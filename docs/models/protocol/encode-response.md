# EncodeResponse

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`send_json(self, 200, {"vectors": vectors})`](../../../onesmcp_embeddings_linux/server.py:128)

## Назначение

Успешное тело ответа `POST /encode`: `{"vectors": [[float, ...], ...]}` — список плотных векторов (dense) по одному на текст запроса, в том же порядке. Это главный «товар» службы: без стабильной формы ответа невозможен ни поиск, ни сверка с эталоном.

## Область применения

Формируется в [`_encode`](../../../onesmcp_embeddings_linux/server.py:108) при `hybrid=False`: движок возвращает `vectors` из [`EmbeddingsEngine.encode`](../../../onesmcp_embeddings_linux/engine.py:357), сервер оборачивает его в dict ([`server.py:124-128`](../../../onesmcp_embeddings_linux/server.py:124)) и отправляет [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) со статусом 200 ([`:129`](../../../onesmcp_embeddings_linux/server.py:129)). Тот же код обслуживает `/encode_hybrid` только в ветке `hybrid=False` — для гибридного ответа есть отдельная модель [`EncodeHybridResponse`](./encode-hybrid-response.md). Ответ OpenAI-маршрута `/v1/embeddings` устроен иначе (`data[].embedding`, [`server.py:226-234`](../../../onesmcp_embeddings_linux/server.py:226)) и в эту модель не входит.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `vectors` | `list[list[float]]` | всегда при 200 | — | по одному вектору на элемент `texts` | порядок совпадает с запросом; при `texts: []` — `[]` | плотные векторы bge-m3 |
| `vectors[i][j]` | `float` | всегда | — | конечные числа JSON | приведены `float(...)` в движке ([`engine.py:377`](../../../onesmcp_embeddings_linux/engine.py:377)) | компонента вектора |
| размерность | — | фиксирована | `1024` | только 1024 | параметр `dimensions` игнорируется ([`README.md:172`](../../../README.md:172)) | длина каждого вектора |

## Валидация

Ответ не валидируется — он генерируется из доверенного пути. Гарантии формируются ранее:

- вход прошёл [`EncodeRequest`](./encode-request.md) и лимит `MAX_TEXTS`;
- движок вернул ровно `len(texts)` векторов (выход SentenceTransformer);
- каждое значение приведено к `float` ([`engine.py:377`](../../../onesmcp_embeddings_linux/engine.py:377)) — numpy-скаляры в JSON не попадают.

Сериализация: [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) — `json.dumps(..., ensure_ascii=False, separators=(",", ":"))`, заголовок `Content-Type: application/json; charset=utf-8`; русские тексты в отказах того же канала не экранируются.

## Жизненный цикл

1. **Расчёт** — [`encode`](../../../onesmcp_embeddings_linux/engine.py:357) под замком вычислений; после выхода векторы иммутабельны по смыслу.
2. **Упаковка** — dict `{"vectors": vectors}` живёт до записи в сокет ([`server.py:128`](../../../onesmcp_embeddings_linux/server.py:128)).
3. **Отправка** — `send_json` пишет статус, заголовки, тело; [`_record`](../../../onesmcp_embeddings_linux/protocol.py:54) фиксирует 200 в телеметрии ([`Telemetry`](../telemetry-ops/telemetry.md)).
4. **Побочный эффект статуса**: успешный расчёт выставляет `model_loaded` — `_model_used=True`, `_model_error=None` ([`engine.py:378-379`](../../../onesmcp_embeddings_linux/engine.py:378)), видимые в [`EngineSnapshot`](../engine/engine-snapshot.md).

## Бизнес-правила и логика создания и изменения

- **Плотный вектор L2-нормализован**: косинусное расстояние совпадает со скалярным произведением ([`README.md:177`](../../../README.md:177)) — клиент может не нормализовать повторно.
- **Порядок — контракт**: `vectors[i]` соответствует `texts[i]`; сортировки/фильтрации сервер не выполняет.
- **Байт-в-байт с эталоном**: сверка [`verify.py`](../../../scripts/verify.py:40) считает `maxdiff` по компонентам и требует `dense exact` ([`:43`](../../../scripts/verify.py:43), [`:44-47`](../../../scripts/verify.py:44)) — ответ обязан воспроизводиться между развёртываниями.
- **Форма ответа выбирается маршрутом, не телом запроса**: `/encode` → `{"vectors": [[...]]}` ([`server.py:124-128`](../../../onesmcp_embeddings_linux/server.py:124)), `/encode_hybrid` → объекты гибридных векторов ([`:119-123`](../../../onesmcp_embeddings_linux/server.py:119)).
- **Ошибка — не этот ответ**: при `BusyError`/`CpuComputeForbidden`/`FailedError` уходят 503/503/500 с формой [`ProtocolErrorResponse`](./protocol-error-response.md) ([`server.py:130-138`](../../../onesmcp_embeddings_linux/server.py:130)).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EncodeRequest`](./encode-request.md) | запрос, на который это ответ | запрос → ответ |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | источник `vectors` (`encode`) | движок → ответ |
| [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) | `send_json` сериализует и пишет в сокет | ответ → отправка |
| [`EncodeHybridResponse`](./encode-hybrid-response.md) | альтернативная форма для `/encode_hybrid` | соседство маршрутов |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | форма при неуспехе того же маршрута | альтернатива |
| [`Telemetry`](../telemetry-ops/telemetry.md) | учитывает 200 в статистике маршрутов | ответ → учёт |

## Примеры использования

Запрос-эталон ([`verify.py:33-35`](../../../scripts/verify.py:33)) и ожидаемая форма ответа ([`tests/fixtures/embed_reference.json`](../../../tests/fixtures/embed_reference.json)):

```json
{"vectors": [[0.0134, -0.0421, "... всего 1024 компонента ...", 0.0087]]}
```

Проверка байт-в-байт ([`verify.py:40-47`](../../../scripts/verify.py:40)):

```python
diff = max(abs(a - b) for a, b in zip(mine["vectors"][i], theirs["dense"]))
dense_equal = mine["vectors"][i] == theirs["dense"]   # dense maxdiff=0.0, dense exact=True
```

Минимальный клиент:

```bash
curl -s http://127.0.0.1:60174/encode \
  -H 'Content-Type: application/json' \
  -d '{"texts": ["Справка. Как работает подключение к серверу"], "batch_size": 8, "bulk": false}' \
  | python3 -c 'import json,sys; v=json.load(sys.stdin)["vectors"]; print(len(v), len(v[0]))'
# 1 1024
```

## Известные ограничения и ловушки

- **Размерность не обсуждается**: любые `dimensions` в теле игнорируются ([`README.md:172`](../../../README.md:172)); клиент, ожидающий 768, получит 1024 и молча.
- **`vectors` — «голые» списки без id**: соответствие текстам держится только на порядке; при параллельной нарезке пакетов сопоставляйте сами.
- **Плавающая точка через JSON**: `float` → decimal text → `float` может дать последний бит; эталонная сверка использует `maxdiff == 0` именно поэтому ([`verify.py:40`](../../../scripts/verify.py:40)).
- **Пустой запрос даёт `{"vectors": []}` без предупреждения** — отличить «текстов не было» от «тексты пустые» по ответу нельзя.
- **HTTP-статус 200 не гарантирует непустой результат**, но гарантирует отсутствие отказов движка: все они уже разобраны в 4xx/5xx ([`server.py:130-138`](../../../onesmcp_embeddings_linux/server.py:130)).

## Рекомендации по интеграции

- Считайте косинус как скалярное произведение — повторная нормализация не нужна ([`README.md:177`](../../../README.md:177)).
- Фиксируйте у себя размерность 1024 и падайте на другом значении — это сигнал подмены ML-модели на службе.
- После деплоя прогоняйте [`verify.py`](../../../scripts/verify.py:1) против `embed_reference.json`: `dense maxdiff=0.0` — критерий совместимости.
- Таймаут клиента ≥ 60 с: запрос может ждать замок вычислений ([`README.md:179`](../../../README.md:179)); 503 ретраить, форму ответа при 200 — нет.

## Открытые вопросы

- Стоит ли добавлять в ответ `model` и `dim` (как у OpenAI) для самодокументируемости, или оставить минимальную mcp_embeddings-совместимую форму?
- Нужен ли ответственный за порядок `index` в явном виде при батчинге на стороне башни?

## См. также

- [./encode-request.md](./encode-request.md) — запрос, порождающий этот ответ.
- [./encode-hybrid-response.md](./encode-hybrid-response.md) — гибридная форма ответа.
- [`send_json`](../../../onesmcp_embeddings_linux/protocol.py:63) — сериализация и телеметрия ответа.
- [../engine/embeddings-engine.md](../engine/embeddings-engine.md) — `encode`: источник векторов.
- [../../../scripts/verify.py](../../../scripts/verify.py) — эталонная сверка формы и значений.
- [../../README.md](../../README.md) — глоссарий: Плотный вектор (dense).
