# _CrossEncoder

> **Категория:** бизнес · **Слой:** движок · **Исходник:** [`_CrossEncoder`](../../../onesmcp_embeddings_linux/engine.py:69)

## Назначение

Прямая обвязка `transformers` поверх `AutoModelForSequenceClassification`: принимает пары `[query, text]` и возвращает оценку релевантности 0..1 — логит классификатора, пропущенный через sigmoid ([`:123`](../../../onesmcp_embeddings_linux/engine.py:123)). Написана вручную, потому что `FlagEmbedding.CrossEncoder` тянет приватные API токенизатора, которые transformers v5 удалил ([`CHANGELOG.md:40`](../../../CHANGELOG.md:40)); docstring класса фиксирует это решение ([`:70-76`](../../../onesmcp_embeddings_linux/engine.py:70)).

## Область применения

Один экземпляр живёт в [`EmbeddingsEngine._reranker`](../../../onesmcp_embeddings_linux/engine.py:136) и создаётся лениво в [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:347-351) при `rerank_mode != "off"`. Единственный потребитель — [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:433-437), вызывающий [`compute_score`](../../../onesmcp_embeddings_linux/engine.py:103) для каждой [`RerankGroup`](../protocol/rerank-group.md) под замком вычислений. HTTP-слой про этот класс ничего не знает: наружу выходят только словари `{candidate_id: score}`.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`tokenizer`](../../../onesmcp_embeddings_linux/engine.py:81) | `AutoTokenizer` | всегда | `from_pretrained(model_name)` | токенизатор rerank-модели | всегда «быстрый» (rust) | собирает пары `[query, text]` в [`_pair`](../../../onesmcp_embeddings_linux/engine.py:89) |
| [`model`](../../../onesmcp_embeddings_linux/engine.py:82) | `AutoModelForSequenceClassification` | всегда | `from_pretrained(model_name)` | — | `.to(device)` ([`:83`](../../../onesmcp_embeddings_linux/engine.py:83)), `.eval()` ([`:84`](../../../onesmcp_embeddings_linux/engine.py:84)), `.half()` только при `fp16` и cuda ([`:85-86`](../../../onesmcp_embeddings_linux/engine.py:85)) | классификатор с одним логом на пару |
| [`device`](../../../onesmcp_embeddings_linux/engine.py:87) | `str` | всегда | аргумент конструктора | `cuda` / `cpu` | фиксируется при создании | куда кладутся тензоры батча ([`:117`](../../../onesmcp_embeddings_linux/engine.py:117)) |

Аргументы конструктора — `model_name`, `device`, `fp16` ([`:78`](../../../onesmcp_embeddings_linux/engine.py:78)) — приходят из [`Settings.rerank_model / device / fp16`](../config-runtime/settings.md) в [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:347-351).

## Валидация

Класс не валидирует ничего: пустые пары, нулевой `batch_size` и прочее не проверяются. Единственные защитные приведения — `current_batch = max(1, batch_size)` ([`:111`](../../../onesmcp_embeddings_linux/engine.py:111)) и финальный `float(value)` ([`:123`](../../../onesmcp_embeddings_linux/engine.py:123)). Некорректный вход уйдёт внутрь модели и будет переведён в [`FailedError`](./failed-error.md) контекстным менеджером [`_translated`](../../../onesmcp_embeddings_linux/engine.py:296) вызывающего кода.

## Жизненный цикл

1. **Создание** — [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:347) под `_init_lock`: загрузка токенизатора и классификатора из кэша HF; веса фильтруются при скачивании ([`model-file-filters.md`](../model-files/model-file-filters.md)).
2. **Использование** — каждый [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:413) вызывает `compute_score` по очереди на группу; параллельно с `encode` расчёт невозможен (единый замок).
3. **Смерть** — сбой подготовки или расчёта ставит движку липкий `_reranker_failed` ([`:423`](../../../onesmcp_embeddings_linux/engine.py:423), [`:446`](../../../onesmcp_embeddings_linux/engine.py:446)): экземпляр больше не создаётся и не используется до перезапуска процесса.

## Бизнес-правила и логика создания и изменения

- **Пара без приватных API** — [`_pair`](../../../onesmcp_embeddings_linux/engine.py:89-101) зовёт `tokenizer(query, text, add_special_tokens=True, truncation=True, max_length=max_length)`; это замена удалённым в transformers v5 `build_inputs_with_special_tokens`/`create_token_type_ids_from_sequences` ([`CHANGELOG.md:40`](../../../CHANGELOG.md:40)). Тест [`test_engine.py:25-36`](../../../tests/test_engine.py:25) фиксирует ровно этот набор kwargs.
- **`token_type_ids` — только если токенизатор их вернул непустыми** ([`:98-100`](../../../onesmcp_embeddings_linux/engine.py:98)): у XLM-R (семейство bge-reranker) их нет, и просить их у `pad` нельзя; тест [`test_engine.py:39-45`](../../../tests/test_engine.py:39) проверяет сквозную передачу, когда они есть.
- **Сортировка батчей по убыванию длины** ([`:109`](../../../onesmcp_embeddings_linux/engine.py:109)): длинные пары уходят первыми, padding в остальных батчах минимален; порядок результатов восстанавливается через массив `scores` с исходными индексами ([`:110`](../../../onesmcp_embeddings_linux/engine.py:110), [`:121-122`](../../../onesmcp_embeddings_linux/engine.py:121)).
- **Padding и перенос** — `tokenizer.pad(..., padding=True, return_tensors="pt")` ([`:114-116`](../../../onesmcp_embeddings_linux/engine.py:114)), затем `.to(self.device)` каждого тензора ([`:117`](../../../onesmcp_embeddings_linux/engine.py:117)).
- **Инференс без градиентов** — `torch.no_grad()` ([`:118`](../../../onesmcp_embeddings_linux/engine.py:118)); логит берётся как `logits.view(-1).float()` ([`:119`](../../../onesmcp_embeddings_linux/engine.py:119)) — у модели одна выходная голова.
- **Sigmoid** — `1.0 / (1.0 + math.exp(-value))` ([`:123`](../../../onesmcp_embeddings_linux/engine.py:123)): оценки сопоставимы между группами и лежат в (0, 1).
- **`max_length` и `batch_size` задаёт вызывающий** — из [`Settings.rerank_max_length / rerank_batch`](../config-runtime/settings.md) ([`engine.py:435-436`](../../../onesmcp_embeddings_linux/engine.py:435)); по умолчанию 1024 на пару ([`README.md:187`](../../../README.md:187)).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EmbeddingsEngine`](./embeddings-engine.md) | создаёт в `_ensure_reranker`, зовёт из `rerank_many` | движок → модель |
| [`RerankGroup`](../protocol/rerank-group.md) | источник пар `[query, text]` | протокол → модель |
| [`Settings`](../config-runtime/settings.md) | `rerank_model`, `device`, `fp16`, `rerank_max_length`, `rerank_batch` | конфигурация → модель |
| [`ModelFileFilters`](../model-files/model-file-filters.md) | фильтры скачивания весов reranker'а | файлы → модель |
| [`FailedError`](./failed-error.md) | во что превращается сбой расчёта (через `_translated`) | модель → протокол |

## Примеры использования

Вызов из движка ([`engine.py:432-437`](../../../onesmcp_embeddings_linux/engine.py:432)):

```python
pairs = [[group.query, text] for _, text in group.candidates]
values = reranker.compute_score(
    pairs, max_length=self.settings.rerank_max_length, batch_size=self.settings.rerank_batch
)
```

Оценка группы «как работает подключение» — логиты до sigmoid могли быть `[-1.2, 3.4]`, на выходе:

```json
{"doc-17": 0.2315, "doc-42": 0.9677}
```

Лог успешной загрузки ([`engine.py:353`](../../../onesmcp_embeddings_linux/engine.py:353)):

```text
INFO onesmcp_embeddings_linux: реранкер загружен: BAAI/bge-reranker-v2-m3 на cuda
```

## Известные ограничения и ловушки

- **Sigmoid скрывает «сырую» уверенность**: два текста с логитами 3.4 и 3.5 дадут почти равные оценки; для жёстких порогов сырой логит недоступен — интерфейс отдаёт только 0..1.
- **`fp16` только с cuda** ([`:85-86`](../../../onesmcp_embeddings_linux/engine.py:85)): на CPU модель остаётся в fp32 — память и скорость отличаются от ожиданий, выставленных настройкой `fp16=True`.
- **Токенизация идёт в python-цикле по одной паре** ([`:108`](../../../onesmcp_embeddings_linux/engine.py:108)): на тысячах кандидатов узкое место — процессор, а не GPU.
- **`_check_cpu` не вызывается**: при `gpu_required=True` кросс-энкодер на CPU загрузится и будет считать молча ([`error-codes.md:91`](../protocol/error-codes.md:91)) — гейт действует только на эмбеддер.
- **Липкая смерть**: `FailedError` в `compute_score` → `_reranker_failed=True` навсегда ([`:444-447`](../../../onesmcp_embeddings_linux/engine.py:444)); временная OOM убивает переоценку до перезапуска.
- **Пустой список пар** — `compute_score([])` вернёт `[]` без обращения к модели; `zip` в [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:441) при этом схлопнет дубли `candidate_id`.

## Рекомендации по интеграции

- Держите `rerank_max_length` = 1024 ([`README.md:187`](../../../README.md:187)): увеличение линейно раздувает время группы, уменьшение — тихо обрезает хвосты длинных документов.
- Оценки используйте для сортировки внутри запроса, а не как абсолютную меру релевантности между запросами: sigmoid калиброван только порядком.
- Считайте `available: false` штатным состоянием ([`server.py:169-174`](../../../onesmcp_embeddings_linux/server.py:169)): выдача без переоценки лучше ошибки, а чинится только перезапуском службы.
- При апгрейде transformers прогоняйте [`tests/test_engine.py:25-45`](../../../tests/test_engine.py:25) — они сторожат контракт `_pair` с публичным API токенизатора.

## Открытые вопросы

- Нужна ли опция отключения sigmoid (отдача сырых логитов) для клиентов со своими порогами?
- Стоит ли токенизировать все пары одним вызовом (batch-токенизация transformers) ради скорости на больших группах?
- Не пора ли предусмотреть сброс `_reranker_failed` по таймеру — сейчас это осознанная, но жёсткая деградация?

## См. также

- [`./embeddings-engine.md`](./embeddings-engine.md) — владелец экземпляра и `rerank_many`.
- [`../protocol/rerank-group.md`](../protocol/rerank-group.md) — входные группы пар.
- [`../protocol/rerank-response.md`](../protocol/rerank-response.md) — чем оценки становятся в HTTP.
- [`../config-runtime/settings.md`](../config-runtime/settings.md) — `rerank_mode`, `rerank_max_length`, `rerank_batch`.
- [`../../README.md`](../../README.md) — обзор архитектуры и реестр моделей.
