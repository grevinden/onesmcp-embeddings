# -*- coding: utf-8 -*-
"""Кольцевая телеметрия запросов для дашборда."""
from __future__ import annotations

import threading
import time
from collections import Counter, deque
from dataclasses import dataclass
from typing import Any

# Служебные страницы сами часто опрашивают метрики и не должны искажать график.
# `/v1/models` — дешёвая проба клиентов, а не полезная нагрузка.
EXCLUDED_ROUTES = frozenset(
    {
        "/",
        "/dashboard",
        "/metrics",
        "/health",
        "/stats",
        "/v1/models",
        "/favicon.ico",
    }
)

# Группы отказов для панели: «что чинить» видно сразу.
# queue — GPU занят соседом, это не поломка, а порядок очереди;
# limits — запрос не проходит по нашим пределам (чинит клиент);
# gpu — нет видеокарты; engine — сломалась служба;
# остальные 4xx — клиент, 5xx — сервер.
QUEUE_CODES = frozenset({"warming_up", "indexing", "search", "busy"})
LIMIT_CODES = frozenset({"too_much"})
GPU_CODES = frozenset({"gpu_required"})
ENGINE_CODES = frozenset({"engine_failed", "model_files_missing"})


def error_group(code: str | None, status: int) -> str:
    if code in QUEUE_CODES:
        return "queue"
    if code in LIMIT_CODES:
        return "limits"
    if code in GPU_CODES:
        return "gpu"
    if code in ENGINE_CODES:
        return "engine"
    if status >= 500:
        return "server"
    return "client"


@dataclass(frozen=True)
class Record:
    ts: float
    route: str
    duration_ms: float
    status: int
    # Машинный код отказа (search, too_much, engine_failed...) или None.
    code: str | None = None
    # Размер нагрузки: сколько текстов и сколько байт тела получил запрос.
    texts: int = 0
    body_bytes: int = 0


class Telemetry:
    def __init__(self, max_records: int = 5000) -> None:
        self._records: deque[Record] = deque(maxlen=max_records)
        self._lock = threading.Lock()

    def record(
        self,
        route: str,
        duration_ms: float,
        status: int,
        *,
        code: str | None = None,
        texts: int = 0,
        body_bytes: int = 0,
    ) -> None:
        if route in EXCLUDED_ROUTES:
            return
        with self._lock:
            self._records.append(
                Record(
                    ts=time.time(),
                    route=route,
                    duration_ms=duration_ms,
                    status=status,
                    code=code,
                    texts=texts,
                    body_bytes=body_bytes,
                )
            )

    def snapshot(self, window_seconds: int = 300, buckets: int = 30) -> dict[str, Any]:
        window = max(1, min(int(window_seconds), 3600))
        count_buckets = max(1, min(int(buckets), 120))
        now = time.time()
        cutoff = now - window
        with self._lock:
            records = [record for record in self._records if record.ts >= cutoff]

        durations = sorted(record.duration_ms for record in records)
        total = len(durations)
        by_route = Counter(record.route for record in records)
        failures = [record for record in records if record.status >= 400]
        errors = len(failures)

        by_status = Counter(f"{record.status // 100}xx" for record in records)
        error_codes = Counter(
            record.code or f"http_{record.status}" for record in failures
        )
        errors_by_group = Counter(
            error_group(record.code, record.status) for record in failures
        )

        routes: dict[str, dict[str, Any]] = {}
        for route, count in by_route.items():
            inside = [record for record in records if record.route == route]
            route_durations = sorted(record.duration_ms for record in inside)
            route_errors = sum(1 for record in inside if record.status >= 400)
            routes[route] = {
                "requests": count,
                "errors": route_errors,
                "error_percent": round(100.0 * route_errors / count, 1) if count else 0.0,
                "avg_ms": (
                    round(sum(route_durations) / len(route_durations), 2)
                    if route_durations
                    else 0.0
                ),
                "p95_ms": (
                    _percentile(route_durations, 0.95) if route_durations else 0.0
                ),
            }

        recent_errors = [
            {
                "ts": round(record.ts, 3),
                "route": record.route,
                "status": record.status,
                "code": record.code,
                "texts": record.texts,
                "body_bytes": record.body_bytes,
                "duration_ms": round(record.duration_ms, 2),
            }
            for record in sorted(failures, key=lambda item: item.ts, reverse=True)[:10]
        ]

        span = window / count_buckets
        history: list[dict[str, Any]] = []
        for index in range(count_buckets):
            start = cutoff + index * span
            # На грубых часах Windows time.time() может вернуть то же значение
            # для записи и для now: последний интервал обязан включать правый
            # край, иначе свежие запросы не попадают ни в один столбец.
            last = index == count_buckets - 1
            end = now if last else start + span
            inside = [
                record.duration_ms
                for record in records
                if start <= record.ts and (record.ts <= end if last else record.ts < end)
            ]
            history.append(
                {
                    "ts": round(end, 3),
                    "requests": len(inside),
                    "avg_ms": round(sum(inside) / len(inside), 2) if inside else 0.0,
                }
            )

        return {
            "window_seconds": window,
            "updated": round(now, 3),
            "requests": total,
            "errors": errors,
            "error_percent": round(100.0 * errors / total, 1) if total else 0.0,
            "avg_ms": round(sum(durations) / total, 2) if total else 0.0,
            "p95_ms": _percentile(durations, 0.95) if total else 0.0,
            "by_route": dict(sorted(by_route.items())),
            "by_status": dict(sorted(by_status.items())),
            "error_codes": dict(error_codes.most_common()),
            "errors_by_group": dict(errors_by_group.most_common()),
            "routes": dict(sorted(routes.items())),
            "recent_errors": recent_errors,
            "history": history,
        }


def _percentile(sorted_values: list[float], part: float) -> float:
    index = min(len(sorted_values) - 1, int(len(sorted_values) * part))
    return round(sorted_values[index], 2)
