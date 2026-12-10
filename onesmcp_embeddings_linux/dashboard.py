# -*- coding: utf-8 -*-
"""Живое состояние панели: bindable-модель и событийное обновление.

Страница не перерисовывается по таймеру. Источники событий — телеметрия
(каждый запрос и его завершение) и движок (прогрев, занятость GPU). Событие
будит корутину, она собирает снимок и обновляет только те элементы, чьи
данные изменились: тексты — через bindable-свойства, таблицы — через
``update_rows``, графики — через ``options`` + ``update``.
"""
from __future__ import annotations

import asyncio
import html
import logging
import time
from dataclasses import field
from typing import Any

from nicegui import binding, ui

from .engine import EmbeddingsEngine
from .telemetry import Telemetry

log = logging.getLogger("onesmcp_embeddings_linux")

# Период, на котором обновляются часы/аптайм и истекающие окна статистики.
# Сами данные приходят событиями, поэтому это не «перезагрузка страницы».
TICK_SECONDS = 1.0
# Пачка событий (например, 20 параллельных запросов) собирается в один снимок.
COALESCE_SECONDS = 0.15
# Сколько клиентов показывать на графике, в карточках и в таблице.
CHART_CLIENTS = 10
CARD_CLIENTS = 8
TABLE_CLIENTS = 20
WINDOW_SECONDS = 300

# Один и тот же цвет маршрута во всех визуализациях: полосы, donut, легенда.
ROUTE_PALETTE = [
    "#22d3ee",
    "#a78bfa",
    "#f472b6",
    "#fbbf24",
    "#34d399",
    "#60a5fa",
    "#fb923c",
    "#e879f9",
]


@binding.bindable_dataclass
class DashboardState:
    # Заголовок и статус модели.
    title: str = "one-s-mcp · эмбеддинги"
    status_html: str = '<span class="dot"></span><span>модель не загружена</span>'
    busy_text: str = ""
    busy: bool = False
    retry_text: str = ""
    retry: bool = False
    model_error_text: str = ""
    has_model_error: bool = False
    # Состояние службы.
    device: str = "—"
    model_name: str = "—"
    uptime: str = "—"
    attempts: str = "0"
    reranker: str = "—"
    download_text: str = ""
    has_download: bool = False
    # KPI.
    kpi_requests: str = "0"
    kpi_requests_sub: str = f"за {WINDOW_SECONDS // 60} минут"
    kpi_errors: str = "0"
    kpi_errors_sub: str = "0%"
    kpi_p95: str = "—"
    kpi_p95_sub: str = "среднее —"
    kpi_active: str = "0"
    kpi_active_sub: str = "очередь GPU"
    kpi_clients: str = "0"
    kpi_clients_sub: str = "уникальных"
    updated: str = "ещё не было событий"
    # Инфографика и группировка по клиентам.
    flow_html: str = ""
    clients_html: str = ""
    legend_html: str = ""
    has_clients: bool = False
    # Запросы «прямо сейчас».
    active_text: str = "сейчас никто не считает"
    active_rows: list[dict[str, Any]] = field(default_factory=list)
    active_count: int = 0
    clients_rows: list[dict[str, Any]] = field(default_factory=list)
    clients_note: str = ""
    has_more_clients: bool = False
    # Легенда к donut: маршрут, число, доля.
    donut_legend_html: str = ""
    # Маршруты и отказы.
    routes_rows: list[dict[str, Any]] = field(default_factory=list)
    recent_rows: list[dict[str, Any]] = field(default_factory=list)
    group_queue: int = 0
    group_limits: int = 0
    group_gpu: int = 0
    group_engine: int = 0
    group_client: int = 0
    group_server: int = 0
    codes_text: str = ""
    has_codes: bool = False
    # Графики: клиенты×маршруты, доли маршрутов, поток запросов.
    chart_options: dict[str, Any] = field(default_factory=dict)
    donut_options: dict[str, Any] = field(default_factory=dict)
    history_options: dict[str, Any] = field(default_factory=dict)


class DashboardHub:
    def __init__(self, engine: EmbeddingsEngine, telemetry: Telemetry) -> None:
        self.engine = engine
        self.telemetry = telemetry
        self.state = DashboardState()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.Event | None = None
        self._task: asyncio.Task | None = None
        # (элемент, поле состояния): таблицы и графики обновляются точечно.
        self._widgets: list[tuple[Any, str]] = []
        self._last: dict[tuple[int, str], Any] = {}
        # Время последнего события телеметрии: на простое не тикает.
        self._last_event: float | None = None

    # ---------- жизненный цикл ----------
    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        self.telemetry.on_record = self._notify
        self.engine.on_change = self._notify_threadsafe
        self._task = asyncio.create_task(self._run(), name="dashboard")
        self.refresh()

    async def stop(self) -> None:
        self.telemetry.on_record = None
        self.engine.on_change = None
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    # ---------- события ----------
    def _notify(self) -> None:
        """Запрос записан/завершён: будим сборщик снимка."""
        self._last_event = time.time()
        wake = self._wake
        if wake is not None:
            wake.set()

    def _notify_threadsafe(self) -> None:
        """Движок мог измениться из потока прогрева — переносим в event loop."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._notify)
        except RuntimeError:
            pass

    async def _run(self) -> None:
        assert self._wake is not None
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=TICK_SECONDS)
            except TimeoutError:
                pass
            else:
                self._wake.clear()
                # Собираем пачку событий: один снимок вместо десяти.
                await asyncio.sleep(COALESCE_SECONDS)
            try:
                self.refresh()
            except Exception:  # панель не должна падать целиком
                log.exception("обновление панели не удалось")

    # ---------- обновление состояния ----------
    def register(self, element: Any, field_name: str) -> None:
        """Таблица или график, которому нужен push при изменении данных."""
        self._widgets.append((element, field_name))

    def refresh(self) -> None:
        stats = self.engine.snapshot()
        telemetry = self.telemetry.snapshot(
            window_seconds=WINDOW_SECONDS,
            include_history=True,
        )
        now = time.time()
        state = self.state

        version = str(stats.get("version", ""))
        state.title = f"one-s-mcp · эмбеддинги {version}".strip()
        warming = bool(stats.get("warming"))
        ready = bool(stats.get("model_loaded"))
        if warming:
            status = "прогрев модели"
            dot = "warm"
        elif ready:
            status = "модель готова"
            dot = "ready"
        else:
            status = "модель не загружена"
            dot = "down"
        state.status_html = (
            f'<span class="dot {dot}"></span><span>{html.escape(status)}</span>'
        )

        busy = stats.get("busy_with")
        state.busy = bool(busy)
        state.busy_text = f"считает: {busy}" if busy else ""

        retry_at = stats.get("warmup_retry_at")
        if retry_at:
            left = max(0, int(retry_at - now))
            state.retry = True
            state.retry_text = f"повтор прогрева через {left} с"
        else:
            state.retry = False
            state.retry_text = ""

        model_error = stats.get("model_error")
        state.has_model_error = bool(model_error)
        state.model_error_text = f"ошибка модели: {model_error}" if model_error else ""

        state.device = str(stats.get("device", "—"))
        state.model_name = str(stats.get("model_name", "—"))
        state.uptime = _duration(int(stats.get("uptime_seconds", 0)))
        state.attempts = str(stats.get("warmup_attempts", 0))
        if stats.get("reranker_failed"):
            state.reranker = "отказ"
        elif stats.get("reranker_loaded"):
            state.reranker = "готов"
        else:
            state.reranker = "не загружен"

        downloads = stats.get("download") or []
        active_downloads = [
            item
            for item in downloads
            if item.get("status") in {"pending", "checking", "downloading"}
        ]
        state.has_download = bool(active_downloads)
        state.download_text = "; ".join(
            f"{item.get('repo', '?')}: {_download_progress(item)}"
            for item in active_downloads
        )

        routes: dict[str, dict[str, Any]] = telemetry.get("routes") or {}
        colors = _route_colors(routes)
        clients = telemetry.get("clients") or []
        active_rows = telemetry.get("active") or []

        # KPI — то, что видно с первого взгляда.
        state.kpi_requests = str(telemetry["requests"])
        state.kpi_errors = str(telemetry["errors"])
        state.kpi_errors_sub = f"{telemetry['error_percent']}% от всех"
        state.kpi_p95 = f"{telemetry['p95_ms']:g} мс" if telemetry["requests"] else "—"
        state.kpi_p95_sub = (
            f"среднее {telemetry['avg_ms']:g} мс"
            if telemetry["requests"]
            else "среднее —"
        )
        state.kpi_active = str(len(active_rows))
        state.kpi_active_sub = "в работе" if busy else "очередь GPU"
        clients_total = int(telemetry.get("clients_total", len(clients)))
        state.kpi_clients = str(clients_total)
        state.kpi_clients_sub = "уникальных"
        state.has_more_clients = clients_total > TABLE_CLIENTS
        state.clients_note = (
            f"Показаны {TABLE_CLIENTS} самых активных из {clients_total}; "
            "KPI учитывает всех."
            if state.has_more_clients
            else ""
        )

        state.flow_html = _flow_html(
            clients=len(clients),
            active=len(active_rows),
            busy=str(busy) if busy else "",
            status={"ready": "готова", "warm": "прогрев", "down": "не загружена"}[dot],
            dot=dot,
        )
        state.clients_html = _clients_html(clients[:CARD_CLIENTS], colors)
        state.legend_html = _legend_html(routes, colors)
        state.donut_legend_html = _donut_legend_html(routes, colors)
        state.has_clients = bool(clients)

        state.active_count = len(active_rows)
        state.active_text = (
            f"сейчас выполняются: {len(active_rows)}"
            if active_rows
            else "сейчас никто не считает"
        )
        state.active_rows = [
            {
                # Токен запроса из телеметрии: два одинаковых запроса одного
                # клиента, начатые в одну секунду, остаются разными строками.
                "id": str(item["id"]),
                "started": _clock(item["started"]),
                "client": _compact_client(item["ip"], item["user_agent"]),
                "route": item["route"],
                "waiting": f"{item['elapsed_ms'] / 1000:.0f} с",
            }
            for item in active_rows
        ]

        state.clients_rows = [
            {
                "id": row["id"],
                "client": _compact_client(row["ip"], row["user_agent"]),
                "active": row["active"],
                "requests": row["requests"],
                "errors": row["errors"],
                "routes_text": row["routes_text"],
                "p95_ms": row["p95_ms"],
                "last_time": _clock(row["last_ts"]),
            }
            for row in clients[:TABLE_CLIENTS]
        ]
        state.chart_options = _chart_options(clients, colors)
        state.donut_options = _donut_options(routes, colors)
        state.history_options = _history_options(telemetry.get("history") or [])

        state.routes_rows = [
            {
                "route": route,
                "requests": item["requests"],
                "errors": item["errors"],
                "avg_ms": item["avg_ms"],
                "p95_ms": item["p95_ms"],
                "clients_text": item["clients_text"],
            }
            for route, item in routes.items()
        ]

        groups = telemetry.get("errors_by_group") or {}
        state.group_queue = int(groups.get("queue", 0))
        state.group_limits = int(groups.get("limits", 0))
        state.group_gpu = int(groups.get("gpu", 0))
        state.group_engine = int(groups.get("engine", 0))
        state.group_client = int(groups.get("client", 0))
        state.group_server = int(groups.get("server", 0))
        codes = telemetry.get("error_codes") or {}
        state.has_codes = bool(codes)
        state.codes_text = "коды: " + ", ".join(
            f"{code} ×{number}" for code, number in codes.items()
        )

        state.recent_rows = [
            {
                "id": item["id"],
                "time": _clock(item["ts"]),
                "client": _compact_client(item["ip"], item["user_agent"]),
                "route": item["route"],
                "status": item["status"],
                "code": item.get("code") or "—",
                "duration_ms": item["duration_ms"],
                "texts": item["texts"],
            }
            for item in telemetry.get("recent_errors") or []
        ]

        # Время последнего события: на простое не тикает, поэтому это не
        # «обновление каждую секунду», а честная метка изменения данных.
        if self._last_event is not None:
            state.updated = f"последнее событие {_clock(self._last_event)}"
        self._push_widgets()

    def _push_widgets(self) -> None:
        alive: list[tuple[Any, str]] = []
        for element, field_name in self._widgets:
            key = (id(element), field_name)
            if element.is_deleted:
                self._last.pop(key, None)
                continue
            alive.append((element, field_name))
            value = getattr(self.state, field_name)
            if self._last.get(key) == value:
                continue
            if isinstance(element, ui.table):
                element.update_rows(value)
            elif isinstance(element, ui.echart):
                element._props["options"] = value
                element.update()
            # Запоминаем только после успешного обновления: если браузер
            # отвалился, следующий снимок попробует отправить данные снова.
            self._last[key] = value
        self._widgets = alive


def _duration(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} с"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} мин {seconds} с"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} ч {minutes} мин"


def _clock(ts: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(ts))


def _download_progress(item: dict[str, Any]) -> str:
    percent = item.get("percent")
    if percent is None:
        return str(item.get("status", "?"))
    return f"{item.get('status', '')} {percent}%".strip()


def _app_label(user_agent: str) -> str:
    """Короткое имя приложения для карточек и графика."""
    ua = (user_agent or "").strip()
    if not ua or ua == "—":
        return "без User-Agent"
    for marker, name in (
        ("Edg/", "Edge"),
        ("OPR/", "Opera"),
        ("Chrome/", "Chrome"),
        ("Firefox/", "Firefox"),
        ("Safari/", "Safari"),
    ):
        if marker in ua:
            return name
    for marker, name in (
        ("python-requests", "python-requests"),
        ("Python-urllib", "Python-urllib"),
        ("aiohttp", "aiohttp"),
        ("okhttp", "okhttp"),
        ("curl/", "curl"),
        ("httpx", "httpx"),
    ):
        if marker in ua:
            return name
    return ua[:22]


def _route_colors(routes: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Цвет маршрута постоянен: по имени, а не по текущей популярности.

    Иначе при смене лидера маршруты менялись бы цветами прямо на глазах.
    Порядок легенды при этом остаётся по числу запросов.
    """
    ordered = sorted(routes)
    return {
        route: ROUTE_PALETTE[index % len(ROUTE_PALETTE)]
        for index, route in enumerate(ordered)
    }


def _compact_client(ip: str, user_agent: str) -> str:
    """Короткая подпись клиента для таблиц: адрес и приложение."""
    return f"{ip} · {_app_label(user_agent)}"


def _donut_legend_html(
    routes: dict[str, dict[str, Any]], colors: dict[str, str]
) -> str:
    total = sum(item["requests"] for item in routes.values())
    if not total:
        return ""
    rows = []
    for route, item in sorted(
        routes.items(), key=lambda pair: (-pair[1]["requests"], pair[0])
    ):
        percent = 100.0 * item["requests"] / total
        rows.append(
            '<div class="dl-row">'
            f'<span class="dl-dot" style="background:{colors.get(route, "#64748b")}"></span>'
            f'<span class="dl-name" title="{html.escape(route)}">'
            f"{html.escape(route)}</span>"
            f'<span class="dl-count">{item["requests"]}</span>'
            f'<span class="dl-pct">{percent:.0f}%</span>'
            "</div>"
        )
    return '<div class="donut-legend">' + "".join(rows) + "</div>"


def _flow_html(*, clients: int, active: int, busy: str, status: str, dot: str) -> str:
    """Схема конвейера: клиенты → очередь → GPU → модель, со счётчиками."""
    live = " live" if active else ""
    gpu_value = html.escape(busy) if busy else "простаивает"
    gpu_title = f' title="{gpu_value}"' if busy else ""
    gpu_hint = "выполняется" if busy else "свободен"
    return (
        '<div class="flow">'
        f'<div class="flow-node"><span class="flow-kicker">КЛИЕНТЫ</span>'
        f'<b>{clients}</b><span class="flow-sub">уникальных</span></div>'
        f'<div class="flow-link{live}"></div>'
        f'<div class="flow-node"><span class="flow-kicker">В РАБОТЕ</span>'
        f'<b>{active}</b><span class="flow-sub">запросов</span></div>'
        f'<div class="flow-link{live}"></div>'
        f'<div class="flow-node accent"><span class="flow-kicker">GPU</span>'
        f'<b{gpu_title}>{gpu_value}</b><span class="flow-sub">{gpu_hint}</span></div>'
        f'<div class="flow-link"></div>'
        f'<div class="flow-node"><span class="flow-kicker">МОДЕЛЬ</span>'
        f'<b><span class="dot {dot}"></span>{html.escape(status)}</b>'
        f'<span class="flow-sub">bge-m3 + reranker</span></div>'
        "</div>"
    )


def _clients_html(
    clients: list[dict[str, Any]], colors: dict[str, str]
) -> str:
    """Карточки клиентов: IP, приложение, сегментная полоса маршрутов."""
    if not clients:
        return (
            '<div class="empty-state">Пока ни одного запроса. '
            "Отправьте <code>/encode</code> или <code>/v1/embeddings</code> — "
            "карточка появится сразу.</div>"
        )
    blocks: list[str] = []
    for row in clients:
        total = max(1, int(row["requests"]))
        segments = "".join(
            '<span class="seg" style="width:'
            f"{max(2.0, 100.0 * count / total):.1f}%;"
            f'background:{colors.get(route, "#64748b")}" '
            f'title="{html.escape(route)}: {count}"></span>'
            for route, count in sorted(
                (row.get("routes") or {}).items(), key=lambda pair: -pair[1]
            )
        )
        live = ""
        if row["active"]:
            live = (
                '<span class="client-badge live">● считает '
                f'{int(row["active"])}</span>'
            )
        errors = ""
        if row["errors"]:
            errors = (
                f'<span class="client-badge err">✕ {int(row["errors"])}</span>'
            )
        peer = ""
        if row.get("peer") and row["peer"] != row["ip"]:
            peer = f'title="через {html.escape(row["peer"])}"'
        blocks.append(
            '<div class="client-card">'
            '<div class="client-head">'
            '<div class="client-id">'
            f'<span class="client-ip" {peer}>{html.escape(row["ip"])}</span>'
            f'<span class="client-app">{html.escape(_app_label(row["user_agent"]))}</span>'
            f"</div>"
            f'<div class="client-badges">{live}{errors}</div>'
            "</div>"
            f'<div class="segbar">{segments}</div>'
            '<div class="client-meta">'
            f'<span><b>{int(row["requests"])}</b> запросов</span>'
            f'<span>p95 <b>{row["p95_ms"]:g} мс</b></span>'
            f'<span>{_clock(row["last_ts"])}</span>'
            "</div>"
            "</div>"
        )
    return '<div class="clients-grid">' + "".join(blocks) + "</div>"


def _legend_html(routes: dict[str, dict[str, Any]], colors: dict[str, str]) -> str:
    if not routes:
        return ""
    chips = "".join(
        '<span class="legend-chip">'
        f'<i style="background:{colors.get(route, "#64748b")}"></i>'
        f"{html.escape(route)} <b>{item['requests']}</b></span>"
        for route, item in sorted(
            routes.items(), key=lambda pair: (-pair[1]["requests"], pair[0])
        )
    )
    return f'<div class="legend">{chips}</div>'


def _tooltip() -> dict[str, Any]:
    return {
        "backgroundColor": "rgba(8, 13, 24, .96)",
        "borderColor": "rgba(148, 163, 184, .25)",
        "textStyle": {"color": "#e2e8f0", "fontSize": 12},
        "extraCssText": "border-radius:10px;box-shadow:0 12px 30px rgba(0,0,0,.45);",
    }


def _chart_options(
    clients: list[dict[str, Any]], colors: dict[str, str]
) -> dict[str, Any]:
    """Горизонтальные полосы: клиент — полоса, маршрут — сектор полосы."""
    rows = [row for row in clients if row["requests"]]
    # Стабильный порядок по объёму: строки не переставляются на каждом
    # событии и не «прыгают» во время анимации. Активные клиенты видны
    # в таблице и на карточках, а столбик всё равно растёт.
    rows.sort(key=lambda row: (-row["requests"], row["ip"], row["user_agent"]))
    rows = rows[:CHART_CLIENTS]
    if not rows:
        return {"xAxis": [], "yAxis": [], "series": []}
    routes = sorted(
        {route for row in rows for route in (row.get("routes") or {})},
        key=lambda route: (
            -sum((row.get("routes") or {}).get(route, 0) for row in rows),
            route,
        ),
    )
    labels = [
        f"{row['ip']} · {_app_label(row['user_agent'])}" for row in rows
    ]
    series = [
        {
            "name": route,
            "type": "bar",
            "stack": "routes",
            "barMaxWidth": 22,
            "itemStyle": {"color": colors.get(route, "#64748b"), "borderRadius": 3},
            "emphasis": {"focus": "series"},
            "data": [(row.get("routes") or {}).get(route, 0) for row in rows],
        }
        for route in routes
    ]
    return {
        "backgroundColor": "transparent",
        "animationDuration": 600,
        "animationDurationUpdate": 250,
        "animationEasing": "cubicOut",
        "textStyle": {"color": "#94a3b8", "fontFamily": "inherit"},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, **_tooltip()},
        "legend": {
            "top": 0,
            "type": "scroll",
            "textStyle": {"color": "#94a3b8"},
            "icon": "roundRect",
        },
        "grid": {"left": 8, "right": 28, "top": 42, "bottom": 26, "containLabel": True},
        "xAxis": {
            "type": "value",
            "minInterval": 1,
            "name": "запросов",
            "nameLocation": "middle",
            "nameGap": 26,
            "nameTextStyle": {"color": "#64748b"},
            "axisLabel": {"color": "#64748b"},
            "splitLine": {"lineStyle": {"color": "rgba(148,163,184,.10)"}},
        },
        "yAxis": {
            "type": "category",
            "data": labels,
            "inverse": True,
            "axisLabel": {"width": 210, "overflow": "truncate", "color": "#cbd5e1"},
            "axisLine": {"lineStyle": {"color": "rgba(148,163,184,.18)"}},
        },
        "series": series,
    }


def _donut_options(
    routes: dict[str, dict[str, Any]], colors: dict[str, str]
) -> dict[str, Any]:
    items = sorted(routes.items(), key=lambda pair: -pair[1]["requests"])
    if not items:
        return {}
    total = sum(item["requests"] for _, item in items)
    return {
        "backgroundColor": "transparent",
        "animationDuration": 700,
        "animationEasing": "cubicOut",
        "textStyle": {"color": "#94a3b8", "fontFamily": "inherit"},
        "tooltip": {"trigger": "item", **_tooltip()},
        "legend": {"show": False},
        "series": [
            {
                "type": "pie",
                "radius": ["58%", "82%"],
                "center": ["50%", "46%"],
                # Один сектор на 100% не должен выглядеть разомкнутой дугой.
                "padAngle": 2 if len(items) > 1 else 0,
                "itemStyle": {
                    "borderColor": "#0b1220",
                    "borderWidth": 2,
                    "borderRadius": 8,
                },
                "label": {"show": False},
                "emphasis": {
                    "scale": True,
                    "scaleSize": 7,
                    "itemStyle": {
                        "shadowBlur": 24,
                        "shadowColor": "rgba(34, 211, 238, .45)",
                    },
                },
                "data": [
                    {
                        "name": route,
                        "value": item["requests"],
                        "itemStyle": {"color": colors.get(route, "#64748b")},
                    }
                    for route, item in items
                ],
            }
        ],
        "title": {"show": False},
        "graphic": [
            {
                "type": "text",
                "left": "center",
                "top": "40%",
                "style": {
                    "text": str(total),
                    "fill": "#f8fafc",
                    "fontSize": 26,
                    "fontWeight": 600,
                    "fontFamily": "ui-monospace, SFMono-Regular, Menlo, monospace",
                    "textAlign": "center",
                },
            },
            {
                "type": "text",
                "left": "center",
                "top": "54%",
                "style": {
                    "text": "запросов",
                    "fill": "#64748b",
                    "fontSize": 11,
                    "textAlign": "center",
                },
            },
        ],
    }


def _history_options(history: list[dict[str, Any]]) -> dict[str, Any]:
    if not history:
        return {}
    times = [time.strftime("%H:%M:%S", time.localtime(item["ts"])) for item in history]
    requests = [item["requests"] for item in history]
    errors = [item.get("errors", 0) for item in history]
    return {
        "backgroundColor": "transparent",
        "animationDuration": 600,
        "animationDurationUpdate": 300,
        "textStyle": {"color": "#94a3b8", "fontFamily": "inherit"},
        "tooltip": {"trigger": "axis", **_tooltip()},
        "legend": {
            "top": 0,
            "right": 0,
            "textStyle": {"color": "#94a3b8"},
            "icon": "roundRect",
        },
        "grid": {"left": 8, "right": 16, "top": 36, "bottom": 8, "containLabel": True},
        "xAxis": {
            "type": "category",
            "boundaryGap": False,
            "data": times,
            "axisLabel": {"color": "#64748b", "interval": 4},
            "axisLine": {"lineStyle": {"color": "rgba(148,163,184,.18)"}},
        },
        "yAxis": {
            "type": "value",
            "minInterval": 1,
            "axisLabel": {"color": "#64748b"},
            "splitLine": {"lineStyle": {"color": "rgba(148,163,184,.10)"}},
        },
        "series": [
            {
                "name": "запросы",
                "type": "line",
                "smooth": True,
                "symbol": "none",
                "data": requests,
                "lineStyle": {"width": 2, "color": "#22d3ee"},
                "itemStyle": {"color": "#22d3ee"},
                "areaStyle": {
                    "opacity": 0.35,
                    "color": {
                        "type": "linear",
                        "x": 0,
                        "y": 0,
                        "x2": 0,
                        "y2": 1,
                        "colorStops": [
                            {"offset": 0, "color": "rgba(34,211,238,.55)"},
                            {"offset": 1, "color": "rgba(34,211,238,0)"},
                        ],
                    },
                },
            },
            {
                "name": "ошибки",
                "type": "line",
                "smooth": True,
                "symbol": "none",
                "data": errors,
                "lineStyle": {"width": 2, "color": "#f87171"},
                "itemStyle": {"color": "#f87171"},
            },
        ],
    }
