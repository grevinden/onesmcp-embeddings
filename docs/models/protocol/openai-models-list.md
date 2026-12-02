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

## Валидация

Входящих полей нет — payload формируется сервером целиком, проверять нечего. Гарантии сборки:

| Инвариант | Где обеспечен |
| --- | --- |
| Повторяющиеся идентификаторы схлопываются в один, порядок первого вхождения сохраняется (`dict.fromkeys`) | [`protocol.py:284`](../../../onesmcp_embeddings_linux/protocol.py:284) |
| Источник списка — ровно `[settings.model, settings.rerank_model]` | [`server.py:81-84`](../../../onesmcp_embeddings_linux/server.py:81) |
| `created` идентичен во всех элементах одного ответа | [`protocol.py:276`](../../../onesmcp_embeddings_linux/protocol.py:276) |
| Форма ответа зафиксирована тестом | [`test_openai_models_payload_shape`](../../../tests/test_protocol.py:90) |

## Жизненный цикл

1. Клиент шлёт `GET /v1/models` без тела и без заголовка авторизации ([`server.py:79`](../../../onesmcp_embeddings_linux/server.py:79)).
2. [`do_GET`](../../../onesmcp_embeddings_linux/server.py:55) сопоставляет точный путь; другие пути — плоский 404 ([`server.py:87-88`](../../../onesmcp_embeddings_linux/server.py:87)).
3. Сервер читает `self.engine.settings.model` и `self.engine.settings.rerank_model` — значения из [`Settings`](../config-runtime/settings.md), без обращения к весам и кэшe Hugging Face.
4. [`openai_models_payload`](../../../onesmcp_embeddings_linux/protocol.py:275) один раз вычисляет `created`, строит карточки, дедуплицирует список.
5. [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) отдаёт `200` c `application/json`.
6. Ответ не кэшируется на сервере: при изменении `ONESMCP_EMBEDDINGS_MODEL`/`ONESMCP_EMBEDDINGS_RERANK_MODEL` и перезапуске список меняется.

## Бизнес-правила и логика создания и изменения

- Список — производная от конфигурации, а не от реально загруженных весов: модель может ещё не быть в кэше Hugging Face, но уже присутствовать в `data`.
- `rerank_model` включается в список безусловно, даже при `rerank_mode="off"` ([`server.py:81-84`](../../../onesmcp_embeddings_linux/server.py:81) не смотрит на `rerank_mode`).
- Дедупликация через `dict.fromkeys` ([`protocol.py:284`](../../../onesmcp_embeddings_linux/protocol.py:284)): если `model == rerank_model`, в ответе будет один элемент.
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
  {"id": "BAAI/bge-m3", "object": "model", "created": 1764492000, "owned_by": "onesmcp-embeddings"},
  {"id": "BAAI/bge-reranker-v2-m3", "object": "model", "created": 1764492000, "owned_by": "onesmcp-embeddings"}
]}
```

Форма фиксируется тестом ([`tests/test_protocol.py:90-95`](../../../tests/test_protocol.py:90)):

```python
payload = openai_models_payload(["a", "b", "a"])
assert payload["object"] == "list"
assert [item["id"] for item in payload["data"]] == ["a", "b"]
assert all(item["owned_by"] == "onesmcp-embeddings" for item in payload["data"])
```

В контейнере с пробросом порта ([`README.md:310`](../../../README.md:310)):

```bash
curl -s http://127.0.0.1/v1/models
```

## Известные ограничения и ловушки

- `BAAI/bge-reranker-v2-m3` присутствует в списке, но эмбеддинги для неё не отдаются: `/v1/embeddings` всегда кодирует `BAAI/bge-m3`, поле `model` игнорируется ([`server.py:232`](../../../onesmcp_embeddings_linux/server.py:232)). Клиент, выбравший rerank-модель из списка, получит эмбеддинги эмбеддера без ошибки.
- `created` — время формирования ответа, а не дата релиза модели; строгого формата OpenAI-спецификация не требует, но сверять его с реальностью бессмысленно.
- 404 на `GET /v1/modelz` приходит в плоском виде `{"error": ..., "code": ...}` ([`server.py:87-88`](../../../onesmcp_embeddings_linux/server.py:87)), а не в конверте `{"error": {...}}` — SDK-обработчики ошибок должны это учитывать.
- Список не отражает состояние загрузки весов: наличие модели в `data` не гарантирует, что первый запрос не упрётся в скачивание.

## Рекомендации по интеграции

- Для OpenAI-клиентов берите `data[0]["id"]` (`BAAI/bge-m3`) — это единственный идентификатор, реально обслуживаемый `/v1/embeddings`.
- Используйте `GET /v1/models` как дешёвую проверку «служба отвечает по OpenAI-контракту»; для проверки готовности весов используйте `/health` ([`./health-response.md`](./health-response.md)).
- Не кэшируйте список на стороне клиента дольше времени жизни процесса службы: перезапуск с другими `Settings` меняет `data`.

## Открытые вопросы

- Стоит ли исключать `rerank_model` из списка при `rerank_mode="off"` — сейчас она видна всегда.
- Нужен ли отдельный маркер в `data[]`, различающий эмбеддер и reranker (в OpenAI-контракте такого поля нет).

## См. также

- [`OpenAIEmbeddingsRequest`](./openai-embeddings-request.md) — запрос `POST /v1/embeddings`, где игнорируется поле `model`.
- [`OpenAIEmbeddingsResponse`](./openai-embeddings-response.md) — ответ эмбеддингов с полем `model`.
- [`OpenAIError`](./openai-error.md) — OpenAI-конверт ошибок на маршрутах `/v1/*`.
- [`Settings`](../config-runtime/settings.md) — конфигурационный источник идентификаторов моделей.
- [`HealthResponse`](./health-response.md) — проверка готовности моделей, а не только контракта.
- [Реестр моделей](../../README.md) — общий каталог моделей данных проекта.
