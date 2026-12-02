# Telemetry

> **Категория:** гибрид · **Слой:** телеметрия и операции · **Исходник:** [`Telemetry`](../../../onesmcp_embeddings_linux/telemetry.py:25)

## Назначение

Кольцевой буфер последних записей [`Record`](./telemetry-record.md) плюс вычисляемая статистика по ним: внутреннее состояние — deque под `threading.Lock`, наружу — dict-снимок для `/metrics` и дашборда. Это единственная «система наблюдательности» службы: внешних метрик (Prometheus и т.п.) в коде нет. Детали снимка — отдельная карточка [`TelemetrySnapshot`](./telemetry-snapshot.md), здесь не дублируются.

## Область применения

Экземпляр создаётся один раз в [`build_server()`](../../../onesmcp_embeddings_linux/server.py:238) — [`_Handler.telemetry = Telemetry()`](../../../onesmcp_embeddings_linux/server.py:242) — и доступен всем HTTP-потокам `ThreadingHTTPServer` ([`server.py:243`](../../../onesmcp_embeddings_linux/server.py:243)) через атрибут класса ([`server.py:46`](../../../onesmcp_embeddings_linux/server.py:46)). Пишет каждый ответ [`_record()`](../../../onesmcp_embeddings_linux/protocol.py:54); читает [`do_GET`](../../../onesmcp_embeddings_linux/server.py:55) на `/metrics` ([`server.py:72`](../../../onesmcp_embeddings_linux/server.py:72)). В юнит-тестах создаётся напрямую ([`test_telemetry.py:14`](../../../tests/test_telemetry.py:14)), в интеграционных — через свежий `build_server` ([`test_telemetry.py:43`](../../../tests/test_telemetry.py:43)).

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`max_records`](../../../onesmcp_embeddings_linux/telemetry.py:26) | `int` | параметр конструктора | `5000` | любой положительный (проверки нет) | только из кода, из окружения — нет | ёмкость буфера |
| [`_records`](../../../onesmcp_embeddings_linux/telemetry.py:27) | `deque[`[`Record`](./telemetry-record.md)`]` | всегда | пустой | записи `Record` | `maxlen=max_records` — переполнение вытесняет старейшие | история запросов |
| [`_lock`](../../../onesmcp_embeddings_linux/telemetry.py:28) | `threading.Lock` | всегда | свободен | — | один на экземпляр, общий для записи и чтения | взаимная исключительность |

Публичный контракт (единственные методы класса):

| Метод | Сигнатура | Результат |
| --- | --- | --- |
| [`record()`](../../../onesmcp_embeddings_linux/telemetry.py:30) | `(route: str, duration_ms: float, status: int) -> None` | append в буфер либо игнор ([`EXCLUDED_ROUTES`](../../../onesmcp_embeddings_linux/telemetry.py:12)) |
| [`snapshot()`](../../../onesmcp_embeddings_linux/telemetry.py:38) | `(window_seconds: int = 300, buckets: int = 30) -> dict` | [`TelemetrySnapshot`](./telemetry-snapshot.md) |

## Валидация

- `record()` аргументы не проверяет (кроме фильтра маршрута, [`telemetry.py:31-32`](../../../onesmcp_embeddings_linux/telemetry.py:31)) — типы на совести [`_record()`](../../../onesmcp_embeddings_linux/protocol.py:54).
- `snapshot()` зажимает параметры: `window = max(1, min(int(window_seconds), 3600))` ([`:39`](../../../onesmcp_embeddings_linux/telemetry.py:39)), `buckets = max(1, min(int(buckets), 120))` ([`:40`](../../../onesmcp_embeddings_linux/telemetry.py:40)); тест зажима — [`test_telemetry.py:31-38`](../../../tests/test_telemetry.py:31) (`99999 → 3600` и `120`).
- `max_records` не валидируется: `Telemetry(max_records=0)` дал бы пустой deque — в коде таких вызовов нет.

## Жизненный цикл

1. **Создание** — [`build_server()`](../../../onesmcp_embeddings_linux/server.py:242): `Telemetry()` с дефолтным `max_records=5000`; в `main()` — один раз на процесс ([`server.py:253`](../../../onesmcp_embeddings_linux/server.py:253)).
2. **Пополнение** — каждый JSON/текстовый ответ через [`_record()`](../../../onesmcp_embeddings_linux/protocol.py:60) → [`record()`](../../../onesmcp_embeddings_linux/telemetry.py:30).
3. **Опрос** — дашборд каждые 2 с ([`dashboard.py:267`](../../../onesmcp_embeddings_linux/dashboard.py:267)) бьёт в `/metrics`, тот зовёт [`snapshot()`](../../../onesmcp_embeddings_linux/server.py:72).
4. **Вытеснение** — после 5000-й записи `deque(maxlen=...)` сбрасывает старейшие ([`telemetry.py:27`](../../../onesmcp_embeddings_linux/telemetry.py:27)).
5. **Гибель** — вместе с процессом: данные только в памяти, при рестарте/перезапуске контейнера история теряется полностью ([`README.md:101-102`](../../../README.md:101)); персистентности в коде нет.

## Бизнес-правила и логика создания и изменения

- **Кольцевой буфер**: `collections.deque(maxlen=max_records)` ([`telemetry.py:27`](../../../onesmcp_embeddings_linux/telemetry.py:27)) — никаких сдвиговых окон вручную; старая запись исчезает без события.
- **Исключение служебных маршрутов**: [`EXCLUDED_ROUTES = frozenset({"/", "/dashboard", "/metrics", "/health", "/stats", "/favicon.ico"})`](../../../onesmcp_embeddings_linux/telemetry.py:12) проверяется до блокировки и append ([`:31-32`](../../../onesmcp_embeddings_linux/telemetry.py:31)). Причина — самонаблюдение: дашборд опрашивает `/metrics` каждые 2 с ([`dashboard.py:267`](../../../onesmcp_embeddings_linux/dashboard.py:267)), healthcheck контейнера бьёт в `/health` каждые 30 с ([`Dockerfile:29-30`](../../../Dockerfile:29)); без исключения метрики «съедали» бы себя и график отражал опросы, а не нагрузку. Комментарий автора — [`telemetry.py:11`](../../../onesmcp_embeddings_linux/telemetry.py:11).
- **Потокобезопасность**: append под `_lock` ([`:33`](../../../onesmcp_embeddings_linux/telemetry.py:33)); `snapshot()` под тем же `_lock` копирует записи окна в список ([`:43-44`](../../../onesmcp_embeddings_linux/telemetry.py:43)), а агрегирует уже без блокировки ([`:46-74`](../../../onesmcp_embeddings_linux/telemetry.py:46)). Это блокировка коротких операций со списком, а не всего HTTP-запроса: расчёт модели и отправка ответа идут без захвата телеметрии.
- **Ошибки**: `errors = sum(1 for record in records if record.status >= 400)` ([`:49`](../../../onesmcp_embeddings_linux/telemetry.py:49)) — порог зафиксирован в коде.
- **Окно снимка**: в статистику попадают только записи с `ts >= now - window` ([`:42-44`](../../../onesmcp_embeddings_linux/telemetry.py:42)); более старые лежат в буфере, но не видны.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`Record`](./telemetry-record.md) | элемент буфера | телеметрия → данные |
| [`TelemetrySnapshot`](./telemetry-snapshot.md) | результат `snapshot()` | данные → данные |
| [`MetricsPayload`](./metrics-payload.md) | снимок — блок `telemetry` ответа `/metrics` ([`server.py:70-73`](../../../onesmcp_embeddings_linux/server.py:70)) | телеметрия → протокол |
| [`DashboardClient`](./dashboard-client.md) | опрашивает `/metrics`, рисует график | потребитель |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | сосед по `/metrics`: блок `stats` из [`snapshot()`](../../../onesmcp_embeddings_linux/engine.py:143); `busy_with` ([`engine.py:150`](../../../onesmcp_embeddings_linux/engine.py:150)) объясняет пики 503 в телеметрии | соседство |
| [`Settings`](../config-runtime/settings.md) | телеметрию не настраивает: полей про `max_records`/маршруты в коде нет | отсутствие связи |
| [`HealthResponse`](../protocol/health-response.md) | `/health` исключён из записей как служебный | протокол → телеметрия |

## Примеры использования

```python
from onesmcp_embeddings_linux.telemetry import Telemetry

telemetry = Telemetry()                       # буфер на 5000 записей
telemetry.record("/encode", 12.5, 200)
telemetry.record("/health", 0.4, 200)         # исключён, буфер не тронут
telemetry.record("/rerank", 80.0, 503)

snap = telemetry.snapshot(window_seconds=60, buckets=12)
assert snap["requests"] == 2 and snap["errors"] == 1
assert snap["by_route"] == {"/encode": 1, "/rerank": 1}
```

Эталон поведения — [`test_telemetry.py:13-28`](../../../tests/test_telemetry.py:13). Живой просмотр:

```bash
curl -s 'http://127.0.0.1:60174/metrics?window=300' | python3 -m json.tool
# в ответе два блока: "stats" (движок) и "telemetry" (эта модель)
```

## Известные ограничения и ловушки

- **`EXCLUDED_ROUTES` не настраивается**: модульный `frozenset` ([`telemetry.py:12`](../../../onesmcp_embeddings_linux/telemetry.py:12)); в `Settings` переменной нет — в коде отсутствует.
- **`max_records` нельзя задать из окружения**: только параметр конструктора ([`telemetry.py:26`](../../../onesmcp_embeddings_linux/telemetry.py:26)), а [`build_server`](../../../onesmcp_embeddings_linux/server.py:242) зовёт `Telemetry()` без аргументов.
- **Видны не все запросы**: телеметрия пишет только `send_json`/`send_text` ([`protocol.py:70`](../../../onesmcp_embeddings_linux/protocol.py:70), [`:86`](../../../onesmcp_embeddings_linux/protocol.py:86)); ответы, отклонённые до `_start()` или минушие их (например, неподдерживаемые методы базового `BaseHTTPRequestHandler`), в буфер не попадают.
- **Память**: 4 скалярных поля + overhead датакласса ≈ 100–200 байт на запись (оценочный порядок величины, не измерение); 5000 записей ≈ сотни КБ, рост линеен до `maxlen`, далее константа.
- **История эфемерна**: рестарт обнуляет всё ([`README.md:101-102`](../../../README.md:101)); долгие окна (до 3600 с в `snapshot`) при RPS > ~16.7 в буфер физически не помещаются (5000 / 3600).

## Рекомендации по интеграции

- Не создавайте второй `Telemetry` в обработчиках — используйте атрибут класса `_Handler.telemetry` ([`server.py:46`](../../../onesmcp_embeddings_linux/server.py:46)); в тестах подменяйте его или собирайте сервер заново ([`test_telemetry.py:43`](../../../tests/test_telemetry.py:43)).
- Не опрашивайте `snapshot()` чаще дашбордных 2 с: агрегация линейна по числу записей окна ([`telemetry.py:44-63`](../../../onesmcp_embeddings_linux/telemetry.py:44)).
- Для алертов берите `errors`/`requests` из `/metrics` серией, сопоставляя с `busy_with` блока `stats` ([`engine-snapshot.md`](../engine/engine-snapshot.md)): всплеск 503 на прогреве — норма, а не деградация.
- Планируя мониторинг за пределы жизни процесса, закладывайте внешний сбор: персистентности нет.

## Открытые вопросы

- Выносить ли `max_records` и `EXCLUDED_ROUTES` в `Settings`/окружение — сейчас оба зашиты в код.
- Нужна ли персистентность телеметрии (сейчас поведение «теряется при рестарте» зафиксировано только в [`README.md:101-102`](../../../README.md:101)).
- `/v1/models` не входит в [`EXCLUDED_ROUTES`](../../../onesmcp_embeddings_linux/telemetry.py:12) — опросы списка моделей клиентами будут раздувать `by_route`; стоит ли исключать этот маршрут, решение за автором.

## См. также

- [`./telemetry-record.md`](./telemetry-record.md) — структура одной записи в буфере.
- [`./telemetry-snapshot.md`](./telemetry-snapshot.md) — формат и ключи `snapshot()`.
- [`./metrics-payload.md`](./metrics-payload.md) — как снимок попадает в `/metrics`.
- [`../engine/engine-snapshot.md`](../engine/engine-snapshot.md) — соседний блок `stats`.
- [`docs/README.md`](../../README.md) — обзор архитектуры и реестр моделей.
