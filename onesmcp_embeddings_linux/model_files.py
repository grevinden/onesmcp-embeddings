# -*- coding: utf-8 -*-
"""Список файлов, которые реально нужны onnx-независимым моделям.

``snapshot_download`` без фильтров тянет весь репозиторий. В BAAI/bge-m3
вместе с нужным ``pytorch_model.bin`` (~2.27 ГБ) скачивается ещё и
``onnx/model.onnx_data`` (~2.27 ГБ), который FlagEmbedding не использует.
"""
from __future__ import annotations

from typing import Any

# =============================================================================
# ДЛЯ РАЗРАБОТЧИКОВ: файлы, которые нужны для загрузки моделей в кэш.
# Если добавляете новую модель, явно перечислите её файлы здесь, чтобы не
# скачивать лишние веса из репозитория.
# =============================================================================

_MODEL_FILES: dict[str, dict[str, list[str]]] = {
    "BAAI/bge-m3": {
        "allow_patterns": ["*.json", "*.model", "*.bin", "*.safetensors", "*.pt", "1_Pooling/*"],
        "ignore_patterns": ["onnx/*", "imgs/*"],
    },
    "BAAI/bge-reranker-v2-m3": {
        "allow_patterns": ["*.json", "*.model", "*.bin", "*.safetensors"],
        "ignore_patterns": ["assets/*"],
    },
}


def snapshot_kwargs(repo: str) -> dict[str, Any]:
    """Параметры ``snapshot_download`` для известных моделей.

    Для неизвестного репозитория возвращает пустой словарь: поведение
    huggingface_hub по умолчанию (скачать всё) сохраняется.
    """
    settings = _MODEL_FILES.get(repo)
    return {key: list(value) for key, value in settings.items()} if settings else {}
