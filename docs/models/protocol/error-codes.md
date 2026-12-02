# ProtocolErrorCodes

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`TOO_MUCH_CODE`](../../../onesmcp_embeddings_linux/protocol.py:17)

## Назначение

Шесть строковых констант — машинночитаемые значения поля `code` в JSON-отказах службы. Без них клиент различал бы отказы только по русскому тексту `error` и HTTP-статусу; по `code` строится ветвление «дробить пакет / ждать и ретраить / поднимать алерт».

## Область применения

Константы объявлены в [`protocol.py:17-23`](../../../onesmcp_embeddings_linux/protocol.py:17) и подставляются в два способа: явным телом отказа ([`too_much`](../../../onesmcp_embeddings_linux/protocol.py:89)) и полем `body["code"]` в обработчике исключений движка ([`_encode`](../../../onesmcp_embeddings_linux/server.py:130), [`_rerank`](../../../onesmcp_embeddings_linux/server.py:159)). Значения держателей замка вычислений (`warming_up`/`indexing`/`search`) совпадают с `holder` в [`BusyError`](../../../onesmcp_embeddings_linux/engine.py:38) и `busy_with` в [`EngineSnapshot`](../../../onesmcp_embeddings_linux/engine.py:150).

## Константы

| Константа | Значение | HTTP | Кто генерирует | Действие клиента |
| --- | --- | --- | --- | --- |
| [`TOO_MUCH_CODE`](../../../onesmcp_embeddings_linux/protocol.py:17) | `too_much` | 400 | [`too_much()`](../../../onesmcp_embeddings_linux/protocol.py:89) из [`read_raw`](../../../onesmcp_embeddings_linux/protocol.py:136)/[`:148`](../../../onesmcp_embeddings_linux/protocol.py:148), [`body_json`](../../../onesmcp_embeddings_linux/protocol.py:164), [`too_many`](../../../onesmcp_embeddings_linux/protocol.py:96) | уменьшить пакет/тело, повторить уже новым запросом |
| [`GPU_REQUIRED_CODE`](../../../onesmcp_embeddings_linux/protocol.py:18) | `gpu_required` | 503 | [`CpuComputeForbidden`](../../../onesmcp_embeddings_linux/engine.py:48) → [`server.py:135-136`](../../../onesmcp_embeddings_linux/server.py:135) | дождаться видеокарты либо добавить заголовок `x-onesmcp-compute-processor` ([`compute-processor-header.md`](./compute-processor-header.md)) |
| [`ENGINE_FAILED_CODE`](../../../onesmcp_embeddings_linux/protocol.py:19) | `engine_failed` | 500 | [`FailedError`](../../../onesmcp_embeddings_linux/engine.py:44) → [`server.py:137-138`](../../../onesmcp_embeddings_linux/server.py:137) (`/encode*`) и [`:165-166`](../../../onesmcp_embeddings_linux/server.py:165) (`/rerank`) | алерт; повтор имеет смысл только после починки службы |
| [`WARMING_UP_CODE`](../../../onesmcp_embeddings_linux/protocol.py:21) | `warming_up` | 503 | держатель замка при прогреве ([`engine.py:284-286`](../../../onesmcp_embeddings_linux/engine.py:284)) → `BusyError` → [`server.py:130-134`](../../../onesmcp_embeddings_linux/server.py:130) | повторить позже; это временное состояние старта |
| [`INDEXING_CODE`](../../../onesmcp_embeddings_linux/protocol.py:22) | `indexing` | 503 | держатель замка при `bulk=True` ([`engine.py:287`](../../../onesmcp_embeddings_linux/engine.py:287)) | повторить после конца индексации; bulk-запросы ждут замок бесконечно |
| [`SEARCH_CODE`](../../../onesmcp_embeddings_linux/protocol.py:23) | `search` | 503 | держатель обычного поиска ([`engine.py:288`](../../../onesmcp_embeddings_linux/engine.py:288)) | повторить с экспоненциальной задержкой |

Держательские коды (`warming_up`/`indexing`/`search`) — не тексты ошибок, а **идентификаторы holder'а** замка вычислений: они пишутся в `body["code"]` из `error.holder` ([`server.py:132-133`](../../../onesmcp_embeddings_linux/server.py:132), [`:161-162`](../../../onesmcp_embeddings_linux/server.py:161)).

## Валидация

Константы не валидируются. Формируемые с ними отказы проходят единственную структурную проверку на стороне сервера — dict с ключами `error` и `code` ([`protocol.py:89-90`](../../../onesmcp_embeddings_linux/protocol.py:89)); сериализация — компактный JSON `ensure_ascii=False` ([`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63)). Клиентская валидация не регламентирована: коды стабильны, но формального контракта в OpenAPI-спецификации нет.

## Жизненный цикл

1. **Импорт модуля** — значения зафиксированы.
2. **Отказ** — код попадает в тело ответа один раз при генерации; история кодов не ведётся (телеметрия считает только статусы HTTP, [`telemetry.py`](../../../onesmcp_embeddings_linux/telemetry.py:25)).
3. **Изменение** — только правка исходника; обратной совместимости кодов между версиями служба не обещает.

## Бизнес-правила и логика создания и изменения

- **Текст и код едут вместе** только у `too_much`: [`too_much()`](../../../onesmcp_embeddings_linux/protocol.py:89) возвращает готовый `{"error": reason, "code": "too_much"}`, а маршрут пересылает его как есть при условии, что dict содержит **оба** ключа ([`server.py:110-112`](../../../onesmcp_embeddings_linux/server.py:110), [`:142-144`](../../../onesmcp_embeddings_linux/server.py:142)).
- **Держательские коды — это `BusyError.holder`**: текст берётся из [`_BUSY_MESSAGES`](../../../onesmcp_embeddings_linux/engine.py:25) («Модель поиска ещё поднимается, повторите запрос.» / «Служба эмбеддингов занята расчётом индекса, повторите запрос.» / «Модель поиска занята соседним запросом, повторите запрос.»), код — из `holder` ([`engine.py:279-283`](../../../onesmcp_embeddings_linux/engine.py:279)).
- **`gpu_required`** поднимается в [`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308) при `gpu_required=true` + устройство `cpu` + отсутствие разрешающего заголовка; текст — [`CPU_COMPUTE_FORBIDDEN_MESSAGE`](../../../onesmcp_embeddings_linux/protocol.py:25).
- **`engine_failed`** — финальный код для всего, что не `BusyError`/`CpuComputeForbidden`: [`_translated`](../../../onesmcp_embeddings_linux/engine.py:296) переводит любую внутреннюю ошибку в `FailedError` с текстом [`_explain`](../../../onesmcp_embeddings_linux/engine.py:541) (недостающие веса → `MODEL_FILES_MISSING_MESSAGE`, иначе «Расчёт векторов упал внутри службы: {тип}»).
- **Отказы без кода**: плохой JSON на native-маршрутах ([`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104)), 404 «не найдено» ([`:88`](../../../onesmcp_embeddings_linux/server.py:88), [`:103`](../../../onesmcp_embeddings_linux/server.py:103)) и сбой разжатия gzip ([`server.py:145-147`](../../../onesmcp_embeddings_linux/server.py:145)) — только `error`, без `code`.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | форма `{"error", "code"}`, куда попадают эти значения | коды → отказ |
| [`ProtocolLimits`](./protocol-limits.md) | источник причин для `too_much` | лимиты → коды |
| [`BusyError`](../engine/busy-error.md) | `holder` = `warming_up`/`indexing`/`search` | движок → коды |
| [`CpuComputeForbidden`](../engine/cpu-compute-forbidden.md) | носитель кода `gpu_required` | движок → коды |
| [`FailedError`](../engine/failed-error.md) | носитель кода `engine_failed` | движок → коды |
| [`_Handler`](../../../onesmcp_embeddings_linux/server.py:43) | раскладывает исключения по HTTP-статусам | сервер → коды |
| [`ComputeProcessorHeader`](./compute-processor-header.md) | заголовок, снимающий `gpu_required` | заголовок → код |

## Примеры использования

Разбор отказа в клиенте:

```python
import urllib.request, urllib.error, json

try:
    with urllib.request.urlopen("http://127.0.0.1:60174/encode",
                                data=payload, timeout=60) as resp:
        vectors = json.load(resp)["vectors"]
except urllib.error.HTTPError as err:
    body = json.load(err)
    code = body.get("code")
    if code in {"warming_up", "indexing", "search"}:
        retry_later()          # 503, повторить с задержкой
    elif code == "too_much":
        repack_smaller()       # 400, дробить пакет
    elif code == "gpu_required":
        wait_gpu_or_send_header()
    else:
        alert(body["error"])   # engine_failed или отказ без кода
```

Ожидаемые тела зондов ([`selftest.py:43-46`](../../../scripts/selftest.py:43)):

```json
{"error": "в одном запросе 2049 текстов, предел — 2048: нарежьте работу порциями", "code": "too_much"}
{"error": "плохой JSON-запрос"}
```

## Известные ограничения и ловушки

- **503 без `code` возможен**: `holder` читается из `self._holder` уже после проигранного `acquire` ([`engine.py:279-283`](../../../onesmcp_embeddings_linux/engine.py:279)); в гонке держатель может смениться на `None`, и тогда [`server.py:132-133`](../../../onesmcp_embeddings_linux/server.py:132) не добавит поле `code`. Клиент обязан tolerate 503 без кода.
- **`gpu_required` не действует на `/rerank`**: [`_rerank`](../../../onesmcp_embeddings_linux/server.py:140) не перехватывает `CpuComputeForbidden`, а [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:337) не вызывает `_check_cpu` — переоценка на CPU выполнится молча.
- **`engine_failed` на `/rerank` не означает смерть эмбеддера**: при сбое reranker'а [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:444) возвращает `(None, False)` без исключения; 500 приходит только от замка/загрузки внутри `_gpu`.
- **У `too_much` два носителя статуса**: из `read_raw`/`body_json` он уходит через passthrough 400 ([`server.py:110-111`](../../../onesmcp_embeddings_linux/server.py:110)), из `too_many` — явным `send_json(400, ...)` ([`:116`](../../../onesmcp_embeddings_linux/server.py:116)); форма одинаковая.
- **Коды OpenAI-маршрута другие**: `/v1/embeddings` отдаёт вложенный `{"error": {message, type, param, code}}` ([`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252)) и не использует эти константы.

## Рекомендации по интеграции

- Ветвитесь по `code`, а не по тексту: русские `error`-строки могут меняться, коды — точка согласования.
- Для 503 с `warming_up`/`indexing`/`search` используйте повтор с экспоненциальной задержкой и таймаут запроса ≥ 60 с ([`README.md:179`](../../../README.md:179)); перед боевым трафиком дождитесь конца прогрева по `busy_with` в [`/stats`](../../../onesmcp_embeddings_linux/server.py:75).
- Трактуйте отсутствие `code` при 503 как «занято» (тот же `BusyError`, потерявший holder), при 400 — как «плохой JSON».
- Не кэшируйте `gpu_required` как фатальный: он проходит, как только служба увидит CUDA, либо когда запрос понесёт разрешающий заголовок.

## Открытые вопросы

- Не добавить ли `code` в 404 и в «плохой JSON-запрос» native-маршрутов ([`server.py:88`](../../../onesmcp_embeddings_linux/server.py:88), [`:104-105`](../../../onesmcp_embeddings_linux/server.py:104)) — сейчас клиенты различают их только статусом?
- Стоит ли зафиксировать коды публичным контрактом (OpenAPI/таблица в README), раз на них завязано поведение ретраев?

## См. также

- [./protocol-error-response.md](./protocol-error-response.md) — форма отказа и таблица статусов.
- [./protocol-limits.md](./protocol-limits.md) — лимиты, рождающие `too_much`.
- [../engine/busy-error.md](../engine/busy-error.md) — `BusyError` и holder'ы держательских кодов.
- [../engine/cpu-compute-forbidden.md](../engine/cpu-compute-forbidden.md) — путь возникновения `gpu_required`.
- [./compute-processor-header.md](./compute-processor-header.md) — как клиентом снять `gpu_required`.
- [../../README.md](../../README.md) — глоссарий (Отказ, Holder, Замок вычислений).
