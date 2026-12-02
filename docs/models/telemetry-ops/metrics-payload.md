# MetricsPayload

> **Категория:** данные · **Слой:** телеметрия и операции · **Исходник:** [`_Handler.do_GET()`](../../../onesmcp_embeddings_linux/server.py:55)

## Назначение

Транспортная оболочка ответа `GET /metrics`: dict из ровно двух ключей — `stats` ([`EngineSnapshot`](../engine/engine-snapshot.md)) и `telemetry` ([`TelemetrySnapshot`](./telemetry-snapshot.md)) — собираемый на месте в обработчике ([`server.py:70-73`](../../../onesmcp_embeddings_linux/server.py:70)). Оба присутствуют всегда. Это единая точка наблюдения службы: состояние движка и метрики нагрузки в одном round trip.

## Область применения

Отдаёт маршрут `/metrics` ([`server.py:60-74`](../../../onesmcp_embeddings_linux/server.py:60)). Потребители: встроенный дашборд — опрашивает `/metrics?window=<60|300|900>` каждые 2 с ([`dashboard.py:142`](../../../onesmcp_embeddings_linux/dashboard.py:142), [`:267`](../../../onesmcp_embeddings_linux/dashboard.py:267), кнопки [`:72-74`](../../../onesmcp_embeddings_linux/dashboard.py:72)) — см. [`DashboardClient`](./dashboard-client.md); внешний мониторинг (Prometheus blackbox/textfile, Graphite, cron-скрипт) может использовать те же значения. В отличие от `/stats` ([`server.py:75-76`](../../../onesmcp_embeddings_linux/server.py:75)), payload всегда содержит телеметрию ([`README.md:103-104`](../../../README.md:103)).

## Атрибуты

Поля ответа:

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `stats` | `dict` ([`EngineSnapshot`](../engine/engine-snapshot.md)) | всегда | — | 10 ключей | собирается заново на каждый вызов ([`server.py:71`](../../../onesmcp_embeddings_linux/server.py:71)) | состояние движка |
| `telemetry` | `dict` ([`TelemetrySnapshot`](./telemetry-snapshot.md)) | всегда | — | 8 ключей | считается на запрошенное окно ([`server.py:72`](../../../onesmcp_embeddings_linux/server.py:72)) | нагрузка за окно |

Параметры запроса:

| Параметр | По умолчанию | Обработка |
| --- | --- | --- |
| `window` | `"300"` ([`server.py:62`](../../../onesmcp_embeddings_linux/server.py:62)) | `int(window)` в `try/except ValueError` → `300` ([`server.py:63-66`](../../../onesmcp_embeddings_linux/server.py:63)); далее зажим 1..3600 в `snapshot()` ([`telemetry.py:39`](../../../onesmcp_embeddings_linux/telemetry.py:39)) |
| `buckets` | — | **сервером не читается**: `snapshot()` вызывается без этого аргумента ([`server.py:72`](../../../onesmcp_embeddings_linux/server.py:72)), всегда 30 по умолчанию ([`telemetry.py:38`](../../../onesmcp_embeddings_linux/telemetry.py:38)) |

Разбор: [`urlparse(self.path)`](../../../onesmcp_embeddings_linux/server.py:56) и [`parse_qs(parsed.query)`](../../../onesmcp_embeddings_linux/server.py:61); берётся первое значение `window`, повторы игнорируются.

## Валидация

- Статус всегда `200` ([`server.py:67-69`](../../../onesmcp_embeddings_linux/server.py:67)): ошибка движка не влияет на код ответа и выражается только через `stats.model_error` ([`engine.py:151`](../../../onesmcp_embeddings_linux/engine.py:151)).
- Нечисловой `window` молча заменяется на `300` ([`server.py:63-66`](../../../onesmcp_embeddings_linux/server.py:63)); выход за границы — на границу ([`telemetry.py:39`](../../../onesmcp_embeddings_linux/telemetry.py:39)); неизвестные параметры query игнорируются. Отказов у этого маршрута нет вообще.
- Сериализация: `json.dumps(..., ensure_ascii=False, separators=(",", ":"))` — сжатый JSON без пробелов ([`protocol.py:64`](../../../onesmcp_embeddings_linux/protocol.py:64)), `Content-Type: application/json; charset=utf-8` ([`protocol.py:66`](../../../onesmcp_embeddings_linux/protocol.py:66)).

## Жизненный цикл

1. **Запрос** — соединение принимает `ThreadingHTTPServer` из [`build_server()`](../../../onesmcp_embeddings_linux/server.py:238); телеметрия общая для всех потоков ([`server.py:242`](../../../onesmcp_embeddings_linux/server.py:242)).
2. **Маршрутизация** — `do_GET` сопоставляет путь с `/metrics` ([`server.py:56-60`](../../../onesmcp_embeddings_linux/server.py:56)).
3. **Разбор `window`** — [`server.py:61-66`](../../../onesmcp_embeddings_linux/server.py:61).
4. **Сборка** — литерал dict: `engine.snapshot()` ([`server.py:71`](../../../onesmcp_embeddings_linux/server.py:71), [`engine.py:143-155`](../../../onesmcp_embeddings_linux/engine.py:143)) затем `telemetry.snapshot(window_seconds=seconds)` ([`server.py:72`](../../../onesmcp_embeddings_linux/server.py:72), [`telemetry.py:38`](../../../onesmcp_embeddings_linux/telemetry.py:38)).
5. **Отправка** — [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) пишет ответ и зовёт `_record` ([`protocol.py:70`](../../../onesmcp_embeddings_linux/protocol.py:70)); маршрут `/metrics` исключён из учёта ([`telemetry.py:12-13`, `:31-32`](../../../onesmcp_embeddings_linux/telemetry.py:12)), поэтому опрос не накручивает `requests`.
6. **Гибель** — payload нигде не кэшируется, живёт до окончания записи сокета.

## Бизнес-правила и логика создания и изменения

- Payload — не класс-модель, а dict-литерал в обработчике ([`server.py:70-73`](../../../onesmcp_embeddings_linux/server.py:70)); изменить состав блоков можно только правкой `do_GET`.
- Оба ключа обязательны: дашборд подстраховывается `data.telemetry || {}` ([`dashboard.py:145`](../../../onesmcp_embeddings_linux/dashboard.py:145)), но `stats` читает напрямую.
- Блоки считаются последовательно в одном потоке: `telemetry.updated` и снимок `gpu_memory`/`download` внутри `stats` могут разойтись на время вычислений.
- Изменения состояния движка в payload отражаются мгновенно (оба snapshot читают живые поля), но история телеметрии ограничена кольцевым буфером 5000 записей ([`README.md:101-102`](../../../README.md:101)).

### Поле → источник

| Поле | Источник | Значение |
| --- | --- | --- |
| `stats.tools` | [`engine.py:145`](../../../onesmcp_embeddings_linux/engine.py:145) | всегда `{}` — наследие MCP |
| `stats.model_loaded` | [`:146`](../../../onesmcp_embeddings_linux/engine.py:146) | эмбеддер хотя бы раз посчитал успешно |
| `stats.reranker_loaded` | [`:147`](../../../onesmcp_embeddings_linux/engine.py:147) | reranker хотя бы раз отработал |
| `stats.device` | [`:148`](../../../onesmcp_embeddings_linux/engine.py:148) | `cuda`/`cpu`; до загрузки — значение `auto` из настроек |
| `stats.model_name` | [`:149`](../../../onesmcp_embeddings_linux/engine.py:149) | имя модели эмбеддинга |
| `stats.busy_with` | [`:150`](../../../onesmcp_embeddings_linux/engine.py:150) | держатель замка вычислений: `warming_up`/`indexing`/`search` или `null` |
| `stats.model_error` | [`:151`](../../../onesmcp_embeddings_linux/engine.py:151) | текст последней ошибки или `null` |
| `stats.embeddings_busy` | [`:152`](../../../onesmcp_embeddings_linux/engine.py:152) | всегда `null` — наследие MCP |
| `stats.gpu_memory` | [`:153`](../../../onesmcp_embeddings_linux/engine.py:153) | [`GpuMemorySnapshot`](../engine/gpu-memory-snapshot.md) или `null` без CUDA |
| `stats.download` | [`:154`](../../../onesmcp_embeddings_linux/engine.py:154) | [`DownloadStatus`](../engine/download-status.md) |
| `telemetry.window_seconds` | [`telemetry.py:66`](../../../onesmcp_embeddings_linux/telemetry.py:66) | применённое окно; см. [`TelemetrySnapshot`](./telemetry-snapshot.md) |
| `telemetry.updated` | [`:67`](../../../onesmcp_embeddings_linux/telemetry.py:67) | время формирования снимка |
| `telemetry.requests` | [`:68`](../../../onesmcp_embeddings_linux/telemetry.py:68) | запросов в окне |
| `telemetry.errors` | [`:69`](../../../onesmcp_embeddings_linux/telemetry.py:69) | ответов `status >= 400` |
| `telemetry.avg_ms` | [`:70`](../../../onesmcp_embeddings_linux/telemetry.py:70) | средняя задержка |
| `telemetry.p95_ms` | [`:71`](../../../onesmcp_embeddings_linux/telemetry.py:71) | 95-й перцентиль |
| `telemetry.by_route` | [`:72`](../../../onesmcp_embeddings_linux/telemetry.py:72) | счётчик по маршрутам |
| `telemetry.history` | [`:73`](../../../onesmcp_embeddings_linux/telemetry.py:73) | ряд из 30 бакетов |

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EngineSnapshot`](../engine/engine-snapshot.md) | блок `stats` | данные → payload |
| [`TelemetrySnapshot`](./telemetry-snapshot.md) | блок `telemetry` | данные → payload |
| [`DashboardClient`](./dashboard-client.md) | главный потребитель, опрос каждые 2 с | потребитель |
| [`GpuMemorySnapshot`](../engine/gpu-memory-snapshot.md) | вложен в `stats` | данные → данные |
| [`DownloadStatus`](../engine/download-status.md) | вложен в `stats` | данные → данные |
| [`HealthResponse`](../protocol/health-response.md) | соседний маршрут `{"ok": true}` ([`server.py:77-78`](../../../onesmcp_embeddings_linux/server.py:77)) | протокол |

## Примеры использования

```bash
# readiness + сводка нагрузки (порт по умолчанию 60174, config.py:34)
curl -s 'http://127.0.0.1:60174/metrics?window=900' | jq '{ready: .stats.model_loaded,
  error: .stats.model_error, p95: .telemetry.p95_ms,
  rps: (.telemetry.requests / .telemetry.window_seconds),
  err_rate: (if .telemetry.requests > 0 then (.telemetry.errors / .telemetry.requests) else 0 end)}'
```

Сокращённый ответ прогретой службы (`window=900`, `buckets` сервером фиксирован → 30):

```json
{
  "stats": {
    "tools": {}, "model_loaded": true, "reranker_loaded": true,
    "device": "cuda", "model_name": "BAAI/bge-m3",
    "busy_with": null, "model_error": null, "embeddings_busy": null,
    "gpu_memory": {"free": 6442450944, "total": 8589934592, "allocated": 1811939328, "reserved": 2147483648},
    "download": {"repo": "BAAI/bge-m3", "status": "ready", "percent": 100.0, "downloaded": 2271140224, "total": 2271140224, "cached": true, "updated": 1764503900.125}
  },
  "telemetry": {
    "window_seconds": 900, "updated": 1764504012.483,
    "requests": 128, "errors": 2, "avg_ms": 44.31, "p95_ms": 187.4,
    "by_route": {"/encode": 90, "/encode_hybrid": 12, "/rerank": 26},
    "history": [{"ts": 1764503142.483, "requests": 0, "avg_ms": 0.0},
                {"ts": 1764503172.483, "requests": 7, "avg_ms": 39.86},
                {"ts": 1764503202.483, "requests": 11, "avg_ms": 52.18}]
  }
}
```

В тесте после неудачного `POST /encode` → 400 ([`test_telemetry.py:70-77`](../../../tests/test_telemetry.py:70)) запрос `/metrics?window=60` даёт `stats.model_loaded is False`, `telemetry.requests == 1`, `errors == 1`, `by_route == {"/encode": 1}` ([`test_telemetry.py:79-86`](../../../tests/test_telemetry.py:79)) — опросы самого `/metrics` в счёт не попали.

## Известные ограничения и ловушки

- **`?buckets=` игнорируется**: сервер не передаёт аргумент в `snapshot()` ([`server.py:72`](../../../onesmcp_embeddings_linux/server.py:72)); ряд всегда 30 точек — главная ловушка маршрута.
- **`window` обрабатывается молча**: `?window=abc` → 300 ([`server.py:63-66`](../../../onesmcp_embeddings_linux/server.py:63)), `> 3600` зажимается ([`telemetry.py:39`](../../../onesmcp_embeddings_linux/telemetry.py:39)); фактическое окно видно только в `telemetry.window_seconds`.
- **HTTP 200 даже при битом движке**: readiness только по `stats.model_loaded`/`model_error`, не по коду ответа.
- **Только GET**: обработчики — `do_GET` и `do_POST` ([`server.py:55`, `:90`](../../../onesmcp_embeddings_linux/server.py:90)); `do_HEAD` нет, HEAD вернёт 501 от `BaseHTTPRequestHandler`.
- **Ответ немаленький**: `download` + 30 точек `history` при каждом опросе; дашборд умножает это на каждые 2 с ([`dashboard.py:267`](../../../onesmcp_embeddings_linux/dashboard.py:267)).
- **Авторизации нет**: payload раскрывает имена моделей и профиль нагрузки — не выносить наружу.

## Рекомендации по интеграции

- RPS = `telemetry.requests / telemetry.window_seconds`; доля ошибок — с защитой `requests == 0`; `p95_ms` как SLI, `history[].avg_ms` для тренда.
- Readiness: `stats.model_loaded && stats.model_error == null`; `stats.busy_with` — для graceful drain перед рестартом; прогресс cold start — по `stats.download.status`/`percent` ([`DownloadStatus`](../engine/download-status.md)).
- После рестарта телеметрия обнуляется ([`README.md:101-102`](../../../README.md:101)) — не алертить на первое окно; метрики не персистентны.
- Опрашивать не чаще 2 с (ритм дашборда, [`dashboard.py:267`](../../../onesmcp_embeddings_linux/dashboard.py:267)); сами опросы `/metrics` нагрузку в телеметрию не добавляют ([`telemetry.py:12-13`](../../../onesmcp_embeddings_linux/telemetry.py:12)).

## Открытые вопросы

- Передавать ли `?buckets=` в `snapshot()` (или убрать параметр из сигнатуры, раз сервер его не использует)?
- Возвращать ли не-200 (например 503) при `model_error`, чтобы балансировщик отсекал сломанный инстанс без разбора тела?
- Добавлять ли в payload версию службы и uptime — сейчас мониторинг не может отличить свежий процесс от прожившего сутки?

## См. также

- [`./telemetry-snapshot.md`](./telemetry-snapshot.md) — блок `telemetry` построчно.
- [`../engine/engine-snapshot.md`](../engine/engine-snapshot.md) — блок `stats` построчно.
- [`./dashboard-client.md`](./dashboard-client.md) — потребитель payload.
- [`./telemetry.md`](./telemetry.md) — кольцевой буфер, источник телеметрии.
- [`docs/README.md`](../../README.md) — обзор архитектуры и реестр моделей.
