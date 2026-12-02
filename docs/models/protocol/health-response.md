# HealthResponse

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`/health`](../../../onesmcp_embeddings_linux/server.py:77)

## Назначение

Liveness-ответ службы: `GET /health` → `200 {"ok": true}` ([`server.py:77-78`](../../../onesmcp_embeddings_linux/server.py:77)). Единственный маршрут, который не трогает ни движок, ни замок вычислений, ни лимиты тела — он отвечает «процесс жив и принимает соединения», а не «модели прогреты». В реестре маршрутов закреплён как «— (liveness `{"ok": true}`)» ([`docs/README.md:114`](../../README.md:114)).

## Область применения

Обрабатывается в [`do_GET`](../../../onesmcp_embeddings_linux/server.py:55) до всякой работы с телом; сериализация — общий [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63). Главный потребитель — `HEALTHCHECK` Docker-образа ([`Dockerfile:29-30`](../../../Dockerfile:29)): `urllib.request.urlopen('http://127.0.0.1:80/health', timeout=2)` каждые 30 с, старт-период 1800 с, 3 ретрая. Также используется балансировщиками/мониторингом как дешёвый щуп порта.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `ok` | `bool` | всегда | — | только `true` | константа литерала ([`server.py:78`](../../../onesmcp_embeddings_linux/server.py:78)) | процесс отвечает |
| HTTP-статус | — | всегда | — | 200 | только GET; POST на `/health` → 404 ([`:102-103`](../../../onesmcp_embeddings_linux/server.py:102)) | успех щупа |

## Валидация

Ответ не нуждается в валидации — это литерал. Валидируется сам запрос тривиально: неизвестный GET-путь получает 404 `{"error": "не найдено"}` ([`server.py:87-88`](../../../onesmcp_embeddings_linux/server.py:87)), поэтому `/healthz` или `/health/` (с косой чертой) — уже не liveness. Тело запроса не читается; заголовки не проверяются.

## Жизненный цикл

1. **Запуск** — сервер поднимается сразу ([`build_server`](../../../onesmcp_embeddings_linux/server.py:238)); `/health` отвечает 200 с первой секунды, ещё до конца Прогрева.
2. **Прогрев фоном** — тяжёлая загрузка моделей идёт отдельным демоном ([`server.py:254`](../../../onesmcp_embeddings_linux/server.py:254)); liveness на него не смотрит — иначе контейнер убивали бы во время 30-минутной закачки весов.
3. **Работа** — каждый `GET /health` даёт `{"ok": true}` и засчитывается в статистику через [`_record`](../../../onesmcp_embeddings_linux/protocol.py:54).
4. **Остановка** — процесс мрёт, щуп перестаёт отвечать; `HEALTHCHECK` после 3 ретраев помечает контейнер unhealthy.

## Бизнес-правила и логика создания и изменения

- **Liveness ≠ readiness**: готовность моделей смотрят не здесь, а в [`EngineSnapshot`](../engine/engine-snapshot.md) — поля `model_loaded` ([`engine.py:146`](../../../onesmcp_embeddings_linux/engine.py:146)) и `busy_with` ([`:150`](../../../onesmcp_embeddings_linux/engine.py:150)) маршрута `/stats`.
- **Старт-период 1800 с** ([`Dockerfile:29`](../../../Dockerfile:29)) — компромисс: прогрев с закачкой весов может длиться полчаса, в этот период провалы щупа не считаются.
- **Нулевая стоимость**: обработчик не берёт [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:262) и не импортирует torch — щуп не может разбудить GPU или заблокироваться на расчёте.
- **Только `true`**: поле не отражает состояние движка даже когда тот падает — `FailedError` на `/encode` соседствует с `{"ok": true}` на `/health`.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`_Handler`](../../../onesmcp_embeddings_linux/server.py:43) | `do_GET` отдаёт литерал | обработчик → ответ |
| [`EngineSnapshot`](../engine/engine-snapshot.md) | readiness — там, не здесь | снимок ↔ liveness |
| [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:262) | `/health` намеренно не берёт замок | liveness ⟂ замок |
| [`warm_up`](../engine/embeddings-engine.md) | прогрев идёт фоном, щуп его ждёт | движок → старт |
| [`Telemetry`](../telemetry-ops/telemetry.md) | каждый щуп засчитывается в счётчики | ответ → метрики |

## Примеры использования

Ручная проверка ([`Dockerfile:30`](../../../Dockerfile:30) делает то же самое):

```bash
curl -s http://127.0.0.1:80/health
# {"ok": true}
```

Аналог HEALTHCHECK из образа:

```bash
python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:80/health', timeout=2)"
```

Пайплайн деплоя: ждать 200 от `/health`, затем опрашивать `/stats` и ждать `model_loaded: true` перед трафиком ([`engine.py:146`](../../../onesmcp_embeddings_linux/engine.py:146)).

## Известные ограничения и ловушки

- **200 не означает «модели готовы»**: сразу после старта `/health` green, а `/encode` отвечает 503 `warming_up` ([`server.py:130-134`](../../../onesmcp_embeddings_linux/server.py:130)) — грейте воркеры по `/stats`, а не по `/health`.
- **POST `/health` → 404** ([`server.py:102-103`](../../../onesmcp_embeddings_linux/server.py:102)): мониторящие системы, шлющие POST, будут считать службу мёртвой.
- **Щуп засчитывается в метрики** как обычный запрос — при агрессивном интервале опроса график `routes` заполняется шумом ([`_record`](../../../onesmcp_embeddings_linux/protocol.py:54)).
- **Таймаут щупа 2 с** ([`Dockerfile:30`](../../../Dockerfile:30)) при `--timeout=3s`: на перегруженном хосте Python-щуп может не успеть; ретраи (3) сглаживают единичные промахи.

## Рекомендации по интеграции

- Используйте `/health` только для решения «перезапускать ли контейнер»; для управления трафиком — `/stats` + `model_loaded`.
- Держите интервал опроса ≥30 с (как в образе), чтобы не раздувать метрики.
- В systemd-связке ([`README.md:198`](../../../README.md:198)) liveness даёт `WatchdogSec`/пробу порта, готовность — первый успешный `/encode` или `model_loaded`.

## Открытые вопросы

- Задача не подтвердила кодом наличия отдельного readiness-маршрута (например, `/ready`) — сейчас роль readiness выполняет `/stats` ([`engine.py:143-155`](../../../onesmcp_embeddings_linux/engine.py:143)).

## См. также

- [../engine/engine-snapshot.md](../engine/engine-snapshot.md) — `model_loaded`/`busy_with` для readiness.
- [./error-codes.md](./error-codes.md) — `warming_up`: когда `/health` уже green, а работа ещё нет.
- [`do_GET`](../../../onesmcp_embeddings_linux/server.py:55) — маршрут `/health` и раздача 404.
- [../../README.md](../../README.md) — обзор архитектуры и реестр моделей.
