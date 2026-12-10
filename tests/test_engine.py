import asyncio
import logging
from typing import Any

import pytest
from nicegui import app

from onesmcp_embeddings_linux.config import EMBEDDING_MAX_TOKENS, Settings, _env_float
from onesmcp_embeddings_linux.engine import (
    MODEL_FILES_MISSING_MESSAGE,
    CpuComputeForbidden,
    EmbeddingsEngine,
    FailedError,
    _CrossEncoder,
)
from onesmcp_embeddings_linux.protocol import MODEL_FILES_MISSING_CODE
from onesmcp_embeddings_linux.server import _warm_up_loop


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


def test_empty_encode_returns_empty_without_touching_model(monkeypatch):
    engine = EmbeddingsEngine(Settings())
    called: list[Any] = []

    def _unexpected(headers):
        called.append(headers)
        raise AssertionError("пустой батч не должен загружать модель")

    monkeypatch.setattr(engine, "_ensure_embedder", _unexpected)

    assert engine.encode([], batch_size=64, headers={}) == []
    assert engine.encode_hybrid([], batch_size=64, headers={}) == []
    assert engine.encode_colbert([], batch_size=64, max_length=512, headers={}) == []
    assert called == []


def test_encode_colbert_returns_dense_sparse_and_token_vectors(monkeypatch):
    engine = EmbeddingsEngine(Settings())
    calls: dict[str, Any] = {}

    class _Fake:
        def encode(self, texts, **kwargs):
            calls["texts"] = texts
            calls["kwargs"] = kwargs
            return {
                "dense_vecs": [[0.5, 0.25] for _ in texts],
                "lexical_weights": [{7: 0.5, 9: 1.0} for _ in texts],
                "colbert_vecs": [[[1.0, 0.0], [0.0, 1.0]] for _ in texts],
            }

    monkeypatch.setattr(engine, "_ensure_embedder", lambda headers: _Fake())

    vectors = engine.encode_colbert(
        ["урок"], batch_size=8, max_length=256, headers={}
    )

    assert calls["texts"] == ["урок"]
    assert calls["kwargs"]["max_length"] == 256
    assert calls["kwargs"]["return_dense"] is True
    assert calls["kwargs"]["return_sparse"] is True
    assert calls["kwargs"]["return_colbert_vecs"] is True
    assert vectors[0].dense == [0.5, 0.25]
    assert vectors[0].sparse_indices == [7, 9]
    assert vectors[0].sparse_values == [0.5, 1.0]
    assert vectors[0].colbert == [[1.0, 0.0], [0.0, 1.0]]
    assert engine.model_ready is True


def test_encode_colbert_rejects_incomplete_result(monkeypatch):
    engine = EmbeddingsEngine(Settings())

    class _Short:
        def encode(self, texts, **kwargs):
            return {
                "dense_vecs": [[0.1] for _ in texts],
                "lexical_weights": [{} for _ in texts],
                "colbert_vecs": [[[0.1]] for _ in texts[:-1]],
            }

    monkeypatch.setattr(engine, "_ensure_embedder", lambda headers: _Short())

    with pytest.raises(FailedError):
        engine.encode_colbert(
            ["первый", "второй"], batch_size=8, max_length=512, headers={}
        )


def test_reranker_failure_is_logged_and_disables_reranker(monkeypatch, caplog):
    engine = EmbeddingsEngine(Settings())

    def _boom(headers=None):
        raise RuntimeError("модель не загрузилась")

    monkeypatch.setattr(engine, "_ensure_reranker", _boom)

    with caplog.at_level(logging.WARNING, logger="onesmcp_embeddings_linux"):
        assert engine.prepare_reranker({}) is None

    assert engine._reranker_failed is True
    assert "не удалось подготовить реранкер" in caplog.text


def test_snapshot_reports_current_model_parameters():
    engine = EmbeddingsEngine(Settings(rerank_mode="off"))

    params = engine.snapshot()["model_parameters"]

    assert params["model"] == "BAAI/bge-m3"
    assert params["context_length"] == 8192
    assert params["embedding_dimensions"] == 1024
    assert params["reranker"] is None
    assert params["rerank_mode"] == "off"


def test_default_context_matches_tokenizer_maximum():
    assert EMBEDDING_MAX_TOKENS == 8192
    # Без переопределения окружения служба берёт предел токенизатора, а не
    # прежние 512 токенов: длинные документы больше не обрезаются молча.
    assert Settings().max_tokens == EMBEDDING_MAX_TOKENS


def test_model_parameters_enable_fp16_only_on_cuda():
    cpu = EmbeddingsEngine(Settings(device="cpu"))
    cuda = EmbeddingsEngine(Settings(device="cuda"))

    assert cpu.model_parameters()["fp16"] is False
    assert cuda.model_parameters()["fp16"] is True
    assert cuda.model_parameters()["reranker"] == "BAAI/bge-reranker-v2-m3"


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
        engine.prepare_reranker({})

    # Запрет CPU — настройка, а не поломка весов: липкий флаг не ставим.
    assert engine._reranker_failed is False


class _RetryEngine:
    """Движок для проверки цикла прогрева в server._warm_up_loop."""

    def __init__(self, outcomes: list[bool]) -> None:
        self._outcomes = list(outcomes)
        self.model_ready = False
        self.warming = False
        self.calls = 0
        self.pauses: list[float] = []
        self.retry_is_set = False

    def begin_warmup(self) -> None:
        self.warming = True

    def end_warmup(self) -> None:
        self.warming = False
        self.retry_is_set = False

    def warm_up(self) -> bool:
        self.calls += 1
        self.model_ready = self._outcomes.pop(0)
        return self.model_ready

    def warmup_pause(self, attempt: int, *, pause: float, max_pause: float) -> float:
        if pause <= 0:
            return 0.0
        return min(max_pause, pause * (2 ** max(0, attempt - 1)))

    def schedule_retry(self, delay: float) -> None:
        self.pauses.append(delay)
        self.retry_is_set = True


def _run_warm_up_loop(engine: _RetryEngine, retry_seconds: float) -> None:
    had_gate = hasattr(app.state, "gpu_gate")
    gate = getattr(app.state, "gpu_gate", None)

    async def _gate(work):
        return work()

    app.state.gpu_gate = _gate
    try:
        asyncio.run(
            _warm_up_loop(engine, Settings(warmup_retry_seconds=retry_seconds))
        )
    finally:
        if had_gate:
            app.state.gpu_gate = gate
        else:
            del app.state.gpu_gate


def test_warm_up_loop_retries_until_model_ready():
    engine = _RetryEngine([False, False, True])

    _run_warm_up_loop(engine, retry_seconds=0.001)

    assert engine.calls == 3
    # Первый заход без паузы, дальше пауза растёт вдвое до верхней границы.
    assert engine.pauses[:2] == pytest.approx([0.001, 0.002])
    assert engine.warming is False
    assert engine.retry_is_set is False


def test_warm_up_retry_can_be_switched_off():
    engine = _RetryEngine([False, False])

    _run_warm_up_loop(engine, retry_seconds=0.0)

    assert engine.calls == 1
    assert engine.pauses == []
    assert engine.warming is False


def test_warm_up_records_preparation_failure_and_survives(monkeypatch):
    engine = EmbeddingsEngine(Settings(rerank_mode="off"))

    def _broken() -> None:
        raise RuntimeError("нет сети, local_files_only")

    monkeypatch.setattr(engine, "prepare_models", _broken)
    monkeypatch.setattr(engine, "encode", lambda *args, **kwargs: [])

    assert engine.warm_up() is False
    assert engine._warmup_attempts == 1
    assert "Файлов модели" in (engine._model_error or "")


def test_env_float_falls_back_to_default_on_typo(monkeypatch):
    monkeypatch.setenv("ONESMCP_TEST_FLOAT", "двадцать")
    assert _env_float("ONESMCP_TEST_FLOAT", 30.0) == 30.0
    monkeypatch.setenv("ONESMCP_TEST_FLOAT", "3.5")
    assert _env_float("ONESMCP_TEST_FLOAT", 30.0) == 3.5
    monkeypatch.delenv("ONESMCP_TEST_FLOAT")
    assert _env_float("ONESMCP_TEST_FLOAT", 30.0) == 30.0


def test_reranker_failure_during_warmup_is_not_sticky(monkeypatch):
    engine = EmbeddingsEngine(Settings(rerank_mode="on"))

    def _broken(headers=None):
        raise RuntimeError("веса ещё докачиваются")

    monkeypatch.setattr(engine, "_ensure_reranker", _broken)

    assert engine.prepare_reranker({}, warming=True) is None
    # Прогрев — не работа с пользователем: сбой не выключает реранкер навсегда.
    assert engine._reranker_failed is False

    assert engine.prepare_reranker({}) is None
    assert engine._reranker_failed is True

