# -*- coding: utf-8 -*-
"""Минимальный HTTP-сервер на стандартной библиотеке.

Повторяет служебные HTTP-роуты mcp_embeddings (/encode, /encode_hybrid,
/rerank) и добавляет OpenAI-совместимые /v1/embeddings и /v1/models.
"""
from __future__ import annotations

import base64
import logging
import os
import struct
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .config import Settings
from .dashboard import DASHBOARD_HTML
from .engine import BusyError, CpuComputeForbidden, EmbeddingsEngine, FailedError
from .protocol import (
    BUSY_CODE,
    GPU_REQUIRED_CODE,
    RETRY_AFTER_SECONDS,
    BadRequest,
    body_json,
    openai_models_payload,
    parse_encode,
    parse_json,
    parse_openai_embeddings,
    parse_rerank,
    send_json,
    send_openai_error,
    send_text,
    too_many,
)
from .telemetry import Telemetry

log = logging.getLogger("onesmcp_embeddings_linux")


def _busy(error: BusyError) -> tuple[dict[str, Any], dict[str, str]]:
    """Тело и заголовки отказа занятости: стабильный код и Retry-After."""
    holder = error.holder
    body: dict[str, Any] = {"error": str(error), "code": holder or BUSY_CODE}
    retry = RETRY_AFTER_SECONDS.get(holder or "", 1)
    return body, {"Retry-After": str(retry)}


def _model_cards(engine: EmbeddingsEngine) -> list[dict[str, Any]]:
    """Карточки /v1/models с текущими параметрами расчёта.

    Служба отдаёт не только ``id``, но и то, с чем она работает сейчас:
    контекст, размерность, устройство, FP16 и параметры реранкера. Клиент,
    который спрашивает параметры модели, получает их без чтения логов.
    """
    params = engine.model_parameters()
    settings = engine.settings
    cards: list[dict[str, Any]] = [
        {
            "id": settings.model,
            "role": "embedding",
            "context_length": params["context_length"],
            "max_tokens": params["context_length"],
            "dimensions": params["embedding_dimensions"],
            "device": params["device"],
            "fp16": params["fp16"],
            "parameters": {
                "model": settings.model,
                "context_length": params["context_length"],
                "max_tokens": params["context_length"],
                "dimensions": params["embedding_dimensions"],
                "embedding_dimensions": params["embedding_dimensions"],
                "device": params["device"],
                "fp16": params["fp16"],
            },
        }
    ]
    reranker: dict[str, Any] = {
        "id": settings.rerank_model,
        "role": "reranker",
        "enabled": params["rerank_mode"] != "off",
        "context_length": params["rerank_max_length"],
        "device": params["device"],
        "fp16": params["fp16"],
        "parameters": {
            "model": settings.rerank_model,
            "context_length": params["rerank_max_length"],
            "device": params["device"],
            "fp16": params["fp16"],
            "rerank_mode": params["rerank_mode"],
            "rerank_batch": params["rerank_batch"],
        },
    }
    cards.append(reranker)
    return cards


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    engine: EmbeddingsEngine
    telemetry: Telemetry

    def log_message(self, fmt: str, *args: Any) -> None:
        log.debug("%s - %s", self.address_string(), fmt % args)

    def _start(self, path: str) -> None:
        self._route = path
        self._started = time.monotonic()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        self._start(parsed.path)
        if parsed.path in {"/", "/dashboard"}:
            send_text(self, 200, DASHBOARD_HTML)
        elif parsed.path == "/metrics":
            query = parse_qs(parsed.query)
            window = query.get("window", ["300"])[0]
            try:
                seconds = int(window)
            except ValueError:
                seconds = 300
            buckets = query.get("buckets", ["30"])[0]
            try:
                count = int(buckets)
            except ValueError:
                count = 30
            send_json(
                self,
                200,
                {
                    "stats": self.engine.snapshot(),
                    "telemetry": self.telemetry.snapshot(
                        window_seconds=seconds, buckets=count
                    ),
                },
            )
        elif parsed.path == "/stats":
            send_json(self, 200, self.engine.snapshot())
        elif parsed.path == "/health":
            send_json(self, 200, {"ok": True})
        elif parsed.path == "/v1/models":
            send_json(self, 200, openai_models_payload(_model_cards(self.engine)))
        else:
            send_json(self, 404, {"error": "не найдено"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        self._start(path)
        try:
            if path == "/encode":
                self._encode(hybrid=False)
            elif path == "/encode_hybrid":
                self._encode(hybrid=True)
            elif path == "/rerank":
                self._rerank()
            elif path == "/v1/embeddings":
                self._openai_embeddings()
            else:
                send_json(self, 404, {"error": "не найдено"})
        except BadRequest:
            send_json(self, 400, {"error": "плохой JSON-запрос"})

    # ---------- маршруты ----------
    def _encode(self, *, hybrid: bool) -> None:
        obj = parse_json(self)
        if isinstance(obj, dict) and "code" in obj and "error" in obj:
            send_json(self, 400, obj)
            return
        texts, batch_size, bulk = parse_encode(obj)
        refusal = too_many(len(texts))
        if refusal is not None:
            send_json(self, 400, refusal)
            return
        try:
            if hybrid:
                vectors = self.engine.encode_hybrid(
                    texts, batch_size=batch_size, bulk=bulk, headers=self.headers
                )
                payload = {"vectors": [asdict(vector) for vector in vectors]}
            else:
                vectors = self.engine.encode(
                    texts, batch_size=batch_size, bulk=bulk, headers=self.headers
                )
                payload = {"vectors": vectors}
            send_json(self, 200, payload)
        except BusyError as error:
            body, headers = _busy(error)
            send_json(self, 503, body, headers=headers)
        except CpuComputeForbidden as error:
            send_json(self, 503, {"error": str(error), "code": GPU_REQUIRED_CODE})
        except FailedError as error:
            send_json(self, 500, {"error": str(error), "code": error.code})

    def _rerank(self) -> None:
        obj = body_json(self)
        if isinstance(obj, dict) and "code" in obj and "error" in obj:
            send_json(self, 400, obj)
            return
        if isinstance(obj, dict) and set(obj) == {"error"}:
            send_json(self, 400, obj)
            return
        try:
            groups, batched = parse_rerank(obj)
        except BadRequest:
            send_json(self, 400, {"error": "плохой JSON-запрос"})
            return
        refusal = too_many(sum(len(group.candidates) for group in groups))
        if refusal is not None:
            send_json(self, 400, refusal)
            return
        try:
            scores, available = self.engine.rerank_many(groups, headers=self.headers)
        except BusyError as error:
            body, headers = _busy(error)
            send_json(self, 503, body, headers=headers)
            return
        except CpuComputeForbidden as error:
            send_json(self, 503, {"error": str(error), "code": GPU_REQUIRED_CODE})
            return
        except FailedError as error:
            send_json(self, 500, {"error": str(error), "code": error.code})
            return
        if batched:
            send_json(self, 200, {"scores": scores, "available": available})
        else:
            send_json(
                self,
                200,
                {"scores": scores[0] if scores else None, "available": available},
            )

    def _openai_embeddings(self) -> None:
        obj = parse_json(self)
        if isinstance(obj, dict) and "error" in obj:
            send_openai_error(self, 400, str(obj["error"]))
            return
        try:
            texts, encoding = parse_openai_embeddings(obj)
        except BadRequest as error:
            send_openai_error(self, 400, str(error))
            return
        refusal = too_many(len(texts))
        if refusal is not None:
            send_openai_error(self, 400, refusal["error"], param="input")
            return
        try:
            vectors = self.engine.encode(
                texts, batch_size=64, bulk=False, headers=self.headers
            )
        except BusyError as error:
            body, headers = _busy(error)
            send_openai_error(
                self,
                503,
                str(error),
                code=body["code"],
                error_type="server_error",
                headers=headers,
            )
            return
        except CpuComputeForbidden as error:
            send_openai_error(
                self, 503, str(error), code="gpu_required", error_type="server_error"
            )
            return
        except FailedError as error:
            send_openai_error(
                self, 500, str(error), code=error.code, error_type="server_error"
            )
            return

        if encoding == "base64":
            embeddings: list[Any] = [
                base64.b64encode(struct.pack(f"<{len(vector)}f", *vector)).decode("ascii")
                for vector in vectors
            ]
        else:
            embeddings = vectors
        tokens = self.engine.count_tokens(texts)
        send_json(
            self,
            200,
            {
                "object": "list",
                "data": [
                    {"object": "embedding", "index": index, "embedding": value}
                    for index, value in enumerate(embeddings)
                ],
                "model": self.engine.settings.model,
                "usage": {"prompt_tokens": tokens, "total_tokens": tokens},
            },
        )


def build_server(settings: Settings | None = None) -> tuple[ThreadingHTTPServer, EmbeddingsEngine]:
    settings = settings or Settings()
    engine = EmbeddingsEngine(settings)
    _Handler.engine = engine
    _Handler.telemetry = Telemetry()
    server = ThreadingHTTPServer((settings.host, settings.port), _Handler)
    server.daemon_threads = True
    return server, engine


def main() -> None:
    level_name = os.environ.get("ONESMCP_EMBEDDINGS_LOGLEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings()
    server, engine = build_server(settings)
    threading.Thread(
        target=engine.warm_up_until_ready,
        kwargs={"pause": settings.warmup_retry_seconds},
        name="warm-up",
        daemon=True,
    ).start()
    cache = os.environ.get("HF_HOME") or "~/.cache/huggingface"
    log.info("кэш Hugging Face: %s", cache)
    log.info(
        "служба эмбеддингов слушает %s:%s, модель=%s, устройство=%s",
        settings.host,
        settings.port,
        settings.model,
        settings.device,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
