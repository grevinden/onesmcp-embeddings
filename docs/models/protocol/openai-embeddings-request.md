# OpenAIEmbeddingsRequest

> **Категория:** бизнес · **Слой:** протокол · **Исходник:** [`parse_openai_embeddings`](../../../onesmcp_embeddings_linux/protocol.py:232)

## Назначение

Разбирает и валидирует JSON-тело маршрута `POST /v1/embeddings` в формате OpenAI API, превращая его в кортеж `(texts, encoding)`. В отличие от нативного [`EncodeRequest`](./encode-request.md), сообщения об ошибках — русские, поимённые по полям, — и доходят до клиента дословно: на этом маршруте их перехватывает [`_openai_embeddings`](../../../onesmcp_embeddings_linux/server.py:184-185) и пересылает через [`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252), а не подменяет каноном «плохой JSON-запрос».

## Область применения

Вызывается единственным местом — [`_openai_embeddings`](../../../onesmcp_embeddings_linux/server.py:183) внутри `try`-блока ([`server.py:182-186`](../../../onesmcp_embeddings_linux/server.py:182)); сырое тело к этому моменту уже прочитано [`parse_json`](../../../onesmcp_embeddings_linux/protocol.py:172) (gzip **не** разжимается). Маршрут подключён в [`do_POST`](../../../onesmcp_embeddings_linux/server.py:100-101). Результат уходит в [`EmbeddingsEngine.encode`](../../../onesmcp_embeddings_linux/engine.py:357) с **фиксированными** `batch_size=64, bulk=False` ([`server.py:192-194`](../../../onesmcp_embeddings_linux/server.py:192)); заголовок `x-onesmcp-compute-processor` парсер не видит — `self.headers` передаётся движку напрямую. Нативные `/encode*` этот парсер **не** используют.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`input`](../../../onesmcp_embeddings_linux/protocol.py:236) | `str` \| `list[str]` | да | — | одна строка или массив строк | каждый элемент обязан быть `str`; длина пачки проверяется после парсера в [`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93) (≤ 2048) | корпус для расчёта плотных векторов |
| [`model`](../../../onesmcp_embeddings_linux/protocol.py:243) | `str` | нет | `""` | любая строка | проверяется только тип; **не** сверяется с каталогом и **не** возвращается из парсера ([`:249`](../../../onesmcp_embeddings_linux/protocol.py:249)) | имя модели «для клиента»: на вычисление не влияет |
| [`encoding_format`](../../../onesmcp_embeddings_linux/protocol.py:246) | `str` | нет | `"float"` | `float` / `base64` | иные значения отвергаются ([`:247-248`](../../../onesmcp_embeddings_linux/protocol.py:247)) | упаковка `data[].embedding` в ответе |

## Валидация

Все проверки поднимают [`BadRequest`](../../../onesmcp_embeddings_linux/protocol.py:38) с собственным текстом (доходит до клиента):

| Проверка | Сообщение | Место | Пример отказа |
| --- | --- | --- | --- |
| тело — не dict | «плохой JSON-запрос» | [`protocol.py:234-235`](../../../onesmcp_embeddings_linux/protocol.py:234) | `[1, 2]` |
| `input` — не строка и не массив строк | «поле input должно быть строкой или массивом строк» | [`:236-242`](../../../onesmcp_embeddings_linux/protocol.py:236) | `{}` ([`test_protocol.py:78`](../../../tests/test_protocol.py:78)), `{"input": 1}`, `{"input": ["a", 2]}` |
| `model` — не строка | «поле model должно быть строкой» | [`:243-245`](../../../onesmcp_embeddings_linux/protocol.py:243) | `{"input": "a", "model": 1}` ([`test_protocol.py:82`](../../../tests/test_protocol.py:82)) |
| `encoding_format` вне `{float, base64}` | «поддерживаются encoding_format=float и base64» | [`:246-248`](../../../onesmcp_embeddings_linux/protocol.py:246) | `{"input": "a", "encoding_format": "blob"}` |

Не проверяется: длина каждого текста и число текстов (это делает [`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93) уже после парсера, [`server.py:187-190`](../../../onesmcp_embeddings_linux/server.py:187)), значение `model` ([`README.md:135-136`](../../../README.md:135)), наличие API-ключа — ключ не проверяется вообще ([`README.md:108-109`](../../../README.md:108)).

## Жизненный цикл

1. **Маршрутизация**: `do_POST` узнаёт `/v1/embeddings` ([`server.py:100-101`](../../../onesmcp_embeddings_linux/server.py:100)) и зовёт `_openai_embeddings`.
2. **Чтение тела**: [`parse_json`](../../../onesmcp_embeddings_linux/protocol.py:172) отдаёт dict или dict-отказ по лимиту тела; отказ с ключом `error` пересылается как OpenAI-ошибка 400 ([`server.py:179-181`](../../../onesmcp_embeddings_linux/server.py:179)).
3. **Разбор**: `parse_openai_embeddings` — чистая функция без состояния: dict на входе, `(texts, encoding)` на выходе; экземпляр модели не существует.
4. **Лимит пачки**: `too_many(len(texts))` — при превышении 400 с `param="input"` ([`server.py:187-190`](../../../onesmcp_embeddings_linux/server.py:187)).
5. **Исполнение**: значения только читаются движком; исходный dict забывается. При `BadRequest` поток отвечает 400 и завершает обработку ([`server.py:184-186`](../../../onesmcp_embeddings_linux/server.py:184)).
6. **Тредобезопасность** тривиальна: общего mutable-состояния нет.

## Бизнес-правила и логика создания и изменения

- **`model` игнорируется**: поле валидируется по типу, но не возвращается из парсера ([`protocol.py:249`](../../../onesmcp_embeddings_linux/protocol.py:249)) и не влияет на вычисление; в ответе сервер подставляет фактически загруженную ML-модель `settings.model` ([`server.py:232`](../../../onesmcp_embeddings_linux/server.py:232), [`README.md:170`](../../../README.md:170)).
- **`input` нормализуется**: одиночная строка превращается в список из одного элемента ([`protocol.py:237-238`](../../../onesmcp_embeddings_linux/protocol.py:237)) — движок всегда видит `list[str]`.
- **Параметры вычисления закреплены сервером**: `batch_size=64`, `bulk=False` ([`server.py:192-194`](../../../onesmcp_embeddings_linux/server.py:192), [`README.md:174-175`](../../../README.md:174)); клиентский `batch_size`/`bulk` в теле даже не читается.
- **API-ключ не проверяется**: любой непустой `Authorization` принимается, клиенты требуют его наличия ([`README.md:108-109`](../../../README.md:108), [`:158`](../../../README.md:158)).
- **Порядок проверок фиксирован**: dict → `input` → `model` → `encoding_format`; первое нарушение прерывает разбор.
- **`encoding_format` выбирает упаковку ответа**, а не вычисление: `base64` пакует те же float32 в little-endian ([`server.py:215-219`](../../../onesmcp_embeddings_linux/server.py:215)).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`OpenAIEmbeddingsResponse`](./openai-embeddings-response.md) | ответ на разобранный запрос | парсер → ответ |
| [`OpenAIError`](./openai-error.md) | конверт отказа при `BadRequest` | парсер → отказ |
| [`BadRequest`](./bad-request.md) | язык отказа; здесь текст сохраняется | парсер → исключение |
| [`ProtocolLimits`](./protocol-limits.md) | `too_many(len(texts))` после парсера | лимиты → маршрут |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | потребитель `(texts, encoding)` | парсер → движок |
| [`EncodeRequest`](./encode-request.md) | нативный аналог с другим контрактом | сравнение контрактов |
| [`ComputeProcessorHeader`](./compute-processor-header.md) | заголовок идёт в движок мимо парсера | заголовок → движок |

## Примеры использования

Строка и массив строк ([`README.md:129-131`](../../../README.md:129)):

```bash
curl -s -X POST http://127.0.0.1:60174/v1/embeddings \
  -H 'Content-Type: application/json' \
  -d '{"model":"BAAI/bge-m3","input":["первый текст","второй текст"]}'
```

Клиент OpenAI — ключ обязателен «для клиента», но серверу безразличен ([`README.md:111-123`](../../../README.md:111)):

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:60174/v1", api_key="not-needed")
response = client.embeddings.create(model="BAAI/bge-m3", input=["первый текст"])
```

Экономия трафика — `encoding_format="base64"` ([`test_protocol.py:68-72`](../../../tests/test_protocol.py:68)):

```bash
curl -s -X POST http://127.0.0.1:60174/v1/embeddings \
  -H 'Content-Type: application/json' \
  -d '{"input":"один текст","encoding_format":"base64"}'
```

Юнит-тесты позитива и негатива ([`test_protocol.py:63-87`](../../../tests/test_protocol.py:63)):

```python
texts, encoding = parse_openai_embeddings({"model": "bge-m3", "input": "текст"})
assert texts == ["текст"] and encoding == "float"

for bad in ({}, {"input": 1}, {"input": ["a", 2]},
            {"input": "a", "encoding_format": "blob"}, {"input": "a", "model": 1}):
    with pytest.raises(BadRequest):
        parse_openai_embeddings(bad)
```

## Известные ограничения и ловушки

- **`model` — декорация**: можно послать `"model": "gpt-4"`, и расчёт всё равно выполнит загруженный `BAAI/bge-m3` ([`README.md:135`](../../../README.md:135)); при этом `model: 42` — уже 400 ([`protocol.py:244-245`](../../../onesmcp_embeddings_linux/protocol.py:244)).
- **`input: []` валиден**: пустой массив проходит парсер и `too_many`, ответ содержит пустой `data` — «ноль текстов» неотличим от ошибки на уровне статуса.
- **Числа и `null` внутри массива** — самая частая причина 400: `all(isinstance(item, str))` отвергает смешанные пачки целиком ([`protocol.py:239`](../../../onesmcp_embeddings_linux/protocol.py:239)).
- **gzip не принимается**: [`parse_json`](../../../onesmcp_embeddings_linux/protocol.py:172) читает тело как есть; сжатый запрос даст «плохой JSON-запрос».
- **Лимиты те же, что у нативных маршрутов**: 2048 текстов и 2048 байт на текст ([`protocol.py:13-14`](../../../onesmcp_embeddings_linux/protocol.py:13), [`README.md:144`](../../../README.md:144)); превышение числа текстов оформляется уже как OpenAI-отказ с `param="input"`.

## Рекомендации по интеграции

- Ставьте в клиенте `model="BAAI/bge-m3"` ([`README.md:159`](../../../README.md:159)) — не для сервера, а для совместимости самих клиентов; полагаться на выбор модели полем `model` нельзя.
- Для массовых вызовов передавайте `input` массивом и режьте пачки до 2048 текстов; 400 не ретрайте — правьте payload ([`error-codes.md`](./error-codes.md)).
- Экономьте полосу на больших корпусах: `encoding_format="base64"` компактнее JSON-чисел ([`README.md:173`](../../../README.md:173)).
- 503 (`warming_up`/`indexing`/`search`) ретрайте с бэк-оффом: маршрут всегда работает в поисковом режиме `bulk=False` ([`README.md:179`](../../../README.md:179)).

## Открытые вопросы

- Сверять ли `model` с каталогом загруженных репозиториев (сейчас — только проверка типа, [`protocol.py:243-245`](../../../onesmcp_embeddings_linux/protocol.py:243))?
- Поддерживать ли токенные массивы в `input` (OpenAI допускает `list[int]` и вложенные списки — здесь они отвергаются)?

## См. также

- [./openai-embeddings-response.md](./openai-embeddings-response.md) — ответ `/v1/embeddings` на разобранный запрос.
- [./openai-error.md](./openai-error.md) — конверт отказа этого маршрута.
- [./encode-request.md](./encode-request.md) — нативный парсер с управляемыми `batch_size`/`bulk`.
- [./protocol-limits.md](./protocol-limits.md) — `MAX_TEXTS` и `MAX_TEXT_BYTES`, проверяемые после парсера.
- [../engine/embeddings-engine.md](../engine/embeddings-engine.md) — исполнитель `(texts, encoding)`.
- [../../README.md](../../README.md) — таблица маршрутов, параметры клиентов, реестр моделей.
