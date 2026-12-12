# -*- coding: utf-8 -*-
"""Настройки службы. Имена повторяют префикс MCP_EMBEDDINGS_ оригинала."""
from __future__ import annotations

import os
from dataclasses import dataclass

# Токенизатор BAAI/bge-m3 объявляет model_max_length=8192 (позиционных
# эмбеддингов 8194). Это предел контекста модели, он же — значение по умолчанию:
# меньшее значение молча обрезало бы длинные документы.
EMBEDDING_MAX_TOKENS = 8192


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None or value == "" else value


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    try:
        return float(value)
    except ValueError:
        # Опечатка не должна мешать службе подняться: берём умолчание.
        return default


@dataclass(frozen=True)
class Settings:
    model: str = _env("MCP_EMBEDDINGS_MODEL", "BAAI/bge-m3")
    device: str = _env("MCP_EMBEDDINGS_DEVICE", "auto").lower()
    max_tokens: int = int(
        _env("MCP_EMBEDDINGS_MAX_TOKENS", str(EMBEDDING_MAX_TOKENS))
    )
    fp16: bool = _env_bool("MCP_EMBEDDINGS_FP16", True)

    rerank_model: str = _env("MCP_EMBEDDINGS_RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
    rerank_mode: str = _env("MCP_EMBEDDINGS_RERANK_MODE", "auto").lower()
    rerank_max_length: int = int(_env("MCP_EMBEDDINGS_RERANK_MAX_LENGTH", "1024"))
    rerank_batch: int = int(_env("MCP_EMBEDDINGS_RERANK_BATCH", "32"))

    host: str = _env("ONESMCP_EMBEDDINGS_HOST", "127.0.0.1")
    port: int = int(_env("ONESMCP_EMBEDDINGS_PORT", "60174"))

    # Запрет процессора на сервере — как в orig: ONESMCP_GPU_REQUIRED.
    gpu_required: bool = _env_bool("ONESMCP_GPU_REQUIRED", False)
    compute_pass: str = _env("ONESMCP_COMPUTE_PASS", "")

    # Скачивать веса в кэш Hugging Face при первом старте.
    auto_download: bool = _env_bool("ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD", True)

    # Замок GPU (cashews): очередь расчёта без отсечения по времени.
    # TTL — срок жизни самого замка, он обязан переживать самый длинный батч,
    # иначе замок освободится посреди расчёта и впустит соседа.
    gpu_lock_ttl: float = _env_float("ONESMCP_EMBEDDINGS_GPU_LOCK_TTL", 1800.0)
    # Как часто ожидающий проверяет, освободился ли замок.
    gpu_lock_check_interval: float = _env_float(
        "ONESMCP_EMBEDDINGS_GPU_LOCK_CHECK_INTERVAL", 0.02
    )
    # Греть модель фоном при старте службы (выключают только тесты).
    warmup: bool = _env_bool("ONESMCP_EMBEDDINGS_WARMUP", True)

    # Пауза между повторными прогревами после сбоя, секунды (0 — не повторять).
    warmup_retry_seconds: float = _env_float(
        "ONESMCP_EMBEDDINGS_WARMUP_RETRY_SECONDS", 30.0
    )

    # Дисковый кэш результатов расчёта: одинаковые запросы не считаются повторно.
    cache_dir: str = _env(
        "ONESMCP_EMBEDDINGS_CACHE_DIR",
        os.path.expanduser("~/.cache/onesmcp-embeddings/calc"),
    )
    cache_ttl: float = _env_float("ONESMCP_EMBEDDINGS_CACHE_TTL", 86400.0)
