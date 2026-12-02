# EngineSnapshot

> **Категория:** данные · **Слой:** движок · **Исходник:** [`EmbeddingsEngine.snapshot()`](../../../onesmcp_embeddings_linux/engine.py:143)

## Назначение

Набор ключей, описывающих движок «здесь и сейчас»: загружены ли модели, чем занят замок, какая VRAM и как идёт скачивание весов. Это не dataclass, а dict, собираемый на каждый вызов [`snapshot()`](../../../onesmcp_embeddings_linux/engine.py:143) — единый источник правды для readiness-проб, дашборда и `/metrics`. Контракт исторически унаследован от MCP-службы: поля `tools` и `embeddings_busy` — его окаменелости.

## Область применения

Снимок отдают два GET-маршрута: [`/stats`](../../../onesmcp_embeddings_linux/server.py:75-76) — чистым dict'ом, и [`/metrics`](../../../onesmcp_embeddings_linux/server.py:60-74) — вложенным в `stats` рядом с `telemetry`. Дашборд ([`DASHBOARD_HTML`](../../../onesmcp_embeddings_linux/server.py:58)) опрашивает `/metrics` и рисует отсюда устройство, занятость, VRAM и прогресс загрузки ([`CHANGELOG.md:15`](../../../CHANGELOG.md:15)). Проба готовности в systemd/Docker смотрит на [`/health`](../../../onesmcp_embeddings_linux/server.py:77) — снимок для «жив ли процесс» не нужен, он для «готов ли считать».

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`tools`](../../../onesmcp_embeddings_linux/engine.py:145) | `dict` | всегда | `{}` | только `{}` | мёртвое поле MCP-наследия | реальных инструментов нет — не использовать |
| [`model_loaded`](../../../onesmcp_embeddings_linux/engine.py:146) | `bool` | всегда | `False` | `False` / `True` | ставится один раз, обратно не сбрасывается | хотя бы один успешный `encode*` ([`:378`](../../../onesmcp_embeddings_linux/engine.py:378)) |
| [`reranker_loaded`](../../../onesmcp_embeddings_linux/engine.py:147) | `bool` | всегда | `False` | `False` / `True` | ставится один раз | хотя бы один успешный `rerank_many` ([`:448`](../../../onesmcp_embeddings_linux/engine.py:448)) |
| [`device`](../../../onesmcp_embeddings_linux/engine.py:148) | `str` | всегда | `settings.device` | `cuda` / `cpu` / исходное `auto` | до загрузки моделей показывает конфигурацию, после — факт ([`:334`](../../../onesmcp_embeddings_linux/engine.py:334)) | где физически считается |
| [`model_name`](../../../onesmcp_embeddings_linux/engine.py:149) | `str` | всегда | `settings.model` | HF repo id | константа процесса | какая dense-модель заявлена |
| [`model_parameters`](../../../onesmcp_embeddings_linux/engine.py:163) | `dict` | всегда | [`model_parameters()`](../../../onesmcp_embeddings_linux/engine.py:163) | `model`, `device`, `context_length`, `embedding_dimensions`, `fp16`, `reranker`, `rerank_mode`, `rerank_max_length`, `rerank_batch` | устройство и FP16 отражают факт загрузки | текущие параметры расчёта для дашборда и `/v1/models` |
| [`warmup_attempts`](../../../onesmcp_embeddings_linux/engine.py:152) | `int` | всегда | `0` | ≥ 0 | растёт при каждом заходе прогрева | сколько раз служба пыталась поднять модели |
| [`warmup_retry_at`](../../../onesmcp_embeddings_linux/engine.py:153) | `float \| None` | всегда | `None` | unix-время / `None` | `None`, пока прогрев идёт или уже успешен | когда будет следующая попытка после сбоя |
| [`busy_with`](../../../onesmcp_embeddings_linux/engine.py:150) | `str \| None` | всегда | `None` | `warming_up` / `indexing` / `search` / `None` | читается без замка — может устареть на миллисекунды | holder замка вычислений ([`busy-error.md`](./busy-error.md)) |
| [`model_error`](../../../onesmcp_embeddings_linux/engine.py:151) | `str \| None` | всегда | `None` | текст [`_explain`](../../../onesmcp_embeddings_linux/engine.py:541) | очищается следующим успехом ([`:379`](../../../onesmcp_embeddings_linux/engine.py:379)) | последняя ошибка эмбеддера; кросс-энкодер её не пишет (`marks_model=False`) |
| [`embeddings_busy`](../../../onesmcp_embeddings_linux/engine.py:152) | `None` | всегда | `None` | только `None` | никогда не заполняется | зарезервировано — не использовать |
| [`gpu_memory`](../../../onesmcp_embeddings_linux/engine.py:153) | [`GpuMemorySnapshot`](./gpu-memory-snapshot.md) \| `None` | всегда | вызов `_gpu_memory()` | dict байт / `None` | `None` без CUDA и при любом сбое замера ([`:237-247`](../../../onesmcp_embeddings_linux/engine.py:237)) | VRAM: free/total/allocated/reserved |
| [`download`](../../../onesmcp_embeddings_linux/engine.py:154) | `list[`[`DownloadStatus`](./download-status.md)`]` | всегда | `[]` | по элементу на репозиторий | копия под `_download_lock` ([`:158-160`](../../../onesmcp_embeddings_linux/engine.py:158)) | прогресс скачивания весов |

## Валидация

Снимок не валидируется — он конструируется из внутреннего состояния движка и по построению согласован с ним на момент вызова. Единственная «проверка» — изоляция замера VRAM: исключение в [`_gpu_memory`](../../../onesmcp_embeddings_linux/engine.py:246-247) гасится в `None`, чтобы отказ `torch.cuda` не уронил `/stats`. Значения читаются без общего замка вычислений, поэтому `busy_with` и `gpu_memory` — моментальный снимок с допустимой миллисекундной погрешностью.

## Жизненный цикл

1. **Вызов** — HTTP-поток попадает в [`/stats`](../../../onesmcp_embeddings_linux/server.py:76) или [`/metrics`](../../../onesmcp_embeddings_linux/server.py:71).
2. **Сборка** — dict создаётся заново ([`:144`](../../../onesmcp_embeddings_linux/engine.py:144)); `gpu_memory` измеряется в этот момент, `download` копируется под `_download_lock`, скаляры читаются как есть.
3. **Отдача** — сериализуется `send_json` ([`protocol.py:63`](../../../onesmcp_embeddings_linux/protocol.py:63)); объект живёт до окончания записи ответа.
4. **Нет кэша** — каждый вызов независим; между двумя опросами состояние может измениться полностью.

## Бизнес-правила и логика создания и изменения

- Снимок **нельзя изменить извне**: вложенные dict'ы (`gpu_memory`, элементы `download`) — свежие копии, мутация ответа клиента ничего не трогает в движке.
- `model_loaded`/`reranker_loaded` отражают **успешный опыт**, а не наличие весов в памяти: модель может быть загружена, но пока ни один запрос не прошёл — флаги `False`.
- `model_error` — поле только эмбеддера: `rerank_many` вызывает [`_translated(marks_model=False)`](../../../onesmcp_embeddings_linux/engine.py:429), поэтому смерть кросс-энкодера видна лишь по `available: false` на `/rerank`.
- Поля-окаменелости `tools` и `embeddings_busy` сохраняются ради старых MCP-клиентов ([`embeddings-engine.md`](./embeddings-engine.md), «Открытые вопросы»).

### Поле → readiness-проверка

| Поле | Как использовать |
| --- | --- |
| `model_loaded == true` и `busy_with == null` | пускать боевой трафик ([`embeddings-engine.md`](./embeddings-engine.md)) |
| `busy_with == "warming_up"` | прогрев идёт — повторить пробу через 1–2 с |
| `model_error != null` | последний расчёт упал; текст уже расшифрован ([`failed-error.md`](./failed-error.md)) |
| `device == "cpu"` при `gpu_required=True` | видеокарта пропала после старта — эмбеддер ещё в памяти, новый расчёт упрётся в [`cpu-compute-forbidden.md`](./cpu-compute-forbidden.md) |
| `download[].status == "error"` | веса не скачаны — поиск будет падать в `engine_failed` |
| `gpu_memory == null` | CUDA недоступна или замер упал — алерт только в связке с `device` |

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EmbeddingsEngine`](./embeddings-engine.md) | единственный источник снимка | движок → данные |
| [`GpuMemorySnapshot`](./gpu-memory-snapshot.md) | вложенный блок `gpu_memory` | данные → данные |
| [`DownloadStatus`](./download-status.md) | элементы блока `download` | данные → данные |
| [`BusyError`](./busy-error.md) | семантика значений `busy_with` | данные ↔ исключения |
| [`FailedError`](./failed-error.md) | семантика `model_error` | исключения → данные |
| [`MetricsPayload`](../telemetry-ops/metrics-payload.md) | снимок — блок `stats` ответа `/metrics` | данные → телеметрия |
| [`DashboardClient`](../telemetry-ops/dashboard-client.md) | главный потребитель через `/metrics` | данные → дашборд |

## Примеры использования

```bash
curl -s http://127.0.0.1:60174/stats
```

```json
{
  "tools": {},
  "model_loaded": true,
  "reranker_loaded": true,
  "device": "cuda",
  "model_name": "BAAI/bge-m3",
  "busy_with": null,
  "model_error": null,
  "embeddings_busy": null,
  "gpu_memory": {"free": 6442450944, "total": 8589934592, "allocated": 1811939328, "reserved": 2147483648},
  "download": [
    {"repo": "BAAI/bge-m3", "status": "ready", "percent": 100.0, "downloaded": 2271088128, "total": 2271088128, "cached": true, "updated": 1764504012.483}
  ]
}
```

Readiness-проба перед пуском трафика:

```python
import httpx

def ready(base: str) -> bool:
    stats = httpx.get(f"{base}/stats", timeout=5).json()
    return stats["model_loaded"] and stats["busy_with"] is None and stats["model_error"] is None
```

Во время прогрева тот же запрос вернёт `"model_loaded": false, "busy_with": "warming_up"`; в `/metrics` этот же dict лежит под ключом `stats` рядом с `telemetry` ([`server.py:70-73`](../../../onesmcp_embeddings_linux/server.py:70)).

## Известные ограничения и ловушки

- **`embeddings_busy` всегда `null`** ([`:152`](../../../onesmcp_embeddings_linux/engine.py:152)) и **`tools` всегда `{}`** ([`:145`](../../../onesmcp_embeddings_linux/engine.py:145)) — не стройте на них логику.
- **`busy_with` без гарантий атомарности**: между «замок свободен» и чтением `_holder` состояние меняется; для принятия решений используйте ответ 503, а не опрос снимка.
- **`model_loaded` ≠ веса в VRAM**: флаг про успех запроса; после OOM-смерти процесса флаги просто исчезнут вместе со снимком.
- **`model_error` эфемерен**: следующий успешный `encode` очищает его ([`:379`](../../../onesmcp_embeddings_linux/engine.py:379)) — для расследования нужен лог службы, а не поздний опрос.
- **`device` до первой загрузки показывает конфиг**: `auto` в снимке сразу после старта — норма, а не ошибка.

## Рекомендации по интеграции

- Совмещайте `/health` (процесс жив) с `/stats` (модели готовы) — это разные пробы; `model_loaded` без `busy_with == null` ещё не готовность.
- Опрашивайте не чаще раза в 2–5 с: `gpu_memory` измеряется на каждый вызов ([`:153`](../../../onesmcp_embeddings_linux/engine.py:153)), частые опросы — лишний CUDA-вызов.
- Для алертов используйте серию: одиночный непустой `model_error` легален (например, запрос без весов при `auto_download=off`) и сам исчезнет при успехе.
- Мониторируйте `download[].status == "error"` на старте: это единственный сигнал, что служба поднялась без весов ([`download-status.md`](./download-status.md)).

## Открытые вопросы

- Удалить ли `tools` и `embeddings_busy` следующим мажором, объявив снимок v2?
- Стоит ли добавить в снимок номер версии службы для сопоставления с [`CHANGELOG.md`](../../../CHANGELOG.md)?
- Нужен ли счётчик успешных/упавших расчётов в снимок, или его место в `telemetry`?

## См. также

- [`./embeddings-engine.md`](./embeddings-engine.md) — из чего складывается каждое поле.
- [`./gpu-memory-snapshot.md`](./gpu-memory-snapshot.md) — блок `gpu_memory`.
- [`./download-status.md`](./download-status.md) — элементы блока `download`.
- [`../telemetry-ops/metrics-payload.md`](../telemetry-ops/metrics-payload.md) — ответ `/metrics` целиком.
- [`../../README.md`](../../README.md) — обзор архитектуры и реестр моделей.
