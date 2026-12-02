# -*- coding: utf-8 -*-
"""Тело запросов/ответов и пределы — по mcp_embeddings/routes.py поставки."""
from __future__ import annotations

import gzip
import io
import json
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler
from typing import Any

MAX_TEXTS = 2048
# Потолок тела запроса — 8 МиБ. Длина отдельного текста не ограничивается:
# токенизатор всё равно обрежет её до MCP_EMBEDDINGS_MAX_TOKENS.
MAX_PLAIN_BODY = 8 * 1024 * 1024

TOO_MUCH_CODE = "too_much"
GPU_REQUIRED_CODE = "gpu_required"
ENGINE_FAILED_CODE = "engine_failed"
MODEL_FILES_MISSING_CODE = "model_files_missing"

WARMING_UP_CODE = "warming_up"
INDEXING_CODE = "indexing"
SEARCH_CODE = "search"
# Замок занят, но держатель не назван: клиенту всё равно нужен стабильный код.
BUSY_CODE = "busy"

# Сколько клиенту подождать перед повтором: прогрев идёт минутами, а очередь
# поиска/индексации на одном замке рассасывается за секунды.
RETRY_AFTER_SECONDS = {WARMING_UP_CODE: 15, INDEXING_CODE: 1, SEARCH_CODE: 1}

CPU_COMPUTE_FORBIDDEN_MESSAGE = (
    "Серверу нечем считать отпечатки: видеокарта недоступна, "
    "а расчёт на процессоре на сервере отменён. "
    "Индексация и поиск подождут появления видеокарты."
)


@dataclass(frozen=True)
class RerankGroup:
    query: str
    candidates: list[tuple[str, str]]


class BadRequest(Exception):
    pass


def plural_text(count: int) -> str:
    last_two = count % 100
    last = count % 10
    if 11 <= last_two <= 14:
        return "текстов"
    if last == 1:
        return "текст"
    if 2 <= last <= 4:
        return "текста"
    return "текстов"


def _record(handler: BaseHTTPRequestHandler, status: int) -> None:
    telemetry = getattr(handler, "telemetry", None)
    if telemetry is None:
        return
    started = getattr(handler, "_started", None)
    elapsed = 0.0 if started is None else (time.monotonic() - started) * 1000
    telemetry.record(getattr(handler, "_route", "?"), elapsed, status)


def send_json(
    handler: BaseHTTPRequestHandler,
    status: int,
    payload: Any,
    *,
    headers: dict[str, str] | None = None,
) -> None:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    for key, value in (headers or {}).items():
        handler.send_header(key, value)
    handler.end_headers()
    handler.wfile.write(data)
    _record(handler, status)


def send_text(
    handler: BaseHTTPRequestHandler,
    status: int,
    body: str,
    *,
    content_type: str = "text/html; charset=utf-8",
) -> None:
    data = body.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)
    _record(handler, status)


def too_much(reason: str) -> dict[str, Any]:
    return {"error": reason, "code": TOO_MUCH_CODE}


def too_many(count: int) -> dict[str, Any] | None:
    if count <= MAX_TEXTS:
        return None
    return too_much(
        f"в одном запросе {count} {plural_text(count)}, предел — {MAX_TEXTS}: "
        "нарежьте работу порциями"
    )


def _discard(handler: BaseHTTPRequestHandler, length: int) -> None:
    """Сбросить непринятое тело, чтобы соединение осталось пригодным."""
    while length > 0:
        chunk = handler.rfile.read(min(length, 65536))
        if not chunk:
            break
        length -= len(chunk)


def read_raw(handler: BaseHTTPRequestHandler) -> bytes | dict[str, Any]:
    """Сырое тело с потолком; при превышении возвращает готовый отказ."""
    encoding = handler.headers.get("Transfer-Encoding", "").strip().lower()
    if encoding == "chunked":
        parts: list[bytes] = []
        size = 0
        too_large = False
        while True:
            line = handler.rfile.readline().strip()
            try:
                chunk_size = int(line.split(b";", 1)[0], 16)
            except ValueError:
                raise BadRequest("плохой JSON-запрос")
            if chunk_size == 0:
                handler.rfile.readline()
                break
            size += chunk_size
            if size > MAX_PLAIN_BODY:
                too_large = True
            if too_large:
                _discard(handler, chunk_size)
            else:
                parts.append(handler.rfile.read(chunk_size))
            handler.rfile.read(2)
        if too_large:
            return too_much(f"тело запроса больше предела {MAX_PLAIN_BODY} байт")
        return b"".join(parts)

    raw_length = handler.headers.get("Content-Length", "0")
    try:
        length = int(raw_length)
    except ValueError:
        raise BadRequest("плохой JSON-запрос")
    if length < 0:
        raise BadRequest("плохой JSON-запрос")
    if length > MAX_PLAIN_BODY:
        _discard(handler, length)
        return too_much(f"тело запроса больше предела {MAX_PLAIN_BODY} байт")
    return handler.rfile.read(length)


def body_json(handler: BaseHTTPRequestHandler) -> Any | dict[str, Any]:
    """Тело /rerank: сжатое разжимаем по заголовку, как в orig."""
    raw = read_raw(handler)
    if isinstance(raw, dict):
        return raw
    if handler.headers.get("content-encoding", "").strip().lower() == "gzip":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                plain = stream.read(MAX_PLAIN_BODY + 1)
        except (OSError, EOFError):
            return {"error": "сжатое тело не разжалось"}
        if len(plain) > MAX_PLAIN_BODY:
            return too_much("сжатое тело разворачивается сверх предела")
        raw = plain
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"error": "плохой JSON-запрос"}


def parse_json(handler: BaseHTTPRequestHandler) -> Any | dict[str, Any]:
    """Тело /encode и /encode_hybrid: сжатие НЕ принимаем, как в orig."""
    raw = read_raw(handler)
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"error": "плохой JSON-запрос"}


def parse_encode(obj: Any) -> tuple[list[str], int, bool]:
    if not isinstance(obj, dict):
        raise BadRequest("плохой JSON-запрос")
    texts = obj.get("texts")
    if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
        raise BadRequest("плохой JSON-запрос")
    batch_size = obj.get("batch_size", 64)
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size <= 0:
        raise BadRequest("плохой JSON-запрос")
    bulk = obj.get("bulk", True)
    if not isinstance(bulk, bool):
        raise BadRequest("плохой JSON-запрос")
    return texts, batch_size, bulk


def parse_rerank(obj: Any) -> tuple[list[RerankGroup], bool]:
    if not isinstance(obj, dict):
        raise BadRequest("плохой JSON-запрос")
    batched = "groups" in obj
    if batched:
        raw_groups = obj.get("groups")
        if not isinstance(raw_groups, list):
            raise BadRequest("плохой JSON-запрос")
        groups = [_one_group(item) for item in raw_groups]
    else:
        groups = [_one_group(obj)]
    return groups, batched


def _one_group(obj: Any) -> RerankGroup:
    if not isinstance(obj, dict):
        raise BadRequest("плохой JSON-запрос")
    query = obj.get("query")
    candidates = obj.get("candidates")
    if not isinstance(query, str) or not isinstance(candidates, list):
        raise BadRequest("плохой JSON-запрос")
    pairs: list[tuple[str, str]] = []
    for item in candidates:
        if (
            not isinstance(item, (list, tuple))
            or len(item) != 2
            or not isinstance(item[0], str)
            or not isinstance(item[1], str)
        ):
            raise BadRequest("плохой JSON-запрос")
        pairs.append((item[0], item[1]))
    return RerankGroup(query=query, candidates=pairs)


def parse_openai_embeddings(obj: Any) -> tuple[list[str], str]:
    """Разбор тела ``POST /v1/embeddings`` в стиле OpenAI API."""
    if not isinstance(obj, dict):
        raise BadRequest("плохой JSON-запрос")
    value = obj.get("input")
    if isinstance(value, str):
        texts = [value]
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        texts = value
    else:
        raise BadRequest("поле input должно быть строкой или массивом строк")
    model = obj.get("model", "")
    if not isinstance(model, str):
        raise BadRequest("поле model должно быть строкой")
    encoding = obj.get("encoding_format", "float")
    if encoding not in {"float", "base64"}:
        raise BadRequest("поддерживаются encoding_format=float и base64")
    return texts, encoding


def send_openai_error(
    handler: BaseHTTPRequestHandler,
    status: int,
    message: str,
    *,
    code: str = "invalid_request_error",
    error_type: str = "invalid_request_error",
    param: str | None = None,
    headers: dict[str, str] | None = None,
) -> None:
    send_json(
        handler,
        status,
        {
            "error": {
                "message": message,
                "type": error_type,
                "param": param,
                "code": code,
            }
        },
        headers=headers,
    )


def openai_models_payload(
    models: list[str | dict[str, Any]],
) -> dict[str, Any]:
    """Собрать OpenAI-список моделей, сохраняя параметры карточек.

    Строка превращается в минимальную карточку, dict — в карточку с
    дополнительными полями (``context_length``, ``dimensions`` и т.п.).
    Повторяющиеся ``id`` схлопываются, порядок первого вхождения сохраняется.
    """
    created = int(time.time())
    data: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in models:
        card = {"id": item} if isinstance(item, str) else dict(item)
        identifier = card.get("id")
        if not isinstance(identifier, str) or identifier in seen:
            continue
        seen.add(identifier)
        card.setdefault("object", "model")
        card.setdefault("created", created)
        card.setdefault("owned_by", "onesmcp-embeddings")
        data.append(card)
    return {"object": "list", "data": data}


def processor_allowed(headers: Any) -> bool:
    value = headers.get("x-onesmcp-compute-processor", "")
    return str(value).strip().lower() not in {"", "0"}
