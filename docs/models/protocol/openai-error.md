# OpenAIError

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252)

## Назначение

Отказ маршрута `POST /v1/embeddings` в стандартном конверте OpenAI: `{"error": {"message", "type", "param", "code"}}` ([`protocol.py:261-272`](../../../onesmcp_embeddings_linux/protocol.py:261)). SDK-клиенты OpenAI разбирают именно эту форму и сами поднимают привычные исключения; русские `message` при этом сохраняются и пригодны для логов и поддержки.

## Область применения

Вызывается только из [`_openai_embeddings`](../../../onesmcp_embeddings_linux/server.py:177) — все семь точек отказа маршрута ([`server.py:180`](../../../onesmcp_embeddings_linux/server.py:180), [`:185`](../../../onesmcp_embeddings_linux/server.py:185), [`:189`](../../../onesmcp_embeddings_linux/server.py:189), [`:196`](../../../onesmcp_embeddings_linux/server.py:196), [`:205`](../../../onesmcp_embeddings_linux/server.py:205), [`:210`](../../../onesmcp_embeddings_linux/server.py:210)). Сериализация общая — [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63). Нативные маршруты (`/encode`, `/encode_hybrid`, `/rerank`) этот конверт **не** используют: там плоская форма [`ProtocolErrorResponse`](./protocol-error-response.md) `{"error", "code"}`; 404 «не найдено» ([`server.py:88`](../../../onesmcp_embeddings_linux/server.py:88), [`:103`](../../../onesmcp_embeddings_linux/server.py:103)) тоже остаётся плоской — конверт OpenAI у него только у `/v1/embeddings`.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`error.message`](../../../onesmcp_embeddings_linux/protocol.py:266) | `str` | всегда | — | русский текст | источник задаёт вызывающий | человекочитаемое объяснение |
| [`error.type`](../../../onesmcp_embeddings_linux/protocol.py:267) | `str` | всегда | `invalid_request_error` | `invalid_request_error` / `server_error` | `server_error` передаёт явный `error_type` ([`:201`](../../../onesmcp_embeddings_linux/server.py:201)) | класс ошибки |
| [`error.param`](../../../onesmcp_embeddings_linux/protocol.py:268) | `str` \| `null` | всегда | `null` | `input` / `null` | заполняется только для `too_many` ([`server.py:189`](../../../onesmcp_embeddings_linux/server.py:189)) | проблемное поле запроса |
| [`error.code`](../../../onesmcp_embeddings_linux/protocol.py:269) | `str` | всегда | `invalid_request_error` | `invalid_request_error`, `warming_up`, `indexing`, `search`, `server_error`, `gpu_required`, `engine_failed` | при `BusyError` без holder — `server_error` ([`:200`](../../../onesmcp_embeddings_linux/server.py:200)) | машинный признак |

## Валидация

Сам конверт не валидируется; контракт задаёт таблица «условие → HTTP → type → code → param»:

| Условие | HTTP | `type` | `code` | `param` | Место |
| --- | --- | --- | --- | --- | --- |
| тело прочитано с отказом (dict с ключом `error`, напр. лимит байтов) | 400 | `invalid_request_error` | `invalid_request_error` | `null` | [`server.py:179-181`](../../../onesmcp_embeddings_linux/server.py:179) |
| `BadRequest` — структура тела | 400 | `invalid_request_error` | `invalid_request_error` | `null` | [`server.py:182-186`](../../../onesmcp_embeddings_linux/server.py:182) |
| больше 2048 текстов (`too_many`) | 400 | `invalid_request_error` | `invalid_request_error` | `"input"` | [`server.py:187-190`](../../../onesmcp_embeddings_linux/server.py:187) |
| `BusyError` (holder `warming_up`/`indexing`/`search`) | 503 | `server_error` | holder | `null` | [`server.py:195-203`](../../../onesmcp_embeddings_linux/server.py:195) |
| `BusyError` без holder (гонка освобождения замка) | 503 | `server_error` | `server_error` | `null` | [`engine.py:279-283`](../../../onesmcp_embeddings_linux/engine.py:279) → [`server.py:200`](../../../onesmcp_embeddings_linux/server.py:200) |
| `CpuComputeForbidden` | 503 | `server_error` | `gpu_required` | `null` | [`server.py:204-208`](../../../onesmcp_embeddings_linux/server.py:204) |
| `FailedError` (модель упала при расчёте) | 500 | `server_error` | `engine_failed` | `null` | [`server.py:209-213`](../../../onesmcp_embeddings_linux/server.py:209) |

## Жизненный цикл

1. **Возникновение**: исключение (`BadRequest`, `BusyError`, `CpuComputeForbidden`, `FailedError`) или готовый dict-отказ читателя тела / лимитера.
2. **Перехват и маппинг**: `except`-ветки `_openai_embeddings` выбирают `(status, error_type, code, param)`; текст — всегда `str(error)` или текст dict-отказа.
3. **Сборка**: `send_openai_error` оборачивает поля в вложенный `error` и зовёт `send_json` ([`protocol.py:261-272`](../../../onesmcp_embeddings_linux/protocol.py:261)).
4. **Сериализация**: compact, `ensure_ascii=False`, charset utf-8; счётчик — [`_record`](../../../onesmcp_embeddings_linux/protocol.py:54).
5. **Потребление**: SDK по `status`/`type` поднимает исключение; оператор смотрит `code`: 503 — повторить, 400 — править payload, 500 — алерт.

## Бизнес-правила и логика создания и изменения

- **Значения по умолчанию — «плохой запрос»** (`code=invalid_request_error`, `error_type=invalid_request_error`, `param=None`, [`protocol.py:257-259`](../../../onesmcp_embeddings_linux/protocol.py:257)); серверные сбои передают `error_type="server_error"` явно.
- **`code` есть всегда**: в отличие от нативной формы, где `code` может отсутствовать, здесь `code=error.holder or "server_error"` дописывает запасной код ([`server.py:200`](../../../onesmcp_embeddings_linux/server.py:200)).
- **Текст `BadRequest` сохраняется**: на `/v1/embeddings` кастомные русские сообщения доходят до клиента ([`server.py:184-185`](../../../onesmcp_embeddings_linux/server.py:184)); нативные маршруты подменяют их каноном ([`:104-105`](../../../onesmcp_embeddings_linux/server.py:104)).
- **`param` указывает на поле** только там, где поле однозначно — `too_many` помечает `input` ([`server.py:189`](../../../onesmcp_embeddings_linux/server.py:189)).
- **Коды занятости совпадают с holder'ами** замка вычислений (`warming_up`/`indexing`/`search`, [`engine.py:25-29`](../../../onesmcp_embeddings_linux/engine.py:25), [`:38-41`](../../../onesmcp_embeddings_linux/engine.py:38)) и лексически едины с нативными [`ProtocolErrorCodes`](./error-codes.md).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`OpenAIEmbeddingsRequest`](./openai-embeddings-request.md) | структурные отказы → 400 с сохранённым текстом | парсер → отказ |
| [`OpenAIEmbeddingsResponse`](./openai-embeddings-response.md) | успешная форма того же маршрута | сравнение форм |
| [`BadRequest`](./bad-request.md) | исключение-источник 400 | исключение → отказ |
| [`ProtocolLimits`](./protocol-limits.md) | `too_many` → 400 с `param="input"` | лимиты → отказ |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | `BusyError`/`CpuComputeForbidden`/`FailedError` | движок → отказ |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | нативный аналог для сравнения | сравнение контрактов |

## Примеры использования

Структурная ошибка (`input` не строка, [`README.md:140-142`](../../../README.md:140)):

```json
{"error":{"message":"поле input должно быть строкой или массивом строк","type":"invalid_request_error","param":null,"code":"invalid_request_error"}}
```

Превышение числа текстов — единственный случай с `param` ([`protocol.py:96-99`](../../../onesmcp_embeddings_linux/protocol.py:96) → [`server.py:189`](../../../onesmcp_embeddings_linux/server.py:189)):

```json
{"error":{"message":"в одном запросе 2049 текстов, предел — 2048: нарежьте работу порциями","type":"invalid_request_error","param":"input","code":"invalid_request_error"}}
```

Занято прогревом ([`engine.py:25`](../../../onesmcp_embeddings_linux/engine.py:25) → [`server.py:195-203`](../../../onesmcp_embeddings_linux/server.py:195)):

```json
{"error":{"message":"Модель поиска ещё поднимается, повторите запрос.","type":"server_error","param":null,"code":"warming_up"}}
```

```bash
curl -s -X POST http://127.0.0.1:60174/v1/embeddings \
  -H 'Content-Type: application/json' -d '{"input": 1}' | jq .error.code
# "invalid_request_error"
```

## Известные ограничения и ловушки

- **404 — не в этом конверте**: неизвестный путь отвечает плоским `{"error":"не найдено"}` ([`server.py:88`](../../../onesmcp_embeddings_linux/server.py:88), [`:103`](../../../onesmcp_embeddings_linux/server.py:103)); строгие OpenAI-SDK могут не разобрать такую форму.
- **`code` смешивает смыслы**: для 400 это всегда `invalid_request_error` (деталь — только в `message`), для 503 — holder замка; ветвить «не тот input / не тот лимит» по `code` нельзя.
- **`param` почти всегда `null`** — не стоит строить логику на его наличии.
- **500 `engine_failed` не ретраят** механически: модель нужно чинить/перезапускать ([`error-codes.md`](./error-codes.md)).
- **`type=server_error` нет в официальной схеме OpenAI** для 4xx-классов; дефолтные SDK обычно терпимы, но самописные парсеры проверяйте.

## Рекомендации по интеграции

- Ретрайте 503 (`warming_up`/`indexing`/`search`/`server_error`) с экспоненциальным бэк-оффом и общим таймаутом ≥60 с ([`README.md:179`](../../../README.md:179)); 400 — никогда, `gpu_required` — только после добавления заголовка `x-onesmcp-compute-processor` или GPU ([`compute-processor-header.md`](./compute-processor-header.md)).
- Логируйте `message` целиком: `ensure_ascii=False` сохраняет читаемый русский ([`protocol.py:63-70`](../../../onesmcp_embeddings_linux/protocol.py:63)).
- В валидаторах клиентов опирайтесь на `status` + `code`, текст считайте человекочитаемым, но нестабильным.
- При `param="input"` режьте пачку пополам и повторяйте — это единственный «самоизлечимый» 400.

## Открытые вопросы

- Вводить ли собственные `code` для структурных 400 (сейчас все — `invalid_request_error`, различаются только текстом)?
- Оборачивать ли 404 в конверт OpenAI ради единообразия для SDK?

## См. также

- [./protocol-error-response.md](./protocol-error-response.md) — нативная форма отказа.
- [./openai-embeddings-request.md](./openai-embeddings-request.md) — парсер, порождающий 400 этого конверта.
- [./openai-embeddings-response.md](./openai-embeddings-response.md) — успешная форма маршрута.
- [./error-codes.md](./error-codes.md) — реестр кодов и стратегия повторов.
- [./bad-request.md](./bad-request.md) — сохранение и потеря текста `BadRequest`.
- [../../README.md](../../README.md) — обзор архитектуры и реестр моделей.
