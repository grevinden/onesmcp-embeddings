# TelemetrySnapshot

> **Категория:** данные · **Слой:** телеметрия и операции · **Исходник:** [`Telemetry.snapshot()`](../../../onesmcp_embeddings_linux/telemetry.py:38)

## Назначение

Восемь ключей, агрегирующих кольцевой буфер [`Telemetry`](./telemetry.md) за один опрос: окно, счётчики запросов и ошибок, средняя задержка и p95, гистограмма по маршрутам, временной ряд загруженности. Это не dataclass — dict, собираемый заново на каждый вызов [`snapshot()`](../../../onesmcp_embeddings_linux/telemetry.py:38) (строки 38–74). Наружу уходит блоком `telemetry` ответа `/metrics` ([`MetricsPayload`](./metrics-payload.md)).

## Область применения

Вычисляется на каждый [`GET /metrics`](../../../onesmcp_embeddings_linux/server.py:60) — обработчик зовёт [`snapshot(window_seconds=seconds)`](../../../onesmcp_embeddings_linux/server.py:72), не передавая `buckets`. Потребители: встроенный дашборд ([`dashboard.py:145`](../../../onesmcp_embeddings_linux/dashboard.py:145) читает `data.telemetry`) и внешний мониторинг. Иных вызывающих в коде нет: `/stats` и `/health` телеметрию не трогают ([`server.py:75-78`](../../../onesmcp_embeddings_linux/server.py:75)).

## Атрибуты

Параметры метода — design-time, но формируют контракт ([`telemetry.py:38`](../../../onesmcp_embeddings_linux/telemetry.py:38)):

| Параметр | Тип | По умолчанию | Зажим | Описание |
| --- | --- | --- | --- | --- |
| `window_seconds` | `int` | `300` | `max(1, min(int(...), 3600))` ([`:39`](../../../onesmcp_embeddings_linux/telemetry.py:39)) | глубина статистики |
| `buckets` | `int` | `30` | `max(1, min(int(...), 120))` ([`:40`](../../../onesmcp_embeddings_linux/telemetry.py:40)) | число бакетов `history` |

Возвращаемые поля:

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `window_seconds` | `int` | всегда | `300` | `1..3600` | значение после зажима ([`:66`](../../../onesmcp_embeddings_linux/telemetry.py:66)) | фактически применённое окно |
| `updated` | `float` | всегда | — | unix-время, 3 знака | `round(now, 3)`, `now` снят до копирования записей ([`:41`, `:67`](../../../onesmcp_embeddings_linux/telemetry.py:41)) | время формирования снимка |
| `requests` | `int` | всегда | `0` | ≥ 0 | число записей с `ts >= now - window` ([`:42-44`, `:68`](../../../onesmcp_embeddings_linux/telemetry.py:42)) | запросов в окне |
| `errors` | `int` | всегда | `0` | `0..requests` | записи со `status >= 400` ([`:49`, `:69`](../../../onesmcp_embeddings_linux/telemetry.py:49)) | 4xx и 5xx вместе |
| `avg_ms` | `float` | всегда | `0.0` | ≥ 0, 2 знака | среднее по всем запросам окна ([`:70`](../../../onesmcp_embeddings_linux/telemetry.py:70)) | средняя задержка |
| `p95_ms` | `float` | всегда | `0.0` | одна из фактических длительностей | `durations[min(total - 1, int(total * 0.95))]` по отсортированному списку ([`:46`, `:71`](../../../onesmcp_embeddings_linux/telemetry.py:46)) | 95-й перцентиль без интерполяции |
| `by_route` | `dict[str, int]` | всегда | `{}` | маршрут → число | ключи отсортированы ([`:48`, `:72`](../../../onesmcp_embeddings_linux/telemetry.py:48)) | попадания по маршрутам |
| `history` | `list[dict]` | всегда | бакеты пустых | см. ниже | длина всегда равна `buckets` после зажима ([`:53-63`](../../../onesmcp_embeddings_linux/telemetry.py:53)) | временной ряд загруженности |

Элемент `history` ([`:57-63`](../../../onesmcp_embeddings_linux/telemetry.py:57)):

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `ts` | `float` | всегда | — | unix-время, 3 знака | **конец бакета** `round(end, 3)` ([`:59`](../../../onesmcp_embeddings_linux/telemetry.py:59)) | не время запроса |
| `requests` | `int` | всегда | `0` | ≥ 0 | записи с `start <= ts < end` ([`:56`, `:60`](../../../onesmcp_embeddings_linux/telemetry.py:56)) | запросы в бакете |
| `avg_ms` | `float` | всегда | `0.0` | ≥ 0, 2 знака | среднее внутри бакета; пустой бакет → `0.0` ([`:61`](../../../onesmcp_embeddings_linux/telemetry.py:61)) | средняя задержка в бакете |

Ширина бакета = `window / buckets` ([`:51`](../../../onesmcp_embeddings_linux/telemetry.py:51)); бакеты покрывают `[now - window, now)` слева направо; `ts` последнего бакета совпадает с `updated` (оба `round(now, 3)`). Сумма `requests` по бакетам равна `requests` окна — подтверждено тестом ([`test_telemetry.py:28`](../../../tests/test_telemetry.py:28)).

## Валидация

Метод не бросает исключений для числовых аргументов: отрицательные и огромные значения поглощают зажимы ([`:39-40`](../../../onesmcp_embeddings_linux/telemetry.py:39)); пустое окно даёт `avg_ms == 0.0` и `p95_ms == 0.0` через ветки ([`:70-71`](../../../onesmcp_embeddings_linux/telemetry.py:70)). `int(window_seconds)` и `int(buckets)` не обёрнуты в try/except — нечисловая строка поднимет `ValueError` внутри `snapshot()`; преобразование типа делает вызывающая сторона (сервер) ([`server.py:63-66`](../../../onesmcp_embeddings_linux/server.py:63)), см. [`MetricsPayload`](./metrics-payload.md).

## Жизненный цикл

1. **Вызов** — HTTP-поток на `/metrics` ([`server.py:72`](../../../onesmcp_embeddings_linux/server.py:72)).
2. **Зажим и фиксация времени** — `window`, `count_buckets`, `now`, `cutoff` ([`:39-42`](../../../onesmcp_embeddings_linux/telemetry.py:39)).
3. **Копирование** — под `_lock` записи окна копируются в список ([`:43-44`](../../../onesmcp_embeddings_linux/telemetry.py:43)); агрегация ([`:46-74`](../../../onesmcp_embeddings_linux/telemetry.py:46)) идёт без блокировки.
4. **Отдача** — новый dict; ничего не кэшируется, каждый опрос получает свежий снимок.
5. **Гибель** — dict живёт до окончания записи ответа; исходные данные живут в кольцевом буфере и теряются при рестарте ([`README.md:101-102`](../../../README.md:101)).

## Бизнес-правила и логика создания и изменения

- Окно: только записи с `ts >= now - window` ([`:44`](../../../onesmcp_embeddings_linux/telemetry.py:44)); старше лежат в буфере, но не видны.
- `errors` — единый критерий `status >= 400` ([`:49`](../../../onesmcp_embeddings_linux/telemetry.py:49)); семантика кодов — [`error-codes.md`](../protocol/error-codes.md).
- `p95_ms` — индекс `min(total - 1, int(total * 0.95))` по отсортированным длительностям ([`:46`, `:71`](../../../onesmcp_embeddings_linux/telemetry.py:71)); интерполяции нет, значение всегда реальная длительность какого-то запроса.
- `by_route` — `Counter` + `dict(sorted(...))` ([`:48`, `:72`](../../../onesmcp_embeddings_linux/telemetry.py:72)): стабильный порядок ключей в JSON.
- `history` — полуоткрытые бакеты `[start, end)` ([`:54-56`](../../../onesmcp_embeddings_linux/telemetry.py:54)); `ts` — конец бакета, а не время запроса ([`:59`](../../../onesmcp_embeddings_linux/telemetry.py:59)).

### Тестовый эталон ([`test_telemetry.py:13-28`](../../../tests/test_telemetry.py:13))

Записи `/encode` 10.0 мс/200, `/encode` 30.0 мс/200, `/rerank` 100.0 мс/503 (четвёртая — `/metrics` — исключена): `requests == 3`, `errors == 1`, `by_route == {"/encode": 2, "/rerank": 1}`, `len(history) == 5` при `buckets=5`. Вычисления: `avg_ms = (10 + 30 + 100) / 3 = 46.666… → 46.67`; индекс p95 = `min(3 - 1, int(3 * 0.95)) = min(2, 2) = 2` → `durations[2] = 100.0`, поэтому `p95_ms == 100.0`. Зажимы ([`test_telemetry.py:31-38`](../../../tests/test_telemetry.py:31)): `window_seconds=99999 → 3600`, `buckets=99999 → 120`.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`Telemetry`](./telemetry.md) | владелец `snapshot()` | телеметрия → данные |
| [`Record`](./telemetry-record.md) | исходные данные агрегации | данные → данные |
| [`MetricsPayload`](./metrics-payload.md) | снимок — блок `telemetry` ответа `/metrics` | данные → протокол |
| [`DashboardClient`](./dashboard-client.md) | рисует график по `history` | потребитель |
| [`EngineSnapshot`](../engine/engine-snapshot.md) | соседний блок `stats` того же ответа | соседство |
| [`ErrorCodes`](../protocol/error-codes.md) | семантика `status` для `errors` | протокол → данные |

## Примеры использования

```python
from onesmcp_embeddings_linux.telemetry import Telemetry

snap = Telemetry().snapshot(window_seconds=60, buckets=6)
# пустой буфер: requests == 0, errors == 0, avg_ms == 0.0, p95_ms == 0.0,
# by_route == {}, len(history) == 6, во всех точках history avg_ms == 0.0
```

Блок `telemetry` ответа `/metrics` (`window=300`, `buckets=30` → бакет 10 с):

```json
{
  "window_seconds": 300,
  "updated": 1764504012.483,
  "requests": 42,
  "errors": 1,
  "avg_ms": 38.12,
  "p95_ms": 121.5,
  "by_route": {"/encode": 30, "/encode_hybrid": 4, "/rerank": 8},
  "history": [
    {"ts": 1764503722.483, "requests": 0, "avg_ms": 0.0},
    {"ts": 1764503732.483, "requests": 3, "avg_ms": 41.67}
  ]
}
```

## Известные ограничения и ловушки

- **p95 на малой выборке статистически неосмыслен**: на 3 запросах формула даёт максимум ([`test_telemetry.py:25`](../../../tests/test_telemetry.py:25): `p95_ms == 100.0`).
- **`avg_ms` — среднее по запросам окна, а не по бакетам**: пустые бакеты на него не влияют.
- **`errors` суммирует 4xx и 5xx** ([`:49`](../../../onesmcp_embeddings_linux/telemetry.py:49)): 503 `warming_up` считается ошибкой.
- **Окно больше времени жизни процесса недостоверно**: буфер до старта пуст, левая часть `history` нулевая.
- **`history` фиксированной длины**: `buckets=30` и `window=3600` → бакет 120 с ([`:51`](../../../onesmcp_embeddings_linux/telemetry.py:51)).
- **Взвешивания по длительности нет**: `avg_ms` в бакете — среднее длительностей запросов, а не их доля во времени.
- **`updated` опережает копирование записей** ([`:41`, `:43-44`](../../../onesmcp_embeddings_linux/telemetry.py:41)): запись, пришедшая в этот промежуток, попадёт в окно, но «после» времени снимка.
- **`int()` от нечисловой строки в методе не обработан** — прямой вызов без серверного try/except упадёт с `ValueError`.

## Рекомендации по интеграции

- RPS = `telemetry.requests / telemetry.window_seconds`; доля ошибок = `errors / requests` с защитой `requests == 0`.
- `p95_ms` как SLI задержки, `avg_ms` как тенденция; для графиков использовать `history[].ts` как конец бакета.
- Не опрашивать чаще дашбордных 2 с: агрегация линейна по числу записей окна ([`telemetry.py:44-63`](../../../onesmcp_embeddings_linux/telemetry.py:44)).
- После рестарта счётчики нулевые ([`README.md:101-102`](../../../README.md:101)) — не алертить на первое окно.

## Открытые вопросы

- `p95_ms` без интерполяции (индекс через `int()`) — заменить на линейную интерполяцию или сохранить семантику «реальной длительности»?
- Бакеты `history` выровнены по `cutoff = now - window`, а не по границам реального времени — нужно ли выравнивание для сопоставимости между опросами?
- Стоит ли включать готовые доли (`error_rate`, медиану) в снимок?

## См. также

- [`./telemetry.md`](./telemetry.md) — владелец буфера и `snapshot()`.
- [`./telemetry-record.md`](./telemetry-record.md) — что такое запись, которую агрегируют.
- [`./metrics-payload.md`](./metrics-payload.md) — как снимок попадает в ответ `/metrics`.
- [`./dashboard-client.md`](./dashboard-client.md) — потребитель графика.
- [`../protocol/error-codes.md`](../protocol/error-codes.md) — семантика `status >= 400`.
- [`docs/README.md`](../../README.md) — обзор архитектуры и реестр моделей.
