# -*- coding: utf-8 -*-
"""Настройки службы. Имена повторяют префикс MCP_EMBEDDINGS_ оригинала."""
from __future__ import annotations

import os
from dataclasses import dataclass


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
    max_tokens: int = int(_env("MCP_EMBEDDINGS_MAX_TOKENS", "512"))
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

    # Пауза между повторными прогревами после сбоя, секунды (0 — не повторять).
    warmup_retry_seconds: float = _env_float(
        "ONESMCP_EMBEDDINGS_WARMUP_RETRY_SECONDS", 30.0
    )
