# -*- coding: utf-8 -*-
"""Тело запросов/ответов и пределы — по mcp_embeddings/routes.py поставки.

Здесь только разбор/сборка данных без привязки к HTTP-транспортy: читает и
отправляет ``api.py`` (FastAPI), а коды и пределы остаются общими.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

MAX_TEXTS = 2048
# Мультивектор ColBERT — это вектор на каждый токен, поэтому ответ растёт
# линейно от длины текста: 512 текстов уже дают сотни мегабайт JSON. Предел
# ниже общего: клиент режет работу порциями, как и с MAX_TEXTS.
MAX_COLBERT_TEXTS = 512
# Длина входа для мультивектора по умолчанию. BGE-M3 умеет 8192 токена, но
# ColBERT-представление на пассажах длиннее 512 раздувает и ответ, и хранение;
# клиент может попросить больше явным max_length.
COLBERT_DEFAULT_MAX_LENGTH = 512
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
# расчёта на одном замке рассасывается сама, поэтому другим занятиям хватает
# секунды (``WARMING_UP_CODE`` — единственный случай, где смысл ждать дольше).
RETRY_AFTER_SECONDS = {WARMING_UP_CODE: 15}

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


def error_code(payload: Any) -> str | None:
    """Машинный код отказа из тела ответа обоих форматов (legacy и OpenAI)."""
    if isinstance(payload, dict):
        code = payload.get("code")
        if isinstance(code, str):
            return code
        inner = payload.get("error")
        if isinstance(inner, dict):
            code = inner.get("code")
            if isinstance(code, str):
                return code
    return None


def too_much(reason: str) -> dict[str, Any]:
    return {"error": reason, "code": TOO_MUCH_CODE}


def too_many(count: int) -> dict[str, Any] | None:
    if count <= MAX_TEXTS:
        return None
    return too_much(
        f"в одном запросе {count} {plural_text(count)}, предел — {MAX_TEXTS}: "
        "нарежьте работу порциями"
    )


def too_many_colbert(count: int) -> dict[str, Any] | None:
    if count <= MAX_COLBERT_TEXTS:
        return None
    return too_much(
        f"в одном запросе {count} {plural_text(count)}, предел для мультивектора — "
        f"{MAX_COLBERT_TEXTS}: нарежьте работу порциями"
    )


def decode_json(raw: bytes) -> Any:
    """Разбор JSON-тела: плохой JSON — отдельное исключение маршрута."""
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        raise BadRequest("плохой JSON-запрос") from error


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


def parse_colbert(obj: Any, *, max_tokens: int) -> tuple[list[str], int, int]:
    """Тело ``/encode_colbert``: тексты, батч и длина входа мультивектора.

    ``max_length`` ограничен контекстом модели: просить больше, чем служба
    умеет, — ошибка запроса, а не молчаливое урезание. По умолчанию — 512,
    чтобы ответ и хранение оставались предсказуемыми.
    """
    texts, batch_size, _bulk = parse_encode(obj)
    default = min(COLBERT_DEFAULT_MAX_LENGTH, max_tokens)
    max_length = obj.get("max_length", default)
    if (
        not isinstance(max_length, int)
        or isinstance(max_length, bool)
        or max_length <= 0
        or max_length > max_tokens
    ):
        raise BadRequest("плохой JSON-запрос")
    return texts, batch_size, max_length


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


def openai_error_payload(
    message: str,
    *,
    code: str = "invalid_request_error",
    error_type: str = "invalid_request_error",
    param: str | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "message": message,
            "type": error_type,
            "param": param,
            "code": code,
        }
    }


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
