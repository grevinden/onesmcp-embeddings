# RerankResponse

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`{"scores": scores, "available": available}`](../../../onesmcp_embeddings_linux/server.py:168)

## Назначение

JSON-ответ маршрута `POST /rerank`: оценки переоценки (Переоценка, `score ∈ (0, 1)`) для каждого кандидата плюс флаг доступности `available`. Форма ответа зависит от формата запроса: batched отдаёт список словарей, legacy — словарь первой группы (или `null`).

## Область применения

Формируется в [`_rerank`](../../../onesmcp_embeddings_linux/server.py:140) из кортежа `(all_scores, available)`, возвращаемого [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:413): batched-ветка — [`server.py:168-169`](../../../onesmcp_embeddings_linux/server.py:168), legacy-ветка — [`:170-175`](../../../onesmcp_embeddings_linux/server.py:170). Отправка — [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) с кодом 200. Ключ выбора формы — флаг `batched` из [`parse_rerank`](../../../onesmcp_embeddings_linux/protocol.py:198).

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `scores` (batched) | `list[dict[str, float]] \| null` | всегда | — | по словарю `{id: score}` на группу | `null` при `available: false` ([`engine.py:419-426`](../../../onesmcp_embeddings_linux/engine.py:419)) | оценки по группам |
| `scores` (legacy) | `dict[str, float] \| null` | всегда | — | словарь первой группы | `scores[0] if scores else None` ([`server.py:170-175`](../../../onesmcp_embeddings_linux/server.py:170)) | оценки единственной группы |
| `available` | `bool` | всегда | — | `true` / `false` | `false` ⇔ `scores: null` ([`engine.py:425-426`](../../../onesmcp_embeddings_linux/engine.py:425), [`:444-447`](../../../onesmcp_embeddings_linux/engine.py:444)) | работал ли переоценщик |
| ключи словаря оценок | `str` | на кандидата | — | `id` из [`RerankGroup.candidates`](./rerank-group.md) | дубликаты схлопываются, побеждает последний ([`engine.py:439-442`](../../../onesmcp_embeddings_linux/engine.py:439)) | id кандидата |
| значения оценок | `float` | на кандидата | — | строго между 0 и 1 | sigmoid логита ([`engine.py:123`](../../../onesmcp_embeddings_linux/engine.py:123)) | вероятность релевантности |

## Валидация

Ответ не валидируется — он сериализуется как есть ([`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63), compact, `ensure_ascii=False`). Гарантии даёт движок: значения — результат [`sigmoid`](../../../onesmcp_embeddings_linux/engine.py:123), поэтому лежат в `(0, 1)`; сортировка и фильтрация по `top_k` не выполняются ([`README.md:195`](../../../README.md:195): «Сервер не фильтрует и не сортирует»).

## Жизненный цикл

1. **Расчёт** — [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:413) под замком вычислений (`_gpu(bulk=False)`, [`:428`](../../../onesmcp_embeddings_linux/engine.py:428)) считает логиты и прогоняет их через sigmoid.
2. **Сборка** — на каждую группу строится `{candidate_id: float(value)}` ([`:431-443`](../../../onesmcp_embeddings_linux/engine.py:431)); при успехе `_rerank_used = True` и возвращается `(all_scores, True)` ([`:448-449`](../../../onesmcp_embeddings_linux/engine.py:448)).
3. **Отказ движка** — если переоценщик выключен/не загрузился/упал, возвращается `(None, False)` ([`:419-426`](../../../onesmcp_embeddings_linux/engine.py:419), [`:444-447`](../../../onesmcp_embeddings_linux/engine.py:444)) — HTTP всё равно 200.
4. **Отправка** — `_rerank` выбирает форму по флагу `batched` и шлёт 200 ([`server.py:168-175`](../../../onesmcp_embeddings_linux/server.py:168)).

## Бизнес-правила и логика создания и изменения

- **Две формы одного контракта**: batched → `"scores": [{...}, {...}]`; legacy → `"scores": {...}` первой группы ([`server.py:170-175`](../../../onesmcp_embeddings_linux/server.py:170)). Пустой batched-запрос (`groups: []`) даёт `scores: []` при `available: true`.
- **Degradation вместо ошибки**: недоступный переоценщик — это 200 + `{"scores": null, "available": false}`, а не 5xx ([`engine.py:425-426`](../../../onesmcp_embeddings_linux/engine.py:425)); клиент обязан проверять `available`.
- **Legacy + пустота = null**: если `scores` пуст (теоретически — пустые группы при живом модели), legacy-ветка отдаёт `scores: null` даже при `available: true` ([`server.py:171`](../../../onesmcp_embeddings_linux/server.py:171)).
- **Оценки не нормализуются внутри группы**: sigmoid независим по парам — сумма оценок не равна 1, сравнение корректно только внутри одной группы.
- **Порядок не гарантирован**: словарь оценок не сортируется; упорядочивание — задача клиента ([`README.md:195`](../../../README.md:195)).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`RerankRequest`](./rerank-request.md) | флаг `batched` выбирает форму ответа | парсер → ответ |
| [`RerankGroup`](./rerank-group.md) | id кандидатов становятся ключами `scores` | данные → ответ |
| [`CrossEncoder`](../engine/cross-encoder.md) | источник логитов (sigmoid → `score`) | движок → ответ |
| [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:262) | расчёт под замком вычислений | замок → ответ |
| [`_Handler`](../../../onesmcp_embeddings_linux/server.py:43) | `_rerank` сериализует ответ | ответ → HTTP |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | форма отказа при плохом запросе | ответ ↔ отказ |

## Примеры использования

Batched-ответ ([`server.py:168-169`](../../../onesmcp_embeddings_linux/server.py:168)):

```json
{
  "scores": [
    {"doc1": 0.934122324005127, "doc2": 0.12043312817811966},
    {"doc3": 0.661200332641604}
  ],
  "available": true
}
```

Legacy-ответ ([`server.py:170-175`](../../../onesmcp_embeddings_linux/server.py:170), запрос — [`selftest.py:31`](../../../scripts/selftest.py:31)):

```json
{"scores": {"a": 0.41230010986328125}, "available": true}
```

Переоценщик недоступен (`ONESMCP_RERANK_MODE=off` или модель не поднялась, [`engine.py:425-426`](../../../onesmcp_embeddings_linux/engine.py:425)):

```json
{"scores": null, "available": false}
```

## Известные ограничения и ловушки

- **HTTP 200 при неработающем переоценщике**: код статуса не говорит об успехе скоринга — смотрите `available` ([`engine.py:419-426`](../../../onesmcp_embeddings_linux/engine.py:419)).
- **Дубликаты id схлопываются**: кандидаты с одинаковым id дают одну запись, побеждает последний ([`engine.py:439-442`](../../../onesmcp_embeddings_linux/engine.py:439)).
- **`gpu_required` не сторожит `/rerank`**: проверка CPU ([`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308)) вызывается только из `_ensure_embedder` ([`:318`](../../../onesmcp_embeddings_linux/engine.py:318)); на `/rerank` счёт CPU возможен без заголовка.
- **Legacy-форма теряет группы**: если клиент по ошибке пришлёт legacy-тело с несколькими группами — это невозможно (legacy не содержит `groups`), но batched-клиент, читающий legacy-ответ, потеряет все группы кроме первой.
- **Оценки — не вероятности нерелевантности за пределами группы**: сравнивать `score` между разными `query` некорректно.

## Рекомендации по интеграции

- Всегда проверяйте `available` до чтения `scores`; при `false` — откатывайтесь на собственный рейтинг (например, порядок dense-поиска).
- Сортируйте кандидатов по `score` убыванию и берите `top_k` на клиенте — сервер этого не делает ([`README.md:195`](../../../README.md:195)).
- Используйте batched-форму: она экономит Round-Trip и не теряет группы.
- Таймаут клиента ставьте с запасом (≥60 с): расчёт идёт под замком вычислений ([`README.md:179`](../../../README.md:179)).

## Открытые вопросы

- Задача не подтвердила кодом намерение когда-либо возвращать 5xx при недоступном переоценщике — текущая деградация (200 + `available: false`) зафиксирована как контракт.

## См. также

- [./rerank-request.md](./rerank-request.md) — парсер и флаг `batched`.
- [./rerank-group.md](./rerank-group.md) — источник ключей словаря оценок.
- [../engine/cross-encoder.md](../engine/cross-encoder.md) — sigmoid-скоринг пар.
- [../engine/embeddings-engine.md](../engine/embeddings-engine.md) — `rerank_many` и флаг `_rerank_used`.
- [../../README.md](../../README.md) — обзор архитектуры и реестр моделей.
