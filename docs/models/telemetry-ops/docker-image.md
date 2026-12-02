# DockerImage

> **Категория:** гибрид · **Слой:** телеметрия и операции · **Исходник:** [`Dockerfile`](../../../Dockerfile:1)

## Назначение

Рецепт сборки продуктового контейнерного образа HTTP-службы эмбеддингов: весь файл, 9 директив — `FROM`, `ENV`, `RUN`×3, `VOLUME`, `EXPOSE`, `HEALTHCHECK`, `CMD` ([`Dockerfile`](../../../Dockerfile:1)). База — CUDA 13 runtime для NVIDIA ([`Dockerfile:1`](../../../Dockerfile:1)); приложение НЕ собирается из контекста сборки, а ставится `uv tool install` из удалённой ветки `main` — комментарий говорит об этом прямо ([`Dockerfile:3-5`](../../../Dockerfile:3), [`README.md:263-266`](../../../README.md:263)). Образ один для всех видеокарт NVIDIA, отдельных вариантов под разные карты нет ([`Dockerfile:3-4`](../../../Dockerfile:3)). Артефакт публикуется в GitHub Container Registry workflow'ом ([`.github/workflows/docker-publish.yml:1`](../../../.github/workflows/docker-publish.yml:1)).

## Область применения

- Контейнерный деплой на Linux-хост с NVIDIA GPU: обязателен `nvidia-container-toolkit` и флаг `--gpus all` ([`README.md:302-303`](../../../README.md:302)).
- Альтернативы образу: нативная установка с пользовательским юнитом systemd ([`./systemd-unit.md`](./systemd-unit.md)) и разовый `uvx` ([`README.md:44-49`](../../../README.md:44)). Образ — способ поставки «потянул из GHCR, не клонируя репозиторий» ([`README.md:273-278`](../../../README.md:273)).
- Внутри контейнера исполняется та же служба ([`../protocol/health-response.md`](../protocol/health-response.md)), настроенная ENV-переменными, которые читает [`Settings`](../config-runtime/settings.md) ([`config.py`](../../../onesmcp_embeddings_linux/config.py)).

## Параметры

Директивы построчно:

| Директива | Значение | Назначение |
| --- | --- | --- |
| `FROM` | `nvidia/cuda:13.5.0-runtime-ubuntu24.04` ([`:1`](../../../Dockerfile:1)) | runtime CUDA 13 без тулкита компиляции, Ubuntu 24.04; единая база для всех NVIDIA ([`:3-4`](../../../Dockerfile:3)) |
| `ENV DEBIAN_FRONTEND` | `noninteractive` ([`:6`](../../../Dockerfile:6)) | apt без интерактивных вопросов |
| `ENV PYTHONUNBUFFERED` | `1` ([`:7`](../../../Dockerfile:7)) | буферизация stdout отключена — логи сразу видны в `docker logs` |
| `ENV PATH` | `/root/.local/bin:$PATH` ([`:8`](../../../Dockerfile:8)) | бинарь `uv tool install` находится без полного пути |
| `ENV ONESMCP_EMBEDDINGS_HOST` | `0.0.0.0` ([`:9`](../../../Dockerfile:9)) | переопределяет дефолт `127.0.0.1` ([`config.py:33`](../../../onesmcp_embeddings_linux/config.py:33)): слушать все интерфейсы контейнера |
| `ENV ONESMCP_EMBEDDINGS_PORT` | `80` ([`:10`](../../../Dockerfile:10)) | переопределяет дефолт `60174` ([`config.py:34`](../../../onesmcp_embeddings_linux/config.py:34)) |
| `ENV ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD` | `1` ([`:11`](../../../Dockerfile:11)) | скачивать веса при первом старте (в коде дефолт тоже `True`, [`config.py:41`](../../../onesmcp_embeddings_linux/config.py:41)) |
| `RUN apt-get` | `python3 python3-venv python3-pip git ca-certificates curl libgomp1` ([`:13-16`](../../../Dockerfile:13)) | интерпретатор, `git` для uv, сертификаты, `curl` для установщика, `libgomp1` — OpenMP для torch; apt-кэш удалён в том же слое ([`:16`](../../../Dockerfile:16)) |
| `RUN` установщик uv | `curl -LsSf https://astral.sh/uv/0.12.21/install.sh \| sh` ([`:18`](../../../Dockerfile:18)) | версия uv зафиксирована (0.12.21), но контрольная сумма скрипта не проверяется |
| `RUN uv tool install` | `--from "git+https://github.com/grevinden/onesmcp-embeddings@main" onesmcp-embeddings-linux && uv cache clean` ([`:20-23`](../../../Dockerfile:20)) | приложение ставится из удалённого `main`, а не из контекста сборки (см. ловушки) |
| `VOLUME` | `/root/.cache/huggingface` ([`:26`](../../../Dockerfile:26)) | точка монтирования кэша Hugging Face; `HF_HOME` намеренно не задаётся ([`:25`](../../../Dockerfile:25)) |
| `EXPOSE` | `80` ([`:27`](../../../Dockerfile:27)) | метаданные о внутреннем порте; сам по себе ничего не публикует |
| `HEALTHCHECK` | `--interval=30s --timeout=3s --start-period=1800s --retries=3`, `CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:80/health', timeout=2)"]` ([`:29-30`](../../../Dockerfile:29)) | проба `/health` каждые 30 с; льготные 30 минут на первую загрузку весов ([`CHANGELOG.md:17-19`](../../../CHANGELOG.md:17)) |
| `CMD` | `["onesmcp-embeddings-linux"]` ([`:32`](../../../Dockerfile:32)) | консольный скрипт `onesmcp_embeddings_linux.server:main` ([`pyproject.toml:31`](../../../pyproject.toml:31)) |

В файле отсутствуют: `COPY`/`ADD` (контекст сборки не участвует в коде приложения), `WORKDIR`, `USER`, `ENTRYPOINT`, `LABEL`, `STOPSIGNAL`, многоэтапная сборка.

## Валидация

- Dockerfile не проверяется тестами: в [`tests/`](../../../tests/test_engine.py:1) обращений к docker нет; CI только собирает образ ([`.github/workflows/docker-publish.yml:43-51`](../../../.github/workflows/docker-publish.yml:43)), не запуская и не тестируя его.
- Единственная runtime-проверка — healthcheck ([`:29-30`](../../../Dockerfile:29)): `urlopen` считает успешным любой HTTP-код `< 400`, а `/health` отвечает `{"ok": true}` независимо от состояния моделей ([`server.py:77-78`](../../../onesmcp_embeddings_linux/server.py:77), [`../protocol/health-response.md`](../protocol/health-response.md)).
- Значения ENV проходят через [`_env`](../../../onesmcp_embeddings_linux/config.py:9) (пустая строка = default) и [`_env_bool`](../../../onesmcp_embeddings_linux/config.py:14) при импорте [`config.py`](../../../onesmcp_embeddings_linux/config.py) ([`../config-runtime/settings.md`](../config-runtime/settings.md)).

## Жизненный цикл

1. **Триггеры сборки** — push в `main`, push тега `v*`, ручной `workflow_dispatch` ([`.github/workflows/docker-publish.yml:3-9`](../../../.github/workflows/docker-publish.yml:3)).
2. **Сборка** — checkout ([`:20`](../../../.github/workflows/docker-publish.yml:20)), buildx ([`:23`](../../../.github/workflows/docker-publish.yml:23)), логин в `ghcr.io` под `github.actor` с `GITHUB_TOKEN` ([`:26-30`](../../../.github/workflows/docker-publish.yml:26)); кэш слоёв gha ([`:50-51`](../../../.github/workflows/docker-publish.yml:50)).
3. **Теги и push** — `docker/metadata-action@v5` ([`:34`](../../../.github/workflows/docker-publish.yml:34)) для образа `ghcr.io/${{ github.repository }}` ([`:36`](../../../.github/workflows/docker-publish.yml:36)), затем `docker/build-push-action@v6` с `push: true` ([`:44-48`](../../../.github/workflows/docker-publish.yml:44)).
4. **Старт контейнера** — `CMD` запускает службу ([`:32`](../../../Dockerfile:32)); при `AUTO_DOWNLOAD=1` веса качаются в кэш ([`:11`](../../../Dockerfile:11), [`:26`](../../../Dockerfile:26)), прогресс виден на дашборде ([`./dashboard-client.md`](./dashboard-client.md), [`../engine/download-status.md`](../engine/download-status.md)).
5. **Health-статус** — первые 30 минут действуют как `start-period` ([`:29`](../../../Dockerfile:29)): сбои пробы не учитываются; далее интервал 30 с, `timeout=3s`, три неудачи подряд → `unhealthy`.

### Теги GHCR

| Тег | Правило | Строка |
| --- | --- | --- |
| `<version>` (например `0.1.5`) | `type=semver,pattern={{version}}` — появляется только при push тега `v*` | [`:38`](../../../.github/workflows/docker-publish.yml:38) |
| `v<version>` | `type=semver,pattern=v{{version}}` | [`:39`](../../../.github/workflows/docker-publish.yml:39) |
| `sha-<commit>` | `type=sha` — на каждой сборке | [`:40`](../../../.github/workflows/docker-publish.yml:40) |
| `latest` | `type=raw,value=latest,enable=true` — на каждой сборке, включая push в `main` | [`:41`](../../../.github/workflows/docker-publish.yml:41) |

Semver берётся из git-тега `v*` ([`:7-8`](../../../.github/workflows/docker-publish.yml:7)), а не из `pyproject.toml`; версия приложения внутри образа определяется состоянием удалённого `main` на момент сборки ([`Dockerfile:20-23`](../../../Dockerfile:20)).

## Бизнес-правила и логика создания и изменения

- **Слушатель всегда `0.0.0.0`** ([`:9`](../../../Dockerfile:9)): ENV можно только переопределить через `docker run -e`, но не отменить; публикация на хост — ответственность оператора: безопасно `-p 127.0.0.1:80:80`, для LAN — `-p 80:80` без авторизации, ограничивать фаерволом ([`README.md:292`](../../../README.md:292), [`README.md:304-306`](../../../README.md:304)).
- **Внутренний порт меняется переменной** `ONESMCP_EMBEDDINGS_PORT` ([`README.md:297`](../../../README.md:297)), но `EXPOSE 80` ([`:27`](../../../Dockerfile:27)) и URL healthcheck ([`:30`](../../../Dockerfile:30)) жёстко зафиксированы на 80.
- **`AUTO_DOWNLOAD=1` делает контейнер без сети к Hugging Face неработоспособным**: служба поднимется, но модель никогда не будет готова; уже скачанные веса из кэша повторно не загружаются ([`README.md:297-299`](../../../README.md:297)).
- **GPU подключается только явно**: `--gpus all` + `nvidia-container-toolkit` ([`README.md:302-303`](../../../README.md:302)); без видеокарты код молча уходит на `cpu` ([`engine.py:59-66`](../../../onesmcp_embeddings_linux/engine.py:59)), жёсткий запрет CPU даёт лишь `ONESMCP_GPU_REQUIRED=1` ([`config.py:37`](../../../onesmcp_embeddings_linux/config.py:37)).
- **Кэш весов персистентен только при монтировании**: `VOLUME` ([`:26`](../../../Dockerfile:26)) объявляет точку монтирования; без `-v` веса живут в анонимном volume и теряются с удалением контейнера.
- **Изменение образа** = правка `Dockerfile` + merge в `main` (сборка берёт код оттуда, [`:21`](../../../Dockerfile:21)); версия приложения здесь не указывается вовсе.

## Связи

- [`../config-runtime/settings.md`](../config-runtime/settings.md) — читает ENV образа при импорте; дефолты `127.0.0.1:60174` перебиты на `0.0.0.0:80`.
- [`./systemd-unit.md`](./systemd-unit.md) — альтернативный деплой той же службы: localhost-адрес, порт `60174`, тот же бинарь из `uv tool install`.
- [`./metrics-payload.md`](./metrics-payload.md), [`./dashboard-client.md`](./dashboard-client.md) — наблюдение за запущенным контейнером.
- [`../protocol/health-response.md`](../protocol/health-response.md) — эндпоинт, на который ходит healthcheck.
- [`../engine/download-status.md`](../engine/download-status.md) — что происходит внутри льготных 30 минут `start-period`.
- [`../model-files/download-cli.md`](../model-files/download-cli.md) — второй консольный скрипт `onesmcp-embeddings-download-models`, тоже установлен в образе ([`pyproject.toml:32`](../../../pyproject.toml:32)).
- [`./package-metadata.md`](./package-metadata.md) — версия пакета и точка входа, ставящиеся в образ.

## Примеры использования

```bash
# запуск с публикацией только на localhost и переиспользованием кэша (README.md:291-295)
docker run --rm --gpus all -p 127.0.0.1:80:80 \
  -v "$HOME/.cache/huggingface:/root/.cache/huggingface" \
  ghcr.io/grevinden/onesmcp-embeddings:0.1.5

# readiness и нагрузка (README.md:308-311)
curl -s http://127.0.0.1/health
curl -s http://127.0.0.1/metrics | jq '.stats.model_loaded'

# альтернативный старт в образе — модуль вместо консольного скрипта
docker run --rm --gpus all -p 127.0.0.1:80:80 \
  ghcr.io/grevinden/onesmcp-embeddings:latest \
  python3 -m onesmcp_embeddings_linux
```

```bash
# локальная сборка (README.md:280-282) — ВНИМАНИЕ: код возьмётся из удалённого
# main (Dockerfile:20-23), локальные правки в образ не попадут
docker build -t onesmcp-embeddings:local .
```

## Известные ограничения и ловушки

- **Установка из `@main`, а не из контекста сборки** ([`:21`](../../../Dockerfile:21)): `docker build .` игнорирует локальные исходники; сборка невоспроизводима — два билда в разные часы дают разный код.
- **Тег образа и код внутри образа могут разойтись**: semver-тег задаёт git-тег `v*` ([`.github/workflows/docker-publish.yml:38-39`](../../../.github/workflows/docker-publish.yml:38)), а содержимое — удалённый `main` на момент сборки ([`Dockerfile:21`](../../../Dockerfile:21)).
- **Зависимости в образе не зафиксированы**: `uv tool install` разрешает их по `pyproject.toml` удалённого `main` ([`pyproject.toml:18-25`](../../../pyproject.toml:18)); `uv.lock` в сборке не участвует.
- **`uv cache clean` в том же `RUN`** ([`:23`](../../../Dockerfile:20)) — это единственно верная расстановка; перенос в отдельный `RUN` оставил бы кэш в предыдущем слое и раздул образ.
- **Крупная база**: CUDA 13 runtime ([`:1`](../../../Dockerfile:1)) плюс torch — образ занимает гигабайты даже до загрузки весов.
- **`curl ... | sh` без проверки контрольной суммы** ([`:18`](../../../Dockerfile:18)): доверие к astral.sh; зафиксирована версия uv, но не содержимое скрипта.
- **Healthcheck не различает «прогревается» и «мёртв»**: `/health` отвечает `{"ok": true}` всегда ([`server.py:77-78`](../../../onesmcp_embeddings_linux/server.py:77)); процесс с упавшей загрузкой модели остаётся `healthy`.
- **URL healthcheck жёстко содержит порт 80** ([`:30`](../../../Dockerfile:30)): при `-e ONESMCP_EMBEDDINGS_PORT=8080` контейнер станет `unhealthy` ([`README.md:297`](../../../README.md:297)).
- **`EXPOSE 80` не публикует порт** ([`:27`](../../../Dockerfile:27)): без `-p` служба с хоста недоступна.
- **Формулировка README расходится с кодом**: «без видеокарты расчёт эмбеддингов запрещён» ([`README.md:303-304`](../../../README.md:303)), но без `ONESMCP_GPU_REQUIRED=1` fallback на CPU молчаливый ([`engine.py:59-66`](../../../onesmcp_embeddings_linux/engine.py:59)).

## Рекомендации по интеграции

- В деплое фиксировать версию: `<version>`/`v<version>` ([`.github/workflows/docker-publish.yml:38-39`](../../../.github/workflows/docker-publish.yml:38)), а не `latest`; для расследований — `sha-<commit>` ([`:40`](../../../.github/workflows/docker-publish.yml:40)).
- Всегда монтировать кэш: `-v "$HOME/.cache/huggingface:/root/.cache/huggingface"` ([`README.md:293`](../../../README.md:293)) — иначе веса качаются при каждом пересоздании контейнера.
- Держать `-p 127.0.0.1:80:80` за reverse-proxy; `-p 80:80` — только под фаерволом ([`README.md:304-306`](../../../README.md:304)).
- readiness для оркестраторов строить по `stats.model_loaded` из `/metrics` ([`./metrics-payload.md`](./metrics-payload.md)), а не по docker-статусу здоровья.
- Локальные правки проверять нативно (`uv run python -m onesmcp_embeddings_linux`, [`README.md:353`](../../../README.md:353)); образ пересобирать только после merge в `main`.

## Открытые вопросы

- Зафиксировать ли `uv tool install` на теге (`@vX.Y.Z`) вместо `@main` ([`Dockerfile:21`](../../../Dockerfile:21)), чтобы образ стал воспроизводимым?
- Передавать ли `uv.lock` в сборку (сейчас контекст не используется, зависимости разрешаются заново)?
- Ставить ли в образ `ONESMCP_GPU_REQUIRED=1`, чтобы соответствовать формулировке README о запрете расчёта без GPU ([`README.md:303-304`](../../../README.md:303), [`engine.py:59-66`](../../../onesmcp_embeddings_linux/engine.py:59))?
- Перевести ли healthcheck на `/metrics` с проверкой `stats.model_loaded` и порт из переменной окружения ([`Dockerfile:30`](../../../Dockerfile:30))?
- Нужен ли непривилегированный `USER` (сейчас всё работает от root, кэш — в `/root/.cache`, [`:26`](../../../Dockerfile:26))?

## См. также

- [`./package-metadata.md`](./package-metadata.md) — версия пакета и консольные скрипты, ставящиеся в образ.
- [`./systemd-unit.md`](./systemd-unit.md) — нативная альтернатива контейнеру.
- [`../config-runtime/settings.md`](../config-runtime/settings.md) — переменные окружения, которые задаёт образ.
- [`../protocol/health-response.md`](../protocol/health-response.md) — цель healthcheck-пробы.
- [`../engine/download-status.md`](../engine/download-status.md) — загрузка весов в `start-period`.
- [`docs/README.md`](../../README.md) — обзор архитектуры и реестр моделей.
