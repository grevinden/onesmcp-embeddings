# -*- coding: utf-8 -*-
"""Движок: одна bge-m3 и один реранкер на процесс.

Сериализацию расчёта наедине с GPU обеспечивает внешний гейт
(``api.py`` на замке cashews): движок отвечает за модели, точный расчёт
и отметку ``busy_with`` для телеметрии, но не за очередь запросов.
"""
from __future__ import annotations

import logging
import math
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Generator

from .config import Settings
from .model_files import snapshot_kwargs
from .protocol import (
    CPU_COMPUTE_FORBIDDEN_MESSAGE,
    ENGINE_FAILED_CODE,
    MODEL_FILES_MISSING_CODE,
    WARMING_UP_CODE,
    RerankGroup,
    processor_allowed,
)

log = logging.getLogger("onesmcp_embeddings_linux")
MODEL_FILES_MISSING_MESSAGE = (
    "Файлов модели поиска нет в кэхе, а скачивать их службе запрещено. "
    "Загрузите модели заранее в HF_HOME и перезапустите службу."
)
# Пауза между заходами прогрева: сбой сети или ещё не докачанные веса не должны
# оставлять службу без модели до перезапуска. Верхняя пауза — пять минут.
WARMUP_PAUSE_SECONDS = 30.0
WARMUP_MAX_PAUSE_SECONDS = 300.0
# Плотный вектор bge-m3 фиксирован: 1024 значения, урезать его нельзя.
EMBEDDING_DIMENSIONS = 1024


class FailedError(RuntimeError):
    """Отказ расчёта; ``code`` отличает отсутствие весов от прочих сбоев."""

    def __init__(self, message: str, *, code: str = ENGINE_FAILED_CODE) -> None:
        super().__init__(message)
        self.code = code


class CpuComputeForbidden(RuntimeError):
    pass


@dataclass(frozen=True)
class HybridVector:
    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]

    def __post_init__(self) -> None:
        # Инвариант разреженной части: индекс и вес идут парами.
        if len(self.sparse_indices) != len(self.sparse_values):
            raise ValueError(
                "sparse_indices и sparse_values разной длины: "
                f"{len(self.sparse_indices)} != {len(self.sparse_values)}"
            )


@dataclass(frozen=True)
class MultiVector:
    """Все три представления bge-m3 для одного текста.

    ``dense`` — смысл, ``sparse_*`` — лексические веса BM25, ``colbert`` —
    вектор на каждый токен для late interaction: близость пары считается как
    сумма по токенам запроса максимумов скалярных произведений с токенами
    документа. Токен-векторы приходят от модели уже единичной длины (проверено
    живым вызовом), служба их не пересчитывает; усечение — на клиенте,
    которому видны его собственные бюджеты хранения.
    """

    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]
    colbert: list[list[float]]

    def __post_init__(self) -> None:
        if len(self.sparse_indices) != len(self.sparse_values):
            raise ValueError(
                "sparse_indices и sparse_values разной длины: "
                f"{len(self.sparse_indices)} != {len(self.sparse_values)}"
            )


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
        # busy_with: чем занят расчёт прямо сейчас ("indexing"/"search"/...).
        # Расчёт сериализован гейтом, поэтому метка — простая переменная:
        # пересечения двух расчётов внутри процесса не бывает.
        self._holder: str | None = None
        # Флаг фонового прогрева: он живёт в lifespan сервера, движок хранит
        # его только чтобы показать состояние в /stats и не спорить с запросами.
        self._warming = False
        self._model_used = False
        self._rerank_used = False
        self._model_error: str | None = None
        self._warmup_attempts = 0
        self._warmup_retry_at: float | None = None
        self._embedder: Any = None
        self._reranker: _CrossEncoder | None = None
        self._reranker_failed = False
        self._device = settings.device
        self._downloads: dict[str, dict[str, Any]] = {}
        self._download_lock = threading.Lock()
        self._init_lock = threading.Lock()
        self._started = time.time()
        # Панель подписывается здесь: изменилось состояние — сразу событие,
        # без опроса по таймеру. Колбэк может прийти из потока прогрева.
        self.on_change: Callable[[], None] | None = None

    def _changed(self) -> None:
        callback = self.on_change
        if callback is None:
            return
        try:
            callback()
        except Exception:  # noqa: BLE001 — панель не должна ронять расчёт
            log.debug("подписчик состояния упал", exc_info=True)

    # ---------- состояние ----------
    def model_parameters(self) -> dict[str, Any]:
        """Текущие параметры расчёта: то, с чем служба работает сейчас.

        Значения берутся из неизменяемых ``Settings`` и фактического устройства:
        после загрузки модели ``device`` уже не ``auto``, а ``cuda``/``cpu``.
        FP16 эффективен только на CUDA — на CPU модель всегда во float32.
        """
        return {
            "model": self.settings.model,
            "device": self._device,
            "context_length": self.settings.max_tokens,
            "embedding_dimensions": EMBEDDING_DIMENSIONS,
            "fp16": bool(self.settings.fp16 and self._device.startswith("cuda")),
            "reranker": (
                None
                if self.settings.rerank_mode == "off"
                else self.settings.rerank_model
            ),
            "rerank_mode": self.settings.rerank_mode,
            "rerank_max_length": self.settings.rerank_max_length,
            "rerank_batch": self.settings.rerank_batch,
        }

    def snapshot(self) -> dict[str, Any]:
        from . import __version__

        return {
            "version": __version__,
            "uptime_seconds": int(time.time() - self._started),
            "tools": {},
            "model_loaded": self._model_used,
            "reranker_loaded": self._rerank_used,
            "reranker_failed": self._reranker_failed,
            "device": self._device,
            "model_name": self.settings.model,
            "busy_with": self._holder,
            "warming": self._warming,
            "model_error": self._model_error,
            "warmup_attempts": self._warmup_attempts,
            "warmup_retry_at": self._warmup_retry_at,
            "model_parameters": self.model_parameters(),
            "capabilities": ["dense", "sparse", "colbert"],
            "embeddings_busy": None,
            "gpu_memory": self._gpu_memory(),
            "download": self.download_status(),
        }

    # ---------- прогресс загрузки моделей ----------
    def download_status(self) -> list[dict[str, Any]]:
        with self._download_lock:
            return [dict(item) for item in self._downloads.values()]

    def _set_download(self, repo: str, **fields: Any) -> None:
        with self._download_lock:
            item = self._downloads.setdefault(
                repo,
                {
                    "repo": repo,
                    "status": "pending",
                    "percent": 0.0,
                    "downloaded": 0,
                    "total": 0,
                    "cached": False,
                },
            )
            item.update(fields)
            item["updated"] = round(time.time(), 3)

    def _report_download(self, repo: str, done: int, total: int) -> None:
        with self._download_lock:
            item = self._downloads.setdefault(
                repo,
                {
                    "repo": repo,
                    "status": "pending",
                    "percent": 0.0,
                    "downloaded": 0,
                    "total": 0,
                    "cached": False,
                },
            )
            # Поздние callback'и tqdm не должны перезаписывать итоговый статус.
            if item["status"] in {"ready", "local", "error"}:
                return
            item["downloaded"] = max(int(item.get("downloaded", 0)), int(done))
            item["total"] = max(int(item.get("total", 0)), int(total or 0))
            if item["total"] > 0:
                item["percent"] = round(
                    max(
                        float(item.get("percent", 0.0)),
                        min(100.0, item["downloaded"] * 100.0 / item["total"]),
                    ),
                    1,
                )
                item["status"] = "downloading"
            item["updated"] = round(time.time(), 3)

    def _progress_class(self, repo: str) -> type[Any]:
        """Перехватываем progress bar huggingface_hub для дашборда."""
        from huggingface_hub.utils import tqdm as hf_tqdm

        engine = self

        class _ReportingTqdm(hf_tqdm):  # type: ignore[misc, valid-type]
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                super().__init__(*args, **kwargs)
                # tqdm не увеличивает счётчик, если бары отключены (без TTY),
                # поэтому прогресс ведём сами — он нужен дашборду.
                self._reported = int(kwargs.get("initial", 0) or 0)
                engine._report_download(repo, self._reported, int(self.total or 0))

            def update(self, n: int | float | None = 1) -> bool | None:
                result = super().update(n)
                self._reported += int(n or 0)
                engine._report_download(repo, self._reported, int(self.total or 0))
                return result

            def close(self) -> None:
                engine._report_download(repo, self._reported, int(self.total or 0))
                super().close()

        return _ReportingTqdm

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

    # ---------- состояние готовности ----------
    @property
    def model_ready(self) -> bool:
        """Модель эмбеддингов загружена и хотя бы раз посчитала."""
        return self._model_used

    @property
    def warming(self) -> bool:
        """Фоновый прогрев идёт: попытки или паузы между ними не закончились."""
        return self._warming

    def begin_warmup(self) -> None:
        self._warming = True
        self._changed()

    def end_warmup(self) -> None:
        self._warming = False
        self._warmup_retry_at = None
        self._changed()

    @property
    def reranker_failed(self) -> bool:
        """Отказ реранкера зафиксирован: повторять подготовку бессмысленно."""
        return self._reranker_failed

    def mark_reranker_failed(self) -> None:
        """Реранкер упал на настоящем запросе — больше его не поднимаем."""
        self._reranker_failed = True
        self._changed()

    def schedule_retry(self, delay: float) -> None:
        """Когда служба ждёт следующую попытку прогрева (видно в ``/stats``)."""
        self._warmup_retry_at = time.time() + delay
        self._changed()

    # ---------- расчёт ----------
    @contextmanager
    def holder(self, code: str | None) -> Generator[None, None, None]:
        """Отметка ``busy_with`` на время расчёта (для ``/stats`` и панели).

        Отметка вкладывается: прогрев помечает себя ``warming_up``, а внутренний
        вызов расчёта после завершения восстанавливает внешнюю метку.
        """
        previous = self._holder
        self._holder = code
        self._changed()
        try:
            yield
        finally:
            self._holder = previous
            self._changed()

    @contextmanager
    def _translated(self, *, marks_model: bool = True) -> Generator[None, None, None]:
        try:
            yield
        except CpuComputeForbidden:
            raise
        except Exception as error:
            explained = _explain(error)
            if marks_model:
                self._model_error = explained
            code = (
                MODEL_FILES_MISSING_CODE
                if explained == MODEL_FILES_MISSING_MESSAGE
                else ENGINE_FAILED_CODE
            )
            raise FailedError(explained, code=code) from error

    def _check_cpu(self, headers: Any) -> None:
        if (
            self.settings.gpu_required
            and self._device == "cpu"
            and not processor_allowed(headers)
        ):
            raise CpuComputeForbidden(CPU_COMPUTE_FORBIDDEN_MESSAGE)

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

    def _ensure_reranker(self, headers: Any) -> _CrossEncoder | None:
        if self.settings.rerank_mode == "off" or self._reranker_failed:
            return None
        if self._reranker is not None:
            return self._reranker
        # Запрет процессора обязан быть общим для всех расчётов: иначе
        # ONESMCP_GPU_REQUIRED=1 пропускает переоценку на CPU.
        self._check_cpu(headers)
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

    def encode(
        self,
        texts: list[str],
        *,
        batch_size: int,
        headers: Any,
    ) -> list[list[float]]:
        """Плотные векторы. Захват замка GPU — на совести вызывающего гейта."""
        # Пустой список — не ошибка расчёта: FlagEmbedding на нём падает с
        # AttributeError. Отвечаем пустым результатом, не занимая GPU.
        if not texts:
            return []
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
        headers: Any,
    ) -> list[HybridVector]:
        """См. encode(): захват замка GPU — вне движка."""
        # Пустой батч не должен доходить до FlagEmbedding (см. encode).
        if not texts:
            return []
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

    def encode_colbert(
        self,
        texts: list[str],
        *,
        batch_size: int,
        max_length: int,
        headers: Any,
    ) -> list[MultiVector]:
        """Dense + sparse + ColBERT одним проходом модели.

        Все три представления считаются одним forward pass: клиенту, которому
        нужен мультивектор, почти всегда нужны и dense со sparse для гибридного
        отбора. Захват замка GPU — на совести вызывающего гейта.
        """
        # Пустой батч не должен доходить до FlagEmbedding (см. encode).
        if not texts:
            return []
        with self._translated():
            embedder = self._ensure_embedder(headers)
            result = embedder.encode(
                texts,
                batch_size=batch_size,
                max_length=max_length,
                return_dense=True,
                return_sparse=True,
                return_colbert_vecs=True,
            )
        dense_part = result["dense_vecs"]
        lexical_part = result["lexical_weights"]
        colbert_part = result["colbert_vecs"]
        if not (len(dense_part) == len(lexical_part) == len(colbert_part) == len(texts)):
            raise FailedError(
                "FlagEmbedding вернул неполный набор представлений: "
                f"{len(dense_part)} dense, {len(lexical_part)} sparse, "
                f"{len(colbert_part)} colbert на {len(texts)} текстов"
            )
        vectors = [
            MultiVector(
                dense=[float(value) for value in dense],
                sparse_indices=[int(key) for key in weights],
                sparse_values=[float(value) for value in weights.values()],
                colbert=[
                    [float(value) for value in token] for token in colbert
                ],
            )
            for dense, weights, colbert in zip(
                dense_part, lexical_part, colbert_part
            )
        ]
        self._model_used = True
        self._model_error = None
        return vectors

    def prepare_reranker(
        self, headers: Any = None, *, warming: bool = False
    ) -> _CrossEncoder | None:
        """Поднять реранкер вне замка GPU; ``None`` — переоценка недоступна.

        Отказ подготовиться (веса докачиваются) не липкий при прогреве:
        следующий заход имеет шанс.
        """
        try:
            return self._ensure_reranker(headers)
        except CpuComputeForbidden:
            # Запрет CPU — это не поломка реранкера: липкий флаг не ставим.
            raise
        except Exception:
            log.exception("не удалось подготовить реранкер")
            if not warming:
                self._reranker_failed = True
            return None

    def rerank_compute(
        self, reranker: _CrossEncoder, groups: list[RerankGroup]
    ) -> list[dict[str, float]]:
        """Оценки групп; захват замка GPU — на совести вызывающего гейта."""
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
        self._rerank_used = True
        return all_scores

    def _model_repos(self) -> list[str]:
        repos = [self.settings.model]
        if self.settings.rerank_mode != "off" and self.settings.rerank_model not in repos:
            repos.append(self.settings.rerank_model)
        return repos

    def prepare_models(self) -> None:
        """Скачать недостающие веса в кэш Hugging Face до первого запроса."""
        repos = self._model_repos()
        if not self.settings.auto_download:
            log.info("автозагрузка моделей отключена — используем только локальный кэш")
            for repo in repos:
                self._set_download(repo, status="local", percent=100.0, cached=True)
            return
        for repo in repos:
            self._set_download(
                repo,
                status="checking",
                percent=0.0,
                downloaded=0,
                total=0,
                cached=False,
                error=None,
            )
        try:
            from huggingface_hub import snapshot_download
        except Exception as error:  # pragma: no cover - зависит от окружения
            log.warning("не могу импортировать huggingface_hub: %s", error)
            for repo in repos:
                self._set_download(repo, status="error", error=str(error))
            return
        for repo in repos:
            log.info("проверяю/скачиваю %s в кэш Hugging Face", repo)
            filters = snapshot_kwargs(repo)
            try:
                path = snapshot_download(repo_id=repo, local_files_only=True, **filters)
            except Exception:
                log.debug("в локальном кэше нет полного набора файлов %s", repo, exc_info=True)
            else:
                self._set_download(
                    repo,
                    status="ready",
                    percent=100.0,
                    cached=True,
                    path=path,
                    error=None,
                )
                log.info("модель %s уже есть в локальном кэше: %s", repo, path)
                continue
            try:
                path = snapshot_download(
                    repo_id=repo, tqdm_class=self._progress_class(repo), **filters
                )
            except Exception as error:
                log.warning("не удалось подготовить %s: %s", repo, error)
                self._set_download(repo, status="error", error=str(error))
            else:
                with self._download_lock:
                    downloaded = self._downloads.get(repo, {}).get("downloaded", 0)
                self._set_download(
                    repo,
                    status="ready",
                    percent=100.0,
                    cached=not downloaded,
                    path=path,
                    error=None,
                )
                log.info("модель %s готова: %s", repo, path)

    def warm_up(self) -> bool:
        """Один заход прогрева; ``True`` — модель эмбеддингов готова.

        Наружу ничего не выпускается: поток прогрева обязан дожить до
        следующего захода. Иначе разовый сбой сети или докачки весов оставляет
        службу без модели до ручного перезапуска — а клиент, который ждёт
        ``model_loaded: true``, перестаёт присылать запросы вовсе.
        """
        self._warmup_attempts += 1
        self._warmup_retry_at = None
        try:
            self.prepare_models()
        except Exception as error:
            # Причина видна в /stats: иначе служба молча стояла бы холодной.
            self._model_error = _explain(error)
            log.exception("подготовка моделей не удалась")
        else:
            try:
                with self.holder(WARMING_UP_CODE):
                    self.encode(["прогрев"], batch_size=1, headers={})
            except Exception:
                log.exception("прогрев модели эмбеддингов не удался")
        try:
            reranker = self.prepare_reranker({}, warming=True)
        except CpuComputeForbidden:
            log.info("переоценка на CPU запрещена — реранкер не загружаем")
        else:
            if reranker is not None:
                try:
                    with self.holder(WARMING_UP_CODE):
                        self.rerank_compute(
                            reranker,
                            [RerankGroup("прогрев", [("warmup", "прогрев переоценщика выдачи")])],
                        )
                except Exception:
                    log.exception("прогрев реранкера не удался")
        self._changed()
        return self._model_used

    def warmup_pause(self, attempt: int, *, pause: float, max_pause: float) -> float:
        """Пауза перед следующим заходом прогрева: сбой сети или недокачанные
        веса не должны оставлять службу без модели до перезапуска, поэтому
        пауза растёт экспоненциально, но не выше ``max_pause``.
        """
        if pause <= 0:
            return 0.0
        return min(max_pause, pause * (2 ** max(0, attempt - 1)))


def _explain(error: BaseException) -> str:
    text = str(error).lower()
    if any(
        marker in text
        for marker in ("offline mode", "local_files_only", "cached files", "entrynotfound")
    ) or type(error).__name__ in {"LocalEntryNotFoundError", "EntryNotFoundError"}:
        return MODEL_FILES_MISSING_MESSAGE
    return f"Расчёт векторов упал внутри службы: {type(error).__name__}."
