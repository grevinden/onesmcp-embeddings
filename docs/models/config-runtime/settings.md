# Settings

> **Категория:** данные · **Слой:** конфигурация и рантайм · **Исходник:** [`Settings`](../../../onesmcp_embeddings_linux/config.py:22)

## Назначение

Неизменяемый снимок всей конфигурации службы: какие ML-модели загружать, на каком устройстве считать, что принимать по HTTP и можно ли докачивать веса. Без `Settings` движок не знает репозитории bge-m3 и reranker, а сервер — адрес и порт; все остальные модели получают конфигурацию только через этот объект.

## Область применения

Экземпляр создаётся один раз при старте процесса в [`main()`](../../../onesmcp_embeddings_linux/server.py:248) конструктором по умолчанию — то есть значения читаются из окружения в момент [`Settings()`](../../../onesmcp_embeddings_linux/config.py:22). Дальше объект передаётся по ссылке в [`EmbeddingsEngine`](../../../onesmcp_embeddings_linux/engine.py:127) (хранится как `self.settings`) и в [`build_server`](../../../onesmcp_embeddings_linux/server.py:238) (только `host`/`port`). В тестах экземпляр подменяют через `dataclasses.replace` ([`test_telemetry.py`](../../../tests/test_telemetry.py:43)). Hot-reload конфигурации не существует: изменение окружения требует перезапуска процесса.

## Атрибуты

Все значения по умолчанию вычисляются вызовами [`_env`](../../../onesmcp_embeddings_linux/config.py:9) / [`_env_bool`](../../../onesmcp_embeddings_linux/config.py:14) в теле класса — при импорте модуля [`config.py`](../../../onesmcp_embeddings_linux/config.py:1), а не при создании экземпляра.

| Поле | Тип | Переменная окружения | Значение по умолчанию | Кто читает |
| --- | --- | --- | --- | --- |
| [`model`](../../../onesmcp_embeddings_linux/config.py:23) | `str` | `MCP_EMBEDDINGS_MODEL` | `BAAI/bge-m3` | [`_ensure_embedder`](../../../onesmcp_embeddings_linux/engine.py:328), [`_model_repos`](../../../onesmcp_embeddings_linux/engine.py:452), [`/v1/models`](../../../onesmcp_embeddings_linux/server.py:84) |
| [`device`](../../../onesmcp_embeddings_linux/config.py:24) | `str` (`.lower()`) | `MCP_EMBEDDINGS_DEVICE` | `auto` | [`_resolve_device`](../../../onesmcp_embeddings_linux/engine.py:59) |
| [`max_tokens`](../../../onesmcp_embeddings_linux/config.py:25) | `int` | `MCP_EMBEDDINGS_MAX_TOKENS` | `8192` (предел токенизатора bge-m3) | `query_max_length`/`passage_max_length` загрузчика ([`engine.py`](../../../onesmcp_embeddings_linux/engine.py:331)) |
| [`fp16`](../../../onesmcp_embeddings_linux/config.py:26) | `bool` | `MCP_EMBEDDINGS_FP16` | `True` | [`use_fp16`](../../../onesmcp_embeddings_linux/engine.py:326), [`_CrossEncoder`](../../../onesmcp_embeddings_linux/engine.py:350) |
| [`rerank_model`](../../../onesmcp_embeddings_linux/config.py:28) | `str` | `MCP_EMBEDDINGS_RERANK_MODEL` | `BAAI/bge-reranker-v2-m3` | [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:348), [`_model_repos`](../../../onesmcp_embeddings_linux/engine.py:453), [`/v1/models`](../../../onesmcp_embeddings_linux/server.py:84) |
| [`rerank_mode`](../../../onesmcp_embeddings_linux/config.py:29) | `str` (`.lower()`) | `MCP_EMBEDDINGS_RERANK_MODE` | `auto` | [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:338), [`_model_repos`](../../../onesmcp_embeddings_linux/engine.py:453) |
| [`rerank_max_length`](../../../onesmcp_embeddings_linux/config.py:30) | `int` | `MCP_EMBEDDINGS_RERANK_MAX_LENGTH` | `1024` | [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:435) → [`compute_score`](../../../onesmcp_embeddings_linux/engine.py:103) |
| [`rerank_batch`](../../../onesmcp_embeddings_linux/config.py:31) | `int` | `MCP_EMBEDDINGS_RERANK_BATCH` | `32` | [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:436) → [`compute_score`](../../../onesmcp_embeddings_linux/engine.py:103) |
| [`host`](../../../onesmcp_embeddings_linux/config.py:33) | `str` | `ONESMCP_EMBEDDINGS_HOST` | `127.0.0.1` | [`build_server`](../../../onesmcp_embeddings_linux/server.py:238) |
| [`port`](../../../onesmcp_embeddings_linux/config.py:34) | `int` | `ONESMCP_EMBEDDINGS_PORT` | `60174` | [`build_server`](../../../onesmcp_embeddings_linux/server.py:238) |
| [`gpu_required`](../../../onesmcp_embeddings_linux/config.py:37) | `bool` | `ONESMCP_GPU_REQUIRED` | `False` | [`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308) |
| [`compute_pass`](../../../onesmcp_embeddings_linux/config.py:38) | `str` | `ONESMCP_COMPUTE_PASS` | `""` | никто — читается из окружения и не используется |
| [`auto_download`](../../../onesmcp_embeddings_linux/config.py:41) | `bool` | `ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD` | `True` | [`prepare_models`](../../../onesmcp_embeddings_linux/engine.py:457) |
| [`warmup_retry_seconds`](../../../onesmcp_embeddings_linux/config.py:54) | `float` | `ONESMCP_EMBEDDINGS_WARMUP_RETRY_SECONDS` | `30.0` | начальная пауза [`warm_up_until_ready`](../../../onesmcp_embeddings_linux/engine.py:551); `0` — один заход без повторов |

Правила чтения окружения (реализованы в [`_env` и `_env_bool`](../../../onesmcp_embeddings_linux/config.py:9)):

- [`_env`](../../../onesmcp_embeddings_linux/config.py:9): переменная отсутствует **или пуста** (`""`) → default; иначе — строка как есть.
- [`_env_bool`](../../../onesmcp_embeddings_linux/config.py:14): отсутствует или пуста → default; иначе `True` только при `{"1", "true", "yes", "on"}` после `strip().lower()`; `false`, `no`, `0`, `off` и любой мусор → `False`.
- [`_env_float`](../../../onesmcp_embeddings_linux/config.py:21): отсутствует или пуста → default; нечисловое значение → default, чтобы опечатка не мешала службе подняться.

## Валидация

Явной валидации нет — это осознанное ограничение модели, а не пропуск. Единственные преобразования:

- `int(...)` для [`max_tokens`](../../../onesmcp_embeddings_linux/config.py:25), [`rerank_max_length`](../../../onesmcp_embeddings_linux/config.py:30), [`rerank_batch`](../../../onesmcp_embeddings_linux/config.py:31), [`port`](../../../onesmcp_embeddings_linux/config.py:34) — нечисловое значение (`MCP_EMBEDDINGS_MAX_TOKENS=abc`) даёт `ValueError` при импорте модуля, до готовности сервиса;
- `.lower()` для [`device`](../../../onesmcp_embeddings_linux/config.py:24) и [`rerank_mode`](../../../onesmcp_embeddings_linux/config.py:29).

Не проверяются: диапазон `port` (0–65535), положительность `max_tokens`/`rerank_batch`, допустимость `device` (любое значение, кроме `cuda` при доступном GPU, разрешается в `cpu` — [`_resolve_device`](../../../onesmcp_embeddings_linux/engine.py:59)), опечатки в `rerank_mode` (см. «Известные ограничения»).

## Жизненный цикл

1. **Импорт [`config.py`](../../../onesmcp_embeddings_linux/config.py:1)** — вычисляются значения по умолчанию: окружение на этот момент и есть конфигурация службы навсегда.
2. **Старт [`main()`](../../../onesmcp_embeddings_linux/server.py:248)** — единственный `Settings()` в продакшене; с этого момента объект неизменяем ([`@dataclass(frozen=True)`](../../../onesmcp_embeddings_linux/config.py:21)).
3. **Работа** — все потребители только читают поля; мутаций нет, блокировки не нужны, объект безопасно разделяется потоками HTTP.
4. **Тесты** — «изменение» конфигурации — это новый экземпляр через `dataclasses.replace` ([`test_telemetry.py`](../../../tests/test_telemetry.py:43)) или конструктор с аргументами ([`test_engine.py`](../../../tests/test_engine.py:76)).
5. **Уничтожение** — вместе с процессом; перезапуск с другим окружением — единственный способ изменить конфигурацию.

## Бизнес-правила и логика создания и изменения

- **`device=auto`** разрешается в момент загрузки модели, а не настройки: [`_resolve_device`](../../../onesmcp_embeddings_linux/engine.py:59) возвращает `cuda`, если `torch.cuda.is_available()`, иначе `cpu`; отсутствие torch трактуется как `cpu`.
- **`fp16` действует только на CUDA**: [`use_fp16 = fp16 and device.startswith("cuda")`](../../../onesmcp_embeddings_linux/engine.py:326); на CPU значение `True` безвредно.
- **`rerank_mode=off`** полностью отключает переоценку: [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:338) возвращает `None`, а [`_model_repos`](../../../onesmcp_embeddings_linux/engine.py:453) не качает веса reranker'а.
- **`rerank_mode=auto`** на не-CUDA устройстве тоже даёт `None` ([`engine.py`](../../../onesmcp_embeddings_linux/engine.py:345)) — служба работает, `/rerank` отвечает `available: false`.
- **Любое третье значение `rerank_mode`** (например `required` или опечатка) ведёт себя как «обязательно»: reranker грузится даже на CPU.
- **`auto_download=false`** запрещает сетевую докачку: [`prepare_models`](../../../onesmcp_embeddings_linux/engine.py:457) проверяет только локальный кэш Hugging Face и выставляет статус `local`; отсутствующие файлы проявятся как отказ модели при первом расчёте.
- **`gpu_required=true`** запрещает вычисления на CPU: [`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308) поднимает `CpuComputeForbidden` (503, код `gpu_required`), если устройство уже разрешено как `cpu` и заголовок `x-onesmcp-compute-processor` не разрешает явный CPU-режим.
- **`compute_pass`** читается для совместимости имён с one-s-mcp и не участвует ни в какой проверке.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`_env` и `_env_bool`](../../../onesmcp_embeddings_linux/config.py:9) | читает окружение в значения по умолчанию | `Settings` ← помощники |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | главный потребитель: модели, устройство, замок, отказы | `Settings` → движок |
| [`_resolve_device`](../../../onesmcp_embeddings_linux/engine.py:59) | интерпретирует `device` | `Settings` → разрешение |
| [`CrossEncoder`](../engine/cross-encoder.md) | получает `rerank_model`, `fp16`, `rerank_max_length`, `rerank_batch` | `Settings` → переоценка |
| [`ModelFileFilters`](../model-files/model-file-filters.md) | фильтры докачки весов для `model`/`rerank_model` | `Settings` → фильтры |
| [`DownloadCli`](../model-files/download-cli.md) | тот же кэш Hugging Face и репозитории, что и `Settings` | соседство |
| [`ThreadingHTTPServer`](../../../onesmcp_embeddings_linux/server.py:243) | биндит `host:port` | `Settings` → сервер |
| [`SystemdUnit`](../telemetry-ops/systemd-unit.md) | задаёт `ONESMCP_EMBEDDINGS_HOST/PORT`, `MCP_EMBEDDINGS_DEVICE` | юнит → `Settings` |
| [`DockerImage`](../telemetry-ops/docker-image.md) | задаёт `host=0.0.0.0`, `port=80`, `auto_download=1` | образ → `Settings` |

## Примеры использования

Системд-юнит башни ([`onesmcp-embeddings.service`](../../../onesmcp-embeddings.service:10)):

```dotenv
ONESMCP_EMBEDDINGS_HOST=127.0.0.1
ONESMCP_EMBEDDINGS_PORT=60174
MCP_EMBEDDINGS_DEVICE=cuda
# веса уже в кэше Hugging Face — сеть к HF не нужна:
ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=0
```

Docker-образ переопределяет биндинг на все интерфейсы ([`Dockerfile`](../../../Dockerfile:9)):

```dotenv
ONESMCP_EMBEDDINGS_HOST=0.0.0.0
ONESMCP_EMBEDDINGS_PORT=80
ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=1
```

Тестовая подмена frozen-экземпляра ([`test_telemetry.py`](../../../tests/test_telemetry.py:43)) — порт `0` для эфемерного сервера:

```python
from dataclasses import replace

from onesmcp_embeddings_linux.config import Settings
from onesmcp_embeddings_linux.server import build_server

server, _ = build_server(replace(Settings(), host="127.0.0.1", port=0))
```

Явное конструирование в тестах движка ([`test_engine.py`](../../../tests/test_engine.py:76)):

```python
engine = EmbeddingsEngine(Settings(rerank_mode="off"))
```

## Известные ограничения и ловушки

- **Значения по умолчанию фиксируются при импорте** [`config.py`](../../../onesmcp_embeddings_linux/config.py:1) (вызовы `_env` в теле класса): задать `os.environ` после импорта — значит остаться с дефолтами. Все переменные обязаны быть в окружении до запуска процесса.
- **Валидации нет**: `MCP_EMBEDDINGS_MAX_TOKENS=abc` роняет процесс на импорте (`ValueError`), а `MCP_EMBEDDINGS_PORT=999999` пройдёт конструктор и упадёт при бинде.
- **Опечатка в `rerank_mode`** (например `off ` с регистром ок, но `diabled`) не обнаруживается и включает принудительную загрузку reranker'а, в том числе на CPU.
- **`compute_pass` — фикция**: заполняется, но не проверяется; рассчитывать на парольную защиту запросов нельзя.
- **Вне `Settings` живут** `ONESMCP_EMBEDDINGS_LOGLEVEL` ([`server.py`](../../../onesmcp_embeddings_linux/server.py:249)) и `HF_HOME` ([`server.py`](../../../onesmcp_embeddings_linux/server.py:255)): их нет в таблице атрибутов, но они влияют на службу.
- **`host` по умолчанию `127.0.0.1`**: в контейнере без переопределения служба недоступна снаружи; образ задаёт `0.0.0.0` сам ([`Dockerfile`](../../../Dockerfile:9)).
- **`port` по умолчанию `60174`** согласован с `ONESMCP_EMBEDDINGS_URL` супервизора и portproxy; смена порта требует синхронной правки на windows-стороне.

## Рекомендации по интеграции

- Задавайте переменные средствами запуска — `Environment=`/drop-in в systemd ([`SystemdUnit`](../telemetry-ops/systemd-unit.md)) или `ENV`/`-e` в Docker ([`DockerImage`](../telemetry-ops/docker-image.md)); не полагайтесь на экспорт в shell.
- Горячей перезагрузки нет: любое изменение конфигурации = `systemctl --user restart onesmcp-embeddings.service`; дождитесь конца прогрева по `/health` и `busy_with` в [`/stats`](../../../onesmcp_embeddings_linux/server.py:75), прежде чем слать боевой трафик.
- Смена ML-модели: задайте `MCP_EMBEDDINGS_MODEL` (или `MCP_EMBEDDINGS_RERANK_MODEL`), перезапустите, проверьте список в [`/v1/models`](../../../onesmcp_embeddings_linux/server.py:79); при `auto_download=0` заранее предзагрузите веса CLI `onesmcp-embeddings-download-models` ([`download.py`](../../../onesmcp_embeddings_linux/download.py:17)).
- Для офлайн-башен: предзагрузите кэш Hugging Face и поставьте `ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=0` — старт перестанет зависеть от сети.
- Не пытайтесь менять поля `Settings` в рантайме (`object.__setattr__` в обход frozen ломает контракт «конфигурация = константа процесса»); для тестов используйте `dataclasses.replace`.

## Открытые вопросы

- `ONESMCP_COMPUTE_PASS`: закладывать как «запланировано» или вычистить как незакрытый разрыв совместимости с one-s-mcp?
- Нужна ли минимальная валидация (`port` 1–65535, `max_tokens >= 1`, перечисления `device`/`rerank_mode`) — сейчас её полностью нет.
- Документировать ли `ONESMCP_EMBEDDINGS_LOGLEVEL` и `HF_HOME` отдельными моделями или оставить примечаниями в карточках [`ThreadingHTTPServer`](../../../onesmcp_embeddings_linux/server.py:243) и [`DownloadCli`](../model-files/download-cli.md)?

## См. также

- [../engine/embeddings-engine.md](../engine/embeddings-engine.md) — главный потребитель всех полей, кроме `host`/`port`.
- [`_env` и `_env_bool`](../../../onesmcp_embeddings_linux/config.py:9) — правила пустых значений.
- [./model-file-filters.md](../model-files/model-file-filters.md) — какие файлы качаются для `model`/`rerank_model`.
- [./download-cli.md](../model-files/download-cli.md) — предзагрузка весов до старта службы.
- [../telemetry-ops/systemd-unit.md](../telemetry-ops/systemd-unit.md) — где переменные задаются на башне.
- [../telemetry-ops/docker-image.md](../telemetry-ops/docker-image.md) — переопределение `host`/`port`/`auto_download` в образе.
- [../telemetry-ops/package-metadata.md](../telemetry-ops/package-metadata.md) — версия пакета и console scripts.
- [../../README.md](../../README.md) — обзор архитектуры, глоссарий, правила ссылок.
