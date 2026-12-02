# Record

> **Категория:** данные · **Слой:** телеметрия и операции · **Исходник:** [`Record`](../../../onesmcp_embeddings_linux/telemetry.py:17)

## Назначение

Одна строка об одном завершённом HTTP-запросе: когда ответ отправлен (`ts`), какой маршрут обслужен (`route`), сколько длилась обработка (`duration_ms`) и каким кодом завершился ответ (`status`). Неизменяемый dataclass из четырёх полей — [`@dataclass(frozen=True)`](../../../onesmcp_embeddings_linux/telemetry.py:17), строки 17–22 [`telemetry.py`](../../../onesmcp_embeddings_linux/telemetry.py:17). Наружу отдельная запись не уходит: видны только агрегаты по ним в [`TelemetrySnapshot`](./telemetry-snapshot.md).

## Область применения

Записи живут в кольцевом буфере [`Telemetry`](./telemetry.md) внутри процесса службы. Создаёт их [`Telemetry.record()`](../../../onesmcp_embeddings_linux/telemetry.py:30) из [`_record()`](../../../onesmcp_embeddings_linux/protocol.py:54), который вызывается последним действием в [`send_json()`](../../../onesmcp_embeddings_linux/protocol.py:70) и [`send_text()`](../../../onesmcp_embeddings_linux/protocol.py:86) — то есть пишется КАЖДЫЙ JSON/текстовый ответ, включая 400 ([`server.py:105`](../../../onesmcp_embeddings_linux/server.py:105)), 404 ([`server.py:88`](../../../onesmcp_embeddings_linux/server.py:88)), 500/503 ([`server.py:134-138`](../../../onesmcp_embeddings_linux/server.py:134)); ошибки OpenAI тоже — [`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252) делегирует в `send_json` ([`:261`](../../../onesmcp_embeddings_linux/protocol.py:261)). Потребитель один — [`Telemetry.snapshot()`](../../../onesmcp_embeddings_linux/telemetry.py:38) при опросе `/metrics` ([`server.py:72`](../../../onesmcp_embeddings_linux/server.py:72)).

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`ts`](../../../onesmcp_embeddings_linux/telemetry.py:19) | `float` | всегда | — | unix-время, секунды | ставится [`time.time()`](../../../onesmcp_embeddings_linux/telemetry.py:35) в момент записи, не при приходе запроса | когда ответ отправлен |
| [`route`](../../../onesmcp_embeddings_linux/telemetry.py:20) | `str` | всегда | — | путь URL без query | при отсутствии `_route` у обработчика — `"?"` ([`protocol.py:60`](../../../onesmcp_embeddings_linux/protocol.py:60)) | какой маршрут |
| [`duration_ms`](../../../onesmcp_embeddings_linux/telemetry.py:21) | `float` | всегда | — | ≥ 0 | при отсутствии `_started` — `0.0` ([`protocol.py:59`](../../../onesmcp_embeddings_linux/protocol.py:59)) | обработка в миллисекундах |
| [`status`](../../../onesmcp_embeddings_linux/telemetry.py:22) | `int` | всегда | — | фактический HTTP-код ответа | телеметрия считает ошибкой `status >= 400` ([`telemetry.py:49`](../../../onesmcp_embeddings_linux/telemetry.py:49)) | чем завершился запрос |

Происхождение значений:

- `ts` — [`time.time()`](../../../onesmcp_embeddings_linux/telemetry.py:35) внутри `Telemetry.record()`: это момент фактической отправки ответа, а не приёма запроса.
- `duration_ms` — от `time.monotonic()`, снятого в [`_Handler._start()`](../../../onesmcp_embeddings_linux/server.py:51) (первая строка `do_GET`/`do_POST`, [`server.py:57`](../../../onesmcp_embeddings_linux/server.py:57), [`:92`](../../../onesmcp_embeddings_linux/server.py:92)), до вызова `_record` после `wfile.write` ([`protocol.py:69-70`](../../../onesmcp_embeddings_linux/protocol.py:69)); пересчёт `(time.monotonic() - started) * 1000` в [`_record()`](../../../onesmcp_embeddings_linux/protocol.py:59); без `_started` — ровно `0.0`.
- `route` — [`_start()`](../../../onesmcp_embeddings_linux/server.py:52) сохраняет `urlparse(...).path`, поэтому query-строка в `route` не попадает.
- `status` — код, переданный в `send_json`/`send_text`, то есть реально отправленный клиенту.

## Валидация

Валидации нет: `Record` конструируется единственным местом в коде — [`Telemetry.record()`](../../../onesmcp_embeddings_linux/telemetry.py:34-36), типы полей обеспечивает вызывающий код. Frozen-датакласс защищает от мутации, но не от бессмысленных значений (отрицательный `duration_ms` пройдёт); прямой конструктор используется только в тестах.

## Жизненный цикл

1. **Отсчёт** — `do_GET`/`do_POST` вызывают [`_start()`](../../../onesmcp_embeddings_linux/server.py:51): в обработчик пишутся `_route` и `_started = time.monotonic()` ([`:52-53`](../../../onesmcp_embeddings_linux/server.py:52)).
2. **Отправка ответа** — маршрутный код выбирается обработчиком; `send_json`/`send_text` записывают тело в `wfile` ([`protocol.py:69`](../../../onesmcp_embeddings_linux/protocol.py:69), [`:85`](../../../onesmcp_embeddings_linux/protocol.py:85)).
3. **Создание** — сразу после записи [`_record()`](../../../onesmcp_embeddings_linux/protocol.py:54) считает `elapsed` и вызывает [`telemetry.record()`](../../../onesmcp_embeddings_linux/telemetry.py:30); `Record(ts=time.time(), ...)` попадает в deque ([`telemetry.py:35`](../../../onesmcp_embeddings_linux/telemetry.py:35)).
4. **Хранение** — запись живёт в буфере до вытеснения по `maxlen` или до конца процесса.
5. **Чтение** — [`snapshot()`](../../../onesmcp_embeddings_linux/telemetry.py:38) читает все четыре поля для агрегатов; сама запись при этом не изменяется (frozen).

## Бизнес-правила и логика создания и изменения

- **Один ответ — одна запись**: `_record` стоит после `wfile.write` в обоих отправителях ([`protocol.py:70`](../../../onesmcp_embeddings_linux/protocol.py:70), [`:86`](../../../onesmcp_embeddings_linux/protocol.py:86)); ошибочные 400/404/500/503 пишутся наравне с 200 — тест [`test_telemetry.py:70-86`](../../../tests/test_telemetry.py:70) фиксирует `errors == 1` для упавшего `/encode`.
- **Служебные маршруты не пишутся**: `EXCLUDED_ROUTES` отсекает запрос до создания `Record` ([`telemetry.py:31-32`](../../../onesmcp_embeddings_linux/telemetry.py:31), см. [`telemetry.md`](./telemetry.md)).
- **Критерий ошибки один**: `status >= 400` ([`telemetry.py:49`](../../../onesmcp_embeddings_linux/telemetry.py:49)); 503 `warming_up`/`gpu_required` ([`error-codes.md`](../protocol/error-codes.md)) — тоже ошибка.
- **`elapsed` включает запись ответа в сокет**: `_record` вызывается уже после `wfile.write` ([`protocol.py:69-70`](../../../onesmcp_embeddings_linux/protocol.py:69)).
- **Изменений нет**: frozen-запись не обновляется никогда — только создаётся и вытесняется.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`Telemetry`](./telemetry.md) | владелец буфера, единственный продюсер записей | телеметрия → данные |
| [`TelemetrySnapshot`](./telemetry-snapshot.md) | агрегирует записи в `by_route`, `avg_ms`, `p95_ms` | данные → данные |
| [`MetricsPayload`](./metrics-payload.md) | снимок — блок `telemetry` ответа `/metrics` | данные → протокол |
| [`DashboardClient`](./dashboard-client.md) | рисует график, не видя отдельных записей | данные → дашборд |
| [`EngineSnapshot`](../engine/engine-snapshot.md) | соседний блок `stats` того же `/metrics` ([`server.py:70-73`](../../../onesmcp_embeddings_linux/server.py:70)) | соседство |
| [`ErrorCodes`](../protocol/error-codes.md) | семантика кодов `status` (400/500/503) | протокол → данные |

## Примеры использования

```python
from onesmcp_embeddings_linux.telemetry import Record, Telemetry

telemetry = Telemetry()
telemetry.record("/encode", 12.5, 200)
telemetry.record("/rerank", 80.0, 503)   # движок занят: status >= 400

last: Record = telemetry._records[-1]
assert last.route == "/rerank" and last.status == 503
assert last.duration_ms == 80.0
```

Почему 503 считается ошибкой: телеметрия не различает «обратное давление» и «поломку» — любой код ≥ 400 увеличивает счётчик `errors` ([`telemetry.py:49`](../../../onesmcp_embeddings_linux/telemetry.py:49)), поэтому на прогреве модели дашборд показывает всплеск ошибок. Тестовый эталон [`test_telemetry.py:13-28`](../../../tests/test_telemetry.py:13): две записи 200 и одна 503 дают `requests == 3`, `errors == 1`, `p95_ms == 100.0`.

## Известные ограничения и ловушки

- **Immutable**: [`@dataclass(frozen=True)`](../../../onesmcp_embeddings_linux/telemetry.py:17) — поля нельзя поправить после создания записи.
- **Не сериализуется в JSON сама**: клиент `/metrics` видит только агрегаты [`snapshot()`](../../../onesmcp_embeddings_linux/telemetry.py:65-74); отдельные записи из процесса не выходят.
- **Нет идентификатора запроса, метода и адреса клиента**: [`_record()`](../../../onesmcp_embeddings_linux/protocol.py:60) передаёт лишь `route`/`elapsed`/`status` — сопоставить запись со строкой лога службы нельзя.
- **`route == "?"`** — fallback `getattr(handler, "_route", "?")` ([`protocol.py:60`](../../../onesmcp_embeddings_linux/protocol.py:60)): ответ отправлен до `_start()`, маршрут неизвестен.
- **`duration_ms == 0.0` без `_started`** ([`protocol.py:59`](../../../onesmcp_embeddings_linux/protocol.py:59)) неотличим от реально мгновенного ответа.

## Рекомендации по интеграции

- Не конструируйте `Record` вне тестов: контракт полей обеспечивает [`Telemetry.record()`](../../../onesmcp_embeddings_linux/telemetry.py:30); прямой вызов конструктора — только для unit-тестов агрегации.
- При разборе ошибок помните: `ts` — конец ответа; начало запроса ≈ `ts - duration_ms / 1000`.
- Не ждите per-request данных из `/metrics`: journal по запросам — отдельная функция, в коде отсутствует.

## Открытые вопросы

- Добавлять ли в запись HTTP-метод и адрес клиента — сейчас их нет в коде, `route` не различает `GET /encode` и `POST /encode`.
- Разделять ли 503 (занято/GPU нет) и 5xx в статистике `errors` — критерий единый `>= 400` ([`telemetry.py:49`](../../../onesmcp_embeddings_linux/telemetry.py:49)).
- Нужен ли correlation-id для связки записи телеметрии с логами (`log.debug` в [`server.py:48`](../../../onesmcp_embeddings_linux/server.py:48) идентификатора не содержит).

## См. также

- [`./telemetry.md`](./telemetry.md) — владелец буфера и единственный продюсер записей.
- [`./telemetry-snapshot.md`](./telemetry-snapshot.md) — агрегаты, собираемые из записей.
- [`./metrics-payload.md`](./metrics-payload.md) — ответ `/metrics` целиком.
- [`../protocol/error-codes.md`](../protocol/error-codes.md) — семантика кодов `status`.
- [`docs/README.md`](../../README.md) — обзор архитектуры и реестр моделей.
