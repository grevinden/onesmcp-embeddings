# RerankGroup

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`RerankGroup`](../../../onesmcp_embeddings_linux/protocol.py:32)

## Назначение

Frozen dataclass одной группы переоценки: запрос `query` и список кандидатов `candidates` пар `(id, text)`. Это единая внутренняя валюта маршрута `/rerank`: обе формы запроса — legacy и batched — приводятся к списку таких групп, и движок [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:413) принимает именно `list[RerankGroup]`.

## Область применения

Создаётся исключительно парсером [`_one_group`](../../../onesmcp_embeddings_linux/protocol.py:212) внутри [`parse_rerank`](../../../onesmcp_embeddings_linux/protocol.py:198) ([`:229`](../../../onesmcp_embeddings_linux/protocol.py:229)); вручную конструируется только прогревом — [`warm_up`](../../../onesmcp_embeddings_linux/engine.py:533) передаёт `RerankGroup("прогрев", [("warmup", "прогрев переоценщика выдачи")])`. Потребители: [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:413) (скоринг каждой группы) и [`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93) через сумму `len(group.candidates)` ([`server.py:153`](../../../onesmcp_embeddings_linux/server.py:153)).

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `query` | `str` | всегда | — | любая строка (пустая не запрещена) | не-строка → `BadRequest` ([`:215-218`](../../../onesmcp_embeddings_linux/protocol.py:215)) | запрос переоценки |
| `candidates` | `list[tuple[str, str]]` | всегда | — | пары `(id, text)` | каждый элемент — list/tuple длины 2 из строк ([`:221-227`](../../../onesmcp_embeddings_linux/protocol.py:221)) | кандидаты для скоринга |

Сам класс объявлен [`@dataclass(frozen=True)`](../../../onesmcp_embeddings_linux/protocol.py:32) — поля нельзя переприсвоить после создания ([`:32-35`](../../../onesmcp_embeddings_linux/protocol.py:32)).

## Валидация

| Проверка | Место | Отказ |
| --- | --- | --- |
| группа — не объект с `query: str` и `candidates: list` | [`protocol.py:215-218`](../../../onesmcp_embeddings_linux/protocol.py:215) | `BadRequest` → 400 «плохой JSON-запрос» |
| кандидат — не list/tuple | [`:221-223`](../../../onesmcp_embeddings_linux/protocol.py:221) | `BadRequest` |
| кандидат — не пара (`len(item) != 2`) | [`:224-225`](../../../onesmcp_embeddings_linux/protocol.py:224) | `BadRequest` |
| элемент пары — не строка | [`:226-227`](../../../onesmcp_embeddings_linux/protocol.py:226) | `BadRequest` |

Внутри группы не проверяются: пустота `query` и текстов, дубликаты `id` кандидатов, длина группы (лимит `MAX_TEXTS` считается по сумме кандидатов на уровне маршрута, [`server.py:153-156`](../../../onesmcp_embeddings_linux/server.py:153)).

## Жизненный цикл

1. **Создание** — [`_one_group`](../../../onesmcp_embeddings_linux/protocol.py:212) валидирует пару и собирает `pairs` из JSON-элементов; JSON-массивы `[id, text]` сохраняются как есть, кортежами их делает тестовое сравнение ([`test_protocol.py:51-60`](../../../tests/test_protocol.py:51) ожидает `candidates == [("id", "text")]`).
2. **Транспорт** — список групп возвращается [`parse_rerank`](../../../onesmcp_embeddings_linux/protocol.py:198) и передаётся в [`_rerank`](../../../onesmcp_embeddings_linux/server.py:140) → [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:413).
3. **Чтение** — движок перебирает `group.query` и `group.candidates` при скоринге ([`engine.py:431-443`](../../../onesmcp_embeddings_linux/engine.py:431)); id кандидатов становятся ключами словаря оценок.
4. **Уничтожение** — сборщик мусора после ответа; группа не хранится между запросами.

## Бизнес-правила и логика создания и изменения

- **Единая форма для двух контрактов**: legacy-запрос упаковывается в список из одной группы ([`protocol.py:208`](../../../onesmcp_embeddings_linux/protocol.py:208)), batched — по одной группе на элемент `groups`; дальше код не различает форматы.
- **Frozen — гарантия неизменности контракта**: после валидации никто (ни движок, ни ответчик) не может подменить `query`/`candidates` в полёте ([`:32`](../../../onesmcp_embeddings_linux/protocol.py:32)).
- **Frozen поверхностный**: сам список `candidates` остаётся изменяемым — `group.candidates.append(...)` законен; защита только от переприсваивания полей.
- **Id — внешний ключ ответа**: порядок кандидатов в группе не сохраняется в ответе (он dict `{id: score}`), а дубликаты id схлопываются — побеждает последний ([`engine.py:439-442`](../../../onesmcp_embeddings_linux/engine.py:439)).
- **Прогрев использует группу-заглушку**: фиксированная `RerankGroup("прогрев", [("warmup", ...)])` ([`engine.py:533-536`](../../../onesmcp_embeddings_linux/engine.py:533)) — единственный вызов, минуемый парсер.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`RerankRequest`](./rerank-request.md) | единственный создатель (`_one_group`) | парсер → данные |
| [`BadRequest`](./bad-request.md) | язык отказов валидации группы | группа → исключение |
| [`ProtocolLimits`](./protocol-limits.md) | `too_many(Σ candidates)` на маршруте | лимиты → группа |
| [`CrossEncoder`](../engine/cross-encoder.md) | скоринг пар группы (`rerank_many`) | группа → движок |
| [`RerankResponse`](./rerank-response.md) | id кандидатов становятся ключами `scores` | группа → ответ |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | форма отказа при плохой группе | группа → отказ |

## Примеры использования

Legacy-запрос превращается в одну группу ([`test_protocol.py:51-60`](../../../tests/test_protocol.py:51)):

```python
groups, batched = parse_rerank({"query": "q", "candidates": [["id", "text"]]})
assert batched is False
assert groups[0].candidates == [("id", "text")]
```

Batched-запрос из двух групп ([`selftest.py:32-42`](../../../scripts/selftest.py:32)):

```json
{"groups": [
  {"query": "как устроен замок", "candidates": [["doc1", "текст про замок"], ["doc2", "текст про индекс"]]},
  {"query": "размер вектора", "candidates": [["doc3", "dense вектор 1024 мерности"]]}
]}
```

Прямая конструкция (только прогрев, [`engine.py:533-536`](../../../onesmcp_embeddings_linux/engine.py:533)):

```python
RerankGroup("прогрев", [("warmup", "прогрев переоценщика выдачи")])
```

## Известные ограничения и ловушки

- **Frozen не глубокий**: вложенный список `candidates` мутируется; при передаче группы между тредами это ответственность вызывающего.
- **Дубликаты id теряются молча**: два кандидата с одним id дают одну запись в ответе ([`engine.py:439-442`](../../../onesmcp_embeddings_linux/engine.py:439)); клиент не получает сигнала.
- **`candidates` из JSON — списки, не кортежи**: аннотация `tuple[str, str]` не проверяется рантаймом; элементы приходят как `list` и в таком виде лежат в поле.
- **Нет лимита на число групп**: ограничена только сумма кандидатов ([`server.py:153`](../../../onesmcp_embeddings_linux/server.py:153)); тысяча групп по одному кандидату пройдёт.
- **Пустая группа законна**: `{"query": "q", "candidates": []}` даёт пустой dict оценок — это не ошибка.

## Рекомендации по интеграции

- Генерируйте уникальные id кандидатов в пределах группы — иначе ответы схлопнутся.
- Считайте лимит сами: суммарное число кандидатов всех групп не должно превышать 2048 ([`protocol.py:13`](../../../onesmcp_embeddings_linux/protocol.py:13), [«Ограничения протокола»](../../../README.md:340)).
- Не полагайтесь на порядок кандидатов в ответе — сортируйте по `score` на клиенте ([`README.md:195`](../../../README.md:195)).
- Для тестов достаточно `parse_rerank`; конструировать `RerankGroup` напрямую нужно только при вызове `rerank_many` вне HTTP.

## Открытые вопросы

- Аннотация обещает `tuple[str, str]`, рантайм кладёт `list` — оставить как есть (совместимость с тестом) или нормализовать в `tuple`? Код ответа не даёт.
- Стоит ли ограничивать длину `query`/текстов кандидатов — сейчас не ограничено нигде, кроме общего потолка тела.

## См. также

- [./rerank-request.md](./rerank-request.md) — парсер, создающий группы из обеих форм запроса.
- [./rerank-response.md](./rerank-response.md) — ответ, ключи которого приходят из `candidates`.
- [../engine/cross-encoder.md](../engine/cross-encoder.md) — скоринг пар группы.
- [../engine/embeddings-engine.md](../engine/embeddings-engine.md) — `rerank_many` и прогрев.
- [../../README.md](../../README.md) — обзор архитектуры и реестр моделей.
