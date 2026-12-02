# OpenAIModelsList

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`openai_models_payload`](../../../onesmcp_embeddings_linux/protocol.py:275)

## Назначение

Отдать клиенту список моделей службы в формате OpenAI `GET /v1/models`: объект `"list"` с массивом карточек моделей. Это единственный источник истины по идентификаторам моделей для OpenAI-клиентов; поле `model` в запросах при этом не проверяется, поэтому список носит информационный характер.

## Область применения

- Маршрут `GET /v1/models` — единственная точка сборки payload ([`do_GET`](../../../onesmcp_embeddings_linux/server.py:79)).
- Проверка доступности службы «как OpenAI-эндпоинта» без ключа и без тела: [`README.md`](../../../README.md:128), проверка контейнера [`README.md`](../../../README.md:310).
- Автодополнение `model` в SDK (OpenAI, LangChain и т.п.) — список определяет подсказки, но не ограничения.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `object` | `str` | всегда | — | `"list"` | константа | тип ответа OpenAI ([`protocol.py:286`](../../../onesmcp_embeddings_linux/protocol.py:286)) |
| `data` | `list[dict]` | всегда | `[]` | по элементу на уникальную модель | дедупликация | карточки моделей ([`protocol.py:277-285`](../../../onesmcp_embeddings_linux/protocol.py:277)) |
| `data[].id` | `str` | всегда | — | `settings.model`, `settings.rerank_model` | без валидации | идентификатор модели ([`protocol.py:279`](../../../onesmcp_embeddings_linux/protocol.py:279)) |
| `data[].object` | `str` | всегда | — | `"model"` | константа | тип элемента ([`protocol.py:279`](../../../onesmcp_embeddings_linux/protocol.py:279)) |
| `data[].created` | `int` | всегда | — | unix-секунды | одинаково для всех элементов | `int(time.time())` вычисляется один раз на ответ ([`protocol.py:276`](../../../onesmcp_embeddings_linux/protocol.py:276)) |
| `data[].owned_by` | `str` | всегда | — | `"onesmcp-embeddings"` | константа | владелец модели ([`protocol.py:282`](../../../onesmcp_embeddings_linux/protocol.py:282)) |
| `data[].role` | `str` | всегда | — | `"embedding"` / `"reranker"` | маркер роли, вне OpenAI-контракта | чем является модель: эмбеддер или переоценщик |
| `data[].context_length` | `int` | всегда | — | `settings.max_tokens` (8192) у эмбеддера, `settings.rerank_max_length` (1024) у реранкера | предел входа в токенах | сколько токенов модель принимает |
| `data[].max_tokens` | `int` | только у эмбеддера | — | `settings.max_tokens` | дубль `context_length` для клиентов, ищущих `max_tokens` | предел входа эмбеддера |
| `data[].dimensions` | `int` | только у эмбеддера | — | `1024` | фиксировано | размерность плотного вектора |
| `data[].device` | `str` | всегда | — | `cuda` / `cpu` / `auto` | до загрузки модели показывает конфигурацию | фактическое устройство расчёта |
| `data[].fp16` | `bool` | всегда | — | `true` / `false` | эффективный режим: только на CUDA | точность расчёта |
| `data[].enabled` | `bool` | только у реранкера | — | `true` / `false` | `false` при `rerank_mode="off"` | включена ли переоценка |
| `data[].parameters` | `dict` | всегда | — | поля `model_parameters` | у реранкера — подмножество | те же параметры для программного чтения |

## Валидация

Входящих полей нет — payload формируется сервером целиком, проверять нечего. Гарантии сборки:

| Инвариант | Где обеспечен |
| --- | --- |
| Повторяющиеся идентификаторы схлопываются в один, порядок первого вхождения сохраняется | [`protocol.py:284`](../../../onesmcp_embeddings_linux/protocol.py:284) |
| Дополнительные поля готовой карточки-словаря сохраняются, недостающие `object`/`created`/`owned_by` подставляются | [`openai_models_payload`](../../../onesmcp_embeddings_linux/protocol.py:293) |
| Источник списка — `_model_cards(engine)`: эмбеддер и реранкер с текущими параметрами | [`server.py:64-111`](../../../onesmcp_embeddings_linux/server.py:64) |
| `created` идентичен во всех элементах одного ответа | [`protocol.py:276`](../../../onesmcp_embeddings_linux/protocol.py:276) |
| Форма ответа зафиксирована тестами `test_openai_models_payload_shape` и `test_openai_models_payload_keeps_card_parameters` | [`test_protocol.py:90`](../../../tests/test_protocol.py:90) |

## Жизненный цикл

1. Клиент шлёт `GET /v1/models` без тела и без заголовка авторизации ([`server.py:79`](../../../onesmcp_embeddings_linux/server.py:79)).
2. [`do_GET`](../../../onesmcp_embeddings_linux/server.py:55) сопоставляет точный путь; другие пути — плоский 404 ([`server.py:87-88`](../../../onesmcp_embeddings_linux/server.py:87)).
3. Сервер читает `self.engine.settings` и [`model_parameters()`](../engine/engine-snapshot.md) — значения из [`Settings`](../config-runtime/settings.md) и фактическое устройство, без обращения к весам и кэшу Hugging Face.
4. [`_model_cards`](../../../onesmcp_embeddings_linux/server.py:64) собирает карточки с `role`, `context_length`, `dimensions`, `device`, `fp16` и `parameters`; [`openai_models_payload`](../../../onesmcp_embeddings_linux/protocol.py:293) один раз вычисляет `created`, дополняет недостающие поля и дедуплицирует список.
5. [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) отдаёт `200` c `application/json`.
6. Ответ не кэшируется на сервере: при изменении `ONESMCP_EMBEDDINGS_MODEL`/`ONESMCP_EMBEDDINGS_RERANK_MODEL` и перезапуске список меняется.

## Бизнес-правила и логика создания и изменения

- Список — производная от конфигурации, а не от реально загруженных весов: модель может ещё не быть в кэше Hugging Face, но уже присутствовать в `data`.
- `rerank_model` включается в список безусловно, даже при `rerank_mode="off"`; в этом случае у карточки `enabled: false`, а `parameters.rerank_mode` равен `"off"`.
- `context_length` — фактический предел службы, а не рекламный максимум модели: у эмбеддера он равен `MCP_EMBEDDINGS_MAX_TOKENS` (по умолчанию 8192), у реранкера — `MCP_EMBEDDINGS_RERANK_MAX_LENGTH` (1024).
- Параметры отражают момент ответа: до загрузки модели `device` может быть `auto`, после — `cuda`/`cpu`; `fp16` эффективен только на CUDA.
- Дедупликация по `id`: если `model == rerank_model`, в ответе будет один элемент (первая карточка, роль эмбеддера).
- Поле `model` в `POST /v1/embeddings` не сверяется со списком ([`parse_openai_embeddings`](../../../onesmcp_embeddings_linux/protocol.py:243)); список нужен SDK для автодополнения, а не для авторизации запросов ([`README.md:170`](../../../README.md:170)).
- Изменить состав списка можно только через переменные окружения `Settings` и перезапуск; рантайм-API для изменения списка отсутствует.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`Settings`](../config-runtime/settings.md) | источник `model` и `rerank_model` для `data[].id` | входит |
| [`OpenAIEmbeddingsRequest`](./openai-embeddings-request.md) | `model` из этого списка клиент может подставить в запрос, но сервер его игнорирует | связано |
| [`OpenAIEmbeddingsResponse`](./openai-embeddings-response.md) | `model` в ответе всегда `settings.model`, независимо от запрошенного `data[].id` | связано |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | 404 для неизвестного GET-пути возвращается в плоском виде, не в OpenAI-конверте | исходя |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | `engine.settings` — путь доступа к идентификаторам моделей | входит |

## Примеры использования

Проверка списка из терминала ([`README.md:128`](../../../README.md:128)):

```bash
curl -s http://127.0.0.1:60174/v1/models
```

```json
{"object": "list", "data": [
  {"id": "BAAI/bge-m3", "object": "model", "created": 1764492000, "owned_by": "onesmcp-embeddings",
   "role": "embedding", "context_length": 8192, "max_tokens": 8192, "dimensions": 1024,
   "device": "cuda", "fp16": true,
   "parameters": {"model": "BAAI/bge-m3", "context_length": 8192, "max_tokens": 8192,
     "dimensions": 1024, "embedding_dimensions": 1024, "device": "cuda", "fp16": true}},
  {"id": "BAAI/bge-reranker-v2-m3", "object": "model", "created": 1764492000, "owned_by": "onesmcp-embeddings",
   "role": "reranker", "enabled": true, "context_length": 1024, "device": "cuda", "fp16": true,
   "parameters": {"model": "BAAI/bge-reranker-v2-m3", "context_length": 1024,
     "device": "cuda", "fp16": true, "rerank_mode": "auto", "rerank_batch": 32}}
]}
```

Форма фиксируется тестами ([`tests/test_protocol.py:90`](../../../tests/test_protocol.py:90)):

```python
payload = openai_models_payload(["a", "b", "a"])
assert payload["object"] == "list"
assert [item["id"] for item in payload["data"]] == ["a", "b"]
assert all(item["owned_by"] == "onesmcp-embeddings" for item in payload["data"])

# Готовая карточка сохраняет параметры, недостающие поля подставляются.
cards = openai_models_payload([{"id": "embed", "context_length": 8192}])
assert cards["data"][0]["context_length"] == 8192
```

В контейнере с пробросом порта ([`README.md:310`](../../../README.md:310)):

```bash
curl -s http://127.0.0.1/v1/models
```

## Известные ограничения и ловушки

- `BAAI/bge-reranker-v2-m3` присутствует в списке, но эмбеддинги для неё не отдаются: `/v1/embeddings` всегда кодирует `BAAI/bge-m3`, поле `model` игнорируется ([`server.py:232`](../../../onesmcp_embeddings_linux/server.py:232)). Клиент, выбравший rerank-модель из списка, получит эмбеддинги эмбеддера без ошибки — смотрите на `role`, чтобы этого избежать.
- `created` — время формирования ответа, а не дата релиза модели; строгого формата OpenAI-спецификация не требует, но сверять его с реальностью бессмысленно.
- 404 на `GET /v1/modelz` приходит в плоском виде `{"error": ..., "code": ...}` ([`server.py:87-88`](../../../onesmcp_embeddings_linux/server.py:87)), а не в конверте `{"error": {...}}` — SDK-обработчики ошибок должны это учитывать.
- Список не отражает состояние загрузки весов: наличие модели в `data` не гарантирует, что первый запрос не упрётся в скачивание. Готовность — `model_loaded` в `/stats`.
- `context_length` — предел службы (8192), а не гарантия качества: bge-m3 обучена на парах до 512 токенов, длинный вход может дать худший вектор.

## Рекомендации по интеграции

- Для OpenAI-клиентов берите `data[0]["id"]` (`BAAI/bge-m3`) — это единственный идентификатор, реально обслуживаемый `/v1/embeddings`.
- Используйте `GET /v1/models` как дешёвую проверку «служба отвечает по OpenAI-контракту»; для проверки готовности весов используйте `/health` ([`./health-response.md`](./health-response.md)).
- Не кэшируйте список на стороне клиента дольше времени жизни процесса службы: перезапуск с другими `Settings` меняет `data`.

## Открытые вопросы

- Стоит ли скрывать `rerank_model` из списка при `rerank_mode="off"` — сейчас она видна с `enabled: false`.
- Нужны ли отдельные поля `max_input_tokens`/`model_max_length` для клиентов, которые не читают ни `context_length`, ни `max_tokens`?

## См. также

- [`OpenAIEmbeddingsRequest`](./openai-embeddings-request.md) — запрос `POST /v1/embeddings`, где игнорируется поле `model`.
- [`OpenAIEmbeddingsResponse`](./openai-embeddings-response.md) — ответ эмбеддингов с полем `model`.
- [`OpenAIError`](./openai-error.md) — OpenAI-конверт ошибок на маршрутах `/v1/*`.
- [`Settings`](../config-runtime/settings.md) — конфигурационный источник идентификаторов моделей.
- [`HealthResponse`](./health-response.md) — проверка готовности моделей, а не только контракта.
- [Реестр моделей](../../README.md) — общий каталог моделей данных проекта.
