# -*- coding: utf-8 -*-
"""Маршрут ``/encode_colbert`` на живом транспорте FastAPI.

Проверяется ровно то, что увидит клиент: форма JSON (dense, sparse и
токен-векторы), действие ``max_length`` и отказ на батче сверх предела.
Модель заменена заглушкой: здесь важен протокол, а не веса.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from onesmcp_embeddings_linux.api import _gpu_gate_factory, register_routes
from onesmcp_embeddings_linux.config import Settings
from onesmcp_embeddings_linux.engine import EmbeddingsEngine
from onesmcp_embeddings_linux.protocol import MAX_COLBERT_TEXTS


class _FakeEmbedder:
    """Три представления фиксированной формы — как у BGEM3FlagModel."""

    def encode(self, texts, **kwargs):
        return {
            "dense_vecs": [[0.1, 0.2] for _ in texts],
            "lexical_weights": [{1: 0.5, 4: 0.25} for _ in texts],
            "colbert_vecs": [[[1.0, 0.0], [0.0, 1.0]] for _ in texts],
        }


@pytest.fixture
def client(monkeypatch):
    settings = Settings(warmup=False)
    engine = EmbeddingsEngine(settings)
    monkeypatch.setattr(engine, "_ensure_embedder", lambda headers: _FakeEmbedder())
    app = FastAPI()
    app.state.engine = engine
    app.state.gpu_gate = _gpu_gate_factory(settings)
    register_routes(app, settings)
    return TestClient(app)


def test_encode_colbert_returns_all_three_representations(client):
    response = client.post("/encode_colbert", json={"texts": ["урок"]})

    assert response.status_code == 200
    body = response.json()
    assert body["max_length"] == 512
    vector = body["vectors"][0]
    assert vector["dense"] == [0.1, 0.2]
    assert vector["sparse_indices"] == [1, 4]
    assert vector["sparse_values"] == [0.5, 0.25]
    assert vector["colbert"] == [[1.0, 0.0], [0.0, 1.0]]


def test_encode_colbert_honours_explicit_max_length(client):
    body = client.post(
        "/encode_colbert", json={"texts": ["a"], "max_length": 256}
    ).json()

    assert body["max_length"] == 256


def test_encode_colbert_refuses_batch_over_limit(client):
    response = client.post(
        "/encode_colbert", json={"texts": ["a"] * (MAX_COLBERT_TEXTS + 1)}
    )

    assert response.status_code == 400
    payload = response.json()
    assert payload["code"] == "too_much"
    assert "мультивектор" in payload["error"]


def test_encode_colbert_rejects_bad_max_length(client):
    response = client.post(
        "/encode_colbert", json={"texts": ["a"], "max_length": 8193}
    )

    assert response.status_code == 400
    assert response.json() == {"error": "плохой JSON-запрос"}
