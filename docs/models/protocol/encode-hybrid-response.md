# EncodeHybridResponse

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`send_json(self, 200, {"vectors": [asdict(vector) for vector in vectors]})`](../../../onesmcp_embeddings_linux/server.py:123)

## Назначение

Успешное тело ответа `POST /encode_hybrid`: `{"vectors": [{"dense": [...], "sparse_indices": [...], "sparse_values": [...]}, ...]}` — гибридный вектор (плотный + разреженный) на каждый текст. Это единственный способ получить от службы разреженную составляющую bge-m3 для гибридного поиска.

## Область применения

Формируется в [`_encode`](../../../onesmcp_embeddings_linux/server.py:108) при `hybrid=True` ([`server.py:119-123`](../../../onesmcp_embeddings_linux/server.py:119)): движок возвращает список dataclass [`HybridVector`](../../../onesmcp_embeddings_linux/engine.py:52), сервер разворачивает каждый экземпляр [`dataclasses.asdict`](../../../onesmcp_embeddings_linux/server.py:15) и отправляет [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) со статусом 200 ([`:129`](../../../onesmcp_embeddings_linux/server.py:129)). Источник значений — [`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:382): `dense_vecs` и `lexical_weights` загрузчика превращаются в пары индексов/значений ([`engine.py:401-408`](../../../onesmcp_embeddings_linux/engine.py:401)). Маршрут: `POST /encode_hybrid` ([`server.py:96-97`](../../../onesmcp_embeddings_linux/server.py:96)); запрос разбирает тот же [`EncodeRequest`](./encode-request.md).

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `vectors` | `list[object]` | всегда при 200 | — | по объекту на текст запроса | порядок = порядок `texts` | гибридные векторы |
| `vectors[i].dense` | `list[float]` | всегда | — | 1024 компонента | L2-нормализован ([`README.md:177`](../../../README.md:177)) | плотный вектор (dense) |
| `vectors[i].sparse_indices` | `list[int]` | всегда | — | id токенов словаря bge-m3 | длина переменна ([`README.md:172`](../../../README.md:172)); `int(key)` ([`engine.py:405`](../../../onesmcp_embeddings_linux/engine.py:405)) | индексы разреженного вектора |
| `vectors[i].sparse_values` | `list[float]` | всегда | — | веса лексики | та же длина, что `sparse_indices`; `float(value)` ([`engine.py:406`](../../../onesmcp_embeddings_linux/engine.py:406)) | значения разреженного вектора |

## Валидация

Ответ не валидируется на выходе; корректность обеспечивается конструкцией в движке: `sparse_indices` и `sparse_values` строятся одним проходом по `lexical_weights` ([`engine.py:401-408`](../../../onesmcp_embeddings_linux/engine.py:401)), поэтому их длины совпадают по построению. Имена полей диктуются полями dataclass [`HybridVector`](../../../onesmcp_embeddings_linux/engine.py:52-56) — переименование в dataclass молча меняет контракт JSON. Сериализация — компактный `json.dumps(ensure_ascii=False, separators=(",", ":"))` ([`send_json`](../../../onesmcp_embeddings_linux/protocol.py:64)).

## Жизненный цикл

1. **Расчёт** — [`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:382) под замком вычислений: `_gpu(bulk=bulk)` ([`:390`](../../../onesmcp_embeddings_linux/engine.py:390)) — в отличие от `encode`, параметр `warming` здесь не передаётся.
2. **Упаковка** — `asdict` создаёт новые dict'и; экземпляры `HybridVector` в ответ не попадают.
3. **Отправка** — 200 + телеметрия ([`_record`](../../../onesmcp_embeddings_linux/protocol.py:54)).
4. **Отказы** того же маршрута: 503 `BusyError` (holder-код), 503 `gpu_required`, 500 `engine_failed` ([`server.py:130-138`](../../../onesmcp_embeddings_linux/server.py:130)).

## Бизнес-правила и логика создания и изменения

- **Три поля — один проход**: разреженность не «сжимается» и не сортируется; порядок пар `index → value` соответствует обходу `lexical_weights` ([`engine.py:401-408`](../../../onesmcp_embeddings_linux/engine.py:401)).
- **`asdict` — рекурсивный снимок**: клиент видит ровно публичные поля `HybridVector` (`dense`, `sparse_indices`, `sparse_values`, [`engine.py:52-56`](../../../onesmcp_embeddings_linux/engine.py:52)); приватных полей у dataclass нет.
- **Плотная часть идентична `/encode`**: сверка [`verify.py`](../../../scripts/verify.py:39-43) сравнивает `dense` гибридного ответа с `vectors` эталона и требует равенства sparse ids/values ([`:41-42`](../../../scripts/verify.py:41)).
- **Длина разреженного вектора переменна** ([`README.md:172`](../../../README.md:172)): у коротких текстов — единицы элементов; пустых списков контракт не запрещает.
- **Форма выбирается маршрутом**: тот же запрос к `/encode` даст «голые» `dense`-списки ([`EncodeResponse`](./encode-response.md)), к `/encode_hybrid` — объекты.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EncodeRequest`](./encode-request.md) | разбор тела `/encode_hybrid` | запрос → ответ |
| [`HybridVector`](../engine/hybrid-vector.md) | dataclass-источник трёх полей ответа | движок → ответ |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | `encode_hybrid`: dense + lexical_weights | движок → ответ |
| [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) | `send_json` сериализует список dict'ов | ответ → отправка |
| [`EncodeResponse`](./encode-response.md) | плотная форма ответа того же парсера | соседство |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | форма неуспеха маршрута | альтернатива |

## Примеры использования

Запрос ([`verify.py:34`](../../../scripts/verify.py:34)) и форма эталона ([`tests/fixtures/hybrid_reference.json`](../../../tests/fixtures/hybrid_reference.json)):

```json
{"texts": ["Справка. Как работает подключение к серверу"], "batch_size": 8, "bulk": false}
```

```json
{"vectors": [{"dense": [0.0134, "... 1024 ..."], "sparse_indices": [3286, 140057], "sparse_values": [1.8438, 2.1094]}]}
```

Сверка с эталоном ([`verify.py:39-47`](../../../scripts/verify.py:39)):

```python
sparse_ids_equal = dense_ref_sparse_ids == theirs["sparse_indices"]
sparse_values_equal = dense_ref_sparse_values == theirs["sparse_values"]
# dense maxdiff=0.0, dense exact=True, sparse ids=True, sparse values=True
```

Чтение гибридного вектора клиентом:

```python
vec = response["vectors"][0]
sparse = dict(zip(vec["sparse_indices"], vec["sparse_values"]))
```

## Известные ограничения и ловушки

- **`sparse_indices` — id токенов bge-m3, а не позиции слов**: переносимость в другую tokenizer-модель нулевая; пары индексов/значений осмысленны только внутри bge-m3.
- **Дубликаты индексов внутри одного текста** схлопнулись бы в клиентском `dict(zip(...))` — сервер дубликаты не гарантирует и не запрещает (обход `lexical_weights`, [`engine.py:403-407`](../../../onesmcp_embeddings_linux/engine.py:403)).
- **`asdict` копирует списки целиком**: большой батч → двойная память в HTTP-потоке (списки движка + dict'и ответа); для 2048 текстов × 1024 float это десятки мегабайт.
- **Нет `warming`-ветки**: `/encode_hybrid` во время прогрева получает обычный 1-секундный таймаут замка и 503 `warming_up` ([`engine.py:390`](../../../onesmcp_embeddings_linux/engine.py:390) + [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:262)).
- **Поля answers — контракт dataclass**: правка имени поля в [`HybridVector`](../../../onesmcp_embeddings_linux/engine.py:52) ломает всех клиентов без единого изменения в серверном коде ответа.

## Рекомендации по интеграции

- Индексируйте гибридно: `/encode_hybrid` для склада документов, косинус по `dense` + dot-product по разреженным парам на стороне башни.
- Проверяйте после деплоя `sparse ids=True, sparse values=True` в [`verify.py`](../../../scripts/verify.py:44) — разреженная часть меняется от версий transformers заметнее плотной.
- Храните разреженную часть в формате вашей поисковой системы сразу; не пытайтесь интерпретировать индексы как слова.
- При `bulk=false` закладывайте ретраи 503 `search`: гибридный расчёт держит замок вычислений так же, как плотный.

## Открытые вопросы

- Нужна ли серверная нормализация `sparse_values` (сейчас — сырые `lexical_weights`), чтобы скалярное произведение гибридных векторов было сопоставимо между текстами?
- Зафиксировать ли порядок `sparse_indices` контрактом (сейчас — порядок обхода словаря torch, [`engine.py:403-407`](../../../onesmcp_embeddings_linux/engine.py:403))?

## См. также

- [../engine/hybrid-vector.md](../engine/hybrid-vector.md) — dataclass-источник полей.
- [./encode-request.md](./encode-request.md) — парсер тела маршрута.
- [./encode-response.md](./encode-response.md) — плотная форма ответа.
- [../engine/embeddings-engine.md](../engine/embeddings-engine.md) — `encode_hybrid`.
- [../../../tests/fixtures/hybrid_reference.json](../../../tests/fixtures/hybrid_reference.json) — эталон формы.
- [../../README.md](../../README.md) — глоссарий: Разреженный вектор (sparse), Гибридный вектор.
