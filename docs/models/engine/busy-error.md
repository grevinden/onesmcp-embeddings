# BusyError

> **Категория:** бизнес · **Слой:** движок · **Исходник:** [`BusyError`](../../../onesmcp_embeddings_linux/engine.py:38)

## Назначение

Доменное исключение «замок вычислений занят»: бросается, когда запрос не смог захватить единственную [`_lock`](../../../onesmcp_embeddings_linux/engine.py:129) [`EmbeddingsEngine`](./embeddings-engine.md) в отпущенный ему бюджет ожидания. Носит два полезных груза — человекочитаемое русское [`message`](../../../onesmcp_embeddings_linux/engine.py:39) и машинный [`holder`](../../../onesmcp_embeddings_linux/engine.py:41) (кто именно занимает замок), из которого HTTP-слой делает `code` ответа 503. Без него клиент различал бы только «занято»; с ним — «занято прогревом / индексацией / соседним поиском», и это разные стратегии повтора.

## Область применения

Единственное место рождения — [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:279): просрочка `acquire` любого из четырёх режимов захвата. Оттуда `BusyError` проходит насквозь через [`_translated`](../../../onesmcp_embeddings_linux/engine.py:300) без перевода (это уже доменная ошибка) и ловится во всех трёх POST-маршрутах: [`_encode`](../../../onesmcp_embeddings_linux/server.py:130), [`_rerank`](../../../onesmcp_embeddings_linux/server.py:159), [`_openai_embeddings`](../../../onesmcp_embeddings_linux/server.py:195). Вне движка не создаётся нигде.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`message`](../../../onesmcp_embeddings_linux/engine.py:39) | `str` | всегда (позиционный) | — | тексты из [`_BUSY_MESSAGES`](../../../onesmcp_embeddings_linux/engine.py:25) или [`_UNKNOWN_BUSY_MESSAGE`](../../../onesmcp_embeddings_linux/engine.py:30) | в `args[0]` через `super().__init__` ([`:40`](../../../onesmcp_embeddings_linux/engine.py:40)); в HTTP уходит как `error` без изменений | текст отказа для человека |
| [`holder`](../../../onesmcp_embeddings_linux/engine.py:41) | `str \| None` | keyword-only | `None` | [`WARMING_UP_CODE`](../../../onesmcp_embeddings_linux/protocol.py:21) / [`INDEXING_CODE`](../../../onesmcp_embeddings_linux/protocol.py:22) / [`SEARCH_CODE`](../../../onesmcp_embeddings_linux/protocol.py:23) / `None` | валидации значений нет; читается из `self._holder` **вне замка** ([`:280`](../../../onesmcp_embeddings_linux/engine.py:280)) — может быть уже `None` | кто держал замок; становится `code` ответа |

Наследуется от `RuntimeError` ([`:38`](../../../onesmcp_embeddings_linux/engine.py:38)); собственного состояния, кроме `holder`, нет.

## Валидация

Исключение ничего не валидирует само — конструктор принимает любые `message` и `holder`. Гарантии рождает только единственный производитель [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:279-283): `message` выбирается как `_BUSY_MESSAGES.get(holder or "", _UNKNOWN_BUSY_MESSAGE)` ([`:282`](../../../onesmcp_embeddings_linux/engine.py:282)), поэтому пара `(message, holder)` всегда согласована, а «неизвестный» текст возможен лишь при `holder is None`.

## Жизненный цикл

1. **Рождение** — [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:279): `acquire(timeout=...)` вернул `False`; holder читается из `self._holder` ([`:280`](../../../onesmcp_embeddings_linux/engine.py:280)).
2. **Подъём** — через [`_translated`](../../../onesmcp_embeddings_linux/engine.py:300) (без перевода и без записи в `_model_error`) и весь стек расчёта к обработчику маршрута.
3. **HTTP-развязка** — 503 с телом [`ProtocolErrorResponse`](../protocol/protocol-error-response.md) или вложенной [`OpenAI-ошибкой`](../../../onesmcp_embeddings_linux/protocol.py:252) (см. таблицу ниже).
4. **Гибель** — вместе с обработанным запросом; на состоянии движка (`_model_error`, `_reranker_failed`) `BusyError` не оставляет следа — это не сбой, а очередь.

## Бизнес-правила и логика создания и изменения

### Бюджет ожидания до отказа

| Режим вызова `_gpu` | Кто зовёт | Таймаут `acquire` | Holder при отказе |
| --- | --- | --- | --- |
| `bulk=True` | индексация (`bulk` в запросе) | **бесконечно** ([`:266`](../../../onesmcp_embeddings_linux/engine.py:266)) — `BusyError` для самого себя не возникает | — |
| `warming=True` | warm-up ([`:523`](../../../onesmcp_embeddings_linux/engine.py:523), [`:533`](../../../onesmcp_embeddings_linux/engine.py:533)) | 15 с ([`:269`](../../../onesmcp_embeddings_linux/engine.py:269)) | тот, что держит замок |
| `degradable=True` | [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:428) вне прогрева | 1 с ([`:272`](../../../onesmcp_embeddings_linux/engine.py:272)) | тот, что держит замок |
| обычный | `encode`/`encode_hybrid` с `bulk=False`, `/v1/embeddings` | 15 с, если текущий holder — `warming_up`, иначе 1 с ([`:275-278`](../../../onesmcp_embeddings_linux/engine.py:275)) | тот, что держит замок |

### Holder → сообщение → стратегия повтора

| `holder` / `code` | Кто держит замок | Сообщение ([`_BUSY_MESSAGES`](../../../onesmcp_embeddings_linux/engine.py:25)) | Разумная стратегия клиента |
| --- | --- | --- | --- |
| `warming_up` | поток прогрева ([`warm_up`](../../../onesmcp_embeddings_linux/engine.py:520)) | «Модель поиска ещё поднимается, повторите запрос.» | повторять с backoff до `model_loaded: true`; общий таймаут клиента ≥ 60 с ([`README.md:179`](../../../README.md:179)) |
| `indexing` | чужой `bulk=true`-запрос ([`:287`](../../../onesmcp_embeddings_linux/engine.py:287)) | «Служба эмбеддингов занята расчётом индекса, повторите запрос.» | очередь на клиенте, повтор через десятки секунд ([`README.md:180`](../../../README.md:180)) |
| `search` | соседний поисковый расчёт ([`:289`](../../../onesmcp_embeddings_linux/engine.py:289)) | «Модель поиска занята соседним запросом, повторите запрос.» | короткий backoff с джиттером, 2–3 повтора |
| `None` (без `code`) | замок освободился в зазоре между отказом и чтением | «Модель поиска сейчас занята, повторите запрос.» ([`_UNKNOWN_BUSY_MESSAGE`](../../../onesmcp_embeddings_linux/engine.py:30)) | как `search`; на отсутствие `code` завязываться нельзя |

### Отражение в HTTP

| Маршрут | Обработчик | Статус | Тело |
| --- | --- | --- | --- |
| `/encode`, `/encode_hybrid` | [`server.py:130-134`](../../../onesmcp_embeddings_linux/server.py:130) | 503 | `{"error": message}`, плюс `"code": holder` **только если `holder is not None`** ([`:132-133`](../../../onesmcp_embeddings_linux/server.py:132)) |
| `/rerank` | [`server.py:159-163`](../../../onesmcp_embeddings_linux/server.py:159) | 503 | та же схема с условным `code` |
| `/v1/embeddings` | [`server.py:195-203`](../../../onesmcp_embeddings_linux/server.py:195) | 503 | вложенная ошибка: `code = holder or "server_error"`, `error_type = "server_error"` ([`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252)) |

`Retry-After` сервер не отправляет: [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) пишет только `Content-Type` и `Content-Length` — интервал повтора выбирает клиент.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EmbeddingsEngine`](./embeddings-engine.md) | единственный производитель (`_gpu`) | движок → ошибка |
| [`EngineSnapshot`](./engine-snapshot.md) | `busy_with` показывает holder до отказа | данные → прогноз отказа |
| [`ProtocolErrorCodes`](../protocol/error-codes.md) | значения `holder`: `warming_up`/`indexing`/`search` | протокол → ошибка |
| [`ProtocolErrorResponse`](../protocol/protocol-error-response.md) | форма 503-ответа для `/encode`, `/rerank` | ошибка → протокол |
| [`Settings`](../config-runtime/settings.md) | косвенно: `gpu_required`/`device` определяют, будет ли расчёт вообще | конфигурация → движок |

## Примеры использования

Занято прогревом — `/encode` (структура по [`server.py:130-134`](../../../onesmcp_embeddings_linux/server.py:130)):

```json
{
  "error": "Модель поиска ещё поднимается, повторите запрос.",
  "code": "warming_up"
}
```

Гонка: замок освободился до чтения holder — `code` отсутствует ([`server.py:132-133`](../../../onesmcp_embeddings_linux/server.py:132), ловушка из [`error-codes.md:90`](../protocol/error-codes.md:90)):

```json
{
  "error": "Модель поиска сейчас занята, повторите запрос."
}
```

Клиентский повтор с учётом holder (режим из [`README.md:179-180`](../../../README.md:179)):

```python
import random, time

BASE = {"warming_up": 5.0, "indexing": 30.0, "search": 0.5}

def post_with_retry(session, path, payload, deadline=60.0):
    started = time.monotonic()
    while True:
        r = session.post(path, json=payload, timeout=30)
        if r.status_code != 503:
            return r
        code = r.json().get("code", "search")
        wait = BASE.get(code, 1.0) * (1 + random.random())
        if time.monotonic() - started + wait > deadline:
            raise TimeoutError(f"занято дольше {deadline} с: {code}")
        time.sleep(wait)
```

## Известные ограничения и ловушки

- **503 без `code`** — законное состояние протокола: `holder` читается вне замка ([`engine.py:280`](../../../onesmcp_embeddings_linux/engine.py:280)) и к моменту формирования ответа уже может стать `None`; клиент обязан переживать ответ без поля `code` ([`error-codes.md:90`](../protocol/error-codes.md:90)).
- **`holder` может «соврать» о прошлом**: отказ мог случиться из-за `indexing`, а к чтению замок уже перешёл к `search` — поле описывает момент чтения, а не момент отказа.
- **`bulk=True` сам никогда не получает `BusyError`** (бесконечный `acquire`), но делает его все остальные на время своего расчёта ([`README.md:180`](../../../README.md:180)).
- **На `/rerank` занятость отличается от отказа кросс-энкодера**: `BusyError` — только про замок (1 с, `degradable`); сломанный кросс-энкодер даёт 200 с `available: false`, а не 503 ([`engine.py:444-447`](../../../onesmcp_embeddings_linux/engine.py:444)).
- **Разные коды за отсутствующий holder**: `/encode` и `/rerank` тогда вообще не дают `code`, а `/v1/embeddings` подставляет `server_error` ([`server.py:200`](../../../onesmcp_embeddings_linux/server.py:200)) — единого «unknown»-кода нет.
- **Нет `Retry-After` и нет приоритетов**: `Lock` не честный — несколько ожидающих просыпаются в произвольном порядке, повтор с джиттером обязателен, иначе толпа проигравших циклически сталкивается снова.

## Рекомендации по интеграции

- Ветвится по `code` (`warming_up`/`indexing`/`search`), а при его отсутствии — трактовать как `search`; текст `error` для логики не использовать.
- Держать общий клиентский дедлайн ≥ 60 с: прогрев первой модели занимает минуты, и 503 `warming_up` в этот период — норма ([`README.md:179`](../../../README.md:179)).
- Массовую загрузку векторов вести одним `bulk=true`-потоком с клиентской очередью, поисковые запросы — отдельным, чтобы не отравлять друг другу задержки ([`README.md:180`](../../../README.md:180)).
- Перед кампанией запросов смотреть `busy_with` в [`/stats`](../../../onesmcp_embeddings_linux/server.py:75) ([`EngineSnapshot`](./engine-snapshot.md)): ненулевой `warming_up` — сигнал подождать, а не долбить.
- Backoff с экспоненциальной задержкой и джиттером; считать 503 нормальным фоном, а не аномалией — при одном замке на GPU это штатная очередь.

## Открытые вопросы

- Нужен ли стабильный код для случая `holder is None` (например, `busy`), чтобы клиентам не ветвиться на «нет поля `code`»? Сейчас контракт фиксирует только отсутствие поля.
- Не добавить ли `Retry-After` в 503-ответы — данные для оценки (бюджет holder'а) у движка есть, но в [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) заголовок не передаётся.
- Стоит ли различать на `/rerank` «замок занят» (503) и «кросс-энкодер выключен» (`available: false`) единым кодом занятости для клиентов, которые не читают тело 200?

## См. также

- [`EmbeddingsEngine`](./embeddings-engine.md) — замок вычислений и режимы `_gpu`.
- [`EngineSnapshot`](./engine-snapshot.md) — поле `busy_with`: кто занят прямо сейчас.
- [`ProtocolErrorCodes`](../protocol/error-codes.md) — значения `code` и ловушка 503 без `code`.
- [`ProtocolErrorResponse`](../protocol/protocol-error-response.md) — форма тела 503.
- [Реестр моделей](../../README.md).
