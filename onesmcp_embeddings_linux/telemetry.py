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


@dataclass(frozen=True)
class Record:
    ts: float
    route: str
    duration_ms: float
    status: int


class Telemetry:
    def __init__(self, max_records: int = 5000) -> None:
        self._records: deque[Record] = deque(maxlen=max_records)
        self._lock = threading.Lock()

    def record(self, route: str, duration_ms: float, status: int) -> None:
        if route in EXCLUDED_ROUTES:
            return
        with self._lock:
            self._records.append(
                Record(ts=time.time(), route=route, duration_ms=duration_ms, status=status)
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
        errors = sum(1 for record in records if record.status >= 400)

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
            "avg_ms": round(sum(durations) / total, 2) if total else 0.0,
            "p95_ms": round(durations[min(total - 1, int(total * 0.95))], 2) if total else 0.0,
            "by_route": dict(sorted(by_route.items())),
            "history": history,
        }
