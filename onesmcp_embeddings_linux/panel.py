# -*- coding: utf-8 -*-
"""Панель службы: клиенты и их запросы в реальном времени.

Никакого ``ui.timer`` и полной перерисовки: строки таблиц, карточки клиентов
и опции графиков приходят из ``DashboardHub`` по событиям, а простые значения
подписаны на bindable-состояние. Клиент — первичная группировка, маршрут —
сектор его полосы и доля в общем потоке.
"""
from __future__ import annotations

from nicegui import app, ui

from .dashboard import DashboardHub, DashboardState

CLIENT_COLUMNS = [
    {"name": "client", "label": "клиент", "field": "client", "align": "left", "sortable": True},
    {"name": "active", "label": "сейчас", "field": "active", "align": "center"},
    {"name": "requests", "label": "запросов", "field": "requests", "align": "right", "sortable": True},
    {"name": "errors", "label": "ошибок", "field": "errors", "align": "right", "sortable": True},
    {"name": "routes_text", "label": "маршруты", "field": "routes_text", "align": "left"},
    {"name": "p95_ms", "label": "p95, мс", "field": "p95_ms", "align": "right"},
    {"name": "last_time", "label": "последний", "field": "last_time", "align": "right"},
]

ACTIVE_COLUMNS = [
    {"name": "started", "label": "начат", "field": "started", "align": "left"},
    {"name": "client", "label": "клиент", "field": "client", "align": "left"},
    {"name": "route", "label": "маршрут", "field": "route", "align": "left"},
    {"name": "waiting", "label": "длительность", "field": "waiting", "align": "right"},
]

ROUTE_COLUMNS = [
    {"name": "route", "label": "маршрут", "field": "route", "align": "left"},
    {"name": "requests", "label": "запросов", "field": "requests", "align": "right"},
    {"name": "errors", "label": "ошибок", "field": "errors", "align": "right"},
    {"name": "avg_ms", "label": "среднее, мс", "field": "avg_ms", "align": "right"},
    {"name": "p95_ms", "label": "p95, мс", "field": "p95_ms", "align": "right"},
    {"name": "clients_text", "label": "кто обращался", "field": "clients_text", "align": "left"},
]

ERROR_COLUMNS = [
    {"name": "time", "label": "время", "field": "time", "align": "left"},
    {"name": "client", "label": "клиент", "field": "client", "align": "left"},
    {"name": "route", "label": "маршрут", "field": "route", "align": "left"},
    {"name": "status", "label": "статус", "field": "status", "align": "right"},
    {"name": "code", "label": "код", "field": "code", "align": "left"},
    {"name": "duration_ms", "label": "мс", "field": "duration_ms", "align": "right"},
    {"name": "texts", "label": "текстов", "field": "texts", "align": "right"},
]

PANEL_CSS = """
:root {
  --bg: #060a12;
  --card: rgba(15, 23, 42, .66);
  --line: rgba(148, 163, 184, .14);
  --txt: #e2e8f0;
  --muted: #94a3b8;
  --cyan: #22d3ee;
  --violet: #a78bfa;
  --green: #34d399;
  --amber: #fbbf24;
  --red: #f87171;
}
body {
  background: var(--bg) !important;
  color: var(--txt);
  font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
body::before {
  content: "";
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background:
    radial-gradient(900px 520px at 10% -10%, rgba(34, 211, 238, .16), transparent 60%),
    radial-gradient(820px 500px at 90% -5%, rgba(167, 139, 250, .14), transparent 55%),
    linear-gradient(rgba(148, 163, 184, .045) 1px, transparent 1px) 0 0 / 32px 32px,
    linear-gradient(90deg, rgba(148, 163, 184, .045) 1px, transparent 1px) 0 0 / 32px 32px;
}
.nicegui-content { padding: 0 !important; max-width: none !important; }
.dash { position: relative; z-index: 1; }
.topbar {
  border-bottom: 1px solid var(--line);
  background: rgba(6, 10, 18, .72);
  backdrop-filter: blur(16px);
  position: sticky;
  top: 0;
  z-index: 10;
}
.brand-mark {
  width: 42px;
  height: 42px;
  border-radius: 13px;
  display: grid;
  place-items: center;
  color: #06121a;
  font-size: 22px;
  background: linear-gradient(135deg, var(--cyan), var(--violet));
  box-shadow: 0 10px 30px rgba(34, 211, 238, .35);
}
.brand-kicker {
  font-size: .62rem;
  letter-spacing: .22em;
  text-transform: uppercase;
  color: #64748b;
}
.brand-title { font-size: 1.02rem; font-weight: 600; letter-spacing: .01em; }
.pill {
  display: inline-flex;
  align-items: center;
  gap: .45rem;
  padding: .32rem .72rem;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: rgba(15, 23, 42, .72);
  font-size: .74rem;
  color: var(--muted);
  white-space: nowrap;
}
.pill.primary { color: #a5f3fc; border-color: rgba(34, 211, 238, .35); }
.pill.warn { color: #fde68a; border-color: rgba(251, 191, 36, .35); }
.dot {
  width: .5rem;
  height: .5rem;
  border-radius: 50%;
  display: inline-block;
  background: #64748b;
}
.dot.ready { background: var(--green); animation: pulse-green 2.2s infinite; }
.dot.warm { background: var(--amber); animation: pulse-amber 1.6s infinite; }
.dot.down { background: var(--red); }
@keyframes pulse-green {
  0% { box-shadow: 0 0 0 0 rgba(52, 211, 153, .55); }
  70% { box-shadow: 0 0 0 7px rgba(52, 211, 153, 0); }
  100% { box-shadow: 0 0 0 0 rgba(52, 211, 153, 0); }
}
@keyframes pulse-amber {
  0% { box-shadow: 0 0 0 0 rgba(251, 191, 36, .55); }
  70% { box-shadow: 0 0 0 6px rgba(251, 191, 36, 0); }
  100% { box-shadow: 0 0 0 0 rgba(251, 191, 36, 0); }
}
.dash-card {
  background: linear-gradient(160deg, rgba(23, 32, 48, .86), rgba(13, 19, 31, .92));
  border: 1px solid var(--line);
  border-radius: 18px;
  box-shadow: 0 18px 50px rgba(2, 6, 23, .38);
  backdrop-filter: blur(14px);
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(178px, 1fr));
  gap: .75rem;
  width: 100%;
}
.kpi {
  background: linear-gradient(160deg, rgba(23, 32, 48, .9), rgba(11, 17, 28, .92));
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: .8rem .95rem;
  position: relative;
  overflow: hidden;
}
.kpi::after {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(34, 211, 238, .55), transparent);
}
.kpi-top { display: flex; align-items: center; justify-content: space-between; }
.kpi-label {
  font-size: .64rem;
  letter-spacing: .14em;
  text-transform: uppercase;
  color: #64748b;
}
.kpi-ico { font-size: 1rem; color: rgba(34, 211, 238, .8); }
.kpi-value {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 1.72rem;
  font-weight: 600;
  letter-spacing: -.02em;
  line-height: 1.25;
  color: #f8fafc;
}
.kpi-sub { font-size: .72rem; color: #64748b; }
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: .6rem;
  width: 100%;
}
.stat-chip {
  display: flex;
  align-items: center;
  gap: .65rem;
  padding: .55rem .75rem;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: rgba(15, 23, 42, .5);
}
.stat-ico { color: rgba(167, 139, 250, .85); font-size: 1.05rem; }
.stat-caption { font-size: .62rem; letter-spacing: .1em; text-transform: uppercase; color: #64748b; }
.stat-value {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: .86rem;
  color: #e2e8f0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 180px;
}
.section-title { display: flex; align-items: baseline; gap: .6rem; margin: 1.15rem 0 .45rem; }
.section-title h2 { font-size: .95rem; font-weight: 600; letter-spacing: .02em; }
.section-title span { font-size: .72rem; color: #64748b; }
.flow { display: flex; align-items: center; gap: .45rem; flex-wrap: wrap; }
.flow-node {
  flex: 1 1 120px;
  min-width: 120px;
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: .65rem .8rem;
  background: rgba(2, 6, 23, .45);
  display: flex;
  flex-direction: column;
  gap: .1rem;
}
.flow-node.accent { border-color: rgba(34, 211, 238, .35); background: rgba(8, 47, 73, .25); }
.flow-kicker { font-size: .6rem; letter-spacing: .16em; text-transform: uppercase; color: #64748b; }
.flow-node b {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 1.12rem;
  font-weight: 600;
  color: #f8fafc;
  display: flex;
  align-items: center;
  gap: .4rem;
  line-height: 1.2;
  overflow-wrap: anywhere;
}
.flow-node.accent b { font-size: 1.02rem; }
.flow-sub { font-size: .67rem; color: #64748b; }
.flow-link {
  flex: 0 0 44px;
  height: 2px;
  position: relative;
  background: linear-gradient(90deg, rgba(34, 211, 238, .12), rgba(34, 211, 238, .65));
}
.flow-link::after {
  content: "";
  position: absolute;
  right: -1px;
  top: -4px;
  border-left: 7px solid var(--cyan);
  border-top: 5px solid transparent;
  border-bottom: 5px solid transparent;
}
.flow-link.live::before {
  content: "";
  position: absolute;
  top: -3px;
  left: 0;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--cyan);
  box-shadow: 0 0 12px var(--cyan);
  animation: flow-dot 1.4s linear infinite;
}
@keyframes flow-dot {
  0% { left: 0; opacity: 0; }
  15% { opacity: 1; }
  100% { left: calc(100% - 7px); opacity: 0; }
}
.clients-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: .75rem;
}
.client-card {
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: .75rem .9rem;
  background: rgba(2, 6, 23, .45);
  transition: border-color .25s, transform .25s, box-shadow .25s;
}
.client-card:hover {
  border-color: rgba(34, 211, 238, .4);
  transform: translateY(-1px);
  box-shadow: 0 12px 28px rgba(2, 6, 23, .4);
}
.client-head { display: flex; align-items: center; justify-content: space-between; gap: .5rem; }
.client-id { display: flex; align-items: center; gap: .5rem; min-width: 0; flex: 1; }
.client-ip {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: .88rem;
  font-weight: 600;
  color: #f8fafc;
  flex-shrink: 0;
  cursor: help;
}
.client-app {
  font-size: .68rem;
  color: #94a3b8;
  background: rgba(148, 163, 184, .12);
  padding: .1rem .45rem;
  border-radius: 999px;
  white-space: nowrap;
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  flex-shrink: 0;
}
.client-badges { display: flex; gap: .3rem; flex-shrink: 0; }
.client-badge {
  font-size: .64rem;
  padding: .1rem .45rem;
  border-radius: 999px;
  border: 1px solid var(--line);
  color: #94a3b8;
  white-space: nowrap;
  line-height: 1.5;
}
.client-badge.live {
  color: #6ee7b7;
  border-color: rgba(52, 211, 153, .4);
  background: rgba(52, 211, 153, .1);
}
.client-badge.err {
  color: #fca5a5;
  border-color: rgba(248, 113, 113, .4);
  background: rgba(248, 113, 113, .1);
}
.segbar {
  display: flex;
  gap: 2px;
  height: 10px;
  border-radius: 999px;
  overflow: hidden;
  background: rgba(148, 163, 184, .12);
  margin: .6rem 0 .45rem;
}
.seg { height: 100%; min-width: 2px; transition: width .6s cubic-bezier(.22, 1, .36, 1); }
.client-meta { display: flex; gap: .9rem; flex-wrap: wrap; font-size: .72rem; color: #94a3b8; }
.client-meta b { color: #cbd5e1; font-weight: 600; }
.legend { display: flex; flex-wrap: wrap; gap: .4rem; margin-top: .35rem; }
.legend-chip {
  display: inline-flex;
  align-items: center;
  gap: .35rem;
  font-size: .7rem;
  color: #94a3b8;
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: .15rem .55rem;
  background: rgba(2, 6, 23, .35);
}
.legend-chip i { width: .5rem; height: .5rem; border-radius: 2px; display: inline-block; }
.legend-chip b { color: #e2e8f0; font-family: ui-monospace, monospace; }
.empty-state {
  border: 1px dashed rgba(148, 163, 184, .25);
  border-radius: 14px;
  padding: 1.1rem;
  color: #64748b;
  font-size: .82rem;
  text-align: center;
}
.empty-state code { color: #a5f3fc; }
.donut-legend { display: flex; flex-direction: column; gap: .4rem; width: 100%; }
.dl-row {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr) auto 42px;
  align-items: center;
  gap: .55rem;
  padding: .32rem .55rem;
  border: 1px solid transparent;
  border-radius: 9px;
  background: rgba(2, 6, 23, .35);
  transition: border-color .25s, background .25s;
}
.dl-row:hover { border-color: rgba(34, 211, 238, .3); background: rgba(8, 47, 73, .25); }
.dl-dot { width: 9px; height: 9px; border-radius: 3px; }
.dl-name {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: .74rem;
  color: #cbd5e1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dl-count { font-family: ui-monospace, monospace; font-size: .8rem; color: #f8fafc; }
.dl-pct { font-size: .7rem; color: #64748b; text-align: right; }
.fail-row { display: flex; flex-wrap: wrap; gap: .4rem; }
.fail-chip {
  display: inline-flex;
  align-items: center;
  gap: .35rem;
  font-size: .7rem;
  border-radius: 999px;
  padding: .18rem .6rem;
  border: 1px solid var(--line);
  color: #cbd5e1;
  background: rgba(2, 6, 23, .35);
}
.fail-chip.queue { border-color: rgba(251, 191, 36, .4); color: #fde68a; }
.fail-chip.limits { border-color: rgba(96, 165, 250, .4); color: #bfdbfe; }
.fail-chip.gpu { border-color: rgba(248, 113, 113, .45); color: #fecaca; }
.fail-chip.engine { border-color: rgba(167, 139, 250, .4); color: #ddd6fe; }
.fail-chip.client { border-color: rgba(34, 211, 238, .4); color: #a5f3fc; }
.fail-chip.server { border-color: rgba(148, 163, 184, .4); color: #e2e8f0; }
.q-table__container { background: transparent !important; box-shadow: none !important; max-width: 100%; }
.q-table__middle { overflow-x: auto; }
.q-table { background: transparent !important; color: #cbd5e1; min-width: 100%; }
.q-table thead tr { background: rgba(148, 163, 184, .06); }
.q-table th {
  color: #64748b !important;
  font-size: .66rem;
  text-transform: uppercase;
  letter-spacing: .08em;
  font-weight: 600;
}
.q-table tbody td { border-color: rgba(148, 163, 184, .08) !important; font-size: .8rem; }
.q-table thead th, .q-table tbody td {
  padding-left: .6rem !important;
  padding-right: .6rem !important;
}
.q-table { min-width: 0; max-width: 100%; }
.q-table tbody tr:hover { background: rgba(34, 211, 238, .05) !important; }
.q-table .q-table__bottom { color: #64748b !important; }
"""


def _state() -> DashboardState:
    hub: DashboardHub = app.state.dashboard
    return hub.state


def _kpi(caption: str, value_field: str, sub_field: str, icon: str) -> None:
    with ui.element("div").classes("kpi"):
        with ui.element("div").classes("kpi-top"):
            ui.label(caption).classes("kpi-label")
            ui.icon(icon).classes("kpi-ico")
        ui.label().bind_text_from(_state(), value_field).classes("kpi-value")
        ui.label().bind_text_from(_state(), sub_field).classes("kpi-sub")


def _stat(icon: str, caption: str, field_name: str) -> None:
    with ui.element("div").classes("stat-chip"):
        ui.icon(icon).classes("stat-ico")
        with ui.element("div").classes("flex flex-col min-w-0"):
            ui.label(caption).classes("stat-caption")
            ui.label().bind_text_from(_state(), field_name).classes("stat-value")


def _fail_chip(caption: str, field_name: str, cls: str) -> None:
    state = _state()
    with ui.element("div").classes(f"fail-chip {cls}").bind_visibility_from(
        state, field_name, lambda value: bool(value)
    ):
        ui.label(caption).classes("opacity-70")
        ui.label().bind_text_from(state, field_name, backward=str).classes("font-medium")


@ui.page("/dashboard")
def dashboard_page() -> None:
    hub: DashboardHub = app.state.dashboard
    state = hub.state

    ui.dark_mode(True)
    ui.add_head_html(f"<style>{PANEL_CSS}</style>")

    with ui.column().classes("dash w-full min-h-screen gap-0"):
        with ui.element("div").classes("topbar w-full"):
            with ui.element("div").classes(
                "mx-auto flex w-full max-w-[1560px] flex-wrap items-center gap-3 px-5 py-3"
            ):
                ui.html('<div class="brand-mark">◈</div>')
                with ui.element("div").classes("flex flex-col leading-tight"):
                    ui.label("GPU · embeddings").classes("brand-kicker")
                    ui.label().bind_text_from(state, "title").classes("brand-title")
                with ui.element("div").classes("ml-auto flex flex-wrap items-center gap-2"):
                    with ui.element("div").classes("pill"):
                        ui.html().bind_content_from(state, "status_html")
                    with ui.element("div").classes("pill primary").bind_visibility_from(
                        state, "busy"
                    ):
                        ui.label().bind_text_from(state, "busy_text")
                    with ui.element("div").classes("pill warn").bind_visibility_from(
                        state, "retry"
                    ):
                        ui.label().bind_text_from(state, "retry_text")
                    ui.label().bind_text_from(state, "updated").classes(
                        "text-[11px] text-slate-500"
                    )

        with ui.column().classes(
            "mx-auto w-full max-w-[1560px] gap-3 px-5 py-4"
        ):
            with ui.element("div").classes(
                "w-full rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-2"
            ).bind_visibility_from(state, "has_model_error"):
                ui.label().bind_text_from(state, "model_error_text").classes(
                    "text-sm text-red-300"
                )

            # Обзор: пять KPI и состояние службы.
            with ui.element("div").classes("kpi-grid"):
                _kpi("запросы", "kpi_requests", "kpi_requests_sub", "bolt")
                _kpi("ошибки", "kpi_errors", "kpi_errors_sub", "error_outline")
                _kpi("p95", "kpi_p95", "kpi_p95_sub", "speed")
                _kpi("сейчас", "kpi_active", "kpi_active_sub", "memory")
                _kpi("клиенты", "kpi_clients", "kpi_clients_sub", "groups")

            with ui.element("div").classes("stat-grid"):
                _stat("developer_board", "устройство", "device")
                _stat("inventory_2", "модель", "model_name")
                _stat("schedule", "аптайм", "uptime")
                _stat("refresh", "попыток прогрева", "attempts")
                _stat("reorder", "реранкер", "reranker")

            ui.label().bind_text_from(state, "download_text").classes(
                "text-xs text-amber-300/80"
            ).bind_visibility_from(state, "has_download")

            # Поток и доли маршрутов.
            with ui.element("div").classes(
                "grid w-full gap-3 xl:grid-cols-5"
            ):
                with ui.card().classes("dash-card xl:col-span-3 gap-2 p-4"):
                    _section("Поток запросов", "клиент → очередь → GPU → модель")
                    ui.html().bind_content_from(state, "flow_html").classes("w-full")
                with ui.card().classes("dash-card xl:col-span-2 gap-1 p-4"):
                    _section("Доли маршрутов", "за последние 5 минут")
                    ui.label("Пока нет запросов — диаграмма появится после первого.").classes(
                        "text-xs text-slate-500"
                    ).bind_visibility_from(
                        state, "has_clients", lambda value: not value
                    )
                    with ui.element("div").classes(
                        "flex w-full flex-wrap items-center gap-2"
                    ):
                        donut = ui.echart({}).classes(
                            "h-56 flex-1 min-w-[230px] max-w-[380px]"
                        )
                        hub.register(donut, "donut_options")
                        ui.html().bind_content_from(
                            state, "donut_legend_html"
                        ).classes("flex-1 min-w-[210px]")

            # Клиент — первичная группировка.
            _section(
                "Клиенты",
                "IP и приложение (User-Agent) из запроса; за гейтвеем — "
                "из X-Forwarded-For",
            )
            ui.html().bind_content_from(state, "clients_html").classes("w-full")
            ui.html().bind_content_from(state, "legend_html").classes("w-full")

            with ui.card().classes("dash-card w-full gap-2 p-4"):
                _section(
                    "Клиенты и маршруты",
                    "строка — клиент, сектор — маршрут, длина — число запросов",
                )
                ui.label(
                    "Пока нет запросов — полосы появятся после первого."
                ).classes("text-xs text-slate-500").bind_visibility_from(
                    state, "has_clients", lambda value: not value
                )
                chart = ui.echart({}).classes("w-full h-80")
                hub.register(chart, "chart_options")

            with ui.card().classes("dash-card w-full gap-2 p-4"):
                _section("Поток запросов", "точка — 10 секунд; красная линия — ошибки")
                history = ui.echart({}).classes("w-full h-64")
                hub.register(history, "history_options")

            # Кто считает прямо сейчас.
            with ui.card().classes("dash-card w-full gap-2 p-4"):
                with ui.element("div").classes("flex items-center justify-between gap-2"):
                    _section("Сейчас на GPU", "")
                    ui.label().bind_text_from(state, "active_text").classes(
                        "text-sm text-slate-400"
                    )
                active = ui.table(
                    columns=ACTIVE_COLUMNS,
                    rows=[],
                    row_key="id",
                ).classes("w-full min-w-0").props("dense flat dark")
                hub.register(active, "active_rows")
                ui.label(
                    "Очередь пуста — запросы обслужены."
                ).classes("text-xs text-slate-500").bind_visibility_from(
                    state, "active_count", lambda value: not value
                )

            # Маршруты — вторичная группировка.
            _section("Маршруты", "кто и сколько раз обращался")
            routes = ui.table(
                columns=ROUTE_COLUMNS,
                rows=[],
                row_key="route",
            ).classes("w-full min-w-0").props("dense flat dark")
            hub.register(routes, "routes_rows")

            _section("Клиенты — подробно", "те же данные таблицей: сортировка и p95")
            clients = ui.table(
                columns=CLIENT_COLUMNS,
                rows=[],
                row_key="client",
            ).classes("w-full min-w-0").props("dense flat dark")
            hub.register(clients, "clients_rows")
            ui.label().bind_text_from(state, "clients_note").classes(
                "pt-1 text-xs text-slate-500"
            ).bind_visibility_from(state, "has_more_clients")

            # Отказы.
            _section("Отказы", "сгруппированы по причине")
            with ui.element("div").classes("fail-row"):
                _fail_chip("очередь", "group_queue", "queue")
                _fail_chip("пределы", "group_limits", "limits")
                _fail_chip("GPU", "group_gpu", "gpu")
                _fail_chip("движок", "group_engine", "engine")
                _fail_chip("клиент", "group_client", "client")
                _fail_chip("сервер", "group_server", "server")
            ui.label().bind_text_from(state, "codes_text").classes(
                "text-xs text-slate-500"
            ).bind_visibility_from(state, "has_codes")

            recent = ui.table(
                columns=ERROR_COLUMNS,
                rows=[],
                row_key="time",
            ).classes("w-full min-w-0").props("dense flat dark")
            hub.register(recent, "recent_rows")

            ui.label(
                "Страница обновляется событиями: как только сервер записал запрос "
                "или движок сменил состояние, приходит точечное обновление — "
                "без перезагрузки и таймера."
            ).classes("pt-1 pb-6 text-center text-[11px] text-slate-600")


def _section(title: str, hint: str) -> None:
    with ui.element("div").classes("section-title"):
        ui.html(f"<h2>{title}</h2>")
        if hint:
            ui.html(f"<span>{hint}</span>")
