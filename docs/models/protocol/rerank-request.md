# RerankRequest

> **Категория:** бизнес · **Слой:** протокол · **Исходник:** [`parse_rerank`](../../../onesmcp_embeddings_linux/protocol.py:198)

## Назначение

Разбирает JSON-тело `POST /rerank` в оба исторических формата — legacy (одна группа `{query, candidates}`) и batched (`{groups: [...]`) — и возвращает `(groups, batched)`. Флаг `batched` потом определяет форму ответа; без парсера служба не различила бы два контракта одного маршрута.

## Область применения

Вызывается из [`_rerank`](../../../onesmcp_embeddings_linux/server.py:148) после [`body_json`](../../../onesmcp_embeddings_linux/protocol.py:152) — единственного читателя тела, который **разжимает gzip** по заголовку `Content-Encoding` (совместимость с `mcp_embeddings`). Результат уходит в [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:413) ([`server.py:157-158`](../../../onesmcp_embeddings_linux/server.py:157)). Маршрут: `POST /rerank` ([`server.py:98-99`](../../../onesmcp_embeddings_linux/server.py:98)). Исключение `BadRequest` перехватывается **локально** в `_rerank` ([`:148-152`](../../../onesmcp_embeddings_linux/server.py:148)), а не общим обработчиком `do_POST`.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `groups` | `list[object]` | в batched-формате | — | список групп `{query, candidates}` | не-список → `BadRequest` ([`protocol.py:205`](../../../onesmcp_embeddings_linux/protocol.py:205)) | несколько запросов одним вызовом |
| `query` | `str` | всегда (в группе) | — | любая строка | не-строка → `BadRequest` ([`:215-218`](../../../onesmcp_embeddings_linux/protocol.py:215)) | запрос переоценки |
| `candidates` | `list[[id, text]]` | всегда (в группе) | — | пары `[str, str]` | элемент обязан быть list/tuple длины 2 из строк ([`:221-227`](../../../onesmcp_embeddings_linux/protocol.py:221)) | кандидаты для скоринга |
| `batched` (результат) | `bool` | вычисляется | — | `"groups" in obj` ([`:201`](../../../onesmcp_embeddings_linux/protocol.py:201)) | — | определяет форму ответа |

## Валидация

| Проверка | Место | Отказ |
| --- | --- | --- |
| тело не разжалось из gzip | [`protocol.py:161-162`](../../../onesmcp_embeddings_linux/protocol.py:161) | 400 `{"error": "сжатое тело не разжалось"}` (без `code`) |
| разжатое тело > `MAX_PLAIN_BODY` | [`:163-164`](../../../onesmcp_embeddings_linux/protocol.py:163) | 400 `too_much` «сжатое тело разворачивается сверх предела» |
| тело — не JSON | [`:166-169`](../../../onesmcp_embeddings_linux/protocol.py:166) | 400 `{"error": "плохой JSON-запрос"}` |
| `groups` — не список | [`:205`](../../../onesmcp_embeddings_linux/protocol.py:205) | `BadRequest` → 400 «плохой JSON-запрос» |
| группа без `query: str` / `candidates: list` | [`:215-218`](../../../onesmcp_embeddings_linux/protocol.py:215) | `BadRequest` |
| кандидат — не пара строк | [`:221-227`](../../../onesmcp_embeddings_linux/protocol.py:221) | `BadRequest` |
| сумма кандидатов > `MAX_TEXTS` | [`server.py:153-156`](../../../onesmcp_embeddings_linux/server.py:153) | 400 `too_much` ([`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93)) |

Не проверяются: пустота `query`/текстов кандидатов, дубликаты id кандидатов внутри группы (схлопнутся в ответе), верхняя граница числа групп (только сумма кандидатов).

## Жизненный цикл

1. **Чтение** — [`body_json`](../../../onesmcp_embeddings_linux/protocol.py:152): сырое тело через [`read_raw`](../../../onesmcp_embeddings_linux/protocol.py:111) с потолком `MAX_PLAIN_BODY`; при `Content-Encoding: gzip` — разжатие с чтением не более `MAX_PLAIN_BODY + 1` байта ([`:160`](../../../onesmcp_embeddings_linux/protocol.py:160)) — защита от zip-бомбы.
2. **Разбор** — `parse_rerank` строит список frozen-экземпляров [`RerankGroup`](./rerank-group.md); legacy-форма упаковывается в список из одной группы ([`protocol.py:208`](../../../onesmcp_embeddings_linux/protocol.py:208)).
3. **Использование** — `groups` читает [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:413); `batched` читает [`_rerank`](../../../onesmcp_embeddings_linux/server.py:168) при выборе формы ответа.
4. **Уничтожение** — вместе с HTTP-потоком; общего состояния парсер не имеет, тредобезопасен.

## Бизнес-правила и логика создания и изменения

- **Формат определяется ключом, а не версией API**: наличие `"groups"` в теле переключает batched-режим ([`protocol.py:201`](../../../onesmcp_embeddings_linux/protocol.py:201)); смешанные тела (и `groups`, и `query`) трактуются как batched — legacy-поля игнорируются.
- **gzip принимается только здесь**: docstring [`body_json`](../../../onesmcp_embeddings_linux/protocol.py:153) фиксирует отличие от `/encode*` («сжатое разжимаем по заголовку, как в mcp_embeddings»); сравнение заголовка — точное значение `gzip` ([`:157`](../../../onesmcp_embeddings_linux/protocol.py:157)).
- **Отказы чтения — готовые dict'ы, а не исключения**: `_rerank` пересылает их с 400 по двум признакам — dict с обоими ключами `error`+`code` ([`server.py:142-144`](../../../onesmcp_embeddings_linux/server.py:142)) либо dict ровно с ключом `error` ([`:145-147`](../../../onesmcp_embeddings_linux/server.py:145)).
- **Лимит — сумма кандидатов всех групп** ([`server.py:153`](../../../onesmcp_embeddings_linux/server.py:153)): `too_many(sum(len(group.candidates) for group in groups))`, а не число групп.
- **`BadRequest` перехватывается локально** ([`:148-152`](../../../onesmcp_embeddings_linux/server.py:148)) и отвечает тем же «плохой JSON-запрос» — поведение совпадает с общим обработчиком [`do_POST`](../../../onesmcp_embeddings_linux/server.py:104), но зона catch уже, чем на `/encode`.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`read_raw`](../../../onesmcp_embeddings_linux/protocol.py:111) | `body_json`: чтение + разжатие gzip до парсера | чтение → парсер |
| [`RerankGroup`](./rerank-group.md) | результат разбора | парсер → данные |
| [`BadRequest`](./bad-request.md) | язык структурных отказов | парсер → исключение |
| [`ProtocolLimits`](./protocol-limits.md) | `too_many(Σ кандидатов)` | лимиты → маршрут |
| [`CrossEncoder`](../engine/cross-encoder.md) | конечный потребитель групп (`rerank_many`) | парсер → движок |
| [`RerankResponse`](./rerank-response.md) | форма ответа, выбираемая флагом `batched` | парсер → ответ |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | форма отказов маршрута | парсер → отказ |

## Примеры использования

Legacy-форма ([`selftest.py:31`](../../../scripts/selftest.py:31), [`test_protocol.py:51-60`](../../../tests/test_protocol.py:51)):

```json
{"query": "q", "candidates": [["a", "text"]]}
```

```python
groups, batched = parse_rerank({"query": "q", "candidates": [["id", "text"]]})
assert batched is False and groups[0].candidates == [("id", "text")]
```

Batched-форма с gzip ([`selftest.py:17-18`](../../../scripts/selftest.py:17), [`:32-42`](../../../scripts/selftest.py:32)):

```bash
printf '{"groups": [{"query": "q", "candidates": [["a", "text"]]}, {"query": "q2", "candidates": [["b", "text2"]]}]}' \
  | gzip -c | curl -s --data-binary @- -H 'Content-Encoding: gzip' \
      http://127.0.0.1:60174/rerank
```

```python
groups, batched = parse_rerank({"groups": [{"query": "q", "candidates": [["a", "t"]]}]})
assert batched is True and len(groups) == 1
```

Зонд лимита ([`selftest.py:45`](../../../scripts/selftest.py:45)): 2049 кандидатов → 400 `too_much`.

## Известные ограничения и ловушки

- **`gpu_required` не гейтит `/rerank`**: [`_rerank`](../../../onesmcp_embeddings_linux/server.py:140) не перехватывает `CpuComputeForbidden`, а [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:337) не зовёт `_check_cpu` — при `rerank_mode=on` на CPU переоценка считается молча, вопреки духу флага.
- **Zip-бомба считается по разжатому телу**: потолок проверяется после разжатия ([`protocol.py:163`](../../../onesmcp_embeddings_linux/protocol.py:163)); само разжатие ограничено чтением `MAX_PLAIN_BODY + 1` байта ([`:160`](../../../onesmcp_embeddings_linux/protocol.py:160)), но CPU на разжатие тратится до проверки.
- **Точное совпадение `gzip`**: заголовок `GZIP`/`x-gzip` не распознаётся ([`:157`](../../../onesmcp_embeddings_linux/protocol.py:157)) — тело уйдёт в `json.loads` как есть → «плохой JSON-запрос».
- **Пустые `groups: []` валидны**: `parse_rerank` вернёт `([], True)`, `too_many(0)` пройдёт, а ответ будет `{"scores": [], "available": ...}` — «ноль кандидатов» неотличим от ошибки клиента.
- **Дубликаты id кандидатов** проходят валидацию и схлопываются в dict оценок ([`rerank-response.md`](./rerank-response.md)).

## Рекомендации по интеграции

- Новым клиентам — только batched-форма: она однозначно масштабируется и не конфликтует с расширением полей.
- Для больших кандидатов (до 2048 суммарно) используйте gzip: тело `/rerank` сжимается лучше, чем у `/encode`, и разжимается сервером ([`selftest.py:32-42`](../../../scripts/selftest.py:32)).
- Считайте лимит как Σ кандидатов по всем группам; режьте батчи на ≤ 2048 суммарно ([`protocol-limits.md`](./protocol-limits.md)).
- Не полагайтесь на `gpu_required` как на запрет CPU-переоценки; если переоценка на CPU недопустима, проверяйте `available` и метрики устройства на своей стороне.

## Открытые вопросы

- Чинить ли дыру `gpu_required` для `/rerank` (добавить `_check_cpu` в путь переоценки) или зафиксировать как намеренное исключение?
- Стоит ли отклонять `groups: []` как 400 вместо пустого результата?

## См. также

- [./rerank-group.md](./rerank-group.md) — структура разобранных групп.
- [./rerank-response.md](./rerank-response.md) — форма ответа, включая legacy.
- [`body_json`](../../../onesmcp_embeddings_linux/protocol.py:152) — чтение тела и разжатие gzip.
- [./protocol-limits.md](./protocol-limits.md) — суммарный лимит кандидатов.
- [../engine/cross-encoder.md](../engine/cross-encoder.md) — ML-модель, считающая оценки.
- [../../README.md](../../README.md) — таблица маршрутов (`/rerank`).
