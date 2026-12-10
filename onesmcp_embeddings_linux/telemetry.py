# -*- coding: utf-8 -*-
"""Кольцевая телеметрия запросов для дашборда.

Клиент важнее маршрута: записи хранят IP, peer и User-Agent, поэтому снимок
строит и сводку по клиентам, и текущие запросы «прямо сейчас». Служебные
страницы сами часто опрашивают метрики и не должны искажать статистику.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import Counter, deque
from dataclasses import dataclass
from typing import Any, Callable

log = logging.getLogger("onesmcp_embeddings_linux")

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
        "/docs",
        "/redoc",
        "/openapi.json",
    }
)
# NiceGUI на каждой загрузке страницы тянет десятки своих компонентов;
# это не запросы к модели и не клиенты, которых стоит показывать.
EXCLUDED_PREFIXES = ("/_nicegui/", "/socket.io/")


def is_excluded(route: str) -> bool:
    return route in EXCLUDED_ROUTES or route.startswith(EXCLUDED_PREFIXES)

# Группы отказов для панели: «что чинить» видно сразу.
# queue — GPU занят соседом, это не поломка, а порядок очереди;
# limits — запрос не проходит по нашим пределам (чинит клиент);
# gpu — нет видеокарты; engine — сломалась служба;
# остальные 4xx — клиент, 5xx — сервер.
QUEUE_CODES = frozenset({"warming_up", "indexing", "search", "busy"})
LIMIT_CODES = frozenset({"too_much"})
GPU_CODES = frozenset({"gpu_required"})
ENGINE_CODES = frozenset({"engine_failed", "model_files_missing"})

# Пределы полей: UA приходит от кого угодно, память колец не должна расти.
IP_LIMIT = 64
UA_LIMIT = 160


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


def _clean(value: str | None, limit: int) -> str:
    """Строка для телеметрии: без управляющих символов и лишней длины."""
    if not value:
        return ""
    text = " ".join(str(value).replace("\x00", " ").split())
    return text[:limit]


def client_label(ip: str, user_agent: str) -> str:
    """Короткая подпись клиента для таблиц и графика."""
    address = ip or "—"
    if not user_agent:
        return address
    return f"{address} · {user_agent}"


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
    # Кто прислал запрос: эффективный адрес (X-Forwarded-For, X-Real-IP или
    # peer), peer сокета и User-Agent как есть (обрезанный).
    client_ip: str = ""
    client_peer: str = ""
    user_agent: str = ""
    # Порядковый номер записи: у строки таблицы отказов обязан быть свой ключ,
    # иначе два отказа в одну секунду сливаются в один.
    seq: int = 0


@dataclass(frozen=True)
class _Active:
    started: float
    route: str
    client_ip: str
    client_peer: str
    user_agent: str


class Telemetry:
    def __init__(self, max_records: int = 5000) -> None:
        self._records: deque[Record] = deque(maxlen=max_records)
        self._active: dict[int, _Active] = {}
        self._next_token = 0
        self._next_seq = 0
        self._lock = threading.Lock()
        # Дашборд подписывается здесь: событие важнее опроса по таймеру.
        self.on_record: Callable[[], None] | None = None

    # ---------- события «прямо сейчас» ----------
    def begin(
        self,
        route: str,
        *,
        client_ip: str = "",
        client_peer: str = "",
        user_agent: str = "",
    ) -> int | None:
        """Зарегистрировать выполняющийся запрос; None — служебный маршрут."""
        if is_excluded(route):
            return None
        with self._lock:
            self._next_token += 1
            token = self._next_token
            self._active[token] = _Active(
                started=time.time(),
                route=route,
                client_ip=_clean(client_ip, IP_LIMIT),
                client_peer=_clean(client_peer, IP_LIMIT),
                user_agent=_clean(user_agent, UA_LIMIT),
            )
        self._notify()
        return token

    def end(self, token: int | None) -> None:
        if token is None:
            return
        with self._lock:
            removed = self._active.pop(token, None)
        if removed is not None:
            self._notify()

    def _notify(self) -> None:
        callback = self.on_record
        if callback is None:
            return
        try:
            callback()
        except Exception:  # панель не должна ронять запросы
            log.debug("подписчик телеметрии упал", exc_info=True)

    def record(
        self,
        route: str,
        duration_ms: float,
        status: int,
        *,
        code: str | None = None,
        texts: int = 0,
        body_bytes: int = 0,
        client_ip: str = "",
        client_peer: str = "",
        user_agent: str = "",
    ) -> None:
        if is_excluded(route):
            return
        with self._lock:
            self._next_seq += 1
            self._records.append(
                Record(
                    seq=self._next_seq,
                    ts=time.time(),
                    route=route,
                    duration_ms=duration_ms,
                    status=status,
                    code=code,
                    texts=texts,
                    body_bytes=body_bytes,
                    client_ip=_clean(client_ip, IP_LIMIT),
                    client_peer=_clean(client_peer, IP_LIMIT),
                    user_agent=_clean(user_agent, UA_LIMIT),
                )
            )
        self._notify()

    def snapshot(
        self,
        window_seconds: int = 300,
        buckets: int = 30,
        *,
        include_history: bool = True,
    ) -> dict[str, Any]:
        window = max(1, min(int(window_seconds), 3600))
        count_buckets = max(1, min(int(buckets), 120))
        now = time.time()
        cutoff = now - window
        with self._lock:
            records = [record for record in self._records if record.ts >= cutoff]
            active = list(self._active.items())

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
            route_clients = Counter(
                record.client_ip or "—" for record in inside
            )
            clients_text = ", ".join(
                f"{ip} ×{number}" for ip, number in route_clients.most_common(3)
            )
            if len(route_clients) > 3:
                clients_text += " …"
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
                "clients": len(route_clients),
                "clients_text": clients_text or "—",
            }

        # Клиент — первичная группировка: IP + приложение (User-Agent).
        clients: dict[tuple[str, str], dict[str, Any]] = {}
        for record in records:
            key = (record.client_ip or "—", record.user_agent)
            entry = clients.get(key)
            if entry is None:
                entry = {
                    "ip": key[0],
                    "user_agent": key[1],
                    "peer": record.client_peer,
                    "requests": 0,
                    "errors": 0,
                    "routes": Counter(),
                    "durations": [],
                    "last_ts": 0.0,
                }
                clients[key] = entry
            entry["requests"] += 1
            if record.status >= 400:
                entry["errors"] += 1
            entry["routes"][record.route] += 1
            entry["durations"].append(record.duration_ms)
            entry["last_ts"] = max(entry["last_ts"], record.ts)
            if record.client_peer:
                entry["peer"] = record.client_peer

        active_by_client = Counter(
            (item.client_ip or "—", item.user_agent) for _, item in active
        )
        client_rows: list[dict[str, Any]] = []
        for (ip, user_agent), entry in clients.items():
            requests = entry["requests"]
            client_durations = sorted(entry["durations"])
            routes_text = ", ".join(
                f"{route.lstrip('/')} ×{number}"
                for route, number in entry["routes"].most_common(4)
            )
            if len(entry["routes"]) > 4:
                routes_text += " …"
            client_rows.append(
                {
                    # Ключ группировки: компактная подпись клиента сводит разные
                    # User-Agent к одному имени, а строки таблицы различать надо.
                    "id": f"{ip}|{user_agent}",
                    "client": client_label(ip, user_agent),
                    "ip": ip,
                    "peer": entry["peer"] if entry["peer"] != ip else "",
                    "user_agent": user_agent or "—",
                    "requests": requests,
                    "errors": entry["errors"],
                    "error_percent": (
                        round(100.0 * entry["errors"] / requests, 1)
                        if requests
                        else 0.0
                    ),
                    "active": active_by_client.get((ip, user_agent), 0),
                    "routes": dict(entry["routes"]),
                    "routes_text": routes_text or "—",
                    "avg_ms": (
                        round(sum(client_durations) / len(client_durations), 2)
                        if client_durations
                        else 0.0
                    ),
                    "p95_ms": (
                        _percentile(client_durations, 0.95)
                        if client_durations
                        else 0.0
                    ),
                    "last_ts": round(entry["last_ts"], 3),
                }
            )
        # Сначала те, кто считает прямо сейчас; затем самые активные.
        client_rows.sort(key=lambda row: (-row["active"], -row["requests"], -row["last_ts"]))
        clients_total = len(client_rows)
        client_rows = client_rows[:20]

        active_rows = [
            {
                "id": token,
                "route": item.route,
                "client": client_label(item.client_ip, item.user_agent),
                "ip": item.client_ip or "—",
                "peer": item.client_peer,
                "user_agent": item.user_agent or "—",
                "elapsed_ms": round((now - item.started) * 1000, 1),
                "started": round(item.started, 3),
            }
            for token, item in sorted(active, key=lambda pair: pair[1].started)
        ]

        recent_errors = [
            {
                "id": str(record.seq),
                "ts": round(record.ts, 3),
                "route": record.route,
                "status": record.status,
                "code": record.code,
                "texts": record.texts,
                "body_bytes": record.body_bytes,
                "duration_ms": round(record.duration_ms, 2),
                "client": client_label(record.client_ip, record.user_agent),
                "ip": record.client_ip or "—",
                "user_agent": record.user_agent or "—",
            }
            for record in sorted(failures, key=lambda item: item.ts, reverse=True)[:10]
        ]

        history: list[dict[str, Any]] = []
        if include_history:
            span = window / count_buckets
            # Один проход по записям вместо перебора всех записей в каждом
            # интервале: снимок строится на каждый запрос и должен быть дешёвым.
            buckets: list[list[float]] = [[0, 0.0, 0] for _ in range(count_buckets)]
            for record in records:
                index = int((record.ts - cutoff) / span)
                index = min(count_buckets - 1, max(0, index))
                bucket = buckets[index]
                bucket[0] += 1
                bucket[1] += record.duration_ms
                if record.status >= 400:
                    bucket[2] += 1
            history = [
                {
                    "ts": round(cutoff + (index + 1) * span, 3),
                    "requests": int(bucket[0]),
                    "avg_ms": round(bucket[1] / bucket[0], 2) if bucket[0] else 0.0,
                    "errors": int(bucket[2]),
                }
                for index, bucket in enumerate(buckets)
            ]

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
            "clients": client_rows,
            "clients_total": clients_total,
            "active": active_rows,
            "recent_errors": recent_errors,
            "history": history,
        }


def _percentile(sorted_values: list[float], part: float) -> float:
    index = min(len(sorted_values) - 1, int(len(sorted_values) * part))
    return round(sorted_values[index], 2)
