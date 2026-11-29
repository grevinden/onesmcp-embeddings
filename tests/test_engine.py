import logging

import pytest

from onesmcp_embeddings_linux.config import Settings
from onesmcp_embeddings_linux.engine import EmbeddingsEngine, _CrossEncoder


class _FakeTokenizer:
    def __init__(self, *, with_token_types: bool = False) -> None:
        self.with_token_types = with_token_types
        self.calls: list[tuple] = []

    def encode(self, text, *, add_special_tokens=False):
        return list(text)

    def __call__(self, query, text, **kwargs):
        self.calls.append((query, text, kwargs))
        result = {"input_ids": [0, 1, 2, 3]}
        if self.with_token_types:
            result["token_type_ids"] = [0, 0, 1, 1]
        return result


def test_pair_uses_text_pair_without_private_tokenizer_api():
    tokenizer = _FakeTokenizer()
    encoder = _CrossEncoder.__new__(_CrossEncoder)
    encoder.tokenizer = tokenizer

    item = encoder._pair("запрос", "текст", 1024)

    assert item == {"input_ids": [0, 1, 2, 3]}
    assert len(tokenizer.calls) == 1
    query, text, kwargs = tokenizer.calls[0]
    assert (query, text) == ("запрос", "текст")
    assert kwargs == {"add_special_tokens": True, "truncation": True, "max_length": 1024}


def test_pair_keeps_token_type_ids_when_tokenizer_returns_them():
    encoder = _CrossEncoder.__new__(_CrossEncoder)
    encoder.tokenizer = _FakeTokenizer(with_token_types=True)

    item = encoder._pair("q", "t", 512)

    assert item["token_type_ids"] == [0, 0, 1, 1]


def test_count_tokens_uses_loaded_embedder_tokenizer():
    engine = EmbeddingsEngine(Settings())
    engine._embedder = type("_FakeEmbedder", (), {"tokenizer": _FakeTokenizer()})()

    assert engine.count_tokens(["ab", "cde"]) == 5


def test_count_tokens_without_model_returns_zero():
    assert EmbeddingsEngine(Settings()).count_tokens(["ab"]) == 0


def test_reranker_failure_is_logged_and_disables_reranker(monkeypatch, caplog):
    engine = EmbeddingsEngine(Settings())

    def _boom():
        raise RuntimeError("модель не загрузилась")

    monkeypatch.setattr(engine, "_ensure_reranker", _boom)

    with caplog.at_level(logging.WARNING, logger="onesmcp_embeddings_linux"):
        scores, available = engine.rerank_many([])

    assert (scores, available) == (None, False)
    assert engine._reranker_failed is True
    assert "не удалось подготовить реранкер" in caplog.text
