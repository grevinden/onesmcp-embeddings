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


def test_prepare_models_reports_progress_and_marks_ready(monkeypatch):
    engine = EmbeddingsEngine(Settings(rerank_mode="off"))
    observed = {}

    def _snapshot(repo_id, *, tqdm_class):
        bar = tqdm_class(total=200, initial=0, disable=True)
        bar.update(100)
        observed["during"] = engine.download_status()[0]
        return "/cache/" + repo_id

    monkeypatch.setattr("huggingface_hub.snapshot_download", _snapshot, raising=False)

    engine.prepare_models()

    assert observed["during"]["status"] == "downloading"
    assert observed["during"]["percent"] == 50.0
    status = engine.download_status()[0]
    assert status["status"] == "ready"
    assert status["percent"] == 100.0
    assert status["cached"] is False
    assert status["repo"] == engine.settings.model
    assert "download" in engine.snapshot()


def test_prepare_models_marks_already_cached(monkeypatch):
    engine = EmbeddingsEngine(Settings(rerank_mode="off"))

    monkeypatch.setattr(
        "huggingface_hub.snapshot_download",
        lambda repo_id, **kwargs: "/cache/" + repo_id,
        raising=False,
    )

    engine.prepare_models()

    status = engine.download_status()[0]
    assert status["status"] == "ready"
    assert status["cached"] is True
