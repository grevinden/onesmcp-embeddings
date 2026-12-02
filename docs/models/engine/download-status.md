# DownloadStatus

> **Категория:** данные · **Слой:** движок · **Исходник:** [`EmbeddingsEngine._set_download()`](../../../onesmcp_embeddings_linux/engine.py:162)

## Назначение

Один dict на HF-репозиторий весов: стадия подготовки, проценты, байты и флаг «лежит локально». Это язык, на котором служба объясняет дашборду, что происходит с весами bge-m3 и кросс-энкодера до первого запроса. Модель не dataclass — записи рождаются в [`_downloads`](../../../onesmcp_embeddings_linux/engine.py:139) через [`_set_download`](../../../onesmcp_embeddings_linux/engine.py:162)/[`_report_download`](../../../onesmcp_embeddings_linux/engine.py:178) и отдаются наружу копиями в блоке `download` снимка ([`engine-snapshot.md`](./engine-snapshot.md)).

## Область применения

Заполняется исключительно в [`prepare_models`](../../../onesmcp_embeddings_linux/engine.py:457) (поток `warm-up`, [`server.py:254`](../../../onesmcp_embeddings_linux/server.py:254)) и колбэками tqdm [`_ReportingTqdm`](../../../onesmcp_embeddings_linux/engine.py:213) во время скачивания. Читается через [`download_status()`](../../../onesmcp_embeddings_linux/engine.py:158) в [`snapshot()`](../../../onesmcp_embeddings_linux/engine.py:154) → `/stats` и `/metrics`; дашборд показывает отсюда полосу прогресса ([`CHANGELOG.md:15`](../../../CHANGELOG.md:15) — блок `download` добавлен в 0.1.4). Репозитории — [`_model_repos`](../../../onesmcp_embeddings_linux/engine.py:451): `settings.model` плюс `settings.rerank_model`, если `rerank_mode != "off"`.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`repo`](../../../onesmcp_embeddings_linux/engine.py:167) | `str` | всегда | ключ dict | HF repo id | неизменно | какой репозиторий |
| [`status`](../../../onesmcp_embeddings_linux/engine.py:168) | `str` | всегда | `"pending"` | `pending` / `checking` / `downloading` / `ready` / `local` / `error` | терминальные `ready/local/error` обратно не переписываются ([`:192`](../../../onesmcp_embeddings_linux/engine.py:192)) | стадия подготовки |
| [`percent`](../../../onesmcp_embeddings_linux/engine.py:169) | `float` | всегда | `0.0` | 0.0..100.0, одно десятичное ([`:197-203`](../../../onesmcp_embeddings_linux/engine.py:197)) | монотонно не убывает (`max`) | прогресс скачивания |
| [`downloaded`](../../../onesmcp_embeddings_linux/engine.py:170) | `int` | всегда | `0` | байты | монотонно не убывает (`max`, [`:194`](../../../onesmcp_embeddings_linux/engine.py:194)) | получено |
| [`total`](../../../onesmcp_embeddings_linux/engine.py:171) | `int` | всегда | `0` | байты | монотонно не убывает (`max`, [`:195`](../../../onesmcp_embeddings_linux/engine.py:195)) | ожидаемый объём; `0` пока tqdm не сообщил |
| [`cached`](../../../onesmcp_embeddings_linux/engine.py:172) | `bool` | всегда | `False` | `True` / `False` | см. правила состояний | веса были в кэше заранее |
| [`updated`](../../../onesmcp_embeddings_linux/engine.py:176) | `float` | после любой записи | — | unix-время, 3 знака | пишется в каждой мутации | когда поле менялись в последний раз |
| `error` | `str \| None` | только через kwargs | — | текст исключения | сбрасывается в `None` при `checking` ([`:473`](../../../onesmcp_embeddings_linux/engine.py:473)) | причина `error` |
| `path` | `str` | только через kwargs | — | путь в кэше HF | появляется при `ready`/локальном попадании ([`:495`](../../../onesmcp_embeddings_linux/engine.py:495), [`:515`](../../../onesmcp_embeddings_linux/engine.py:515)) | где лежат файлы |

Поля `error` и `path` отсутствуют в записи до первой записи kwargs — потребитель должен читать их через `.get()`.

## Валидация

Проверок типов нет; согласованность держится на двух механизмах:

- **Замок** — все мутации и чтения под [`_download_lock`](../../../onesmcp_embeddings_linux/engine.py:140) ([`:163`](../../../onesmcp_embeddings_linux/engine.py:163), [`:179`](../../../onesmcp_embeddings_linux/engine.py:179), [`:159`](../../../onesmcp_embeddings_linux/engine.py:159)); колбэки tqdm приходят из того же потока скачивания, но чтение из HTTP-потока без замка дало бы рваные dict'ы.
- **Монотонность** — `downloaded`, `total` и `percent` обновляются только через `max` ([`:194-203`](../../../onesmcp_embeddings_linux/engine.py:194)): переупорядоченные или повторные колбэки не откатывают прогресс назад.

## Жизненный цикл

```mermaid
stateDiagram-v2
    [*] --> pending : _set_download / _report_download создают запись ([engine.py:164-174])
    pending --> local : auto_download=off ([engine.py:460-464])
    pending --> checking : prepare_models, сброс полей ([engine.py:466-474])
    checking --> error : импорт huggingface_hub упал ([engine.py:475-481])
    checking --> ready : снимок с local_files_only попал в кэш ([engine.py:486-498])
    checking --> downloading : первый колбэк tqdm с total > 0 ([engine.py:196-204])
    downloading --> downloading : update/close tqdm, max() прогресса ([engine.py:221-229])
    downloading --> ready : snapshot_download завершился, cached = не было байтов ([engine.py:510-517])
    downloading --> error : snapshot_download бросил ([engine.py:504-506])
    ready --> [*]
    local --> [*]
    error --> [*] : повторный warm_up перезапускает prepare_models
```

Терминальные `ready`/`local`/`error` защищены от поздних колбэков tqdm guard'ом ([`:192-193`](../../../onesmcp_embeddings_linux/engine.py:192)) — тест [`test_engine.py:123-133`](../../../tests/test_engine.py:123) проверяет, что `_report_download(repo, 400, 200)` после `ready` не меняет ни статус, ни проценты.

## Бизнес-правила и логика создания и изменения

- **`auto_download=off`** — состояния `checking` не бывает вовсе: все репозитории сразу получают `local`, `percent=100.0`, `cached=True` ([`:463`](../../../onesmcp_embeddings_linux/engine.py:463)); сеть не трогается ([`settings.md`](../config-runtime/settings.md)).
- **`checking` — полный сброс**: `percent=0.0, downloaded=0, total=0, cached=False, error=None` ([`:466-474`](../../../onesmcp_embeddings_linux/engine.py:466)); это единственная точка, обнуляющая счётчики (нужна для повторных warm-up).
- **`downloading` включается только при `total > 0`** ([`:196-204`](../../../onesmcp_embeddings_linux/engine.py:196)): колбэк с неизвестным объёмом оставит статус прежним, но `updated` обновит.
- **`cached` различает «было» и «скачали»**: локальное попадание — `cached=True` ([`:494`](../../../onesmcp_embeddings_linux/engine.py:494)); полное скачивание — `cached = not downloaded` ([`:514`](../../../onesmcp_embeddings_linux/engine.py:514)): если tqdm сообщил байты, значит качали.
- **Фильтры файлов** уменьшают `total`: скачиваются только веса по allow/ignore-паттернам ([`model-file-filters.md`](../model-files/model-file-filters.md), [`snapshot_kwargs`](../../../onesmcp_embeddings_linux/model_files.py:30)); тест [`test_engine.py:75-101`](../../../tests/test_engine.py:75) сверяет `"onnx/*" in ignore_patterns` и финальные `ready/100.0/cached=False`.
- **Счётчик tqdm ведётся вручную** ([`:216-219`](../../../onesmcp_embeddings_linux/engine.py:216)): без TTY tqdm не дёргает `update`, поэтому `_reported` суммируется в `__init__`/`update`/`close` независимо — прогресс нужен дашборду и в headless-режиме systemd.
- **Локальное попадание — один вызов HF**: сначала `snapshot_download(local_files_only=True)` ([`:486`](../../../onesmcp_embeddings_linux/engine.py:486)); тест [`test_engine.py:104-120`](../../../tests/test_engine.py:104) фиксирует единственный вызов и `cached=True`.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EmbeddingsEngine`](./embeddings-engine.md) | владелец `_downloads`, `prepare_models`, `_progress_class` | движок → данные |
| [`EngineSnapshot`](./engine-snapshot.md) | блок `download` снимка | данные → данные |
| [`Settings`](../config-runtime/settings.md) | `auto_download`, `rerank_mode` — выбор ветки состояний | конфигурация → данные |
| [`ModelFileFilters`](../model-files/model-file-filters.md) | `snapshot_kwargs` задаёт, что вообще скачивается | файлы → данные |
| [`DownloadCli`](../model-files/download-cli.md) | тот же `prepare_models` вне HTTP-службы | CLI → движок |
| [`DashboardClient`](../telemetry-ops/dashboard-client.md) | рисует прогресс из `/metrics` | данные → дашборд |

## Примеры использования

Скачивание на холодном старте (лог — [`engine.py:483`](../../../onesmcp_embeddings_linux/engine.py:483), [`:518`](../../../onesmcp_embeddings_linux/engine.py:518)):

```text
INFO onesmcp_embeddings_linux: проверяю/скачиваю BAAI/bge-m3 в кэш Hugging Face
INFO onesmcp_embeddings_linux: модель BAAI/bge-m3 готова: /home/user/.cache/huggingface/hub/models--BAAI--bge-m3
```

Состояние в полёта (`/stats`, блок `download`):

```json
{"download": [
  {"repo": "BAAI/bge-m3", "status": "downloading", "percent": 47.3, "downloaded": 1074324480, "total": 2271088128, "cached": false, "updated": 1764504001.917},
  {"repo": "BAAI/bge-reranker-v2-m3", "status": "checking", "percent": 0.0, "downloaded": 0, "total": 0, "cached": false, "error": null, "updated": 1764503999.002}
]}
```

Готово после локального попадания ([`test_engine.py:104-120`](../../../tests/test_engine.py:104)):

```json
{"repo": "BAAI/bge-m3", "status": "ready", "percent": 100.0, "downloaded": 0, "total": 0, "cached": true, "path": "/home/user/.cache/huggingface/hub/models--BAAI--bge-m3", "error": null, "updated": 1764503980.125}
```

## Известные ограничения и ловушки

- **`percent` может отстать от `100.0` до финала**: 100 выставляет только `_set_download` при `ready` ([`:493`](../../../onesmcp_embeddings_linux/engine.py:493), [`:513`](../../../onesmcp_embeddings_linux/engine.py:513)); колбэки ограничены `min(100.0, ...)` ([`:200`](../../../onesmcp_embeddings_linux/engine.py:200)).
- **`total == 0` — не ошибка, а неизвестность**: пока HF не объявил объём, `percent` не пересчитывается и статус может оставаться `checking`; не интерпретируйте `total=0` как «скачивание встало» — смотрите `updated`.
- **`downloaded` — байты tqdm, а не файлов на диске**: при обрыве и повторе `prepare_models` счётчик обнуляется в `checking`, но реальные докачанные байты HF учтёт в новом `initial` ([`:218`](../../../onesmcp_embeddings_linux/engine.py:218)).
- **`error`/`path` могут отсутствовать** в записи (появляются только с kwargs) — читайте через `.get()`.
- **`local` ≠ проверено**: при `auto_download=off` статус ставится не глядя на кэш ([`:463`](../../../onesmcp_embeddings_linux/engine.py:463)); отсутствие весов обнаружится позже — в `engine_failed` с текстом [`MODEL_FILES_MISSING_MESSAGE`](../../../onesmcp_embeddings_linux/engine.py:32).
- **Запись одна на репозиторий**: параллельные `snapshot_download` одного repo (служба + CLI) в один dict не сольются, но и раздельного прогресса не покажут.

## Рекомендации по интеграции

- Дашборду и пробам стартова показывайте прогресс только по `status in {"checking", "downloading"}`; `ready`/`local` рисуйте зелёными, `error` — с текстом `error`.
- Считайте службу готовой к весам по `all(d.status in {"ready", "local"} for d in download)` — это ровно то, что проверяет путь перед загрузкой моделей.
- При `auto_download=off` алерт на `error` бесполезен (его не бывает); мониторьте связку `status == "local"` + непустой `model_error` ([`failed-error.md`](./failed-error.md)).
- Диапазон `updated` между опросами — сигнал живости скачивания: при зависшем HF `updated` замирает, а `percent` — нет причин расти.

## Открытые вопросы

- Нужен ли переход `error → checking` внутри одного процесса по таймеру, или перезапуск службы остаётся штатным лечением?
- Стоит ли всегда включать `error`/`path` в запись (со `None`), чтобы форма dict была стабильной для потребителей?
- Правильно ли, что `local` не проверяет кэш, — или при `auto_download=off` нужен тот же `local_files_only` проба?

## См. также

- [`./embeddings-engine.md`](./embeddings-engine.md) — `prepare_models` и warm-up.
- [`./engine-snapshot.md`](./engine-snapshot.md) — блок `download` в снимке.
- [`../model-files/model-file-filters.md`](../model-files/model-file-filters.md) — что именно скачивается.
- [`../model-files/download-cli.md`](../model-files/download-cli.md) — офлайн-скачивание весов.
- [`../../README.md`](../../README.md) — обзор архитектуры и реестр моделей.
