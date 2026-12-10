# -*- coding: utf-8 -*-
"""Точка входа службы: один uvicorn с протоколом и панелью NiceGUI.

Одно приложение (``nicegui.app`` — он же FastAPI) на одном порту: маршруты
протокола регистрирует ``api.register_routes``, панель — ``panel``. Прогрев
модели идёт фоном корутиной в том же event loop и через тот же замок GPU,
поэтому запросы просто встают за ним в очередь вместо отказа по таймеру.
"""
from __future__ import annotations

import asyncio
import logging
import os
import secrets

from nicegui import app, ui

from . import panel  # noqa: F401  (регистрирует страницу /dashboard)
from .api import TelemetryMiddleware, _gpu_gate_factory, register_routes
from .config import Settings
from .dashboard import DashboardHub
from .engine import EmbeddingsEngine
from .telemetry import Telemetry

log = logging.getLogger("onesmcp_embeddings_linux")


async def _warm_up_loop(engine: EmbeddingsEngine, settings: Settings) -> None:
    """Фоновый прогрев: повторы с экспоненциальной паузой до готовности.

    Каждый заход проходит через замок GPU — запросы, пришедшие во время
    прогрева, дожидаются своей очереди без ошибок. Наружу цикл не выпускает
    исключений: разовый сбой сети не должен оставлять службу без модели.
    """
    engine.begin_warmup()
    attempt = 0
    try:
        while not engine.model_ready:
            attempt += 1
            try:
                ready = await app.state.gpu_gate(lambda: engine.warm_up())
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 — прогрев не должен ронять цикл
                log.exception("прогрев не удался — попробуем снова")
                ready = False
            if ready:
                break
            pause = engine.warmup_pause(
                attempt,
                pause=settings.warmup_retry_seconds,
                max_pause=300.0,
            )
            if pause <= 0:
                # `ONESMCP_EMBEDDINGS_WARMUP_RETRY_SECONDS=0` — повторов нет:
                # иначе цикл крутился бы без паузы и жег процессор.
                log.warning("прогрев: повторы отключены, модель останется холодной")
                break
            engine.schedule_retry(pause)
            log.info("прогрев: попытка %s, следующая через %.0f с", attempt, pause)
            await asyncio.sleep(pause)
    except asyncio.CancelledError:
        # Остановка службы: признак прогрева снимаем, висящий badge вредит
        # и /stats, и панели.
        engine.end_warmup()
        raise
    engine.end_warmup()
    log.info("модель прогрета и готова к расчёту")


def build_app(
    settings: Settings | None = None,
) -> tuple[object, EmbeddingsEngine]:
    """Собрать приложение службы; возвращает (app, engine)."""
    conf = settings or Settings()
    engine = EmbeddingsEngine(conf)
    app.state.settings = conf
    app.state.engine = engine
    app.state.telemetry = Telemetry()
    app.state.dashboard = DashboardHub(engine, app.state.telemetry)
    # Замок GPU один на службу: его берут и протокольные маршруты, и прогрев.
    app.state.gpu_gate = _gpu_gate_factory(conf)
    app.add_middleware(TelemetryMiddleware, telemetry=app.state.telemetry)

    register_routes(app, conf)

    async def _startup() -> None:
        # Панель подписывается на события до прогрева: первый же кадр виден.
        await app.state.dashboard.start()
        if not conf.warmup:
            return
        app.state.warmup_task = asyncio.create_task(_warm_up_loop(engine, conf))

    async def _shutdown() -> None:
        await app.state.dashboard.stop()
        task = getattr(app.state, "warmup_task", None)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    app.on_startup(_startup)
    app.on_shutdown(_shutdown)
    return app, engine


def main() -> None:
    level_name = os.environ.get("ONESMCP_EMBEDDINGS_LOGLEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings()
    _, engine = build_app(settings)
    cache = os.environ.get("HF_HOME") or "~/.cache/huggingface"
    log.info("кэш Hugging Face: %s", cache)
    log.info(
        "служба эмбеддингов слушает %s:%s, модель=%s, устройство=%s",
        settings.host,
        settings.port,
        settings.model,
        settings.device,
    )
    try:
        ui.run(
            host=settings.host,
            port=settings.port,
            title="one-s-mcp · эмбеддинги",
            # Протокольный JSON не сжимаем: клиенты mcp_embeddings читают тело как есть.
            gzip_middleware_factory=None,
            show=False,
            reload=False,
            prod_js=True,
            fastapi_docs=False,
            show_welcome_message=False,
            # Хранилище сессий NiceGUI нужно панеле; секрет эфемерный — панель
            # не содержит состояний между перезапусками.
            storage_secret=secrets.token_urlsafe(32),
        )
    except KeyboardInterrupt:
        pass
