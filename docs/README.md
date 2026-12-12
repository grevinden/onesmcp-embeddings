# Модели данных и бизнес-модели onesmcp-embeddings

Каталог описывает модели данных и бизнес-модели службы [`onesmcp-embeddings`](../README.md) — автономной HTTP-службы векторизации и переоценки текстов для Linux + NVIDIA GPU. Служба повторяет HTTP-протокол компонента `mcp_embeddings` из one-s-mcp, но не обслуживает протокол MCP (см. [Архитектура службы](#архитектура-службы) и [Соглашения и известные расхождения](#соглашения-и-известные-расхождения)).

Рабочая версия пакета — 0.1.16. Версия объявлена один раз в
[`__init__.py`](../onesmcp_embeddings_linux/__init__.py:5), а
[`pyproject.toml`](../pyproject.toml:40) читает её через `[tool.hatch.version]`,
поэтому метаданные пакета и ответ `/metrics` не расходятся.

Каталог описывает состояние кода на 0.1.5; правки 0.1.6–0.1.16
перечислены в разделах [«Что изменилось в 0.1.6»](#что-изменилось-в-016),
[«Что изменилось в 0.1.7»](#что-изменилось-в-017),
[«Что изменилось в 0.1.8»](#что-изменилось-в-018),
[«Что изменилось в 0.1.9»](#что-изменилось-в-019),
[«Что изменилось в 0.1.10»](#что-изменилось-в-0110) и
[«Что изменилось в 0.1.11»](#что-изменилось-в-0111) и
[«Что изменилось в 0.1.12»](#что-изменилось-в-0112),
[«Что изменилось в 0.1.13»](#что-изменилось-в-0113) и
[«Что изменилось в 0.1.14»](#что-изменилось-в-0114) и
[«Что изменилось в 0.1.15»](#что-изменилось-в-0115) и
[«Что изменилось в 0.1.16»](#что-изменилось-в-0116). Ссылки с номерами строк в
карточках указывают на файлы версии 0.1.5, если рядом не сказано иное: номера
строк после правок сместились, а имена сущностей остались прежними.

Аудитория каталога:

- **разработчики** — интеграция клиента и доработка службы;
- **аналитики** — семантика полей, лимитов и отказов;
- **тестировщики** — границы, коды ошибок и место, где живут проверки;
- **специалисты продукта** — возможности и ограничения службы без чтения кода.

Каждая модель получает собственную карточку по единому шаблону (см. [Шаблон карточки модели](#шаблон-карточки-модели)). Все 36 карточек написаны и перечислены в [Реестре моделей](#реестр-моделей); переходы между карточками ведут строго по путям из реестра.

## Архитектура службы

Служба — один Python-процесс ([`main()`](../onesmcp_embeddings_linux/server.py:248)) со стандартной библиотекой HTTP-транспорта ([`ThreadingHTTPServer`](../onesmcp_embeddings_linux/server.py:238), `HTTP/1.1`, `daemon_threads=True`). Никаких внешних веб-фреймворков.

Слои (сверху вниз):

| Слой | Ответственность | Исходники |
| --- | --- | --- |
| Транспорт и маршрутизация | приём HTTP, разбор маршрута, коды ответов | [`server.py`](../onesmcp_embeddings_linux/server.py:43) |
| Протокол | лимиты, парсинг тела, отказы, OpenAI-совместимость | [`protocol.py`](../onesmcp_embeddings_linux/protocol.py:1) |
| Движок вычислений | загрузка ML-моделей, замок вычислений, encode/rerank | [`engine.py`](../onesmcp_embeddings_linux/engine.py:126) |
| Конфигурация и ресурсы | настройки из окружения, фильтры файлов моделей, CLI загрузки | [`config.py`](../onesmcp_embeddings_linux/config.py:22), [`model_files.py`](../onesmcp_embeddings_linux/model_files.py:18), [`download.py`](../onesmcp_embeddings_linux/download.py:17) |
| Наблюдаемость | телеметрия запросов, дашборд, снимки | [`telemetry.py`](../onesmcp_embeddings_linux/telemetry.py:25), [`dashboard.py`](../onesmcp_embeddings_linux/dashboard.py:4) |
| Развёртывание | systemd-юнит, Docker-образ, метаданные пакета | [`onesmcp-embeddings.service`](../onesmcp-embeddings.service:7), [`Dockerfile`](../Dockerfile:1), [`pyproject.toml`](../pyproject.toml:5) |

Пуск: `main()` читает `ONESMCP_EMBEDDINGS_LOGLEVEL` ([`server.py`](../onesmcp_embeddings_linux/server.py:249)) — эта переменная сознательно живёт вне `Settings`, — строит [`Settings()`](../onesmcp_embeddings_linux/config.py:22) и [`EmbeddingsEngine`](../onesmcp_embeddings_linux/engine.py:126), поднимает сервер и запускает демон-поток прогрева ([`warm_up()`](../onesmcp_embeddings_linux/engine.py:520): [`prepare_models()`](../onesmcp_embeddings_linux/engine.py:457) — докачка весов в кэш Hugging Face, затем пробные encode/rerank), после чего [`serve_forever()`](../onesmcp_embeddings_linux/server.py:269) принимает запросы. До конца прогрева запросы получают отказ `warming_up` (503).

Топология «супервизор → башня»:

```text
Windows (супервизор one-s-mcp)              Linux-башня (GPU)
  mcp_embeddings, цель:
  ONESMCP_EMBEDDINGS_URL=http://127.0.0.1:60174
        │  netsh portproxy TCP 60174 ──────────► onesmcp-embeddings-linux :60174
        ▼                                              │
  HTTP/encode, /encode_hybrid, /rerank, /v1/embeddings ▼
                                                 BAAI/bge-m3 (плотный 1024 + разреженный),
                                                 BAAI/bge-reranker-v2-m3 (переоценка)
```

Служба **не обслуживает протокол MCP**: у неё нет MCP-рукопожатия, сессий и вызова инструментов. Единственный след MCP-протокола — заглушка `tools: {}` в снимке движка ([`snapshot()`](../onesmcp_embeddings_linux/engine.py:145)), сохраняемая для совместимости формата ответа с `mcp_embeddings`. Плотные векторы байт-в-байт совпадают с CPU-эталонами one-s-mcp (`dense maxdiff = 0.0`, проверка [`scripts/verify.py`](../scripts/verify.py:22) против [`tests/fixtures/hybrid_reference.json`](../tests/fixtures/hybrid_reference.json:1)).

## Схема связей моделей

```mermaid
classDiagram
    class Settings
    class ProtocolLimits
    class ProtocolErrorCodes
    class EncodeRequest
    class EncodeResponse
    class EncodeHybridResponse
    class RerankRequest
    class RerankGroup
    class RerankResponse
    class ProtocolErrorResponse
    class BadRequest
    class OpenAIEmbeddingsRequest
    class OpenAIEmbeddingsResponse
    class OpenAIError
    class OpenAIModelsList
    class HealthResponse
    class ComputeProcessorHeader
    class EmbeddingsEngine
    class HybridVector
    class _CrossEncoder
    class EngineSnapshot
    class DownloadStatus
    class GpuMemorySnapshot
    class BusyError
    class FailedError
    class CpuComputeForbidden
    class ModelFileFilters
    class DownloadCli
    class Telemetry
    class Record
    class TelemetrySnapshot
    class MetricsPayload
    class DashboardClient
    class SystemdUnit
    class DockerImage
    class PackageMetadata

    Settings --> EmbeddingsEngine : конфигурация
    ModelFileFilters --> EmbeddingsEngine : фильтры загрузки весов
    DownloadCli --> ModelFileFilters : CLI предзагрузки
    ProtocolLimits --> EncodeRequest : потолки запросов
    ProtocolLimits --> RerankRequest : потолки запросов
    ProtocolLimits --> OpenAIEmbeddingsRequest : потолки запросов
    ProtocolErrorCodes --> ProtocolErrorResponse : коды отказов
    BadRequest --> ProtocolErrorResponse : 400 плохой JSON
    EncodeRequest --> EmbeddingsEngine : вход /encode
    EmbeddingsEngine --> EncodeResponse : ответ /encode
    EmbeddingsEngine --> EncodeHybridResponse : ответ /encode_hybrid
    EncodeHybridResponse --> HybridVector : элемент vectors
    RerankRequest --> RerankGroup : группы запроса
    RerankRequest --> EmbeddingsEngine : вход /rerank
    EmbeddingsEngine --> RerankResponse : ответ /rerank
    OpenAIEmbeddingsRequest --> EmbeddingsEngine : вход /v1/embeddings
    EmbeddingsEngine --> OpenAIEmbeddingsResponse : ответ /v1/embeddings
    OpenAIEmbeddingsRequest --> OpenAIError : отказы формата OpenAI
    ComputeProcessorHeader --> CpuComputeForbidden : проверка заголовка
    EmbeddingsEngine --> HybridVector : /encode_hybrid
    EmbeddingsEngine --> _CrossEncoder : переоценка
    EmbeddingsEngine --> EngineSnapshot : snapshot()
    EngineSnapshot --> DownloadStatus
    EngineSnapshot --> GpuMemorySnapshot
    EmbeddingsEngine --> BusyError : замок занят
    EmbeddingsEngine --> FailedError : сбой модели
    EmbeddingsEngine --> CpuComputeForbidden : CPU запрещён
    Telemetry --> Record
    Telemetry --> TelemetrySnapshot : snapshot()
    MetricsPayload --> EngineSnapshot : поле stats
    MetricsPayload --> TelemetrySnapshot : поле telemetry
    DashboardClient --> MetricsPayload : GET /metrics
    SystemdUnit --> Settings : окружение процесса
    DockerImage --> Settings : окружение контейнера
    PackageMetadata --> DownloadCli : console script
```

Соответствие HTTP-маршрутов моделям:

| Маршрут | Метод | Обработчик | Модели ответа/обработки |
| --- | --- | --- | --- |
| `/`, `/dashboard` | GET | [`do_GET`](../onesmcp_embeddings_linux/server.py:58) | `DashboardClient` (HTML) |
| `/metrics?window=` | GET | [`do_GET`](../onesmcp_embeddings_linux/server.py:60) | `MetricsPayload` = `EngineSnapshot` + `TelemetrySnapshot` |
| `/stats` | GET | [`do_GET`](../onesmcp_embeddings_linux/server.py:75) | `EngineSnapshot` |
| `/health` | GET | [`do_GET`](../onesmcp_embeddings_linux/server.py:77) | `HealthResponse` (liveness `{"ok": true}`) |
| `/v1/models` | GET | [`do_GET`](../onesmcp_embeddings_linux/server.py:79) | `OpenAIModelsList` |
| `/encode` | POST | [`_encode`](../onesmcp_embeddings_linux/server.py:108) | `EncodeRequest` → `EmbeddingsEngine.encode` → `EncodeResponse` |
| `/encode_hybrid` | POST | [`_encode`](../onesmcp_embeddings_linux/server.py:108) | `EncodeRequest` → `HybridVector` → `EncodeHybridResponse` |
| `/rerank` | POST | [`_rerank`](../onesmcp_embeddings_linux/server.py:140) | `RerankRequest` → `RerankGroup` → `rerank_many` → `RerankResponse` |
| `/v1/embeddings` | POST | [`_openai_embeddings`](../onesmcp_embeddings_linux/server.py:177) | `OpenAIEmbeddingsRequest` → `EmbeddingsEngine.encode` → `OpenAIEmbeddingsResponse` |
| иной маршрут | GET/POST | [`do_GET`](../onesmcp_embeddings_linux/server.py:88) / [`do_POST`](../onesmcp_embeddings_linux/server.py:103) | `ProtocolErrorResponse` (404 `{"error": "не найдено"}`) |

## Реестр моделей

Категория: **данные** — пассивные структуры (поля без логики); **бизнес** — поведение и правила; **гибрид** — артефакт развёртывания с поведением.

| № | Модель | Категория | Слой | Карточка | Исходник |
| --- | --- | --- | --- | --- | --- |
| 1 | `Settings` | данные | config-runtime | [settings.md](models/config-runtime/settings.md) | [`config.py:22`](../onesmcp_embeddings_linux/config.py:22) |
| 2 | `ProtocolLimits` | данные | protocol | [protocol-limits.md](models/protocol/protocol-limits.md) | [`protocol.py:13`](../onesmcp_embeddings_linux/protocol.py:13) |
| 3 | `ProtocolErrorCodes` | данные | protocol | [error-codes.md](models/protocol/error-codes.md) | [`protocol.py:17`](../onesmcp_embeddings_linux/protocol.py:17) |
| 4 | `EncodeRequest` | бизнес | protocol | [encode-request.md](models/protocol/encode-request.md) | [`protocol.py:183`](../onesmcp_embeddings_linux/protocol.py:183) |
| 5 | `EncodeResponse` | данные | protocol | [encode-response.md](models/protocol/encode-response.md) | [`server.py:128`](../onesmcp_embeddings_linux/server.py:128) |
| 6 | `EncodeHybridResponse` | данные | protocol | [encode-hybrid-response.md](models/protocol/encode-hybrid-response.md) | [`server.py:123`](../onesmcp_embeddings_linux/server.py:123) |
| 7 | `RerankRequest` | бизнес | protocol | [rerank-request.md](models/protocol/rerank-request.md) | [`protocol.py:198`](../onesmcp_embeddings_linux/protocol.py:198) |
| 8 | `RerankGroup` | данные | protocol | [rerank-group.md](models/protocol/rerank-group.md) | [`protocol.py:32`](../onesmcp_embeddings_linux/protocol.py:32) |
| 9 | `RerankResponse` | данные | protocol | [rerank-response.md](models/protocol/rerank-response.md) | [`server.py:168`](../onesmcp_embeddings_linux/server.py:168) |
| 10 | `ProtocolErrorResponse` | данные | protocol | [protocol-error-response.md](models/protocol/protocol-error-response.md) | [`protocol.py:89`](../onesmcp_embeddings_linux/protocol.py:89) |
| 11 | `BadRequest` | бизнес | protocol | [bad-request.md](models/protocol/bad-request.md) | [`protocol.py:38`](../onesmcp_embeddings_linux/protocol.py:38) |
| 12 | `OpenAIEmbeddingsRequest` | бизнес | protocol | [openai-embeddings-request.md](models/protocol/openai-embeddings-request.md) | [`protocol.py:232`](../onesmcp_embeddings_linux/protocol.py:232) |
| 13 | `OpenAIEmbeddingsResponse` | данные | protocol | [openai-embeddings-response.md](models/protocol/openai-embeddings-response.md) | [`server.py:177`](../onesmcp_embeddings_linux/server.py:177) |
| 14 | `OpenAIError` | данные | protocol | [openai-error.md](models/protocol/openai-error.md) | [`protocol.py:252`](../onesmcp_embeddings_linux/protocol.py:252) |
| 15 | `OpenAIModelsList` | данные | protocol | [openai-models-list.md](models/protocol/openai-models-list.md) | [`protocol.py:275`](../onesmcp_embeddings_linux/protocol.py:275) |
| 16 | `HealthResponse` | данные | protocol | [health-response.md](models/protocol/health-response.md) | [`server.py:77`](../onesmcp_embeddings_linux/server.py:77) |
| 17 | `ComputeProcessorHeader` | бизнес | protocol | [compute-processor-header.md](models/protocol/compute-processor-header.md) | [`protocol.py:289`](../onesmcp_embeddings_linux/protocol.py:289) |
| 18 | `EmbeddingsEngine` | гибрид | engine | [embeddings-engine.md](models/engine/embeddings-engine.md) | [`engine.py:126`](../onesmcp_embeddings_linux/engine.py:126) |
| 19 | `HybridVector` | данные | engine | [hybrid-vector.md](models/engine/hybrid-vector.md) | [`engine.py:52`](../onesmcp_embeddings_linux/engine.py:52) |
| 20 | `_CrossEncoder` | бизнес | engine | [cross-encoder.md](models/engine/cross-encoder.md) | [`engine.py:69`](../onesmcp_embeddings_linux/engine.py:69) |
| 21 | `EngineSnapshot` | данные | engine | [engine-snapshot.md](models/engine/engine-snapshot.md) | [`engine.py:143`](../onesmcp_embeddings_linux/engine.py:143) |
| 22 | `DownloadStatus` | данные | engine | [download-status.md](models/engine/download-status.md) | [`engine.py:162`](../onesmcp_embeddings_linux/engine.py:162) |
| 23 | `GpuMemorySnapshot` | данные | engine | [gpu-memory-snapshot.md](models/engine/gpu-memory-snapshot.md) | [`engine.py:233`](../onesmcp_embeddings_linux/engine.py:233) |
| 24 | `BusyError` | бизнес | engine | [busy-error.md](models/engine/busy-error.md) | [`engine.py:38`](../onesmcp_embeddings_linux/engine.py:38) |
| 25 | `FailedError` | бизнес | engine | [failed-error.md](models/engine/failed-error.md) | [`engine.py:44`](../onesmcp_embeddings_linux/engine.py:44) |
| 26 | `CpuComputeForbidden` | бизнес | engine | [cpu-compute-forbidden.md](models/engine/cpu-compute-forbidden.md) | [`engine.py:48`](../onesmcp_embeddings_linux/engine.py:48) |
| 27 | `ModelFileFilters` | данные | model-files | [model-file-filters.md](models/model-files/model-file-filters.md) | [`model_files.py:18`](../onesmcp_embeddings_linux/model_files.py:18) |
| 28 | `DownloadCli` | бизнес | model-files | [download-cli.md](models/model-files/download-cli.md) | [`download.py:17`](../onesmcp_embeddings_linux/download.py:17) |
| 29 | `Record` | данные | telemetry-ops | [telemetry-record.md](models/telemetry-ops/telemetry-record.md) | [`telemetry.py:17`](../onesmcp_embeddings_linux/telemetry.py:17) |
| 30 | `Telemetry` | гибрид | telemetry-ops | [telemetry.md](models/telemetry-ops/telemetry.md) | [`telemetry.py:25`](../onesmcp_embeddings_linux/telemetry.py:25) |
| 31 | `TelemetrySnapshot` | данные | telemetry-ops | [telemetry-snapshot.md](models/telemetry-ops/telemetry-snapshot.md) | [`telemetry.py:38`](../onesmcp_embeddings_linux/telemetry.py:38) |
| 32 | `MetricsPayload` | данные | telemetry-ops | [metrics-payload.md](models/telemetry-ops/metrics-payload.md) | [`server.py:55`](../onesmcp_embeddings_linux/server.py:55) |
| 33 | `DashboardClient` | бизнес | telemetry-ops | [dashboard-client.md](models/telemetry-ops/dashboard-client.md) | [`dashboard.py:4`](../onesmcp_embeddings_linux/dashboard.py:4) |
| 34 | `SystemdUnit` | гибрид | telemetry-ops | [systemd-unit.md](models/telemetry-ops/systemd-unit.md) | [`onesmcp-embeddings.service:1`](../onesmcp-embeddings.service:1) |
| 35 | `DockerImage` | гибрид | telemetry-ops | [docker-image.md](models/telemetry-ops/docker-image.md) | [`Dockerfile:1`](../Dockerfile:1) |
| 36 | `PackageMetadata` | данные | telemetry-ops | [package-metadata.md](models/telemetry-ops/package-metadata.md) | [`pyproject.toml:5`](../pyproject.toml:5) |

Категории взяты дословно из шапок карточек. Имена `EncodeRequest`, `RerankRequest` и `ComputeProcessorHeader` — канон реестра.

## Слои и структура docs/

```text
docs/
├── README.md                      # этот обзор: архитектура, реестр, правила
└── models/
    ├── config-runtime/            # 1 карточка: конфигурация из окружения
    │   └── settings.md
    ├── protocol/                  # 16 карточек: лимиты, парсеры, отказы,
    │   │                          # OpenAI-совместимость, health-check
    │   ├── protocol-limits.md
    │   ├── error-codes.md
    │   ├── encode-request.md
    │   ├── encode-response.md
    │   ├── encode-hybrid-response.md
    │   ├── rerank-request.md
    │   ├── rerank-group.md
    │   ├── rerank-response.md
    │   ├── protocol-error-response.md
    │   ├── bad-request.md
    │   ├── openai-embeddings-request.md
    │   ├── openai-embeddings-response.md
    │   ├── openai-error.md
    │   ├── openai-models-list.md
    │   ├── health-response.md
    │   └── compute-processor-header.md
    ├── engine/                    # 9 карточек: ML-модели, замок вычислений,
    │   │                          # снимки состояния, ошибки движка
    │   ├── embeddings-engine.md
    │   ├── hybrid-vector.md
    │   ├── cross-encoder.md
    │   ├── engine-snapshot.md
    │   ├── download-status.md
    │   ├── gpu-memory-snapshot.md
    │   ├── busy-error.md
    │   ├── failed-error.md
    │   └── cpu-compute-forbidden.md
    ├── model-files/               # 2 карточки: фильтры файлов весов, CLI загрузки
    │   ├── model-file-filters.md
    │   └── download-cli.md
    └── telemetry-ops/             # 8 карточек: телеметрия, дашборд, развёртывание
        │                          # (systemd, Docker, метаданные пакета)
        ├── telemetry-record.md
        ├── telemetry.md
        ├── telemetry-snapshot.md
        ├── metrics-payload.md
        ├── dashboard-client.md
        ├── systemd-unit.md
        ├── docker-image.md
        └── package-metadata.md
```

Границы слоёв:

- **protocol** — всё, что видит клиент на проводе: размеры тела, форма JSON, коды и тексты отказов. Не знает о torch и GPU.
- **engine** — всё, что происходит с ML-моделями внутри процесса: загрузка, устройство, замок, расчёт, диагностика. Не знает о HTTP.
- **config-runtime** — точка входа конфигурации: как окружение становится объектом `Settings`.
- **model-files** — ресурсы моделей: какие файлы HF-репозиториев нужны для загрузки и как предзакачать веса в кэш Hugging Face.
- **telemetry-ops** — эксплуатация: учёт запросов, человекочитаемое состояние, запуск и упаковка службы.

## Правила навигации

- Каждая карточка начинается с заголовка `# ИмяМодели` и blockquote-шапки: `> **Категория:** … · **Слой:** … · **Исходник:** …` (канонический вид, см. [Шаблон карточки модели](#шаблон-карточки-модели)).
- Порядок разделов карточки фиксирован ([Шаблон карточки модели](#шаблон-карточки-модели)); пустые разделы не удаляются — в них пишется «нет» или причина отсутствия.
- Переходы между моделями — через раздел «Связи» (по направлению зависимости: от модели к тем, кто её использует или кого использует она) и «См. также» (полезные соседства) в конце карточки.
- Формат ссылки: `[`символ`](относительный/путь:строка)` — имя символа в обратных кавычках, путь относительно файла карточки, номер строки объявления обязателен.
- Глубина путей (критично, иначе ссылки битые):
  - из `docs/README.md` в корень репозитория — **один** уровень: `../onesmcp_embeddings_linux/config.py`, `../tests/test_protocol.py`, `../README.md`;
  - из `docs/models/<слой>/<карточка>.md` в корень — **три** уровня: `../../../onesmcp_embeddings_linux/config.py`, `../../../tests/...`, `../../../README.md`;
  - карточка того же слоя — `./другая-карточка.md`;
  - карточка другого слоя — `../<другой-слой>/карточка.md`;
  - обзор — `../../README.md`.
- Ссылки на исходники, тесты и конфиги обязаны вести на существующие файлы. Все 36 карточек из реестра написаны; переходы между карточками обязаны совпадать с путями реестра.
- Имена моделей, полей, кодов ошибок и переменных окружения — как в коде, в обратных кавычках; переводу не подлежат.

## Шаблон карточки модели

````markdown
# ИмяМодели

> **Категория:** данные | бизнес | гибрид · **Слой:** <слой> ·
> **Исходник:** [`имя`](../../../путь/до/файла.py:строка)

## Назначение
Одно-два предложения: какую задачу решает модель и без неё что сломается.

## Область применения
Где создаётся и где читается: маршруты, потоки, процессы, кто владелец жизни.

## Атрибуты
| Поле | Тип | Значение по умолчанию | Кто читает | Примечание |
| --- | --- | --- | --- | --- |

## Валидация
Что проверяется явно (типы, границы, исключения), а что — нет.

## Жизненный цикл
Создание → изменение → уничтожение; тредобезопасность; неизменяемость.

## Бизнес-правила и логика создания и изменения
Ветвления, разрешения конфликтов, порядок операций, пороговые значения.

## Связи
| Модель | Роль связи | Направление |
| --- | --- | --- |

## Примеры использования
```python / json / bash — минимальные рабочие фрагменты из реального кода.

## Известные ограничения и ловушки
Проверенные по коду подводные камни, заглушки, неочевидные последствия.

## Рекомендации по интеграции
Как правильно подключать: конфигурация, вызовы, обработка отказов.

## Открытые вопросы
Что не решено в коде или спорно; каждую позицию — с ссылкой на факт.

## См. также
- [карточка](../<слой>/<карточка>.md) — зачем смотреть.
````

Допустимые отклонения: у моделей-исключений (константы, функции без полей) раздел «Атрибуты» заменяется на «Форма» / «Константы» / «Варианты»; у деплой-моделей (`SystemdUnit`, `DockerImage`, `PackageMetadata`) — «Параметры» вместо «Атрибуты». Порядок и названия остальных разделов фиксированы.

## Глоссарий

Канон терминов обязателен во всех карточках; синонимы из правой колонки использовать нельзя.

| Канон | Значение | Запрещённые синонимы |
| --- | --- | --- |
| Служба | процесс `onesmcp-embeddings-linux` целиком | «MCP-сервер», «сервер MCP» |
| ML-модель / модель данных | термин всегда уточняется: ML-модель — веса (bge-m3, reranker); модель данных — структура из реестра | «модель» без уточнения |
| Плотный вектор (dense) | L2-нормализованное вложение bge-m3, размерность 1024 | «эмбеддинг» как единственный термин |
| Разреженный вектор (sparse) | `lexical_weights` bge-m3 → пары `sparse_indices`/`sparse_values` | «с-parse», «лексический вектор» |
| Гибридный вектор | пара плотный + разреженный ([`HybridVector`](../onesmcp_embeddings_linux/engine.py:52)) | «смешанный вектор» |
| Переоценка (rerank) | скоринг пар «запрос–кандидат» кросс-энкодером, score ∈ (0, 1) | «ранжирование», «реранк» |
| Прогрев (warm-up) | предзагрузка весов и пробный расчёт до первого запроса | «разогрев» |
| Замок вычислений | единственный замок движка: контекст [`_gpu`](../onesmcp_embeddings_linux/engine.py:262) на все расчёты | «семафор», «мьютекс» |
| Holder (владелец замка) | причина занятости: `warming_up`, `indexing`, `search` | «захватчик», «занявший» |
| bulk-режим / indexing | `bulk=true`: бесконечное ожидание замка, holder `indexing` | «пакетный лок» |
| search-режим | `bulk=false`: короткий таймаут замка, иначе 503 | «боевой режим» |
| Отказ | готовый словарь `{error, code}` с HTTP-кодом | «ошибка ответа», «фол» |
| Снимок (snapshot) | словарь состояния из [`snapshot()`](../onesmcp_embeddings_linux/engine.py:143) / [`telemetry.snapshot()`](../onesmcp_embeddings_linux/telemetry.py:38) | «снапшот» |
| Кэш Hugging Face | `HF_HOME` или `~/.cache/huggingface` | «HF-директория» |
| Башня (tower) | Linux-хост с GPU, где работает служба | «воркер», «нода» |
| Супервизор | windows-часть one-s-mcp, вызывающая службу | «клиент» без уточнения |
| Байт-в-байт (byte-exact) | совпадение dense с CPU-эталоном: `dense maxdiff == 0` | «идентичность с точностью до float» |
| one-s-mcp / `mcp_embeddings` | источник протокола, которому служба следует | «ориджинал», «orig» в тексте карточек |

## Соответствие моделей файлам проекта

| Модель | Исходник | Тесты / фикстуры | Потребители |
| --- | --- | --- | --- |
| `Settings` | [`config.py:22`](../onesmcp_embeddings_linux/config.py:22) | [`test_engine.py:76`](../tests/test_engine.py:76), [`test_telemetry.py:43`](../tests/test_telemetry.py:43) | `EmbeddingsEngine`, `build_server`, `main` |
| `ProtocolLimits` | [`protocol.py:13`](../onesmcp_embeddings_linux/protocol.py:13) | [`test_protocol.py:21`](../tests/test_protocol.py:21) | `parse_encode`, `parse_rerank`, `parse_openai_embeddings`, [`selftest.py`](../scripts/selftest.py:1) |
| `ProtocolErrorCodes` | [`protocol.py:17`](../onesmcp_embeddings_linux/protocol.py:17) | [`test_protocol.py:25`](../tests/test_protocol.py:25) | `ProtocolErrorResponse`, дашборд |
| `EncodeRequest` | [`protocol.py:183`](../onesmcp_embeddings_linux/protocol.py:183) | [`test_protocol.py:28`](../tests/test_protocol.py:28), [`test_protocol.py:46`](../tests/test_protocol.py:46) | `_encode` |
| `EncodeResponse` | [`server.py:128`](../onesmcp_embeddings_linux/server.py:128) | — (формат зафиксирован one-s-mcp) | `/encode` |
| `EncodeHybridResponse` | [`server.py:123`](../onesmcp_embeddings_linux/server.py:123) | [`hybrid_reference.json`](../tests/fixtures/hybrid_reference.json:1), [`verify.py`](../scripts/verify.py:22) | `/encode_hybrid` |
| `RerankRequest` | [`protocol.py:198`](../onesmcp_embeddings_linux/protocol.py:198) | [`test_protocol.py:51`](../tests/test_protocol.py:51) | `_rerank`, `rerank_many` |
| `RerankGroup` | [`protocol.py:32`](../onesmcp_embeddings_linux/protocol.py:32) | [`test_protocol.py:51`](../tests/test_protocol.py:51) | `parse_rerank`, `rerank_many` |
| `RerankResponse` | [`server.py:168`](../onesmcp_embeddings_linux/server.py:168) | — | `/rerank` |
| `ProtocolErrorResponse` | [`protocol.py:89`](../onesmcp_embeddings_linux/protocol.py:89) | [`test_protocol.py:21`](../tests/test_protocol.py:21) | все POST-маршруты, отказы 404 |
| `BadRequest` | [`protocol.py:38`](../onesmcp_embeddings_linux/protocol.py:38) | [`test_protocol.py:47`](../tests/test_protocol.py:47) | парсеры тела → 400 |
| `OpenAIEmbeddingsRequest` | [`protocol.py:232`](../onesmcp_embeddings_linux/protocol.py:232) | [`test_protocol.py:63`](../tests/test_protocol.py:63), [`test_protocol.py:85`](../tests/test_protocol.py:85) | `_openai_embeddings` |
| `OpenAIEmbeddingsResponse` | [`server.py:177`](../onesmcp_embeddings_linux/server.py:177) | — | `/v1/embeddings` |
| `OpenAIError` | [`protocol.py:252`](../onesmcp_embeddings_linux/protocol.py:252) | — | `_openai_embeddings` (отказы формата OpenAI) |
| `OpenAIModelsList` | [`protocol.py:275`](../onesmcp_embeddings_linux/protocol.py:275) | [`test_protocol.py:90`](../tests/test_protocol.py:90) | `GET /v1/models` |
| `HealthResponse` | [`server.py:77`](../onesmcp_embeddings_linux/server.py:77) | — | `GET /health` (liveness) |
| `ComputeProcessorHeader` | [`protocol.py:289`](../onesmcp_embeddings_linux/protocol.py:289) | [`test_protocol.py:98`](../tests/test_protocol.py:98) | [`_check_cpu`](../onesmcp_embeddings_linux/engine.py:308) |
| `EmbeddingsEngine` | [`engine.py:126`](../onesmcp_embeddings_linux/engine.py:126) | [`test_engine.py:49`](../tests/test_engine.py:49) | `_Handler`, `main`, дашборд |
| `HybridVector` | [`engine.py:52`](../onesmcp_embeddings_linux/engine.py:52) | [`hybrid_reference.json`](../tests/fixtures/hybrid_reference.json:1) | `encode_hybrid`, `EncodeHybridResponse` |
| `_CrossEncoder` | [`engine.py:69`](../onesmcp_embeddings_linux/engine.py:69) | [`test_engine.py:25`](../tests/test_engine.py:25) | `rerank_many` |
| `EngineSnapshot` | [`engine.py:143`](../onesmcp_embeddings_linux/engine.py:143) | [`test_engine.py:101`](../tests/test_engine.py:101), [`test_telemetry.py:83`](../tests/test_telemetry.py:83) | `/stats`, `/metrics`, дашборд |
| `DownloadStatus` | [`engine.py:162`](../onesmcp_embeddings_linux/engine.py:162) | [`test_engine.py:75`](../tests/test_engine.py:75) | `EngineSnapshot`, дашборд |
| `GpuMemorySnapshot` | [`engine.py:233`](../onesmcp_embeddings_linux/engine.py:233) | — | `EngineSnapshot`, дашборд |
| `BusyError` | [`engine.py:38`](../onesmcp_embeddings_linux/engine.py:38) | — | `_encode`, `_rerank` → 503 |
| `FailedError` | [`engine.py:44`](../onesmcp_embeddings_linux/engine.py:44) | [`test_engine.py:59`](../tests/test_engine.py:59) | `_encode`, `_rerank` → 500 |
| `CpuComputeForbidden` | [`engine.py:48`](../onesmcp_embeddings_linux/engine.py:48) | — | `_encode` → 503 `gpu_required` |
| `ModelFileFilters` | [`model_files.py:18`](../onesmcp_embeddings_linux/model_files.py:18) | [`test_model_files.py:10`](../tests/test_model_files.py:10), [`test_model_files.py:27`](../tests/test_model_files.py:27) | `prepare_models`, `DownloadCli` |
| `DownloadCli` | [`download.py:17`](../onesmcp_embeddings_linux/download.py:17) | — | оператор башни (console script `onesmcp-embeddings-download-models`) |
| `Record` | [`telemetry.py:17`](../onesmcp_embeddings_linux/telemetry.py:17) | [`test_telemetry.py:13`](../tests/test_telemetry.py:13) | `Telemetry` |
| `Telemetry` | [`telemetry.py:25`](../onesmcp_embeddings_linux/telemetry.py:25) | [`test_telemetry.py:13`](../tests/test_telemetry.py:13), [`test_telemetry.py:31`](../tests/test_telemetry.py:31) | `_Handler`, `/metrics` |
| `TelemetrySnapshot` | [`telemetry.py:38`](../onesmcp_embeddings_linux/telemetry.py:38) | [`test_telemetry.py:20`](../tests/test_telemetry.py:20) | `MetricsPayload`, дашборд |
| `MetricsPayload` | [`server.py:55`](../onesmcp_embeddings_linux/server.py:55) | [`test_telemetry.py:59`](../tests/test_telemetry.py:59) | `DashboardClient` |
| `DashboardClient` | [`dashboard.py:4`](../onesmcp_embeddings_linux/dashboard.py:4) | [`test_telemetry.py:59`](../tests/test_telemetry.py:59) | браузер оператора |
| `SystemdUnit` | [`onesmcp-embeddings.service:1`](../onesmcp-embeddings.service:1) | — | `systemd --user` башни |
| `DockerImage` | [`Dockerfile:1`](../Dockerfile:1) | — | GHCR-образ ([`docker-publish.yml`](../.github/workflows/docker-publish.yml:1)), контейнер башни |
| `PackageMetadata` | [`pyproject.toml:5`](../pyproject.toml:5) | — | pip/uv, console scripts |

## Что изменилось в 0.1.7

- **Самовосстановление прогрева.** [`warm_up_until_ready`](../onesmcp_embeddings_linux/engine.py:551)
  повторяет прогрев после сбоя с паузой
  `ONESMCP_EMBEDDINGS_WARMUP_RETRY_SECONDS` (30 с, верхняя граница 5 минут,
  `0` — один заход). Раньше единственная попытка могла сорваться на докачке
  весов, и служба стояла холодной: клиент, который ждёт `model_loaded: true`,
  переставал присылать запросы, то есть разовый сбой сети превращался в
  вечную деградацию.
- **Причина видна в `/stats`.** Сбой `prepare_models` записывается в
  `model_error`, добавлены `warmup_attempts` и `warmup_retry_at`.
- **Прогрев не выключает реранкер.** Ошибка реранкера при `warming=True` не
  ставит липкий `reranker_failed`: первый настоящий запрос пробует загрузить
  веса снова. Ошибка при обычном запросе по-прежнему выключает реранкер до
  перезапуска.

## Что изменилось в 0.1.9

- **Пустой батч больше не роняет службу.** `EmbeddingsEngine.encode()` и
  `encode_hybrid()` проверяют пустой список до обращения к `FlagEmbedding` и
  возвращают `[]`. `/encode`, `/encode_hybrid` и `/v1/embeddings` с пустым
  входом отвечают `200` и пустым результатом, не занимая GPU. В 0.1.8 такой
  запрос давал `500 engine_failed` из-за `AttributeError` внутри модели.
- **Границы проверены живой нагрузкой.** Контекст 8192/8193/8194/16384/100000
  токенов, батчи до 2048 текстов, тело ровно 8 МиБ и на байт больше, gzip,
  chunked, занятость и параллельные запросы. Подробности и замеры —
  в [`LOAD_TEST.md`](LOAD_TEST.md).

## Что изменилось в 0.1.16

- Guard отключившихся клиентов в `on_gpu` проверяет `is_disconnected()`
  дважды с паузой 50 мс (`client_gone()`). На uvicorn 0.55 при теле запроса
  больше 64 КиБ первый вызов лишь распаузует чтение сокета и всегда `False`;
  без повторной проверки отвалы на реальных батчах не срабатывали вовсе.
  Начатый расчёт не прерывается; отвалившийся запрос — `204` без записи в кэш.

## Что изменилось в 0.1.15

- Дисковый кэш результатов расчёта (cashews + diskcache): `shards=1`,
  `eviction_policy="none"`, без `size_limit`; TTL настраивается
  (`ONESMCP_EMBEDDINGS_CACHE_TTL`, по умолчанию 86400 с), каталог —
  `ONESMCP_EMBEDDINGS_CACHE_DIR` (`~/.cache/onesmcp-embeddings/calc`).
  Ключ — sha256 от JSON настроек службы + маршрут + полезная нагрузка.
- В `compute()` есть pre-check кэша до постановки в очередь GPU-lock; после
  входа в lock выполняется повторная проверка кэша и проверка
  `request.is_disconnected()` (если клиент отвалился — `None` без расчёта,
  маршрут отвечает `204`).
- Dockerfile: `ONESMCP_EMBEDDINGS_CACHE_DIR` и volume
  `/root/.cache/onesmcp-embeddings`. README дополняет пример mount и таблицу env.
- CI tests workflow дополнен `--with diskcache`.

## Что изменилось в 0.1.14

- **Мультивектор наружу: `POST /encode_colbert`.** Маршрут отдаёт все три
  представления `bge-m3` за один проход: `dense` (1024), `sparse_indices` +
  `sparse_values` (лексические веса BM25) и `colbert` — вектор на каждый токен
  для late interaction. До этого клиенты могли получить только dense или
  dense+sparse; третье представление модели, нужное для точного отбора на
  перефразах и редких терминах, было недоступно.
- **Границы отражают цену мультивектора.** До 512 текстов за запрос (против
  2048 у остальных маршрутов), `max_length` по умолчанию 512 и не больше
  `MCP_EMBEDDINGS_MAX_TOKENS`; пустой батч возвращает пустой результат.
- **Возможности видны в состоянии.** `/stats` и `/v1/models` перечисляют
  `capabilities: ["dense", "sparse", "colbert"]`.
- **Совместимость не тронута.** Маршрут — расширение: родная
  `mcp_embeddings` его не знает, старые клиенты и их маршруты работают как
  раньше. Считать близость ColBERT служба не берётся: она отдаёт представления,
  а хранение и формулу late interaction оставляет клиенту.

## Что изменилось в 0.1.13

- **Послойная сборка контейнера.** Зависимости ставятся в окружение
  `/opt/onesmcp` командой `uv sync --frozen --no-install-project` по
  запертому `uv.lock` до `COPY . /src`; сам пакет доустанавливается в него же
  командой `uv pip install --no-deps` в последнем слое. `COPY . /src` раньше
  стоял перед установкой зависимостей, и любая правка кода инвалидировала
  тяжёлый слой: каждая сборка заново скачивала torch, FlagEmbedding и
  transformers. Теперь тяжёлый слой переиспользуется из кэша docker (в CI —
  кэш Buildx `type=gha`) и пересобирается только при правке зависимостей.
  Это же снимает вопрос о прогреве кэша весов: слой весов не затронут.
- **`uv` из официального образа.** Бинарь копируется из
  `ghcr.io/astral-sh/uv:0.12.21` (`COPY --from`), установка скриптом
  `curl astral.sh/.../install.sh | sh` убрана: сборка не зависит от
  доступности astral.sh (на машине разработки он недоступен, локальная
  сборка на этом шаге висла). Контрольная карта
  [docker-image.md](models/telemetry-ops/docker-image.md) описывает рецепт
  0.1.5 — расхождения 0.1.13 перечислены выше.

## Что изменилось в 0.1.12

- **Уникальные ключи строк таблиц.** `row_key` таблиц берётся из источника
  данных: активные запросы — токен запроса из телеметрии, клиенты — пара «IP и
  User-Agent», отказы — порядковый номер записи (`Record.seq`). Раньше ключ
  собирался из времени с точностью до секунды и из короткой подписи клиента,
  поэтому совпадающие запросы, отказы одной секунды и разные версии одного
  браузера сливались в одну строку.
- **Предел доверия к адресу.** `X-Forwarded-For` служба принимает как есть:
  без авторизации на открытом порте адрес клиента подделывается. Это описано в
  README, чтобы панель не читалась как журнал подлинных отправителей.
- **Убраны неработающие `# noqa: BLE001`** в телеметрии и панели.

## Что изменилось в 0.1.11

- **Панель обновляется событиями.** `DashboardHub` получает события
  телеметрии и движка, собирает снимок и точечно обновляет элементы:
  bindable-свойства для текстов, `update_rows` для таблиц, новые `options` для
  ECharts. Перезагрузки страницы по таймеру и `ui.timer` нет.
- **Клиент — первичная группировка.** Телеметрия хранит IP
  (`X-Forwarded-For` → `X-Real-IP` → peer), User-Agent, активные запросы и
  историю по каждому клиенту. Снимок отдаёт `clients`, `clients_total`,
  `active` и маршруты с перечнем клиентов.
- **Новые блоки панели.** KPI, схема потока «клиенты → в работе → GPU →
  модель», donut долей маршрутов, стековые полосы «клиент × маршрут», лента
  запросов и ошибок за 5 минут, карточки клиентов и таблицы активных
  запросов, клиентов, маршрутов и последних отказов.
- **Ассеты панели не считаются запросами.** Маршруты `/_nicegui/` и
  `/socket.io/` исключены из телеметрии.

## Что изменилось в 0.1.10

- **Транспорт — FastAPI + uvicorn.** `build_app()` собирает ASGI-приложение,
  `ui.run()` запускает его; `ThreadingHTTPServer` и ручной разбор запросов
  удалены. `TelemetryMiddleware` пишет каждый ответ в телеметрию, не
  буферизуя тело.
- **Очередь вместо отказа.** Занятость GPU сериализуется замком cashews:
  запрос ждёт своей очереди, а `503` остался только для `warming_up` с
  `Retry-After: 15`. Коды `busy`/`indexing`/`search` больше не возвращаются.
- **Дашборд — страница NiceGUI** `/dashboard`, корень `/` отвечает `307`.
  Телеметрия получила группы отказов, коды и последние отказы.

## Что изменилось в 0.1.8

- **Контекст по умолчанию — максимум токенизатора.** `MCP_EMBEDDINGS_MAX_TOKENS`
  по умолчанию `8192` вместо `512`: это `model_max_length` bge-m3
  (позиционных эмбеддингов 8194). Служба больше не обрезает длинные документы
  молча; прежний предел остаётся доступным переменной окружения. Модель
  обучена на парах до 512 токенов, поэтому на очень длинных текстах качество
  может быть ниже — лимит поднят до максимума, а не потому, что это всегда
  полезно.
- **Текущие параметры в API.** `EmbeddingsEngine.model_parameters()` собирает
  модель, устройство, контекст, размерность вектора, эффективный FP16 и
  параметры реранкера. Блок `model_parameters` добавлен в `snapshot()`, то есть
  в `/stats` и `/metrics`; дашборд выводит его панелью «Параметры модели».
- **Параметры в `/v1/models`.** Карточки моделей теперь несут
  `context_length`, `max_tokens`, `dimensions`, `device`, `fp16`, `role`
  (`embedding`/`reranker`) и вложенный `parameters`. `openai_models_payload`
  принимает готовые карточки-словари и сохраняет дополнительные поля.

## Что изменилось в 0.1.6

Правки сделаны после аудита 0.1.5. Карточки ниже описывают прежнее поведение;
здесь — отличия, на которые опирается код `main`.

- **Версия одна.** `pyproject.toml` читает `__version__` из
  [`__init__.py`](../onesmcp_embeddings_linux/__init__.py:5); `/metrics` и
  дашборд показывают `stats.version`.
- **Коды отказов.** `503` занятости всегда несёт `code` (`warming_up`,
  `indexing`, `search`, `busy`) и `Retry-After`; нехватка весов —
  `500 model_files_missing`, прочие сбои — `engine_failed`.
- **CPU-запрет общий.** `ONESMCP_GPU_REQUIRED=1` проверяется и в
  `_ensure_reranker`; отказ CPU больше не включает липкий `reranker_failed`.
- **Лимиты.** Константы `MAX_TEXT_BYTES` нет: тело — до 8 МиБ
  (`MAX_PLAIN_BODY`), отдельного лимита на текст нет, длинный текст обрезает
  токенизатор.
- **Телеметрия.** `/metrics` принимает `?buckets=`; `/v1/models` исключён как
  служебная проба; последний столбец истории включает правый край, поэтому
  свежие запросы не теряются на грубых часах Windows.
- **Эксплуатация.** Docker-образ собирается из контекста (`COPY . /src`),
  healthcheck смотрит `/stats` на `model_loaded`/`model_error`; systemd-юнит
  получил `Wants=network-online.target`, `Restart=always` и `EnvironmentFile`;
  CI прогоняет pytest.

## Соглашения и известные расхождения

Задокументировано как есть; исправления — задача кода, не документации.

- **Версия теперь одна.** [`__version__`](../onesmcp_embeddings_linux/__init__.py:5) — источник истины; [`pyproject.toml`](../pyproject.toml:40) читает её через `[tool.hatch.version]`, а `/metrics` возвращает в `stats.version`. Расхождение `0.1.1`/`0.1.5` из аудита закрыто в 0.1.6.
- **`ONESMCP_COMPUTE_PASS` читается, но не проверяется.** [`Settings.compute_pass`](../onesmcp_embeddings_linux/config.py:38) заполняется из окружения и нигде дальше не участвует; парольного контроля запросов в службе нет.
- **`embeddings_busy` — всегда `None`.** Поле снимка ([`snapshot()`](../onesmcp_embeddings_linux/engine.py:157)) сохранено для формата one-s-mcp; реальная занятость передаётся полем `busy_with` и holder'ом в отказах.
- **`tools: {}` — заглушка MCP-совместимости** ([`snapshot()`](../onesmcp_embeddings_linux/engine.py:157)); инструментов у службы нет, она не обслуживает протокол MCP.
- **Часть переменных окружения живёт вне `Settings`:** `ONESMCP_EMBEDDINGS_LOGLEVEL` и `HF_HOME` читаются напрямую в [`server.py`](../onesmcp_embeddings_linux/server.py) и [`download.py`](../onesmcp_embeddings_linux/download.py).
- **Docker-образ собирается из контекста того же коммита** ([`Dockerfile`](../Dockerfile:20)), а не из ветки `main`: содержимое образа воспроизводимо, healthcheck проверяет готовность модели, а не только порт.
- **Значения по умолчанию `Settings` вычисляются при импорте модуля** (class body dataclass), поэтому переменные окружения нужно задавать до запуска процесса; подмена `os.environ` после импорта эффекта не даёт.
- **Канон шапки карточки — blockquote.** Все 36 карточек используют единую blockquote-шапку `> **Категория:** … · **Слой:** … · **Исходник:** …`.
- **`docs/` не является источником истины по составу моделей.** Источник истины — код в [`onesmcp_embeddings_linux/`](../onesmcp_embeddings_linux/__init__.py:1); карточки синхронизированы с кодом 0.1.5, а отличия 0.1.6–0.1.16 собраны в разделах выше.

## Открытые вопросы

- Язык документации — русский (принято); имена моделей, полей, кодов ошибок и переменных окружения остаются как в коде. Подтвердить для всех 36 карточек.
- Версия синхронизирована в 0.1.6: единственный источник — [`__version__`](../onesmcp_embeddings_linux/__init__.py:5), манифест читает её динамически. Открытым остаётся только вопрос, показывать ли версию в `/health` (сейчас — в `/stats` и дашборде).
- Считать ли деплой-артефакты ([`Dockerfile`](../Dockerfile:1), [`onesmcp-embeddings.service`](../onesmcp-embeddings.service:1), [`pyproject.toml`](../pyproject.toml:5)) моделями данных? В реестре они числятся как `DockerImage`, `SystemdUnit`, `PackageMetadata`.
- Считать ли `DashboardClient` отдельной моделью (весь JS в [`dashboard.py`](../onesmcp_embeddings_linux/dashboard.py:4)) или частью `MetricsPayload`? В реестре — отдельная модель.
- `ONESMCP_COMPUTE_PASS`: описывать как «запланировано» или как «незакрытый разрыв» с one-s-mcp? В реестре и этой таблице — как факт «читается, не проверяется».
- Нужна ли плоская структура `docs/` вместо слоёв `models/<слой>/`? Сейчас принята слоистая, правила путей выше завязаны на неё.
