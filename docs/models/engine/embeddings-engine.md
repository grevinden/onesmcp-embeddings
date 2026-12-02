# EmbeddingsEngine

> **Категория:** гибрид · **Слой:** движок · **Исходник:** [`EmbeddingsEngine`](../../../onesmcp_embeddings_linux/engine.py:126)

## Назначение

Единственный вычислитель службы: держит одну модель bge-m3 (`BGEM3FlagModel`) и один кросс-энкодер ([`_CrossEncoder`](../../../onesmcp_embeddings_linux/engine.py:69)) на процесс, сериализует все расчёты через единый замок вычислений и переводит внутренние ML-исключения в доменные ([`BusyError`](../../../onesmcp_embeddings_linux/engine.py:38), [`FailedError`](../../../onesmcp_embeddings_linux/engine.py:44), [`CpuComputeForbidden`](../../../onesmcp_embeddings_linux/engine.py:48)). Без него HTTP-слой не знает ни GPU, ни весов: вся тяжёлая логика — здесь, а [`server.py`](../../../onesmcp_embeddings_linux/server.py) только раскладывает исключения по HTTP-статусам.

## Область применения

Экземпляр создаётся ровно один раз в [`build_server`](../../../onesmcp_embeddings_linux/server.py:238) и разделяется всеми потоками HTTP ([`ThreadingHTTPServer` + `daemon_threads`](../../../onesmcp_embeddings_linux/server.py:243)). Вызывается из трёх маршрутов: [`_encode`](../../../onesmcp_embeddings_linux/server.py:108) → [`encode`](../../../onesmcp_embeddings_linux/engine.py:357)/[`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:382), [`_rerank`](../../../onesmcp_embeddings_linux/server.py:140) → [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:413), [`_openai_embeddings`](../../../onesmcp_embeddings_linux/server.py:177) → [`encode`](../../../onesmcp_embeddings_linux/engine.py:357) с фиксированным `batch_size=64`. Отдельный поток `warm-up` ([`server.py:254`](../../../onesmcp_embeddings_linux/server.py:254)) вызывает [`warm_up`](../../../onesmcp_embeddings_linux/engine.py:520). В тестах движок собирается напрямую ([`test_engine.py:76`](../../../tests/test_engine.py:76)).

## Атрибуты

Всё состояние объявляется в [`__init__`](../../../onesmcp_embeddings_linux/engine.py:127); публичных сеттеров нет — поля меняются только методами движка внутри его потоков.

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`settings`](../../../onesmcp_embeddings_linux/engine.py:128) | [`Settings`](../config-runtime/settings.md) | всегда | аргумент конструктора | любой экземпляр | неизменяемый (`frozen`) | конфигурация: модели, устройство, лимиты |
| [`_lock`](../../../onesmcp_embeddings_linux/engine.py:129) | `threading.Lock` | всегда | новая | — | **единый замок вычислений**: один расчёт на GPU одновременно | захватывается в [`_gpu`](../../../onesmcp_embeddings_linux/engine.py:261) |
| [`_init_lock`](../../../onesmcp_embeddings_linux/engine.py:130) | `threading.Lock` | всегда | новая | — | не вложен в `_lock` для моделей; separate от `_download_lock` | двойная проверка при ленивой загрузке моделей |
| [`_holder`](../../../onesmcp_embeddings_linux/engine.py:131) | `str \| None` | всегда | `None` | `warming_up` / `indexing` / `search` / `None` | пишется только держателем `_lock`; вне замка может «устареть» на чтение | кто сейчас занимает замок; попадает в `busy_with` снимка |
| [`_model_used`](../../../onesmcp_embeddings_linux/engine.py:132) | `bool` | всегда | `False` | `False` → `True` | сброса обратно нет | хотя бы один успешный `encode*`; в `model_loaded` |
| [`_rerank_used`](../../../onesmcp_embeddings_linux/engine.py:133) | `bool` | всегда | `False` | `False` → `True` | сброса нет | хотя бы один успешный `rerank_many`; в `reranker_loaded` |
| [`_model_error`](../../../onesmcp_embeddings_linux/engine.py:134) | `str \| None` | всегда | `None` | текст [`_explain`](../../../onesmcp_embeddings_linux/engine.py:541) или `None` | пишется только при `marks_model=True`; очищается успехом ([`:379`](../../../onesmcp_embeddings_linux/engine.py:379)) | последняя расшифрованная ошибка модели; в `model_error` |
| [`_embedder`](../../../onesmcp_embeddings_linux/engine.py:135) | `Any` (`BGEM3FlagModel`) | всегда | `None` | `None` / загруженная модель | создаётся однократно под `_init_lock` | лениво загружаемый эмбеддер |
| [`_reranker`](../../../onesmcp_embeddings_linux/engine.py:136) | [`_CrossEncoder`](../../../onesmcp_embeddings_linux/engine.py:69) \| `None` | всегда | `None` | `None` / загруженный кросс-энкодер | создаётся однократно под `_init_lock` | лениво загружаемый переоценщик |
| [`_reranker_failed`](../../../onesmcp_embeddings_linux/engine.py:137) | `bool` | всегда | `False` | `False` → `True` | **липкий флаг**: сброса нет до перезапуска | кросс-энкодер сломался — больше не пробуем ([`:423`](../../../onesmcp_embeddings_linux/engine.py:423), [`:446`](../../../onesmcp_embeddings_linux/engine.py:446)) |
| [`_device`](../../../onesmcp_embeddings_linux/engine.py:138) | `str` | всегда | `settings.device` | `cuda` / `cpu` / исходное значение | обновляется фактическим устройством при загрузке моделей ([`:334`](../../../onesmcp_embeddings_linux/engine.py:334), [`:352`](../../../onesmcp_embeddings_linux/engine.py:352)) | на чём считаем; участвует в [`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308) |
| [`_downloads`](../../../onesmcp_embeddings_linux/engine.py:139) | `dict[str, dict]` | всегда | `{}` | ключ — HF-репозиторий | доступ только под `_download_lock` | прогресс загрузки весов: repo → [`DownloadStatus`](./download-status.md) |
| [`_download_lock`](../../../onesmcp_embeddings_linux/engine.py:140) | `threading.Lock` | всегда | новая | — | независим от `_lock` (загрузка не блокирует расчёт) | защищает `_downloads` от колбэков tqdm |

## Валидация

Движок **не валидирует входные данные** — это зона ответственности протокольного слоя ([`parse_encode`](../../../onesmcp_embeddings_linux/protocol.py:183), [`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93): не более [`MAX_TEXTS = 2048`](../../../onesmcp_embeddings_linux/protocol.py:13)). Что проверяет сам движок:

- устройство — только через [`_resolve_device`](../../../onesmcp_embeddings_linux/engine.py:59): `cuda`/`auto` при доступном GPU, иначе `cpu`; отсутствие `torch` трактуется как `cpu`;
- режим кросс-энкодера — сравнения `rerank_mode == "off"` / `== "auto"` ([`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:337)); любое значение, отличное от `off`, считается включённым (опечатка `autoo` заставит грузить кросс-энкодер);
- длины текстов, размер батча, заголовки — не проверяются: некорректное уйдёт внутрь `BGEM3FlagModel` и будет переведено в `FailedError`.

## Жизненный цикл

1. **Создание** — [`EmbeddingsEngine(settings)`](../../../onesmcp_embeddings_linux/engine.py:127) в [`build_server`](../../../onesmcp_embeddings_linux/server.py:240): моделей ещё нет, замок свободен, `_downloads` пуст. Служба уже принимает HTTP — тяжёлое не делается в конструкторе.
2. **Прогрев** — поток `warm-up` ([`server.py:254`](../../../onesmcp_embeddings_linux/server.py:254)) вызывает [`warm_up`](../../../onesmcp_embeddings_linux/engine.py:520) (см. ниже).
3. **Работа** — каждый запрос проходит путь «замок → перевод ошибок → ленивая загрузка → расчёт»; параллельные запросы либо ждут, либо получают `BusyError`.
4. **Деградация** — сбой кросс-энкодера выключает его навсегда (`_reranker_failed`), сбой эмбеддера остаётся видимым в [`model_error`](../../../onesmcp_embeddings_linux/engine.py:151) до первого успеха.
5. **Уничтожение** — вместе с процессом; явной выгрузки моделей нет.

### Стартовый warm-up

[`warm_up`](../../../onesmcp_embeddings_linux/engine.py:520) состоит из трёх шагов, каждый изолирован `try/except` — отказ одного не отменяет остальные ([`CHANGELOG.md:40`](../../../CHANGELOG.md:40) — логирование с трейсбеком):

1. [`prepare_models()`](../../../onesmcp_embeddings_linux/engine.py:457) — проверка/скачивание весов в кэш HF (репозитории из [`_model_repos`](../../../onesmcp_embeddings_linux/engine.py:451): `model` плюс `rerank_model`, если `rerank_mode != "off"`); прогресс — в [`DownloadStatus`](./download-status.md).
2. [`encode(["прогрев"], batch_size=1, bulk=False, headers={}, warming=True)`](../../../onesmcp_embeddings_linux/engine.py:523) — поднимает эмбеддер и прогревает CUDA-контекст; удерживает замок с holder'ом `warming_up`.
3. Если [`_ensure_reranker()`](../../../onesmcp_embeddings_linux/engine.py:527) вернул не `None` — [`rerank_many([RerankGroup("прогрев", [("warmup", "прогрев переоценщика выдачи")])], warming=True)`](../../../onesmcp_embeddings_linux/engine.py:533).

Пока прогрев держит замок, клиентские запросы получают 503 `warming_up`; готовность — по `model_loaded`/`busy_with` в [`/stats`](../../../onesmcp_embeddings_linux/server.py:75).

## Бизнес-правила и логика создания и изменения

### Замок вычислений

[`_gpu(bulk, degradable, warming)`](../../../onesmcp_embeddings_linux/engine.py:261) — context manager поверх единственной [`_lock`](../../../onesmcp_embeddings_linux/engine.py:129): один расчёт на процесс, всегда. Режим вызова определяет бюджет ожидания и имя holder'а:

| Режим вызова | Кто зовёт | Таймаут `acquire` | Holder на время расчёта | Поведение клиента |
| --- | --- | --- | --- | --- |
| `bulk=True` | [`encode`/`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:366) при `bulk` в запросе | **бесконечно** ([`acquire()`](../../../onesmcp_embeddings_linux/engine.py:266)) | `indexing` ([`:287`](../../../onesmcp_embeddings_linux/engine.py:287)) | ждёт сколько нужно; сам является источником ожидания для остальных |
| `warming=True` | warm-up ([`:523`](../../../onesmcp_embeddings_linux/engine.py:523), [`:533`](../../../onesmcp_embeddings_linux/engine.py:533)) | 15 с ([`:269`](../../../onesmcp_embeddings_linux/engine.py:269)) | `warming_up` ([`:285`](../../../onesmcp_embeddings_linux/engine.py:285)) | — (внутренний режим) |
| `degradable=True` (не warming) | [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:428) при `warming=False` | 1 с ([`:272`](../../../onesmcp_embeddings_linux/engine.py:272)) | `search` | переоценка — украшение: 503 здесь для клиента привычнее, чем задержка выдачи |
| обычный (`bulk=False`) | [`encode`](../../../onesmcp_embeddings_linux/engine.py:366) c `bulk=False`, [`/v1/embeddings`](../../../onesmcp_embeddings_linux/server.py:192) | 15 с, если текущий holder — `warming_up`, иначе 1 с ([`:275-278`](../../../onesmcp_embeddings_linux/engine.py:275)) | `search` ([`:289`](../../../onesmcp_embeddings_linux/engine.py:289)) | ждать дольше только во время прогрева |

Просрочка `acquire` → [`BusyError`](../../../onesmcp_embeddings_linux/engine.py:279) с сообщением из [`_BUSY_MESSAGES`](../../../onesmcp_embeddings_linux/engine.py:25) по holder'у (детали — в [`busy-error.md`](./busy-error.md)). В `finally` holder сбрасывается и замок освобождается ([`:292-294`](../../../onesmcp_embeddings_linux/engine.py:292)).

### Пайплайны

- **[`encode(texts, batch_size, bulk, headers, warming)`](../../../onesmcp_embeddings_linux/engine.py:357)** → `list[list[float]]`: `_gpu(bulk, warming)` → [`_translated()`](../../../onesmcp_embeddings_linux/engine.py:367) → [`_ensure_embedder(headers)`](../../../onesmcp_embeddings_linux/engine.py:318) → `BGEM3FlagModel.encode(..., return_dense=True, return_sparse=False, return_colbert_vecs=False)` ([`:369-376`](../../../onesmcp_embeddings_linux/engine.py:369)) → `result["dense_vecs"]` в `list[float]` ([`:377`](../../../onesmcp_embeddings_linux/engine.py:377)). Успех выставляет `_model_used=True` и очищает `_model_error` ([`:378-379`](../../../onesmcp_embeddings_linux/engine.py:378)).
- **[`encode_hybrid(texts, batch_size, bulk, headers)`](../../../onesmcp_embeddings_linux/engine.py:382)** → `list[`HybridVector`]`: тот же путь, но `_gpu(bulk=bulk)` **без параметра warming** ([`:390`](../../../onesmcp_embeddings_linux/engine.py:390)) и `return_sparse=True`; из `zip(result["dense_vecs"], result["lexical_weights"])` собирается [`HybridVector`](../../../onesmcp_embeddings_linux/engine.py:401): ключи словаря лексических весов → `sparse_indices`, значения → `sparse_values` ([`:404-405`](../../../onesmcp_embeddings_linux/engine.py:404)).
- **[`rerank_many(groups, warming)`](../../../onesmcp_embeddings_linux/engine.py:413)** → `tuple[list[dict[str, float]] | None, bool]`: сначала [`_ensure_reranker()`](../../../onesmcp_embeddings_linux/engine.py:420) — **вне замка**; исключение подготовки логируется `не удалось подготовить реранкер` ([`:422`](../../../onesmcp_embeddings_linux/engine.py:422)), флаг `_reranker_failed=True` и `(None, False)` (тест [`test_engine.py:59-72`](../../../tests/test_engine.py:59)); `None` кросс-энкодер → `(None, False)` ([`:425-426`](../../../onesmcp_embeddings_linux/engine.py:425)). Внутри `_gpu(bulk=False, degradable=not warming, warming=warming)` и `_translated(marks_model=False)` для каждой [`RerankGroup`](../protocol/rerank-group.md): пары `[query, text]` → [`compute_score`](../../../onesmcp_embeddings_linux/engine.py:103) → `{candidate_id: score}` ([`:438-443`](../../../onesmcp_embeddings_linux/engine.py:438)). `FailedError` внутри расчёта **не долетает до HTTP**: логируется `реранкинг недоступен`, `_reranker_failed=True`, `(None, False)` ([`:444-447`](../../../onesmcp_embeddings_linux/engine.py:444)). Успех → `({candidate_id: score}, True)` и `_rerank_used=True` ([`:448-449`](../../../onesmcp_embeddings_linux/engine.py:448)).

### Ленивая инициализация

- **[`_ensure_embedder(headers)`](../../../onesmcp_embeddings_linux/engine.py:317)**: сначала [`_check_cpu(headers)`](../../../onesmcp_embeddings_linux/engine.py:318) (запрет CPU-расчёта — до любой загрузки), затем двойная проверка под `_init_lock`: `BGEM3FlagModel(settings.model, devices=device, use_fp16=fp16 and cuda, query_max_length=max_tokens, passage_max_length=max_tokens)` ([`:327-333`](../../../onesmcp_embeddings_linux/engine.py:327)); `_device` перезаписывается фактическим ([`:334`](../../../onesmcp_embeddings_linux/engine.py:334)).
- **[`_ensure_reranker()`](../../../onesmcp_embeddings_linux/engine.py:337)**: `rerank_mode == "off"` или `_reranker_failed` → `None` ([`:338-339`](../../../onesmcp_embeddings_linux/engine.py:338)); уже загружен → кэш; `rerank_mode == "auto"` и устройство не `cuda` → `None` ([`:345-346`](../../../onesmcp_embeddings_linux/engine.py:345)); иначе [`_CrossEncoder(rerank_model, device, fp16)`](../../../onesmcp_embeddings_linux/engine.py:347) и `log.info("реранкер загружен: ...")`. **`_check_cpu` здесь не вызывается** — см. «Известные ограничения».

### Трансляция ошибок

- **[`_translated(marks_model=True)`](../../../onesmcp_embeddings_linux/engine.py:296)**: `BusyError`/`CpuComputeForbidden` проходят как есть ([`:300-301`](../../../onesmcp_embeddings_linux/engine.py:300)); любое прочее исключение → текст [`_explain(error)`](../../../onesmcp_embeddings_linux/engine.py:541), при `marks_model=True` пишется в `_model_error` ([`:304-305`](../../../onesmcp_embeddings_linux/engine.py:304)) и бросается `FailedError(explained)` ([`:306`](../../../onesmcp_embeddings_linux/engine.py:306)). `rerank_many` зовёт с `marks_model=False` — падение кросс-энкодера не пачкает `model_error` эмбеддера.
- **[`_explain`](../../../onesmcp_embeddings_linux/engine.py:541)**: маркеры `"offline mode"`, `"local_files_only"`, `"cached files"`, `"entrynotfound"` в тексте (lowercase) или тип `LocalEntryNotFoundError`/`EntryNotFoundError` → [`MODEL_FILES_MISSING_MESSAGE`](../../../onesmcp_embeddings_linux/engine.py:32); иначе «Расчёт векторов упал внутри службы: {тип исключения}.». Подробности — в [`failed-error.md`](./failed-error.md).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`Settings`](../config-runtime/settings.md) | конфигурация: модели, `device`, `max_tokens`, `gpu_required`, `auto_download` | конфигурация → движок |
| [`HybridVector`](./hybrid-vector.md) | результат `encode_hybrid` | движок → данные |
| [`_CrossEncoder`](./cross-encoder.md) | обёртка reranker'а для `rerank_many` | движок → модель |
| [`EngineSnapshot`](./engine-snapshot.md) | снимок состояния из `snapshot()` | движок → данные |
| [`DownloadStatus`](./download-status.md) | прогресс загрузки весов в `_downloads` | движок → данные |
| [`GpuMemorySnapshot`](./gpu-memory-snapshot.md) | VRAM-блок снимка из `_gpu_memory()` | движок → данные |
| [`BusyError`](./busy-error.md) / [`FailedError`](./failed-error.md) / [`CpuComputeForbidden`](./cpu-compute-forbidden.md) | доменные исключения, которые генерирует движок | движок → протокол |
| [`RerankGroup`](../protocol/rerank-group.md) | вход `rerank_many` | протокол → движок |
| [`ModelFileFilters`](../model-files/model-file-filters.md) | `snapshot_kwargs(repo)` — фильтры файлов в `prepare_models` | файлы → движок |
| [`MetricsPayload`](../telemetry-ops/metrics-payload.md) | `snapshot()` встраивается в `stats` ответа `/metrics` | движок → телеметрия |

## Примеры использования

Вызов из HTTP-слоя (плотные векторы, поисковый режим — [`server.py:125-127`](../../../onesmcp_embeddings_linux/server.py:125)):

```python
vectors = engine.encode(
    texts, batch_size=batch_size, bulk=False, headers=self.headers
)
```

Индексация в фоне (`bulk=True` — бесконечное ожидание замка, [`README.md:180`](../../../README.md:180)):

```bash
curl -s -X POST http://127.0.0.1:60174/encode \
  -d '{"texts": ["Справка. Как работает подключение к серверу"], "bulk": true}'
```

Гибридный ответ ([`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:382), сверка эталоном — [`scripts/verify.py`](../../../scripts/verify.py)):

```json
{"vectors": [{"dense": [0.0137, -0.0452], "sparse_indices": [101, 8162], "sparse_values": [2.3125, 1.8906]}]}
```

Лог прогрева при старте:

```text
INFO onesmcp_embeddings_linux: проверяю/скачиваю BAAI/bge-m3 в кэш Hugging Face
INFO onesmcp_embeddings_linux: модель BAAI/bge-m3 уже есть в локальном кэше: /home/user/.cache/huggingface/hub/models--BAAI--bge-m3
INFO onesmcp_embeddings_linux: реранкер загружен: BAAI/bge-reranker-v2-m3 на cuda
```

## Известные ограничения и ловушки

- **`gpu_required` не гейтит кросс-энкодер**: [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:337) не вызывает [`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308) (в отличие от [`_ensure_embedder`](../../../onesmcp_embeddings_linux/engine.py:318)), а [`_rerank`](../../../onesmcp_embeddings_linux/server.py:140) вообще не перехватывает `CpuComputeForbidden` — переоценка на CPU выполнится молча даже при `gpu_required=True` (см. также [`error-codes.md:91`](../protocol/error-codes.md:91)).
- **Дубли `candidate_id` схлопываются**: `{candidate_id: score}` в [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:438-443) — dict; при повторяющихся id в группе победит последний, а клиент потеряет элемент.
- **`embeddings_busy` всегда `None`**: поле снимка зарезервировано ([`:152`](../../../onesmcp_embeddings_linux/engine.py:152)) и никогда не заполняется — не стройте на нём логику.
- **`tools: {}` — MCP-наследие**: пустой dict в [`snapshot()`](../../../onesmcp_embeddings_linux/engine.py:145) для совместимости со старым MCP-контрактом, реальных инструментов нет.
- **Гонка освобождения замка**: `holder` читается уже после проигранного `acquire` ([`:279-283`](../../../onesmcp_embeddings_linux/engine.py:279)) — держатель мог успеть сброситься, и 503 уйдёт без `code` ([`server.py:132-133`](../../../onesmcp_embeddings_linux/server.py:132)).
- **`_reranker_failed` липкий**: один сбой отключает кросс-энкодер до перезапуска процесса ([`:423`](../../../onesmcp_embeddings_linux/engine.py:423), [`:446`](../../../onesmcp_embeddings_linux/engine.py:446)); временный сбой CUDA на кросс-энкодере убивает его навсегда.
- **`_holder` — единственное значение**: при `bulk`-расчёте он один на всех ожидающих; снимок показывает текущего, а не очередь.

## Рекомендации по интеграции

- Массовую индексацию гоняйте `bulk=true` и держите очередь на стороне клиента: параллельно с ней поисковые запросы будут получать 503 `indexing` ([`README.md:180`](../../../README.md:180)).
- Таймаут клиента — от 60 с, ретраи 503 с экспоненциальной задержкой ([`README.md:179`](../../../README.md:179)); перед боевым трафиком дождитесь `model_loaded: true` и `busy_with: null` в [`/stats`](../../../onesmcp_embeddings_linux/server.py:75).
- Считайте кросс-энкодер опциональным: `available: false` в ответе `/rerank` ([`server.py:169-174`](../../../onesmcp_embeddings_linux/server.py:169)) — штатная деградация, а не авария; чинится перезапуском.
- Не поднимайте алерт по `model_error` мгновенно: он очищается следующим успехом ([`:379`](../../../onesmcp_embeddings_linux/engine.py:379)); алерт — на серию 500 `engine_failed`.

## Открытые вопросы

- Нужно ли чистить `_reranker_failed` по таймеру (полустойкий сброс), чтобы временные сбои CUDA не отключали переоценку до перезапуска?
- Не пора ли удалить мёртвые поля `tools` и `embeddings_busy` из снимка, если старые MCP-клиенты больше не поддерживаются?
- Стоит ли вызывать `_check_cpu` в `_ensure_reranker` ради консистентности с `gpu_required` (сейчас — осознанная дыра, зафиксированная в карточке)?

## См. также

- [`./hybrid-vector.md`](./hybrid-vector.md) — результат `encode_hybrid`.
- [`./cross-encoder.md`](./cross-encoder.md) — обёртка reranker'а.
- [`./engine-snapshot.md`](./engine-snapshot.md) — снимок состояния для `/stats` и `/metrics`.
- [`./busy-error.md`](./busy-error.md) — замок, holder'ы и 503.
- [`../protocol/error-codes.md`](../protocol/error-codes.md) — реестр кодов отказов.
- [`../../README.md`](../../README.md) — обзор архитектуры и реестр моделей.
