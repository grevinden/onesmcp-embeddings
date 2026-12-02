# HybridVector

> **Категория:** данные · **Слой:** движок · **Исходник:** [`HybridVector`](../../../onesmcp_embeddings_linux/engine.py:52)

## Назначение

Три плейн-поля, упакованные в один [`@dataclass`](../../../onesmcp_embeddings_linux/engine.py:52): плотный вектор `dense`, индексы разреженных терминов `sparse_indices` и их лексические веса `sparse_values`. Это нативный формат [`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:382) — то, что движок отдаёт HTTP-слою до сериализации. Гибрид нужен потому, что bge-m3 считает оба представления за один проход модели, а переносить их одним контрактом дешевле, чем двумя запросами.

## Область применения

Экземпляры рождаются только в [`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:401-408) — по одному на входной текст — и живут исключительно внутри процесса: [`_encode`](../../../onesmcp_embeddings_linux/server.py:108) тут же разворачивает их [`dataclasses.asdict`](../../../onesmcp_embeddings_linux/server.py:123) в JSON-ответ [`EncodeHybridResponse`](../protocol/encode-hybrid-response.md). В кэш, на диск или в телеметрию объекты не попадают. Потребитель — индексная машина ONESMCP, которая строит dense- и sparse-составляющие индекса из одного ответа.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`dense`](../../../onesmcp_embeddings_linux/engine.py:54) | `list[float]` | всегда | — (позиционный аргумент) | конечные float | длина 1024 — по [`README.md:172`](../../../README.md:172), кодом не проверяется | плотный вектор `result["dense_vecs"]` ([`:403`](../../../onesmcp_embeddings_linux/engine.py:403)) |
| [`sparse_indices`](../../../onesmcp_embeddings_linux/engine.py:55) | `list[int]` | всегда | — | id токенов словаря bge-m3 | длина == `len(sparse_values)` | ключи `lexical_weights` ([`:404`](../../../onesmcp_embeddings_linux/engine.py:404)) |
| [`sparse_values`](../../../onesmcp_embeddings_linux/engine.py:56) | `list[float]` | всегда | — | неотрицательные веса | длина == `len(sparse_indices)` | значения `lexical_weights` ([`:405`](../../../onesmcp_embeddings_linux/engine.py:405)) |

Заморозки нет: dataclass **не `frozen`** ([`engine.py:52`](../../../onesmcp_embeddings_linux/engine.py:52)) — поля технически мутируемы, но после сборки движком их никто не меняет.

## Валидация

Ни конструктор, ни [`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:382) ничего не проверяют — dataclass без `__post_init__`. Инвариант `len(sparse_indices) == len(sparse_values)` обеспечивается не проверкой, а конструкцией: оба списка — `list(dict.keys())` и `list(dict.values())` одного и того же словаря `lexical_weights` ([`:404-405`](../../../onesmcp_embeddings_linux/engine.py:404)), поэтому рассинхрон невозможен. Длина и нормировка `dense` — ответственность FlagEmbedding, не движка.

## Жизненный цикл

1. **Замок и расчёт** — [`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:390) под `_gpu(bulk=bulk)` и `_translated()` зовёт `BGEM3FlagModel.encode(..., return_dense=True, return_sparse=True, return_colbert_vecs=False)` ([`:392-399`](../../../onesmcp_embeddings_linux/engine.py:392)).
2. **Сборка** — `zip(result["dense_vecs"], result["lexical_weights"])` → список `HybridVector` ([`:401-408`](../../../onesmcp_embeddings_linux/engine.py:401)); порядок строго соответствует порядку `texts`.
3. **Отдача** — список возвращается в [`_encode`](../../../onesmcp_embeddings_linux/server.py:108); `asdict` ([`server.py:123`](../../../onesmcp_embeddings_linux/server.py:123)) превращает каждый экземпляр в JSON-объект `{"dense": [...], "sparse_indices": [...], "sparse_values": [...]}`.
4. **Смерть** — вместе со списком после записи ответа; ссылок на объекты движок не хранит.

## Бизнес-правила и логика создания и изменения

- Единственная точка создания — list comprehension в [`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:401-408); отдельной фабрики нет, публичных мутаторов нет.
- `dense` приводится к `list[float]` поэлементно ([`:403`](../../../onesmcp_embeddings_linux/engine.py:403)): numpy-массив `dense_vecs` в JSON не сериализуется, приведение обязательно.
- Sparse-часть — «сырые» лексические веса модели: ни нормировки, ни порога отсечения, ни сортировки движок не применяет; пустой `lexical_weights` даёт два пустых списка (текст без значимых токенов).
- Плотная и разреженная части всегда из **одного и того же прохода модели** — согласованность гарантирована тем, что второй вызов модели не делается.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EmbeddingsEngine`](./embeddings-engine.md) | создаёт экземпляры в `encode_hybrid` | движок → данные |
| [`EncodeHybridResponse`](../protocol/encode-hybrid-response.md) | JSON-форма после `asdict` | данные → протокол |
| [`EncodeRequest`](../protocol/encode-request.md) | вход `encode_hybrid` (те же `texts`/`batch_size`/`bulk`) | протокол → данные |
| [`Settings`](../config-runtime/settings.md) | `settings.model` определяет словарь и размерность | конфигурация → данные |

## Примеры использования

Эталонная проверка гибридного ответа ([`scripts/verify.py`](../../../scripts/verify.py) сверяет с [`tests/fixtures/hybrid_reference.json`](../../../tests/fixtures/hybrid_reference.json)):

```bash
curl -s -X POST http://127.0.0.1:60174/encode_hybrid \
  -d '{"texts": ["Справка. Как работает подключение к серверу"]}'
```

```json
{"vectors": [{"dense": [0.0137, -0.0452, 0.0288], "sparse_indices": [101, 8162], "sparse_values": [2.3125, 1.8906]}]}
```

Сборка внутри движка ([`engine.py:401-408`](../../../onesmcp_embeddings_linux/engine.py:401)):

```python
vectors = [
    HybridVector(
        dense=[float(value) for value in dense_vecs],
        sparse_indices=list(weights.keys()),
        sparse_values=list(weights.values()),
    )
    for dense_vecs, weights in zip(result["dense_vecs"], result["lexical_weights"])
]
```

## Известные ограничения и ловушки

- **Размерность и нормировка — по документу, не по коду**: `dense` = 1024 измерения и L2-нормирован (cosine == скалярное произведение) заявлено только в [`README.md:172`](../../../README.md:172) и [`README.md:177`](../../../README.md:177); движок ни длину, ни норму не контролирует. Смена модели без правки индексной машины молча сломает скалярные произведения.
- **Не `frozen`**: в отличие от [`RerankGroup`](../protocol/rerank-group.md), экземпляр мутируем — случайная правка поля не поймается ни типами, ни рантаймом.
- **`sparse_indices` — id из словаря bge-m3**: интерпретируемы только вместе с этой моделью; перестроение индекса другой моделью делает сохранённые id мусором.
- **Пустые sparse-списки легальны**: проверяйте `if vector.sparse_indices:` до построения sparse-записи индекса.
- **`asdict` — глубокая копия**: мутация JSON-ответа клиентом не влияет на движок, но и обратной связи о «потерянных» разреженных весах нет.

## Рекомендации по интеграции

- Считайте similarity dense-части обычным dot-product: L2-нормировка делает его косинусным ([`README.md:177`](../../../README.md:177)) — отдельная нормировка на клиенте не нужна и только портит точность float32.
- Храните sparse-пары как есть (id → вес), без ренормировки: веса сопоставимы между документами, потому что из одной модели.
- Фиксируйте версию модели в метаданных индекса: связка «sparse_indices ↔ словарь модели» — неформальный контракт.
- Для регрессионных проверок гоняйте [`scripts/verify.py`](../../../scripts/verify.py) после апгрейда FlagEmbedding: эталон в [`tests/fixtures/hybrid_reference.json`](../../../tests/fixtures/hybrid_reference.json) ловит дрейф весов.

## Открытые вопросы

- Стоит ли добавить `__post_init__` с проверкой равенства длин sparse-списков — сейчас инвариант держится только на способе построения.
- Не пора ли сделать dataclass `frozen=True` (как [`RerankGroup`](../protocol/rerank-group.md)), раз мутация полей не предусмотрена?
- Документировать ли верхнюю границу числа разреженных терминов на текст — код её не ограничивает, а размер sparse-записи индекса от неё зависит.

## См. также

- [`./embeddings-engine.md`](./embeddings-engine.md) — единственный создатель `HybridVector`.
- [`../protocol/encode-hybrid-response.md`](../protocol/encode-hybrid-response.md) — JSON-форма ответа.
- [`../protocol/encode-request.md`](../protocol/encode-request.md) — запрос, порождающий векторы.
- [`../config-runtime/settings.md`](../config-runtime/settings.md) — выбор модели, задающий размерность.
- [`../../README.md`](../../README.md) — обзор архитектуры и реестр моделей.
