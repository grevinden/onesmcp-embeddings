# OpenAIEmbeddingsResponse

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`_openai_embeddings`](../../../onesmcp_embeddings_linux/server.py:177)

## Назначение

Успешный ответ маршрута `POST /v1/embeddings` в стандартном формате OpenAI: коллекция `{"object": "list", "data": [...], "model": ..., "usage": {...}}`. Ключевое отличие от «зеркального» контракта OpenAI — поле `model` несёт **фактически загруженную ML-модель** (`settings.model`), а не запрошенную клиентом ([`server.py:232`](../../../onesmcp_embeddings_linux/server.py:232), [`README.md:135-136`](../../../README.md:135)).

## Область применения

Собирается и отправляется единственным местом — хвостом [`_openai_embeddings`](../../../onesmcp_embeddings_linux/server.py:223-235) после успешного [`engine.encode`](../../../onesmcp_embeddings_linux/engine.py:357). Сериализация — через [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63): compact (`separators=(",", ":")`), `ensure_ascii=False`, `Content-Type: application/json; charset=utf-8`, счётчик ответов регистрирует [`_record`](../../../onesmcp_embeddings_linux/protocol.py:54). При любом отказе вместо этой формы уходит [`OpenAIError`](../../../onesmcp_embeddings_linux/protocol.py:252); нативные `/encode*` используют другую форму — [`ProtocolErrorResponse`](./protocol-error-response.md).

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`object`](../../../onesmcp_embeddings_linux/server.py:227) | `str` | всегда | — | `"list"` | константа | тип коллекции OpenAI |
| [`data`](../../../onesmcp_embeddings_linux/server.py:228-231) | `list[dict]` | всегда | — | по элементу на каждый входной текст | порядок и длина совпадают с `input` | векторы по тексту |
| [`data[].object`](../../../onesmcp_embeddings_linux/server.py:229) | `str` | всегда | — | `"embedding"` | константа | тип элемента |
| [`data[].index`](../../../onesmcp_embeddings_linux/server.py:229) | `int` | всегда | — | `0…len(input)-1` | порядок `enumerate` | позиция текста в пачке |
| [`data[].embedding`](../../../onesmcp_embeddings_linux/server.py:229) | `list[float]` \| `str` | всегда | — | 1024 числа или base64-строка | формат задаёт `encoding_format` запроса | плотный L2-нормализованный вектор ([`README.md:160`](../../../README.md:160), [`:177`](../../../README.md:177)) |
| [`model`](../../../onesmcp_embeddings_linux/server.py:232) | `str` | всегда | — | `settings.model` | не читается из запроса | фактически загруженная ML-модель |
| [`usage.prompt_tokens`](../../../onesmcp_embeddings_linux/server.py:233) | `int` | всегда | `0` | ≥ 0 | точность зависит от токенизатора | токены bge-m3 по всей пачке |
| [`usage.total_tokens`](../../../onesmcp_embeddings_linux/server.py:233) | `int` | всегда | `0` | = `prompt_tokens` | completion-токенов нет | дублирует `prompt_tokens` |

## Валидация

Ответ не валидируется — он конструируется из гарантированных источников:

| Гарантия | Механизм | Место |
| --- | --- | --- |
| длина `data` = длина `input`, порядок сохранён | `enumerate(embeddings)` после `encode` | [`server.py:228-231`](../../../onesmcp_embeddings_linux/server.py:228) |
| `base64` — побайтово точная упаковка float32 | `struct.pack(f"<{len(vector)}f", *vector)` + `b64encode(...).decode("ascii")` | [`server.py:215-219`](../../../onesmcp_embeddings_linux/server.py:215) |
| `model` не зависит от запроса | `self.engine.settings.model` | [`server.py:232`](../../../onesmcp_embeddings_linux/server.py:232) |
| `usage` — точные токены или `0` | [`count_tokens`](../../../onesmcp_embeddings_linux/engine.py:249): tokenizer `add_special_tokens=False`, при отсутствии/сбое — `0` | [`engine.py:251-258`](../../../onesmcp_embeddings_linux/engine.py:251) |

## Жизненный цикл

1. **Векторы**: `engine.encode(texts, batch_size=64, bulk=False, headers=...)` отдаёт список векторов либо отказ ([`server.py:192-194`](../../../onesmcp_embeddings_linux/server.py:192)).
2. **Упаковка**: при `encoding == "base64"` каждый вектор пакуется в little-endian float32 и кодируется base64, иначе числа уходят в JSON как есть ([`:215-221`](../../../onesmcp_embeddings_linux/server.py:215)).
3. **Токены**: `tokens = self.engine.count_tokens(texts)` — один проход токенизатором по всей пачке ([`:222`](../../../onesmcp_embeddings_linux/server.py:222)).
4. **Сборка и отправка**: dict-литерал payload → `send_json` 200 ([`:223-235`](../../../onesmcp_embeddings_linux/server.py:223)).
5. **Потребление**: клиент сопоставляет `data[].index` со своим `input` и (для `base64`) распаковывает вектор.

## Бизнес-правила и логика создания и изменения

- **`model` = загруженная модель**: значение берётся из [`Settings.model`](../config-runtime/settings.md) ([`server.py:232`](../../../onesmcp_embeddings_linux/server.py:232)); запросное поле `model` проигнорировано ещё в парсере ([`openai-embeddings-request.md`](./openai-embeddings-request.md)).
- **`base64` = little-endian float32**: те же самые числа, что в `float`, только компактнее ([`server.py:217`](../../../onesmcp_embeddings_linux/server.py:217), [`README.md:173`](../../../README.md:173)); кодировка строки — ASCII.
- **`usage` считает токены токенизатором bge-m3** без специальных токенов ([`engine.py:255`](../../../onesmcp_embeddings_linux/engine.py:255)); это суммарное число по пачке, разбивки по элементам `data` нет.
- **`prompt_tokens == total_tokens`**: completion-составляющей у службы нет ([`server.py:233`](../../../onesmcp_embeddings_linux/server.py:233)).
- **Векторы L2-нормализованы** движком FlagEmbedding — косинус равен скалярному произведению, повторная нормализация не нужна ([`README.md:177`](../../../README.md:177)).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`OpenAIEmbeddingsRequest`](./openai-embeddings-request.md) | поставщик `(texts, encoding)` | запрос → ответ |
| [`OpenAIError`](./openai-error.md) | альтернативная форма при отказе | маршрут → отказ |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | источник векторов и `count_tokens` | движок → ответ |
| [`Settings`](../config-runtime/settings.md) | источник `model` | конфигурация → ответ |
| [`OpenAIModelsList`](./openai-models-list.md) | каталог идентификаторов `model` | каталог → сверка |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | нативная форма отказа для сравнения | сравнение контрактов |

## Примеры использования

Ответ по умолчанию (`float`, компактный JSON):

```json
{"object":"list","data":[{"object":"embedding","index":0,"embedding":[0.0132,-0.0087]}],"model":"BAAI/bge-m3","usage":{"prompt_tokens":7,"total_tokens":7}}
```

Проверка формы через `curl` и `jq`:

```bash
curl -s -X POST http://127.0.0.1:60174/v1/embeddings \
  -H 'Content-Type: application/json' \
  -d '{"input":"привет"}' | jq '.model, .usage, (.data[0].embedding | length)'
# "BAAI/bge-m3"  {"prompt_tokens":1,"total_tokens":1}  1024
```

Распаковка `base64` (little-endian float32, [`server.py:217`](../../../onesmcp_embeddings_linux/server.py:217)):

```python
import base64, struct

raw = base64.b64decode(response["data"][0]["embedding"])
vector = struct.unpack(f"<{len(raw) // 4}f", raw)
assert len(vector) == 1024
```

Токенизаторный учёт `usage` покрыт тестом [`test_count_tokens_uses_loaded_embedder_tokenizer`](../../../tests/test_engine.py:48).

## Известные ограничения и ловушки

- **`usage: 0` — не ошибка и не пустой ввод**: если embedder ещё не поднят или токенизатор сбойнул, `count_tokens` возвращает `0` ([`engine.py:252-258`](../../../onesmcp_embeddings_linux/engine.py:252)); векторы при этом настоящие. Не используйте `usage` для проверки непустоты запроса.
- **Строгие SDK сверяют `model`**: клиент, требующий совпадения запрошенного и ответного имени, отвалится на любом псевдониме ([`README.md:170`](../../../README.md:170)) — сверяйтесь с [`/v1/models`](./openai-models-list.md).
- **`>` вместо `<` при распаковке** даёт мусор: порядок байт зафиксирован little-endian ([`server.py:217`](../../../onesmcp_embeddings_linux/server.py:217)).
- **Пустой `input: []`** даёт `data: []` и `usage: 0` без единого признака ошибки.
- **`total_tokens` не «больше» `prompt_tokens`**: клиенты, ожидающие completion, видят дубль ([`server.py:233`](../../../onesmcp_embeddings_linux/server.py:233)).

## Рекомендации по интеграции

- Сопоставляйте результаты с входом по `data[].index`, а не по порядку приёма (HTTP/1.1 конвейер, `ThreadingHTTPServer`).
- Для bulk-индексаций запрашивайте `encoding_format="base64"` — та же точность float32 при меньшем трафике ([`README.md:173`](../../../README.md:173)).
- `usage` используйте только для статистики/биллинга; контроль длины текста держите на клиенте (2048 байт, [`protocol-limits.md`](./protocol-limits.md)).
- 503 из этого маршрута (`warming_up`/`indexing`/`search`, `gpu_required`) — повод повторить запрос, а не разобрать ответ ([`openai-error.md`](./openai-error.md)).

## Открытые вопросы

- Нужна ли оценка токенов (например, ~4 символа/токен) когда токенизатор не загружен, вместо `0` ([`engine.py:252-253`](../../../onesmcp_embeddings_linux/engine.py:252))?
- Сообщать ли в ответе размерность вектора (OpenAI её не отдаёт, клиенты берут `dimensions` из конфига, [`README.md:160`](../../../README.md:160))?

## См. также

- [./openai-embeddings-request.md](./openai-embeddings-request.md) — разбор тела этого маршрута.
- [./openai-error.md](./openai-error.md) — отказ того же маршрута.
- [./openai-models-list.md](./openai-models-list.md) — каталог `model` для сверки.
- [./encode-response.md](./encode-response.md) — нативный ответ `/encode`.
- [../engine/embeddings-engine.md](../engine/embeddings-engine.md) — `encode` и `count_tokens`.
- [../../README.md](../../README.md) — таблица маршрутов, параметры клиентов, реестр моделей.
