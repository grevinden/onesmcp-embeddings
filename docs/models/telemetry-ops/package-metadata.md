# PackageMetadata

> **Категория:** данные · **Слой:** телеметрия и операции · **Исходник:** [`[project]`](../../../pyproject.toml:5)

## Назначение

Метаданные дистрибутива `onesmcp-embeddings-linux` по PEP 621: весь [`pyproject.toml`](../../../pyproject.toml:1) — имя и версия пакета ([`:6-7`](../../../pyproject.toml:6)), ограничение Python ([`:10`](../../../pyproject.toml:10)), шесть runtime-зависимостей ([`:18-25`](../../../pyproject.toml:18)), dev-extra ([`:27-28`](../../../pyproject.toml:27)), две консольные команды ([`:30-32`](../../../pyproject.toml:30)), цель сборки wheel ([`:37-38`](../../../pyproject.toml:37)) и конфигурация pytest ([`:40-41`](../../../pyproject.toml:40)). Сборка — hatchling ([`:1-3`](../../../pyproject.toml:1)). Эти данные определяют, что именно ставят `uv tool install`/`uvx` ([`README.md:47-56`](../../../README.md:47)) и что попадает в Docker-образ ([`./docker-image.md`](./docker-image.md)).

## Область применения

- Установка пакета: `uvx --from git+...@v0.1.5` и `uv tool install --from git+...@v0.1.5` читают `[project]` при разрешении и установке ([`README.md:47-48`](../../../README.md:47), [`README.md:55-56`](../../../README.md:55)).
- Сборка образа: `uv tool install` в Dockerfile берёт `[project]` удалённого `main` ([`Dockerfile:20-23`](../../../Dockerfile:20)).
- Разработка: `uv sync --extra dev` + `uv run pytest` ([`README.md:351-352`](../../../README.md:351)); wheel собирается из пакета `onesmcp_embeddings_linux` ([`:38`](../../../pyproject.toml:38)).
- Публикация: тег `v*` триггерит workflow сборки образа ([`.github/workflows/docker-publish.yml:7-8`](../../../.github/workflows/docker-publish.yml:7)).

## Атрибуты

| Поле | Значение | Строка |
| --- | --- | --- |
| `[build-system] requires` | `hatchling>=1.27`, backend `hatchling.build` | [`:1-3`](../../../pyproject.toml:1) |
| `name` | `onesmcp-embeddings-linux` (имя дистрибутива) | [`:6`](../../../pyproject.toml:6) |
| `version` | `0.1.5` — канонический источник версии | [`:7`](../../../pyproject.toml:7) |
| `description` | HTTP-служба эмбеддингов, совместимая с `mcp_embeddings` из one-s-mcp, для Linux с GPU | [`:8`](../../../pyproject.toml:8) |
| `readme` | `README.md` | [`:9`](../../../pyproject.toml:9) |
| `requires-python` | `>=3.11` | [`:10`](../../../pyproject.toml:10) |
| `license` | `{ file = "LICENSE" }` (MIT, [`README.md:361-363`](../../../README.md:361)) | [`:11`](../../../pyproject.toml:11) |
| `authors` | `[{ name = "user" }]` — плейсхолдер | [`:12`](../../../pyproject.toml:12) |
| `keywords` | `1c`, `one-s-mcp`, `embeddings`, `bge-m3`, `mcp` | [`:13`](../../../pyproject.toml:13) |
| `classifiers` | `Programming Language :: Python :: 3`, `Operating System :: POSIX :: Linux` | [`:14-17`](../../../pyproject.toml:14) |
| `dependencies` | `flagembedding==1.4.0` ([`:19`](../../../pyproject.toml:19)), `torch>=2.13,<3` ([`:20`](../../../pyproject.toml:20)), `transformers>=5.10.1,<6` ([`:21`](../../../pyproject.toml:21)), `numpy>=2,<3` ([`:22`](../../../pyproject.toml:22)), `sentencepiece>=0.2` ([`:23`](../../../pyproject.toml:23)), `huggingface-hub>=1.5,<3` ([`:24`](../../../pyproject.toml:24)) | [`:18-25`](../../../pyproject.toml:18) |
| `optional-dependencies.dev` | `pytest>=8,<10` | [`:27-28`](../../../pyproject.toml:27) |
| `scripts` | `onesmcp-embeddings-linux = onesmcp_embeddings_linux.server:main` ([`:31`](../../../pyproject.toml:31)); `onesmcp-embeddings-download-models = onesmcp_embeddings_linux.download:main` ([`:32`](../../../pyproject.toml:32)) | [`:30-32`](../../../pyproject.toml:30) |
| `urls.Homepage` | `https://github.com/grevinden/onesmcp-embeddings` | [`:34-35`](../../../pyproject.toml:34) |
| `[tool.hatch.build.targets.wheel] packages` | `["onesmcp_embeddings_linux"]` | [`:37-38`](../../../pyproject.toml:37) |
| `[tool.pytest.ini_options] testpaths` | `["tests"]` | [`:40-41`](../../../pyproject.toml:40) |

В файле отсутствуют: `[project.scripts]`-дубли, dynamic-поля, entry points плагинов, индексы репозиториев, конфиги mypy/ruff.

## Валидация

- `requires-python >=3.11` ([`:10`](../../../pyproject.toml:10)) обеспечивает установщик (PEP 621) при установке, а не код в рантайме.
- Точное совпадение версии (`==`) задано только для `flagembedding==1.4.0` ([`:19`](../../../pyproject.toml:19)); остальные — диапазоны, конфликты разрешает uv/pip. Нижняя граница `huggingface-hub>=1.5` продиктована требованием `transformers 5.x` ([`CHANGELOG.md:55`](../../../CHANGELOG.md:55)), нижняя граница `transformers>=5.10.1` — отозванным выпуском `5.10.0` ([`CHANGELOG.md:56`](../../../CHANGELOG.md:56)).
- `pytest` доступен только через extra `dev` ([`:28`](../../../pyproject.toml:28)); пути тестов — `testpaths = ["tests"]` ([`:41`](../../../pyproject.toml:41)).
- Метаданные версии тестами не проверяются; в CI нет тестового job — в [`.github/workflows/`](../../../.github/workflows/docker-publish.yml:1) единственный файл [`docker-publish.yml`](../../../.github/workflows/docker-publish.yml:1).

## Жизненный цикл

1. **Релиз** — правка `version` ([`:7`](../../../pyproject.toml:7)) + новая секция в [`CHANGELOG.md`](../../../CHANGELOG.md:3) (например `0.1.5`, [`CHANGELOG.md:3-13`](../../../CHANGELOG.md:3)) + строка текущей версии в [`README.md:359`](../../../README.md:359).
2. **Тег** — `vX.Y.Z` ([`README.md:359`](../../../README.md:359)); push тега `v*` запускает публикацию образа в GHCR ([`.github/workflows/docker-publish.yml:7-8`](../../../.github/workflows/docker-publish.yml:7), [`:38-39`](../../../.github/workflows/docker-publish.yml:38)).
3. **Установка** — инсталлятор читает `[project]`, ставит зависимости ([`:18-25`](../../../pyproject.toml:18)) и генерирует консольные скрипты из `[project.scripts]` ([`:30-32`](../../../pyproject.toml:30)) в `~/.local/bin` ([`./systemd-unit.md`](./systemd-unit.md)).
4. **Расхождение** — при релизах 0.1.2–0.1.5 константа `__version__` не обновлялась и осталась `0.1.1` ([`onesmcp_embeddings_linux/__init__.py:3`](../../../onesmcp_embeddings_linux/__init__.py:3), история — [`CHANGELOG.md:53-57`](../../../CHANGELOG.md:53)).

## Бизнес-правила и логика создания и изменения

### Версия: источник → значение

Каноническая версия — `pyproject.toml`; остальные места поддерживаются вручную и разошлись (код не правится, фиксируется как факт):

| Источник | Значение | Строка |
| --- | --- | --- |
| `[project] version` (каноническая, попадает в метаданные wheel) | `0.1.5` | [`pyproject.toml:7`](../../../pyproject.toml:7) |
| Верхняя секция журнала изменений | `0.1.5` | [`CHANGELOG.md:3`](../../../CHANGELOG.md:3) |
| Текст «Текущая версия — 0.1.5» | `0.1.5` | [`README.md:359`](../../../README.md:359) |
| Константа `__version__` пакета | `0.1.1` — устарела | [`__init__.py:3`](../../../onesmcp_embeddings_linux/__init__.py:3) |
| Теги установки в примерах | `@v0.1.5` | [`README.md:47`](../../../README.md:47), [`README.md:55`](../../../README.md:55) |

### Зависимости: сверка трёх источников

| Источник | Содержание | Статус |
| --- | --- | --- |
| [`pyproject.toml:18-25`](../../../pyproject.toml:18) | 6 runtime-зависимостей, исполняемый источник при установке | актуально |
| [`requirements.txt:4-9`](../../../requirements.txt:4) | те же шесть спецификаций дословно; комментарий: версии сверены с поставкой one-s-mcp и живой службой 60174 ([`:1`](../../../requirements.txt:1)) | ручная копия |
| [`uv.lock`](../../../uv.lock:1) | лок-файл: 2582 строки, `version = 1`, `revision = 3`, `requires-python = ">=3.11"` ([`:1-3`](../../../uv.lock:1)) | содержимое построчно не сверялось (см. открытые вопросы) |

Профиль CUDA: `requirements.txt:2-3` предупреждает, что на Linux с CUDA вместо дефолтной сборки torch нужна сборка под свой драйвер, например `uv pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cu124` ([`requirements.txt:2-3`](../../../requirements.txt:2)); в `pyproject.toml` такого указания нет.

### Точки входа

| Скрипт | Определён | Исполняется |
| --- | --- | --- |
| `onesmcp-embeddings-linux` | [`pyproject.toml:31`](../../../pyproject.toml:31) | `CMD` образа ([`Dockerfile:32`](../../../Dockerfile:32)); `ExecStart=%h/.local/bin/onesmcp-embeddings-linux` юнита ([`onesmcp-embeddings.service:15`](../../../onesmcp-embeddings.service:15)) |
| `onesmcp-embeddings-download-models` | [`pyproject.toml:32`](../../../pyproject.toml:32) | CLI предзагрузки весов ([`../model-files/download-cli.md`](../model-files/download-cli.md), [`README.md:69-70`](../../../README.md:69)) |

## Связи

- [`./docker-image.md`](./docker-image.md) — образ ставит этот пакет из удалённого `main`, версия в образе = версия `main`.
- [`./systemd-unit.md`](./systemd-unit.md) — юнит запускает консольный скрипт, сгенерированный из `[project.scripts]`.
- [`../config-runtime/settings.md`](../config-runtime/settings.md) — рантайм-настройка переменными окружения, независима от метаданных.
- [`../model-files/download-cli.md`](../model-files/download-cli.md) — второй entry point ([`:32`](../../../pyproject.toml:32)).
- [`../protocol/protocol-limits.md`](../protocol/protocol-limits.md) — ограничения протокола, которые несёт установленный пакет.
- [`../engine/engine-snapshot.md`](../engine/engine-snapshot.md) — состояние движка установленного сервиса.

## Примеры использования

```bash
# установка конкретной версии (README.md:55-56)
uv tool install --from git+https://github.com/grevinden/onesmcp-embeddings@v0.1.5 \
    onesmcp-embeddings-linux

# запуск службы: аргументов команда не принимает (в server:main нет argparse,
# server.py:248) и сразу стартует на дефолтах 127.0.0.1:60174 (config.py:33-34)
onesmcp-embeddings-linux

# вторая команда, наоборот, с argparse: --hf-home, --repo, --only-embedder
onesmcp-embeddings-download-models --help   # download.py:17-36

# тесты только с extra dev (README.md:351-352; pyproject.toml:28, :41)
uv sync --extra dev && uv run pytest -q
```

```python
from importlib.metadata import version
import onesmcp_embeddings_linux

version("onesmcp-embeddings-linux")      # '0.1.5' — из метаданных пакета
onesmcp_embeddings_linux.__version__     # '0.1.1' — устаревшая константа, __init__.py:3
```

## Известные ограничения и ловушки

- **Имя дистрибутива ≠ имя модуля**: ставят `onesmcp-embeddings-linux` ([`:6`](../../../pyproject.toml:6)), импортируют `onesmcp_embeddings_linux` ([`:38`](../../../pyproject.toml:38)).
- **`__version__` врёт**: константа `0.1.1` ([`__init__.py:3`](../../../onesmcp_embeddings_linux/__init__.py:3)) не обновлялась с релиза 0.1.1; для отчёта версии использовать `importlib.metadata.version`.
- **git-установка без тега тянет `main`**: пример Dockerfile — `@main` ([`Dockerfile:21`](../../../Dockerfile:21)); воспроизводимость даёт только `@vX.Y.Z` ([`README.md:47`](../../../README.md:47)).
- **`torch>=2.13,<3` ([`:20`](../../../pyproject.toml:20)) тянет дефолтные колёса PyPI с CUDA-бандлом**; сборка под конкретный драйвер (cu124) требует отдельного индекса ([`requirements.txt:2-3`](../../../requirements.txt:2)).
- **`requirements.txt` — ручная копия зависимостей** ([`requirements.txt:4-9`](../../../requirements.txt:4)): синхронизацию с `pyproject.toml` ничего не проверяет, риск дрейфа.
- **CI не запускает тесты**: единственный workflow — [`docker-publish.yml`](../../../.github/workflows/docker-publish.yml:1), он только собирает образ; pytest нигде в CI не вызывается.
- **`authors = [{ name = "user" }]`** ([`:12`](../../../pyproject.toml:12)) — плейсхолдер вместо реального автора.

## Рекомендации по интеграции

- Релиз оформлять в трёх местах согласованно: `version` ([`:7`](../../../pyproject.toml:7)), секция [`CHANGELOG.md`](../../../CHANGELOG.md:3), тег `vX.Y.Z` ([`README.md:359`](../../../README.md:359)).
- Установку в окружениях фиксировать тегом (`@vX.Y.Z`), как в примерах README ([`:47`](../../../README.md:47), [`:55`](../../../README.md:55)), а не веткой.
- Версию сервиса читать через `importlib.metadata.version("onesmcp-embeddings-linux")`, игнорируя `__version__`.
- При смене зависимостей править `pyproject.toml` и синхронно обновлять `requirements.txt` и `uv.lock` (`uv lock`), иначе три источника разъедутся.

## Открытые вопросы

- Синхронизировать ли `__version__` с метаданными пакета (например, через `importlib.metadata.version` в [`__init__.py:3`](../../../onesmcp_embeddings_linux/__init__.py:3))? Код в рамках карточки не правится.
- Актуален ли `uv.lock` ([`uv.lock:1-3`](../../../uv.lock:1)): содержимое не сверялось построчно с `pyproject.toml:18-25`.
- Нужен ли `requirements.txt` как дублирующая копия, или его исключить в пользу `pyproject.toml`/`uv.lock`?
- Добавить ли CI job с `pytest` — сейчас тесты в CI не выполняются?
- Заменить ли плейсхолдер автора `user` ([`:12`](../../../pyproject.toml:12)) на реальное имя?

## См. также

- [`./docker-image.md`](./docker-image.md) — как пакет попадает в контейнер.
- [`./systemd-unit.md`](./systemd-unit.md) — запуск консольного скрипта юнитом.
- [`../config-runtime/settings.md`](../config-runtime/settings.md) — конфигурация установленного сервиса.
- [`../model-files/download-cli.md`](../model-files/download-cli.md) — второй консольный скрипт.
- [`docs/README.md`](../../README.md) — обзор архитектуры и реестр моделей.
