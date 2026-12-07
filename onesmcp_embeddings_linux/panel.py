# -*- coding: utf-8 -*-
"""Панель службы на NiceGUI: состояние движка и телеметрия по группам ошибок.

Страница одна (``/dashboard``), данные — прямо из ``app.state`` без HTTP:
``ui.timer`` обновляет карточки, сеть не участвует. Корень ``/`` службы
редиректит сюда (api.py), поэтому ссылка всегда одна.
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from nicegui import app, ui

from .telemetry import error_group

# Человекочитаемые названия групп отказов — тем же порядком, что в error_group.
GROUP_TITLES = {
    "queue": "Очередь",
    "limits": "Лимиты",
    "gpu": "GPU",
    "engine": "Служба",
    "server": "Сервер",
    "client": "Клиент",
}


def _fmt_ago(timestamp: float) -> str:
    """Отметка времени записи телеметрии (epoch) для таблицы."""
    return datetime.fromtimestamp(timestamp).strftime("%H:%M:%S")


@ui.page("/dashboard", title="one-s-mcp · эмбеддинги")
def dashboard() -> None:
    engine = app.state.engine
    telemetry = app.state.telemetry

    def render() -> None:
        stats: dict[str, Any] = engine.snapshot()
        tele: dict[str, Any] = telemetry.snapshot(window_seconds=300, buckets=30)

        ui.label(f"one-s-mcp · эмбеддинги {stats.get('version', '?')}").classes(
            "text-xl font-bold"
        )
        if stats.get("warming"):
            ui.badge("прогрев", color="orange")
        elif stats.get("model_loaded"):
            ui.badge("модель готова", color="green")
        else:
            ui.badge("холодная", color="red")
        busy = stats.get("busy_with")
        if busy:
            ui.badge(f"занято: {busy}", color="blue")
        retry_at = stats.get("warmup_retry_at")
        if retry_at:
            ui.label(f"следующая попытка прогрева: через {max(0, int(retry_at - time.time()))} с").classes(
                "text-sm text-gray-600"
                )

        with ui.row().classes("gap-4 flex-wrap"):
            for title, value in (
                ("Устройство", stats.get("device", "?")),
                ("Модель", stats.get("model_name", "?")),
                ("Аптайм", f"{stats.get('uptime_seconds', 0)} с"),
                ("Попыток прогрева", stats.get("warmup_attempts", 0)),
                ("Реранкер загружен", "да" if stats.get("reranker_loaded") else "нет"),
                (
                    "Реранкер сломан",
                    "да" if stats.get("reranker_failed") else "нет",
                ),
            ):
                with ui.card().tight().classes("p-3 min-w-[180px]"):
                    ui.label(title).classes("text-xs text-gray-500")
                    ui.label(str(value)).classes("text-base font-medium")

        error = stats.get("model_error")
        if error:
            ui.label(f"ошибка модели: {error}").classes("text-red-600 text-sm")

        ui.separator()
        ui.label(
            f"Запросов за {tele.get('window_seconds', 300)} с: {tele.get('requests', 0)} · "
            f"ошибок {tele.get('errors', 0)} ({tele.get('error_percent', 0)}%) · "
            f"среднее {tele.get('avg_ms', 0)} мс · p95 {tele.get('p95_ms', 0)} мс"
        ).classes("text-sm")

        with ui.row().classes("gap-4 flex-wrap"):
            groups: dict[str, int] = tele.get("errors_by_group", {})
            for group, title in GROUP_TITLES.items():
                count = groups.get(group, 0)
                if not count:
                    continue
                color = "green" if group == "queue" else ("orange" if group in {"limits", "client"} else "red")
                with ui.card().tight().classes("p-3 min-w-[140px]"):
                    ui.label(title).classes("text-xs text-gray-500")
                    ui.label(str(count)).classes("text-xl font-bold")
                    ui.badge(str(count), color=color)

        codes: dict[str, int] = tele.get("error_codes", {})
        if codes:
            with ui.row().classes("gap-2 flex-wrap items-center"):
                ui.label("коды отказов:").classes("text-xs text-gray-500")
                for code, count in sorted(codes.items(), key=lambda kv: -kv[1]):
                    color = "green" if error_group(code, 500) == "queue" else "red"
                    ui.badge(f"{code} ×{count}", color=color)

        ui.label("по маршрутам").classes("text-sm font-medium mt-2")
        routes: dict[str, dict[str, Any]] = tele.get("routes", {})
        if routes:
            ui.table(
                columns=[
                    {"name": "route", "label": "маршрут", "field": "route", "align": "left"},
                    {"name": "requests", "label": "запросов", "field": "requests"},
                    {"name": "errors", "label": "ошибок", "field": "errors"},
                    {"name": "avg_ms", "label": "среднее, мс", "field": "avg_ms"},
                    {"name": "p95_ms", "label": "p95, мс", "field": "p95_ms"},
                ],
                rows=[
                    {
                        "route": route,
                        "requests": data.get("requests", 0),
                        "errors": data.get("errors", 0),
                        "avg_ms": data.get("avg_ms", 0),
                        "p95_ms": data.get("p95_ms", 0),
                    }
                    for route, data in sorted(
                        routes.items(), key=lambda kv: -kv[1].get("requests", 0)
                    )
                ],
                row_key="route",
            ).classes("w-full").props("dense flat")

        recent: list[dict[str, Any]] = tele.get("recent_errors", [])
        ui.label("последние отказы").classes("text-sm font-medium mt-2")
        if recent:
            ui.table(
                columns=[
                    {"name": "ts", "label": "время", "field": "ts"},
                    {"name": "route", "label": "маршрут", "field": "route", "align": "left"},
                    {"name": "status", "label": "статус", "field": "status"},
                    {"name": "code", "label": "код", "field": "code"},
                    {"name": "group", "label": "группа", "field": "group"},
                    {"name": "texts", "label": "текстов", "field": "texts"},
                    {"name": "bytes", "label": "байт", "field": "bytes"},
                    {"name": "duration_ms", "label": "мс", "field": "duration_ms"},
                ],
                rows=[
                    {
                        "ts": _fmt_ago(item.get("ts", 0)),
                        "route": item.get("route", "?"),
                        "status": item.get("status", 0),
                        "code": item.get("code") or "—",
                        "group": error_group(item.get("code"), int(item.get("status", 500))),
                        "texts": item.get("texts", 0),
                        "bytes": item.get("body_bytes", 0),
                        "duration_ms": item.get("duration_ms", 0),
                    }
                    for item in reversed(recent)
                ],
            ).classes("w-full").props("dense flat")
        else:
            ui.label("пусто").classes("text-sm text-gray-500")

    body = ui.refreshable(render)
    body()
    ui.timer(2.0, body.refresh)
