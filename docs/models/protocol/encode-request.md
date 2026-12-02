# EncodeRequest

> **Категория:** бизнес · **Слой:** протокол · **Исходник:** [`parse_encode`](../../../onesmcp_embeddings_linux/protocol.py:183)

## Назначение

Разбирает и валидирует JSON-тело маршрутов `/encode` и `/encode_hybrid`, превращая его в кортеж `(texts, batch_size, bulk)`. Без него движок получил бы невалидные типы прямо в `encode`/`encode_hybrid` вместо аккуратного 400 «плохой JSON-запрос». Парсер — [`parse_encode()`](../../../onesmcp_embeddings_linux/protocol.py:183).

## Область применения

Вызывается единственным местом — [`_encode`](../../../onesmcp_embeddings_linux/server.py:113) внутри `try`-блока [`do_POST`](../../../onesmcp_embeddings_linux/server.py:93); сырое тело к этому моменту уже прочитано [`parse_json`](../../../onesmcp_embeddings_linux/protocol.py:172) (gzip **не** разжимается — сжатие на `/encode*` не принимается). Результат передаётся в [`EmbeddingsEngine.encode`](../../../onesmcp_embeddings_linux/engine.py:357) или [`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:382) ([`server.py:121-126`](../../../onesmcp_embeddings_linux/server.py:121)). Маршруты: `POST /encode` ([`server.py:94-95`](../../../onesmcp_embeddings_linux/server.py:94)) и `POST /encode_hybrid` ([`:96-97`](../../../onesmcp_embeddings_linux/server.py:96)). `/v1/embeddings` этот парсер **не** использует — там [`OpenAIEmbeddingsRequest`](./openai-embeddings-request.md) с фиксированными `batch_size=64, bulk=False` ([`server.py:192-193`](../../../onesmcp_embeddings_linux/server.py:192)).

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`texts`](../../../onesmcp_embeddings_linux/protocol.py:186) | `list[str]` | да | — | непустой или пустой список строк | каждый элемент обязан быть `str`; длина проверяется отдельно в [`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93) (≤ 2048) | корпус для расчёта плотных/гибридных векторов |
| [`batch_size`](../../../onesmcp_embeddings_linux/protocol.py:189) | `int` | нет | `64` | целое > 0 | `bool` отвергается как не-`int` ([`:190`](../../../onesmcp_embeddings_linux/protocol.py:190)); `0` и отрицательные — `BadRequest` | размер батча внутри движка |
| [`bulk`](../../../onesmcp_embeddings_linux/protocol.py:192) | `bool` | нет | `True` | `true` / `false` (строго JSON-boolean) | строка `"yes"` отвергается ([`:193-194`](../../../onesmcp_embeddings_linux/protocol.py:193)) | режим индексации: бесконечное ожидание замка вычислений |

## Валидация

Все проверки поднимают [`BadRequest`](../../../onesmcp_embeddings_linux/protocol.py:38) с единым текстом «плохой JSON-запрос»:

| Проверка | Место | Пример отказа |
| --- | --- | --- |
| тело — не dict | [`protocol.py:184-185`](../../../onesmcp_embeddings_linux/protocol.py:184) | `[1, 2]` |
| `texts` — не список | [`:186-188`](../../../onesmcp_embeddings_linux/protocol.py:186) | `{"texts": "not a list"}` ([`test_protocol.py:38`](../../../tests/test_protocol.py:38)) |
| элемент `texts` — не строка | [`:187-188`](../../../onesmcp_embeddings_linux/protocol.py:187) | `{"texts": [1]}` |
| `batch_size` не `int`, либо `bool`, либо `<= 0` | [`:190-191`](../../../onesmcp_embeddings_linux/protocol.py:190) | `{"texts": ["a"], "batch_size": 0}` |
| `bulk` не `bool` | [`:193-194`](../../../onesmcp_embeddings_linux/protocol.py:193) | `{"texts": ["a"], "bulk": "yes"}` |

Не проверяется: длина каждого текста (см. [`protocol-limits.md`](./protocol-limits.md)), верхняя граница `batch_size` (гигантский `batch_size` уйдёт в движок), дубликаты текстов. Параметр `dimensions` не читается — размерность плотного вектора фиксирована 1024 ([`README.md:172`](../../../README.md:172)).

## Жизненный цикл

1. **HTTP-поток** создаёт тело: `read_raw` → `parse_json` → dict.
2. **`parse_encode`** — чистая функция без состояния: dict на входе, кортеж на выходе; экземпляр модели не существует, парсер — модульная функция.
3. **После разбора** значения только читаются движком; исходный dict забывается. При `BadRequest` поток сервера перехватывает исключение ([`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104)) и отвечает 400.
4. **Тредобезопасность** тривиальна: общего mutable-состояния нет.

## Бизнес-правила и логика создания и изменения

- **`bulk=True` по умолчанию** — исторический контракт `mcp_embeddings`: индексация считается основным сценарием, а поиск — гостем. Semantics раскрывает [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:262): `bulk=True` ждёт замок вычислений **бесконечно** ([`:265-266`](../../../onesmcp_embeddings_linux/engine.py:265)) и ставит holder `indexing` ([`:287`](../../../onesmcp_embeddings_linux/engine.py:287)); `bulk=False` ждёт 1 с (15 с, если замок держит прогрев) и при проигрыше отдаёт 503 ([`:276`](../../../onesmcp_embeddings_linux/engine.py:276), [`:279-283`](../../../onesmcp_embeddings_linux/engine.py:279)).
- **Порядок проверок фиксирован**: сначала структура (`texts`), потом `batch_size`, потом `bulk`; первое нарушение прерывает разбор.
- **Проверка `MAX_TEXTS` — не здесь**: парсер возвращает список любой длины, а 400 `too_much` генерирует маршрут через [`too_many(len(texts))`](../../../onesmcp_embeddings_linux/server.py:114-117).
- **Заголовки запроса проходят мимо парсера** в движок ([`server.py:121`](../../../onesmcp_embeddings_linux/server.py:121), [`:126`](../../../onesmcp_embeddings_linux/server.py:126)) — там их читает [`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308) для `gpu_required`.
- **Пустой `texts: []` валиден**: парсер проходит, движок считает пустой батч, ответ — `{"vectors": []}`.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`read_raw`](../../../onesmcp_embeddings_linux/protocol.py:111) | поставляет JSON-тело до разбора | чтение → парсер |
| [`BadRequest`](./bad-request.md) | язык отказа при невалидном теле | парсер → исключение |
| [`ProtocolLimits`](./protocol-limits.md) | `too_many(len(texts))` после парсера | лимиты → маршрут |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | потребитель `(texts, batch_size, bulk)` | парсер → движок |
| [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:262) | `bulk` выбирает стратегию ожидания замка | парсер → замок |
| [`EncodeResponse`](./encode-response.md) | ответ `/encode` для этого запроса | парсер → ответ |
| [`EncodeHybridResponse`](./encode-hybrid-response.md) | ответ `/encode_hybrid` для этого запроса | парсер → ответ |

## Примеры использования

Индексация (дефолты `batch_size=64`, `bulk=true`, [`verify.py:35`](../../../scripts/verify.py:35)):

```json
{"texts": ["Справка. Как работает подключение к серверу", "Настройка Режим работы. Адрес сервера"]}
```

Поиск в живом индексе — `bulk=false`, маленький батч ([`verify.py:34`](../../../scripts/verify.py:34)):

```json
{"texts": ["Справка. Как работает подключение к серверу"], "batch_size": 8, "bulk": false}
```

Юнит-тесты дефолтов и негативов ([`test_protocol.py:28-48`](../../../tests/test_protocol.py:28)):

```python
texts, batch_size, bulk = parse_encode({"texts": ["a"]})
assert (batch_size, bulk) == (64, True)

for bad in (None, {}, {"texts": "not a list"}, {"texts": [1]},
            {"texts": ["a"], "batch_size": 0}, {"texts": ["a"], "bulk": "yes"}):
    with pytest.raises(BadRequest):
        parse_encode(bad)
```

## Известные ограничения и ловушки

- **gzip не принимается**: [`parse_json`](../../../onesmcp_embeddings_linux/protocol.py:172) читает тело как есть (сжатие принималось только в mcp_embeddings-совместимом `/rerank`); сжатый запрос к `/encode` даст «плохой JSON-запрос».
- **`batch_size: true`** — ловушка типизации JSON: `isinstance(True, int)` истино, поэтому парсер явно исключает `bool` ([`protocol.py:190`](../../../onesmcp_embeddings_linux/protocol.py:190)); но `batch_size: 10**9` пройдёт и уйдёт в движок.
- **Единый текст отказа**: все пять проверок дают «плохой JSON-запрос» без указания поля — отладку помогает только [`test_protocol.py:35-48`](../../../tests/test_protocol.py:35).
- **`bulk` ≠ приоритет**: `bulk=false` не «быстрее», а «готов получить 503»; индексационный трафик с `bulk=false` будет отбиваться соседями.
- **Сообщение `BadRequest` теряется**: native-маршруты подменяют его на «плохой JSON-запрос» ([`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104)) — здесь это неважно (тексты и так одинаковые), но отличает `/encode` от `/v1/embeddings`.

## Рекомендации по интеграции

- Для интерактивного поиска всегда шлите `"bulk": false` — иначе запрос встанет в бесконечную очередь за индексацией ([`README.md:175`](../../../README.md:175)).
- Держите `batch_size` в диапазоне 8–64: на GPU это штатный размер батча bge-m3, больше — только риск VRAM.
- Ретрайте 503 (`warming_up`/`indexing`/`search`), но никогда не ретрайте 400 этого парсера — payload надо чинить ([`error-codes.md`](./error-codes.md)).
- Проверяйте на клиенте, что все элементы `texts` — строки: `None`/числа в JSON — самая частая причина 400.

## Открытые вопросы

- Возвращать ли в 400 имя проблемного поля (сейчас — безликий «плохой JSON-запрос», [`protocol.py:184-194`](../../../onesmcp_embeddings_linux/protocol.py:184))?
- Нужна ли верхняя граница `batch_size` (защита от VRAM-переполнения одним запросом)?

## См. также

- [./encode-response.md](./encode-response.md) — ответ `/encode` на разобранный запрос.
- [./encode-hybrid-response.md](./encode-hybrid-response.md) — ответ `/encode_hybrid`.
- [`parse_json`](../../../onesmcp_embeddings_linux/protocol.py:172) — чтение тела до парсера.
- [./bad-request.md](./bad-request.md) — исключения этого парсера и их потеря на native-маршрутах.
- [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:262) — семантика `bulk` внутри движка.
- [../../README.md](../../README.md) — таблица маршрутов и реестр моделей.
