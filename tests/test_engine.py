import logging

import pytest

from onesmcp_embeddings_linux.config import Settings
from onesmcp_embeddings_linux.engine import (
    MODEL_FILES_MISSING_MESSAGE,
    CpuComputeForbidden,
    EmbeddingsEngine,
    FailedError,
    _CrossEncoder,
)
from onesmcp_embeddings_linux.protocol import MODEL_FILES_MISSING_CODE, RerankGroup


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

    def _snapshot(repo_id, *, local_files_only=False, tqdm_class=None, **kwargs):
        if local_files_only:
            raise RuntimeError("нет файлов в кэше")
        observed["kwargs"] = kwargs
        bar = tqdm_class(total=200, initial=0, disable=True)
        bar.update(100)
        observed["during"] = engine.download_status()[0]
        return "/cache/" + repo_id

    monkeypatch.setattr("huggingface_hub.snapshot_download", _snapshot, raising=False)

    engine.prepare_models()

    assert observed["during"]["status"] == "downloading"
    assert observed["during"]["percent"] == 50.0
    assert "onnx/*" in observed["kwargs"]["ignore_patterns"]
    status = engine.download_status()[0]
    assert status["status"] == "ready"
    assert status["percent"] == 100.0
    assert status["cached"] is False
    assert status["downloaded"] == 100
    assert status["repo"] == engine.settings.model
    assert "download" in engine.snapshot()


def test_prepare_models_uses_local_cache_without_downloading(monkeypatch):
    engine = EmbeddingsEngine(Settings(rerank_mode="off"))
    calls = []

    def _snapshot(repo_id, *, local_files_only=False, **kwargs):
        calls.append((repo_id, local_files_only, kwargs))
        return "/cache/" + repo_id

    monkeypatch.setattr("huggingface_hub.snapshot_download", _snapshot, raising=False)

    engine.prepare_models()

    assert len(calls) == 1
    assert calls[0][1] is True
    status = engine.download_status()[0]
    assert status["status"] == "ready"
    assert status["cached"] is True


def test_late_progress_does_not_reset_ready():
    engine = EmbeddingsEngine(Settings(rerank_mode="off"))
    repo = engine.settings.model
    engine._set_download(repo, status="ready", percent=100.0, cached=False, path="/cache")

    engine._report_download(repo, 400, 200)

    status = engine.download_status()[0]
    assert status["status"] == "ready"
    assert status["downloaded"] == 0
    assert status["percent"] == 100.0


def test_missing_weights_get_their_own_error_code():
    engine = EmbeddingsEngine(Settings(rerank_mode="off"))

    with pytest.raises(FailedError) as error, engine._translated():
        raise RuntimeError("cannot find cached files (local_files_only)")

    assert error.value.code == MODEL_FILES_MISSING_CODE
    assert str(error.value) == MODEL_FILES_MISSING_MESSAGE


def test_cpu_forbidden_does_not_mark_reranker_failed():
    engine = EmbeddingsEngine(
        Settings(device="cpu", gpu_required=True, rerank_mode="on")
    )

    with pytest.raises(CpuComputeForbidden):
        engine.rerank_many([RerankGroup("q", [("1", "t")])], headers={})

    # Запрет CPU — настройка, а не поломка весов: липкий флаг не ставим.
    assert engine._reranker_failed is False

