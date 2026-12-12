# -*- coding: utf-8 -*-
"""HTTP-слой службы: маршруты протокола на FastAPI (приложение NiceGUI).

Wire-совместимость с mcp_embeddings — приоритет №1: коды, тела и пределы
разносит ``protocol.py``, здесь только транспорт. Расчёт сериализуется одним
замком ``locked`` из cashews: очередь ожидания без отсечения по времени,
занятая карта не рождает ошибок — запрос просто ждёт своей очереди.
"""
from __future__ import annotations

import asyncio
import base64
import gzip
import io
import json
import struct
import time
import hashlib
from dataclasses import asdict
from typing import Any, Awaitable, Callable

from cashews import Cache
from cashews.decorators import locked
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response

from .config import Settings
from .engine import CpuComputeForbidden, EmbeddingsEngine, FailedError
from .protocol import (
    GPU_REQUIRED_CODE,
    MAX_PLAIN_BODY,
    RETRY_AFTER_SECONDS,
    WARMING_UP_CODE,
    BadRequest,
    decode_json,
    error_code,
    openai_error_payload,
    openai_models_payload,
    parse_colbert,
    parse_encode,
    parse_openai_embeddings,
    parse_rerank,
    too_many,
    too_many_colbert,
    too_much,
)
from .telemetry import Telemetry

# Один замок на процесс: mem:// живёт в текущем event loop, а служба и так
# обслуживает расчёт по одному за раз.
_gpu_cache = Cache()
_gpu_cache.setup("mem://")

# Дисковый кэш результатов расчёта: повторные одинаковые запросы не считаются.
_result_cache = Cache()
_result_cache_configured = False

# Метка занятия в /stats, пока запрос держит замок.
ENCODE_HOLDER = "encode"
RERANK_HOLDER = "rerank"

# Измерение проверено на uvicorn 0.55 (h11): первый is_disconnected() лишь
# распаузует чтение сокета, а FIN ушедшего клиента цикл событий обрабатывает
# следующим витком. Ждём виток с запасом; 50 мс незаметны рядом с расчётом.
DISCONNECT_SETTLE_SECONDS = 0.05


async def client_gone(request: Request) -> bool:
    """Отключился ли клиент.

    Первый ``is_disconnected()`` при теле запроса больше 64 КиБ (HIGH_WATER
    у uvicorn) всегда возвращает ``False``: до этого чтения буфера сокет
    был на паузе и про FIN ничего не известно. Вызов распаузывает чтение,
    так что повторная проверка после короткой паузы видит настоящий край.
    """
    if await request.is_disconnected():
        return True
    await asyncio.sleep(DISCONNECT_SETTLE_SECONDS)
    return await request.is_disconnected()


class TooMuchBody(Exception):
    """Тело запроса сверх предела: маршрут отвечает ``too_much`` (400)."""


class Refusal(Exception):
    """Готовый отказ разбора тела (как раньше возвращали парсеры старика)."""

    def __init__(self, payload: dict[str, Any]) -> None:
        super().__init__(str(payload))
        self.payload = payload


class BusyRefusal(Exception):
    """Внутренний сигнал: маршрут отвечает 503 «занято/прогрев»."""

    def __init__(self, payload: dict[str, Any], retry_after: str) -> None:
        super().__init__(str(payload))
        self.payload = payload
        self.retry_after = retry_after


def json_response(status: int, payload: Any, headers: dict[str, str] | None = None) -> Response:
    """JSON в той же кодировке, что отдавал старый сервер (кириллица как есть)."""
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return Response(
        content=data,
        status_code=status,
        media_type="application/json; charset=utf-8",
        headers=headers,
    )


def busy_payload(holder: str | None) -> tuple[dict[str, Any], dict[str, str]]:
    """Тело и заголовки занятия GPU: стабильный код и Retry-After."""
    code = holder or WARMING_UP_CODE
    body: dict[str, Any] = {
        "error": "Карта занята — расчёт встанет в очередь и дойдёт до дела.",
        "code": code,
    }
    retry = RETRY_AFTER_SECONDS.get(code, 1)
    return body, {"Retry-After": str(retry)}


async def read_raw(request: Request) -> bytes:
    """Тело с потолком MAX_PLAIN_BODY; сверх предела — отказ до чтения whole."""
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            length = int(declared)
        except ValueError:
            raise BadRequest("плохой JSON-запрос") from None
        if length < 0:
            raise BadRequest("плохой JSON-запрос")
        if length > MAX_PLAIN_BODY:
            raise TooMuchBody("тело запроса больше предела")
    parts: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_PLAIN_BODY:
            raise TooMuchBody("тело запроса больше предела")
        parts.append(chunk)
    # Маршрут прочитал тело до конца — размер нужен телеметрии.
    raw = b"".join(parts)
    request.state.body_size = len(raw)
    return raw


async def plain_body(request: Request) -> Any:
    """Тело /encode и /encode_hybrid: сжатие НЕ принимаем, как в orig."""
    raw = await read_raw(request)
    try:
        return decode_json(raw)
    except BadRequest as error:
        raise Refusal({"error": str(error)}) from error


async def rerank_body(request: Request) -> Any:
    """Тело /rerank: сжатое разжимаем по заголовку, как в orig."""
    raw = await read_raw(request)
    if request.headers.get("content-encoding", "").strip().lower() == "gzip":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                plain = stream.read(MAX_PLAIN_BODY + 1)
        except (OSError, EOFError):
            raise Refusal({"error": "сжатое тело не разжалось"}) from None
        if len(plain) > MAX_PLAIN_BODY:
            raise Refusal(too_much("сжатое тело разворачивается сверх предела"))
        raw = plain
    try:
        return decode_json(raw)
    except BadRequest as error:
        raise Refusal({"error": str(error)}) from error


# ---------- кэш результатов ----------
_CACHE_MISS = object()


def _ensure_result_cache(settings: Settings) -> Cache:
    """Подготовить дисковый кэш результатов (один раз на процесс)."""
    global _result_cache_configured
    if not _result_cache_configured:
        _result_cache.setup(
            "disk://",
            directory=settings.cache_dir,
            shards=1,
            eviction_policy="none",
        )
        _result_cache_configured = True
    return _result_cache


def _cache_key(settings: Settings, route: str, payload: dict[str, Any]) -> str:
    body = {
        "settings": asdict(settings),
        "route": route,
        "payload": payload,
    }
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "calc:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ---------- гейт GPU ----------
# Замок сериализует расчёт: ожидание без таймаута и без ошибок (проверено на
# cashews 7.6: пик параллельных = 1, FIFO, исключение из-под замка пробрасывается).
# TTL переживает самый длинный батч; блокирующий PyTorch уходит в to_thread.
def _gpu_gate_factory(settings: Settings) -> Callable[..., Awaitable[Any]]:
    cache = _ensure_result_cache(settings)

    @locked(
        _gpu_cache,
        ttl=settings.gpu_lock_ttl,
        key="gpu",
        wait=True,
        check_interval=settings.gpu_lock_check_interval,
    )
    async def on_gpu(
        work: Callable[[], Any],
        *,
        cache_key: str | None = None,
        request: Request | None = None,
    ) -> Any:
        # Повторный одинаковый запрос: отдаём готовый результат без расчёта.
        if cache_key is not None and settings.cache_ttl > 0:
            cached = await cache.get(cache_key, default=_CACHE_MISS)
            if cached is not _CACHE_MISS:
                return cached
        # Клиент мог отвалиться, пока ждал очередь: расчёт запускать не нужно.
        if request is not None and await client_gone(request):
            return None
        value = await asyncio.to_thread(work)
        if cache_key is not None and settings.cache_ttl > 0:
            await cache.set(cache_key, value, expire=settings.cache_ttl)
        return value

    return on_gpu


def engine_busy(engine: EmbeddingsEngine) -> bool:
    """Прогрев ещё идёт, а модель не готова: считаем не раньше времени."""
    return engine.warming and not engine.model_ready


# ---------- карточки моделей ----------
def model_cards(engine: EmbeddingsEngine) -> list[dict[str, Any]]:
    """Карточки /v1/models с текущими параметрами расчёта (как у предка)."""
    params = engine.model_parameters()
    settings = engine.settings
    cards: list[dict[str, Any]] = [
        {
            "id": settings.model,
            "role": "embedding",
            "context_length": params["context_length"],
            "max_tokens": params["context_length"],
            "dimensions": params["embedding_dimensions"],
            "capabilities": ["dense", "sparse", "colbert"],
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
                "capabilities": ["dense", "sparse", "colbert"],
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


# ---------- телеметрия ----------
# Предел для извлечения кода отказа: тела ошибок маленькие, больше не читаем.
_ERROR_BODY_LIMIT = 8192


class TelemetryMiddleware:
    """Чистый ASGI-слой: пишет каждый ответ (маршрут, длительность, статус, код).

    Статус и начало тела подсматриваем в ``send`` — ответ не буферизуется
    целиком. Route-хелперы кладывают в ``request.state`` размер тела и число
    текстов; состояние лежит в scope, поэтому видно отсюда. Служебные маршруты
    отсеивает сам ``Telemetry.record``. Клиент (IP и User-Agent) запоминается
    и на время выполнения, чтобы панель показывала, кто считает прямо сейчас.
    """

    def __init__(self, app: Any, telemetry: Telemetry) -> None:
        self.app = app
        self.telemetry = telemetry

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "?")
        client_ip, client_peer, user_agent = client_identity(scope)
        token = self.telemetry.begin(
            path,
            client_ip=client_ip,
            client_peer=client_peer,
            user_agent=user_agent,
        )
        started = time.monotonic()
        status = 500
        head = bytearray()

        async def send_wrapper(message: dict) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            elif message["type"] == "http.response.body" and len(head) < _ERROR_BODY_LIMIT:
                head.extend(message.get("body", b"")[: _ERROR_BODY_LIMIT - len(head)])
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            state = scope.get("state", {})
            code: str | None = None
            if status >= 400:
                code = error_code(_json_head(bytes(head)))
            try:
                self.telemetry.record(
                    path,
                    (time.monotonic() - started) * 1000,
                    status,
                    code=code,
                    texts=state.get("texts", 0) or 0,
                    body_bytes=state.get("body_size", 0) or 0,
                    client_ip=client_ip,
                    client_peer=client_peer,
                    user_agent=user_agent,
                )
            finally:
                self.telemetry.end(token)


def _header(scope: dict, name: str) -> str:
    """Значение первого заголовка с именем ``name`` (без учёта регистра)."""
    for key, value in scope.get("headers", ()):
        if key.decode("latin-1").lower() == name:
            return value.decode("latin-1")
    return ""


def client_identity(scope: dict) -> tuple[str, str, str]:
    """Кто прислал запрос: (эффективный IP, peer сокета, User-Agent).

    Эффективный адрес — первый ``X-Forwarded-For``, затем ``X-Real-IP``,
    иначе адрес TCP-соединения. Гейтвей пробрасывает заголовки, поэтому за
    ним видно не «192.168.1.x», а настоящего клиента. Значения только
    отображаются и обрезаются телеметрией; доверять им как авторизации нельзя.
    """
    peer = (scope.get("client") or ("", 0))[0]
    forwarded = _header(scope, "x-forwarded-for").split(",")[0].strip()
    real = _header(scope, "x-real-ip").strip()
    return forwarded or real or peer, peer, _header(scope, "user-agent")


def _json_head(raw: bytes) -> Any:
    """Начало тела ответа как JSON; не распарсалось — кода нет."""
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


# ---------- маршруты ----------
def register_routes(app: FastAPI, settings: Settings) -> None:
    """Все HTTP-роуты протокола на приложении (NiceGUI-апп — тоже FastAPI)."""

    def engine_of(request: Request) -> EmbeddingsEngine:
        return request.app.state.engine

    def gate_of(request: Request) -> Callable[..., Awaitable[Any]]:
        gate = getattr(request.app.state, "gpu_gate", None)
        if gate is None:
            gate = _gpu_gate_factory(settings)
            request.app.state.gpu_gate = gate
        return gate

    def note_texts(request: Request, count: int) -> None:
        request.state.texts = count

    def refusal_or_none(obj: Any) -> Response | None:
        if isinstance(obj, dict) and "code" in obj and "error" in obj:
            return json_response(400, obj)
        return None

    async def compute(
        request: Request,
        work: Callable[[], Any],
        *,
        route: str,
        payload: dict[str, Any],
    ) -> Any:
        """Расчёт под замком, но не раньше конца прогрева."""
        cache_key = _cache_key(settings, route, payload)
        if settings.cache_ttl > 0:
            cached = await _ensure_result_cache(settings).get(cache_key, default=_CACHE_MISS)
            if cached is not _CACHE_MISS:
                return cached
        engine = engine_of(request)
        if engine_busy(engine):
            body, headers = busy_payload(WARMING_UP_CODE)
            raise BusyRefusal(body, headers["Retry-After"])
        return await gate_of(request)(
            work,
            cache_key=cache_key,
            request=request,
        )

    @app.get("/")
    async def root() -> Response:
        return RedirectResponse(url="/dashboard", status_code=307)

    @app.get("/health")
    async def health() -> Response:
        return json_response(200, {"ok": True})

    @app.get("/stats")
    async def stats(request: Request) -> Response:
        return json_response(200, engine_of(request).snapshot())

    @app.get("/metrics")
    async def metrics(request: Request) -> Response:
        query = request.query_params
        try:
            seconds = int(query.get("window", "300"))
        except ValueError:
            seconds = 300
        try:
            buckets = int(query.get("buckets", "30"))
        except ValueError:
            buckets = 30
        return json_response(
            200,
            {
                "stats": engine_of(request).snapshot(),
                "telemetry": request.app.state.telemetry.snapshot(
                    window_seconds=seconds, buckets=buckets
                ),
            },
        )

    @app.get("/v1/models")
    async def models(request: Request) -> Response:
        return json_response(200, openai_models_payload(model_cards(engine_of(request))))

    async def encode_route(request: Request, *, hybrid: bool) -> Response:
        try:
            obj = await plain_body(request)
        except TooMuchBody:
            return json_response(
                400, too_much(f"тело запроса больше предела {MAX_PLAIN_BODY} байт")
            )
        except Refusal as refusal:
            return json_response(400, refusal.payload)
        refusal = refusal_or_none(obj)
        if refusal is not None:
            return refusal
        try:
            texts, batch_size, _bulk = parse_encode(obj)
        except BadRequest:
            return json_response(400, {"error": "плохой JSON-запрос"})
        note_texts(request, len(texts))
        too = too_many(len(texts))
        if too is not None:
            return json_response(400, too)
        engine = engine_of(request)

        def work() -> Any:
            # Метка занятия ставится внутри замка: очередь ожидающих не должна
            # выглядеть в /stats так, будто считает.
            with engine.holder(ENCODE_HOLDER):
                if hybrid:
                    vectors = engine.encode_hybrid(
                        texts, batch_size=batch_size, headers=request.headers
                    )
                    return {"vectors": [asdict(vector) for vector in vectors]}
                return {
                    "vectors": engine.encode(
                        texts, batch_size=batch_size, headers=request.headers
                    )
                }

        try:
            payload = await compute(
                request,
                work,
                route="encode_hybrid" if hybrid else "encode",
                payload={"texts": texts, "hybrid": hybrid},
            )
        except BusyRefusal as busy:
            return json_response(
                503, busy.payload, {"Retry-After": busy.retry_after}
            )
        except CpuComputeForbidden as error:
            return json_response(
                503, {"error": str(error), "code": GPU_REQUIRED_CODE}
            )
        except FailedError as error:
            return json_response(500, {"error": str(error), "code": error.code})
        if payload is None:
            return Response(status_code=204)
        return json_response(200, payload)

    @app.post("/encode")
    async def encode(request: Request) -> Response:
        return await encode_route(request, hybrid=False)

    @app.post("/encode_hybrid")
    async def encode_hybrid(request: Request) -> Response:
        return await encode_route(request, hybrid=True)

    @app.post("/encode_colbert")
    async def encode_colbert(request: Request) -> Response:
        """Dense + sparse + ColBERT: все представления bge-m3 одним проходом.

        Расширение протокола: у родной mcp_embeddings такого маршрута нет, поэтому
        клиенты зовут его явно. Ответ тяжёлый — длина ``colbert`` растёт по
        токенам, поэтому предел текстов ниже, а длина входа ограничена
        ``max_length`` (по умолчанию 512).
        """
        try:
            obj = await plain_body(request)
        except TooMuchBody:
            return json_response(
                400, too_much(f"тело запроса больше предела {MAX_PLAIN_BODY} байт")
            )
        except Refusal as refusal:
            return json_response(400, refusal.payload)
        refusal = refusal_or_none(obj)
        if refusal is not None:
            return refusal
        try:
            texts, batch_size, max_length = parse_colbert(
                obj, max_tokens=settings.max_tokens
            )
        except BadRequest:
            return json_response(400, {"error": "плохой JSON-запрос"})
        note_texts(request, len(texts))
        too = too_many_colbert(len(texts))
        if too is not None:
            return json_response(400, too)
        engine = engine_of(request)

        def work() -> Any:
            with engine.holder(ENCODE_HOLDER):
                vectors = engine.encode_colbert(
                    texts,
                    batch_size=batch_size,
                    max_length=max_length,
                    headers=request.headers,
                )
                return {
                    "vectors": [asdict(vector) for vector in vectors],
                    "max_length": max_length,
                }

        try:
            payload = await compute(
                request,
                work,
                route="encode_colbert",
                payload={"texts": texts, "max_length": max_length},
            )
        except BusyRefusal as busy:
            return json_response(
                503, busy.payload, {"Retry-After": busy.retry_after}
            )
        except CpuComputeForbidden as error:
            return json_response(
                503, {"error": str(error), "code": GPU_REQUIRED_CODE}
            )
        except FailedError as error:
            return json_response(500, {"error": str(error), "code": error.code})
        if payload is None:
            return Response(status_code=204)
        return json_response(200, payload)

    @app.post("/rerank")
    async def rerank(request: Request) -> Response:
        try:
            obj = await rerank_body(request)
        except TooMuchBody:
            return json_response(
                400, too_much(f"тело запроса больше предела {MAX_PLAIN_BODY} байт")
            )
        except Refusal as refusal:
            return json_response(400, refusal.payload)
        refusal = refusal_or_none(obj)
        if refusal is not None:
            return refusal
        if isinstance(obj, dict) and set(obj) == {"error"}:
            return json_response(400, obj)
        try:
            groups, batched = parse_rerank(obj)
        except BadRequest:
            return json_response(400, {"error": "плохой JSON-запрос"})
        note_texts(
            request, sum(len(group.candidates) for group in groups)
        )
        too = too_many(sum(len(group.candidates) for group in groups))
        if too is not None:
            return json_response(400, too)
        engine = engine_of(request)
        try:
            reranker = await asyncio.to_thread(
                engine.prepare_reranker, request.headers
            )
        except CpuComputeForbidden as error:
            return json_response(503, {"error": str(error), "code": GPU_REQUIRED_CODE})
        if reranker is None:
            # Переоценка недоступна (off/отказ/CPU) — это не ошибка запроса:
            # клиент получает available=false, как и раньше.
            empty: Any = [] if batched else None
            return json_response(200, {"scores": empty, "available": False})

        def work() -> list[dict[str, float]]:
            with engine.holder(RERANK_HOLDER):
                return engine.rerank_compute(reranker, groups)

        try:
            scores = await compute(
                request,
                work,
                route="rerank",
                payload={
                    "batched": batched,
                    "groups": [
                        {
                            "query": group.query,
                            "candidates": [
                                {"id": cid, "text": text}
                                for cid, text in group.candidates
                            ],
                        }
                        for group in groups
                    ],
                },
            )
        except BusyRefusal as busy:
            return json_response(
                503, busy.payload, {"Retry-After": busy.retry_after}
            )
        except CpuComputeForbidden as error:
            engine.mark_reranker_failed()
            return json_response(
                503, {"error": str(error), "code": GPU_REQUIRED_CODE}
            )
        except FailedError as error:
            engine.mark_reranker_failed()
            return json_response(500, {"error": str(error), "code": error.code})
        if scores is None:
            return Response(status_code=204)
        if batched:
            return json_response(200, {"scores": scores, "available": True})
        return json_response(
            200,
            {"scores": scores[0] if scores else None, "available": True},
        )

    @app.post("/v1/embeddings")
    async def openai_embeddings(request: Request) -> Response:
        try:
            obj = await plain_body(request)
        except TooMuchBody:
            return json_response(
                400,
                openai_error_payload(
                    f"тело запроса больше предела {MAX_PLAIN_BODY} байт"
                ),
            )
        except Refusal as refusal:
            return json_response(
                400, openai_error_payload(str(refusal.payload.get("error", "")))
            )
        if isinstance(obj, dict) and "error" in obj:
            return json_response(400, openai_error_payload(str(obj["error"])))
        try:
            texts, encoding = parse_openai_embeddings(obj)
        except BadRequest as error:
            return json_response(400, openai_error_payload(str(error)))
        note_texts(request, len(texts))
        too = too_many(len(texts))
        if too is not None:
            return json_response(
                400,
                openai_error_payload(
                    str(too["error"]), code=too["code"], param="input"
                ),
            )
        engine = engine_of(request)

        def work() -> list[list[float]]:
            with engine.holder(ENCODE_HOLDER):
                return engine.encode(texts, batch_size=64, headers=request.headers)

        try:
            vectors = await compute(
                request,
                work,
                route="v1/embeddings",
                payload={"texts": texts, "encoding_format": encoding},
            )
        except BusyRefusal as busy:
            payload = openai_error_payload(
                str(busy.payload.get("error", "")),
                code=str(busy.payload.get("code", WARMING_UP_CODE)),
                error_type="server_error",
            )
            return json_response(503, payload, headers={"Retry-After": busy.retry_after})
        except CpuComputeForbidden as error:
            return json_response(
                503,
                openai_error_payload(
                    str(error),
                    code=GPU_REQUIRED_CODE,
                    error_type="server_error",
                ),
            )
        except FailedError as error:
            return json_response(
                500,
                openai_error_payload(
                    str(error), code=error.code, error_type="server_error"
                ),
            )
        if vectors is None:
            return Response(status_code=204)

        if encoding == "base64":
            embeddings: list[Any] = [
                base64.b64encode(struct.pack(f"<{len(vector)}f", *vector)).decode("ascii")
                for vector in vectors
            ]
        else:
            embeddings = vectors
        tokens = engine.count_tokens(texts)
        return json_response(
            200,
            {
                "object": "list",
                "data": [
                    {"object": "embedding", "index": index, "embedding": value}
                    for index, value in enumerate(embeddings)
                ],
                "model": engine.settings.model,
                "usage": {"prompt_tokens": tokens, "total_tokens": tokens},
            },
        )
