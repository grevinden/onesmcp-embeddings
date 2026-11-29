# -*- coding: utf-8 -*-
"""Движок: одна bge-m3 и один реранкер на процесс, один замок расчёта."""
from __future__ import annotations

import logging
import math
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Generator, Iterable

from .config import Settings
from .protocol import (
    CPU_COMPUTE_FORBIDDEN_MESSAGE,
    ENGINE_FAILED_CODE,
    INDEXING_CODE,
    SEARCH_CODE,
    WARMING_UP_CODE,
    RerankGroup,
    processor_allowed,
)

_BUSY_MESSAGES = {
    WARMING_UP_CODE: "Модель поиска ещё поднимается, повторите запрос.",
    INDEXING_CODE: "Служба эмбеддингов занята расчётом индекса, повторите запрос.",
    SEARCH_CODE: "Модель поиска занята соседним запросом, повторите запрос.",
}
_UNKNOWN_BUSY_MESSAGE = "Модель поиска сейчас занята, повторите запрос."
log = logging.getLogger("onesmcp_embeddings_linux")
MODEL_FILES_MISSING_MESSAGE = (
    "Файлов модели поиска нет в кэше, а скачивать их службе запрещено. "
    "Загрузите модели заранее в HF_HOME и перезапустите службу."
)


class BusyError(RuntimeError):
    def __init__(self, message: str, *, holder: str | None = None) -> None:
        super().__init__(message)
        self.holder = holder


class FailedError(RuntimeError):
    pass


class CpuComputeForbidden(RuntimeError):
    pass


@dataclass
class HybridVector:
    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]


def _resolve_device(requested: str) -> str:
    try:
        import torch
    except Exception:
        return "cpu"
    if requested in {"cuda", "auto"} and torch.cuda.is_available():
        return "cuda"
    return "cpu"


class _CrossEncoder:
    """Прямая обвязка transformers: логит классификатора → sigmoid.

    transformers v5 убрал у быстрых токенизаторов низкоуровневые
    ``build_inputs_with_special_tokens`` и
    ``create_token_type_ids_from_sequences``, поэтому пары собираем обычным
    вызовом токенизатора с ``text_pair`` — результат тот же и без приватных API.
    """

    def __init__(self, model_name: str, device: str, fp16: bool) -> None:
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name)
        self.model.to(device)
        self.model.eval()
        if fp16 and device.startswith("cuda"):
            self.model.half()
        self.device = device

    def _pair(self, query: str, text: str, max_length: int) -> dict[str, Any]:
        encoded = self.tokenizer(
            query,
            text,
            add_special_tokens=True,
            truncation=True,
            max_length=max_length,
        )
        item: dict[str, Any] = {"input_ids": encoded["input_ids"]}
        token_types = encoded.get("token_type_ids")
        if token_types:
            item["token_type_ids"] = token_types
        return item

    def compute_score(
        self, pairs: list[list[str]], *, max_length: int, batch_size: int
    ) -> list[float]:
        import torch

        items = [self._pair(query, text, max_length) for query, text in pairs]
        order = sorted(range(len(items)), key=lambda i: -len(items[i]["input_ids"]))
        scores: list[float | None] = [None] * len(items)
        current_batch = max(1, batch_size)
        for start in range(0, len(order), current_batch):
            indexes = order[start : start + current_batch]
            encoded = self.tokenizer.pad(
                [items[i] for i in indexes], padding=True, return_tensors="pt"
            )
            encoded = {key: value.to(self.device) for key, value in encoded.items()}
            with torch.no_grad():
                logits = self.model(**encoded, return_dict=True).logits.view(-1).float()
            values = logits.cpu().tolist()
            for index, value in zip(indexes, values):
                scores[index] = float(value)
        return [1.0 / (1.0 + math.exp(-float(value))) for value in scores]


class EmbeddingsEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._init_lock = threading.Lock()
        self._holder: str | None = None
        self._model_used = False
        self._rerank_used = False
        self._model_error: str | None = None
        self._embedder: Any = None
        self._reranker: _CrossEncoder | None = None
        self._reranker_failed = False
        self._device = settings.device

    # ---------- состояние ----------
    def snapshot(self) -> dict[str, Any]:
        return {
            "tools": {},
            "model_loaded": self._model_used,
            "reranker_loaded": self._rerank_used,
            "device": self._device,
            "model_name": self.settings.model,
            "busy_with": self._holder,
            "model_error": self._model_error,
            "embeddings_busy": None,
            "gpu_memory": self._gpu_memory(),
        }

    def _gpu_memory(self) -> dict[str, int] | None:
        try:
            import torch

            if not torch.cuda.is_available():
                return None
            free, total = torch.cuda.mem_get_info()
            return {
                "free": int(free),
                "total": int(total),
                "allocated": int(torch.cuda.memory_allocated()),
                "reserved": int(torch.cuda.memory_reserved()),
            }
        except Exception:
            return None

    def count_tokens(self, texts: list[str]) -> int:
        """Точное число токенов для поля ``usage`` в OpenAI-совместимом ответе."""
        tokenizer = getattr(self._embedder, "tokenizer", None)
        if tokenizer is None:
            return 0
        try:
            return int(sum(len(tokenizer.encode(text, add_special_tokens=False)) for text in texts))
        except Exception:
            log.debug("не удалось посчитать токены", exc_info=True)
            return 0

    # ---------- замок ----------
    @contextmanager
    def _gpu(
        self, *, bulk: bool, degradable: bool = False, warming: bool = False
    ) -> Generator[None, None, None]:
        if bulk:
            acquired = self._lock.acquire()
            budget = -1.0
        elif warming:
            acquired = self._lock.acquire(timeout=15.0)
            budget = 15.0
        elif degradable:
            acquired = self._lock.acquire(timeout=1.0)
            budget = 1.0
        else:
            holder = self._holder or ""
            timeout = 15.0 if holder == WARMING_UP_CODE else 1.0
            budget = timeout
            acquired = self._lock.acquire(timeout=timeout)
        if not acquired:
            holder = self._holder
            raise BusyError(
                _BUSY_MESSAGES.get(holder or "", _UNKNOWN_BUSY_MESSAGE), holder=holder
            )
        if warming:
            self._holder = WARMING_UP_CODE
        elif bulk:
            self._holder = INDEXING_CODE
        else:
            self._holder = SEARCH_CODE
        try:
            yield
        finally:
            self._holder = None
            self._lock.release()

    @contextmanager
    def _translated(self, *, marks_model: bool = True) -> Generator[None, None, None]:
        try:
            yield
        except (BusyError, CpuComputeForbidden):
            raise
        except Exception as error:
            explained = _explain(error)
            if marks_model:
                self._model_error = explained
            raise FailedError(explained) from error

    def _check_cpu(self, headers: Any) -> None:
        if (
            self.settings.gpu_required
            and self._device == "cpu"
            and not processor_allowed(headers)
        ):
            raise CpuComputeForbidden(CPU_COMPUTE_FORBIDDEN_MESSAGE)

    # ---------- модели ----------
    def _ensure_embedder(self, headers: Any) -> Any:
        self._check_cpu(headers)
        if self._embedder is not None:
            return self._embedder
        with self._init_lock:
            if self._embedder is None:
                from FlagEmbedding import BGEM3FlagModel

                device = _resolve_device(self.settings.device)
                use_fp16 = self.settings.fp16 and device.startswith("cuda")
                self._embedder = BGEM3FlagModel(
                    self.settings.model,
                    devices=device,
                    use_fp16=use_fp16,
                    query_max_length=self.settings.max_tokens,
                    passage_max_length=self.settings.max_tokens,
                )
                self._device = device
        return self._embedder

    def _ensure_reranker(self) -> _CrossEncoder | None:
        if self.settings.rerank_mode == "off" or self._reranker_failed:
            return None
        if self._reranker is not None:
            return self._reranker
        with self._init_lock:
            if self._reranker is None:
                device = _resolve_device(self.settings.device)
                if self.settings.rerank_mode == "auto" and device != "cuda":
                    return None
                self._reranker = _CrossEncoder(
                    self.settings.rerank_model,
                    device,
                    self.settings.fp16,
                )
                self._device = device
                log.info("реранкер загружен: %s на %s", self.settings.rerank_model, device)
        return self._reranker

    # ---------- расчёт ----------
    def encode(
        self,
        texts: list[str],
        *,
        batch_size: int,
        bulk: bool,
        headers: Any,
        warming: bool = False,
    ) -> list[list[float]]:
        with self._gpu(bulk=bulk, warming=warming):
            with self._translated():
                embedder = self._ensure_embedder(headers)
                result = embedder.encode(
                    texts,
                    batch_size=batch_size,
                    max_length=self.settings.max_tokens,
                    return_dense=True,
                    return_sparse=False,
                    return_colbert_vecs=False,
                )
        vectors = [[float(value) for value in row] for row in result["dense_vecs"]]
        self._model_used = True
        self._model_error = None
        return vectors

    def encode_hybrid(
        self,
        texts: list[str],
        *,
        batch_size: int,
        bulk: bool,
        headers: Any,
    ) -> list[HybridVector]:
        with self._gpu(bulk=bulk):
            with self._translated():
                embedder = self._ensure_embedder(headers)
                result = embedder.encode(
                    texts,
                    batch_size=batch_size,
                    max_length=self.settings.max_tokens,
                    return_dense=True,
                    return_sparse=True,
                    return_colbert_vecs=False,
                )
        vectors = [
            HybridVector(
                dense=[float(value) for value in dense],
                sparse_indices=[int(key) for key in weights],
                sparse_values=[float(value) for value in weights.values()],
            )
            for dense, weights in zip(result["dense_vecs"], result["lexical_weights"])
        ]
        self._model_used = True
        self._model_error = None
        return vectors

    def rerank_many(
        self,
        groups: list[RerankGroup],
        *,
        warming: bool = False,
    ) -> tuple[list[dict[str, float]] | None, bool]:
        try:
            reranker = self._ensure_reranker()
        except Exception:
            log.exception("не удалось подготовить реранкер")
            self._reranker_failed = True
            return None, False
        if reranker is None:
            return None, False
        try:
            with self._gpu(bulk=False, degradable=not warming, warming=warming):
                with self._translated(marks_model=False):
                    all_scores: list[dict[str, float]] = []
                    for group in groups:
                        pairs = [[group.query, text] for _, text in group.candidates]
                        values = reranker.compute_score(
                            pairs,
                            max_length=self.settings.rerank_max_length,
                            batch_size=self.settings.rerank_batch,
                        )
                        all_scores.append(
                            {
                                candidate_id: float(value)
                                for (candidate_id, _), value in zip(group.candidates, values)
                            }
                        )
        except FailedError as error:
            log.warning("реранкинг недоступен: %s", error)
            self._reranker_failed = True
            return None, False
        self._rerank_used = True
        return all_scores, True

    def prepare_models(self) -> None:
        """Скачать недостающие веса в кэш Hugging Face до первого запроса."""
        if not self.settings.auto_download:
            log.info("автозагрузка моделей отключена — используем только локальный кэш")
            return
        repos: list[str] = [self.settings.model]
        if self.settings.rerank_mode != "off" and self.settings.rerank_model not in repos:
            repos.append(self.settings.rerank_model)
        try:
            from huggingface_hub import snapshot_download
        except Exception as error:  # pragma: no cover - зависит от окружения
            log.warning("не могу импортировать huggingface_hub: %s", error)
            return
        for repo in repos:
            log.info("проверяю/скачиваю %s в кэш Hugging Face", repo)
            try:
                path = snapshot_download(repo_id=repo)
            except Exception as error:
                log.warning("не удалось подготовить %s: %s", repo, error)
            else:
                log.info("модель %s готова: %s", repo, path)

    def warm_up(self) -> None:
        self.prepare_models()
        try:
            self.encode(["прогрев"], batch_size=1, bulk=False, headers={}, warming=True)
        except Exception:
            log.exception("прогрев модели эмбеддингов не удался")
        try:
            reranker = self._ensure_reranker()
        except Exception:
            log.exception("прогрев реранкера не удался")
        else:
            if reranker is not None:
                try:
                    self.rerank_many(
                        [RerankGroup("прогрев", [("warmup", "прогрев переоценщика выдачи")])],
                        warming=True,
                    )
                except Exception:
                    log.exception("прогрев реранкера не удался")


def _explain(error: BaseException) -> str:
    text = str(error).lower()
    if any(
        marker in text
        for marker in ("offline mode", "local_files_only", "cached files", "entrynotfound")
    ) or type(error).__name__ in {"LocalEntryNotFoundError", "EntryNotFoundError"}:
        return MODEL_FILES_MISSING_MESSAGE
    return f"Расчёт векторов упал внутри службы: {type(error).__name__}."
