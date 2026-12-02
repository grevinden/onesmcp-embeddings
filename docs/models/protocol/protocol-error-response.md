# ProtocolErrorResponse

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`too_much`](../../../onesmcp_embeddings_linux/protocol.py:89)

## Назначение

Каноническая форма отказа нативных маршрутов (`/encode`, `/encode_hybrid`, `/rerank`): JSON `{"error": "<русский текст>", "code": "<код>"}` — «Отказ» из глоссария ([`docs/README.md`](../../README.md:250)). Текст объясняет проблему человеку, `code` (когда есть) позволяет клиенту ветвить обработку: повторить, нарезать порциями, добавить заголовок.

## Область применения

Сериализуется единой функцией [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) (compact, `ensure_ascii=False`, charset utf-8). Источники отказов: [`too_much`](../../../onesmcp_embeddings_linux/protocol.py:89) и [`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93) в [`protocol.py`](../../../onesmcp_embeddings_linux/protocol.py), перехваты `BusyError`/`CpuComputeForbidden`/`FailedError` в [`_encode`](../../../onesmcp_embeddings_linux/server.py:130-138) и [`_rerank`](../../../onesmcp_embeddings_linux/server.py:159-166), а также «голые» `{"error": ...}` без кода — плохой JSON ([`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104)) и 404 ([`:88`](../../../onesmcp_embeddings_linux/server.py:88), [`:103`](../../../onesmcp_embeddings_linux/server.py:103)). Маршрут `/v1/embeddings` использует отдельную вложенную форму — [`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252).

## Форма

| Поле | Тип | Обязательность | Значения | Описание |
| --- | --- | --- | --- | --- |
| `error` | `str` | всегда | русский текст | человекочитаемое объяснение |
| `code` | `str` | не всегда | коды [`ProtocolErrorCodes`](./error-codes.md) | машинный признак: `too_much`, `gpu_required`, `engine_failed`, `warming_up`, `indexing`, `search` |

Конструктор с кодом — [`too_much(reason)`](../../../onesmcp_embeddings_linux/protocol.py:89-90): `{"error": reason, "code": TOO_MUCH_CODE}`.

## Валидация

Отказ сам не валидируется; важна корректность статусов:

| Статус | Причина | `code` | Место |
| --- | --- | --- | --- |
| 400 | тело/структура — не JSON («плохой JSON-запрос») | — | [`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104), [`_rerank:148-152`](../../../onesmcp_embeddings_linux/server.py:148) |
| 400 | превышение предела тела (`too_much`) | `too_much` | генерация [`protocol.py:136`](../../../onesmcp_embeddings_linux/protocol.py:136)/[`:148`](../../../onesmcp_embeddings_linux/protocol.py:148)/[`:164`](../../../onesmcp_embeddings_linux/protocol.py:164), пересылка [`server.py:110-112`](../../../onesmcp_embeddings_linux/server.py:110)/[`:142-144`](../../../onesmcp_embeddings_linux/server.py:142) |
| 400 | превышение `MAX_TEXTS` (`too_many`) | `too_much` | [`server.py:114-117`](../../../onesmcp_embeddings_linux/server.py:114)/[`:153-156`](../../../onesmcp_embeddings_linux/server.py:153), текст [`protocol.py:96-99`](../../../onesmcp_embeddings_linux/protocol.py:96) |
| 400 | «сжатое тело не разжалось» | — | [`protocol.py:161-162`](../../../onesmcp_embeddings_linux/protocol.py:161) → пересылка по `set(obj) == {"error"}` ([`server.py:145-147`](../../../onesmcp_embeddings_linux/server.py:145)) |
| 404 | «не найдено» | — | [`server.py:88`](../../../onesmcp_embeddings_linux/server.py:88) (GET), [`:103`](../../../onesmcp_embeddings_linux/server.py:103) (POST) |
| 503 | занят (holder) | `warming_up` / `indexing` / `search`, либо отсутствует | [`server.py:130-134`](../../../onesmcp_embeddings_linux/server.py:130)/[`:159-163`](../../../onesmcp_embeddings_linux/server.py:159) |
| 503 | расчёт на CPU запрещён | `gpu_required` | [`server.py:135-136`](../../../onesmcp_embeddings_linux/server.py:135) |
| 500 | модель упала при расчёте | `engine_failed` | [`server.py:137-138`](../../../onesmcp_embeddings_linux/server.py:137)/[`:165-166`](../../../onesmcp_embeddings_linux/server.py:165) |

## Жизненный цикл

1. **Возникновение** — отказ рождается либо как готовый dict (`too_much`/`too_many` возвращаются из читателя тела и лимитера, а не бросаются), либо как исключение (`BadRequest`, `BusyError`, `CpuComputeForbidden`, `FailedError`).
2. **Пересылка** — обработчик маршрута различает dict-отказ по ключам: оба `error`+`code` → переслать как есть ([`server.py:110-112`](../../../onesmcp_embeddings_linux/server.py:110)); ровно `{"error"}` → тоже переслать ([`:145-147`](../../../onesmcp_embeddings_linux/server.py:145)).
3. **Сериализация** — `send_json` пишет тело, `Content-Type: application/json; charset=utf-8`, регистрирует счётчик через [`_record`](../../../onesmcp_embeddings_linux/protocol.py:54).
4. **Потребление** — клиент читает `code`: 503 повторяет запрос, 400 `too_much` режет пачку, остальные 400 правляет.

## Бизнес-правила и логика создания и изменения

- **Отказ — значение, не исключение**: лимитные отказы возвращаются dict'ом из [`read_raw`](../../../onesmcp_embeddings_linux/protocol.py:111)/[`body_json`](../../../onesmcp_embeddings_linux/protocol.py:152)/[`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93) и пересылаются маршрутом дословно — текст не теряется.
- **Исключение `BadRequest` теряет текст** на нативных маршрутах: обработчик подставляет канон «плохой JSON-запрос» ([`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104)), кастомные сообщения живы только в `/v1/embeddings` ([`:184-185`](../../../onesmcp_embeddings_linux/server.py:184) → [`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252)).
- **`code` необязателен**: 404, плохой JSON и провал gzip — без кода; у 503 код равен holder'у, но при гонке может отсутствовать ([`engine.py:279-283`](../../../onesmcp_embeddings_linux/engine.py:279) допускает `holder=None`, [`server.py:132-133`](../../../onesmcp_embeddings_linux/server.py:132) добавляет `code` только если holder не `None`).
- **Политика повторов**: 503 — временные, повторить с бэк-оффом; 400 — повторять бессмысленно ([`README.md:179`](../../../README.md:179)).
- **OpenAI-маршрут — другой контракт**: вложенный `{"error": {message, type, param, code}}` ([`protocol.py:252-272`](../../../onesmcp_embeddings_linux/protocol.py:252)) не смешивается с нативной формой.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`ProtocolErrorCodes`](./error-codes.md) | словарь значений `code` | коды → отказ |
| [`BadRequest`](./bad-request.md) | структурные отказы → 400 без кода | исключение → отказ |
| [`ProtocolLimits`](./protocol-limits.md) | `too_much`/`too_many` — лимитные отказы | лимиты → отказ |
| [`read_raw`](../../../onesmcp_embeddings_linux/protocol.py:111) | возвращает готовые dict-отказы | чтение → отказ |
| [`_Handler`](../../../onesmcp_embeddings_linux/server.py:43) | перехватывает исключения и шлёт отказ | обработчик → отказ |
| [`BusyError`](../engine/busy-error.md) | занятость → 503 с кодом holder'а | движок → отказ |

## Примеры использования

Превышение числа текстов ([`protocol.py:96-99`](../../../onesmcp_embeddings_linux/protocol.py:96), проба [`selftest.py:43`](../../../scripts/selftest.py:43)):

```json
{"error": "в одном запросе 2049 текстов, предел — 2048: нарежьте работу порциями", "code": "too_much"}
```

Занято прогревом ([`engine.py:25`](../../../onesmcp_embeddings_linux/engine.py:25) → [`server.py:130-134`](../../../onesmcp_embeddings_linux/server.py:130)):

```json
{"error": "Модель поиска ещё поднимается, повторите запрос.", "code": "warming_up"}
```

Расчёт на CPU без разрешения ([`protocol.py:25`](../../../onesmcp_embeddings_linux/protocol.py:25) → [`server.py:135-136`](../../../onesmcp_embeddings_linux/server.py:135)):

```json
{"error": "Серверу нечем считать отпечатки: видеокарта недоступна, а расчёт на процессоре на сервере отменён. Индексация и поиск подождут появления видеокарты.", "code": "gpu_required"}
```

```bash
curl -s -X POST http://127.0.0.1:80/encode -d '{"texts": ["привет"]}' | jq .code
# null при успехе; "warming_up" / "gpu_required" / "too_much" при отказе
```

## Известные ограничения и ловушки

- **Не все отказы имеют `code`**: клиент не должен считать поле обязательным — 404, плохой JSON, провал gzip без него ([`server.py:88`](../../../onesmcp_embeddings_linux/server.py:88), [`:104-105`](../../../onesmcp_embeddings_linux/server.py:104); [`protocol.py:161-162`](../../../onesmcp_embeddings_linux/protocol.py:161)).
- **503 без кода возможен**: гонка освобождения замка даёт `holder=None` ([`engine.py:279-283`](../../../onesmcp_embeddings_linux/engine.py:279)) — ориентируйтесь на статус.
- **Текст `BadRequest` не доходит** до клиента нативных маршрутов — отладка структурных ошибок по ответу невозможна, только по коду запроса.
- **Один и тот же `too_much`** прикрывает и превышение байтов тела, и превышение числа текстов — различайте по тексту.

## Рекомендации по интеграции

- Ветвите обработку по `code`, а не по тексту: `too_much` → уменьшить пачку; `warming_up`/`indexing`/`search` → повторить; `gpu_required` → добавить заголовок или GPU; `engine_failed` → алерт.
- Для 503 используйте повтор с экспоненциальным бэк-оффом и общим таймаутом ≥60 с ([`README.md:179`](../../../README.md:179)).
- Логируйте полный ответ отказа: тексты русские и информативные, `ensure_ascii=False` сохраняет читаемость ([`protocol.py:63-70`](../../../onesmcp_embeddings_linux/protocol.py:63)).

## Открытые вопросы

- Задача не подтвердила кодом план унифицировать форму отказов нативных и OpenAI-маршрутов — сейчас это два независимых контракта.

## См. также

- [./error-codes.md](./error-codes.md) — реестр кодов и их генераторов.
- [./protocol-limits.md](./protocol-limits.md) — лимиты, порождающие `too_much`.
- [./bad-request.md](./bad-request.md) — исключение, теряющее текст на нативных маршрутах.
- [../engine/busy-error.md](../engine/busy-error.md) — занятость и holder'ы 503.
- [../../README.md](../../README.md) — обзор архитектуры и реестр моделей.
