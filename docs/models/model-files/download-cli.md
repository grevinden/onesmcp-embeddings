# DownloadCli

> **Категория:** бизнес · **Слой:** файлы модели · **Исходник:** [`main`](../../../onesmcp_embeddings_linux/download.py:17)

## Назначение

Консольная утилита `onesmcp-embeddings-download-models`: предзагружает веса моделей в кэш Hugging Face без запуска службы. Сначала проверяет кэш, скачивает только недостающее и использует те же [`ModelFileFilters`](./model-file-filters.md), что и автозагрузка, поэтому разогретый вручную кэш признаётся движком полным.

## Область применения

- Офлайн-развёртывание: один раз скачать веса при наличии сети, затем запускать службу с `ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=0` ([`README.md:228-242`](../../../README.md:228)).
- Подготовка кэша контейнера перед `docker run` с монтированием тома `-v "$HOME/.cache/huggingface:/root/.cache/huggingface"` ([`README.md:291-295`](../../../README.md:291)).
- Перенос кэша: `--hf-home` переопределяет `HF_HOME` ([`download.py:19-23`](../../../onesmcp_embeddings_linux/download.py:19)).
- Выборочная загрузка: `--repo` и `--only-embedder` для случаев, когда reranker не нужен.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `--hf-home` | `str` | нет | `os.environ.get("HF_HOME")` | записываемый путь | при задании пишется в `os.environ["HF_HOME"]` ([`:38-39`](../../../onesmcp_embeddings_linux/download.py:38)) | каталог кэша Hugging Face |
| `--repo` | `list[str]` | нет | `None` → оба `DEFAULT_REPOS` | `BAAI/bge-m3`, `BAAI/bge-reranker-v2-m3` | `action="append"`, `choices` ([`:24-30`](../../../onesmcp_embeddings_linux/download.py:24)) | повторяемый аргумент, порядок сохраняется |
| `--only-embedder` | флаг | нет | `False` | — | фильтрует список до `DEFAULT_REPOS[0]` ([`:42-43`](../../../onesmcp_embeddings_linux/download.py:42)) | скачать только эмбеддер |

Константы: `DEFAULT_REPOS = ("BAAI/bge-m3", "BAAI/bge-reranker-v2-m3")` ([`download.py:14`](../../../onesmcp_embeddings_linux/download.py:14)); точка входа `onesmcp-embeddings-download-models` ([`pyproject.toml:32`](../../../pyproject.toml:32)).

## Валидация

| Проверка | Поведение | Источник |
| --- | --- | --- |
| значение `--repo` | argparse `choices`; неизвестный репозиторий — выход с кодом 2 | [`:24-30`](../../../onesmcp_embeddings_linux/download.py:24) |
| `--hf-home` | путь не проверяется, пишется в `HF_HOME` как есть | [`:38-39`](../../../onesmcp_embeddings_linux/download.py:38) |
| импорт `huggingface_hub` | ленивый, внутри `main`: без пакета — `ImportError` при запуске | [`:45`](../../../onesmcp_embeddings_linux/download.py:45) |
| полнота кэша | проба `local_files_only=True`; любое исключение пробы → скачивание | [`:52-56`](../../../onesmcp_embeddings_linux/download.py:52) |

## Жизненный цикл

1. `__main__` переключает stdout в utf-8 ([`:62-64`](../../../onesmcp_embeddings_linux/download.py:62)) — русские сообщения в консоли.
2. `main(argv)` разбирает аргументы ([`:19-36`](../../../onesmcp_embeddings_linux/download.py:19)).
3. При заданном `--hf-home` пишет `os.environ["HF_HOME"]` ([`:38-39`](../../../onesmcp_embeddings_linux/download.py:38)).
4. Строит список `repos` ([`:41`](../../../onesmcp_embeddings_linux/download.py:41)); `--only-embedder` сужает его до `BAAI/bge-m3` ([`:42-43`](../../../onesmcp_embeddings_linux/download.py:42)).
5. Лениво импортирует `snapshot_download` ([`:45`](../../../onesmcp_embeddings_linux/download.py:45)) и `snapshot_kwargs` ([`:47`](../../../onesmcp_embeddings_linux/download.py:47)).
6. Для каждого репо: проба `snapshot_download(repo_id=repo, local_files_only=True, **filters)` ([`:53`](../../../onesmcp_embeddings_linux/download.py:53)).
7. Попадание в кэш → печать «{repo} уже есть в кэше {cache}» ([`:58`](../../../onesmcp_embeddings_linux/download.py:58)).
8. Промах → «скачиваю {repo} в кэш {cache}» + полный `snapshot_download(repo_id=repo, **filters)` ([`:55-56`](../../../onesmcp_embeddings_linux/download.py:55)).
9. Печать «готово: {path}» ([`:59`](../../../onesmcp_embeddings_linux/download.py:59)).

## Бизнес-правила и логика создания и изменения

- CLI не запускает движок и не грузит веса в память — только наполняет кэш; служба при старте читает тот же кэш.
- Фильтры берутся из [`snapshot_kwargs`](../../../onesmcp_embeddings_linux/model_files.py:30) ([`:51`](../../../onesmcp_embeddings_linux/download.py:51)): CLI и автозагрузка не могут «разойтись» в наборе файлов.
- `--hf-home` действует только на текущий процесс: запись в `os.environ` выполняется до чтения переменных внутри `huggingface_hub` ([`:38-39`](../../../onesmcp_embeddings_linux/download.py:38)).
- `--repo` и `--only-embedder` совместимы: `--only-embedder` фильтрует уже собранный список ([`:42-43`](../../../onesmcp_embeddings_linux/download.py:42)).
- Поддерживаемые репозитории зашиты в `DEFAULT_REPOS`; добавление модели требует правки и `DEFAULT_REPOS`, и `_MODEL_FILES`.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`ModelFileFilters`](./model-file-filters.md) | поставляет `allow_patterns`/`ignore_patterns` для `snapshot_download` | входит |
| [`Settings`](../config-runtime/settings.md) | служба читает `HF_HOME`/`AUTO_DOWNLOAD` сама; CLI готовит кэш заранее | связано |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | видит разогретый кэш в `prepare_models` и отмечает `cached=True` | потребитель |
| [`DownloadStatus`](../engine/download-status.md) | статусы появятся на дашборде после запуска службы; CLI статусы не публикует | связано |

## Примеры использования

Кэш по умолчанию, обе модели:

```bash
onesmcp-embeddings-download-models
```

Перенос кэша и только эмбеддер (например, для systemd с `AUTO_DOWNLOAD=0`):

```bash
onesmcp-embeddings-download-models --hf-home /var/lib/onesmcp/hf --only-embedder
```

Поверхностный запуск без установки:

```bash
python -m onesmcp_embeddings_linux.download --repo BAAI/bge-m3
```

Прогрев кэша для контейнера ([`README.md:291-295`](../../../README.md:291)):

```bash
onesmcp-embeddings-download-models
docker run -v "$HOME/.cache/huggingface:/root/.cache/huggingface" <image>
```

## Известные ограничения и ловушки

- `--repo` ограничен списком `choices`; скачивать кастомную модель из `Settings` через CLI нельзя — только автозагрузкой службы.
- `except Exception` перехватывает любую ошибку пробы ([`:54`](../../../onesmcp_embeddings_linux/download.py:54)), в том числе сетевую: при недоступной сети и неполном кэше вторая попытка тоже упадёт, и CLI завершится с трейсбеком.
- Значение по умолчанию для `--hf-home` вычисляется при разборе аргументов ([`:19-23`](../../../onesmcp_embeddings_linux/download.py:19)); последующие изменения `HF_HOME` в той же оболочке не влияют на уже запущенный процесс.
- Строка `cache` для печати — `os.environ.get("HF_HOME", "~/.cache/huggingface")` ([`:50`](../../../onesmcp_embeddings_linux/download.py:50)): это отображаемое значение, реальный путь разрешает `huggingface_hub`.
- CLI не проверяет достаточность скачанного набора для FlagEmbedding — за набор отвечают фильтры, а переименование файлов в репозитории проявится только при старте службы ([`./model-file-filters.md`](./model-file-filters.md)).

## Рекомендации по интеграции

- Запускай утилиту в CI/CD или скрипте provisioning перед первым стартом службы: это снимает холодный старт с первого запроса.
- Для systemd используй один и тот же `HF_HOME` в юните и при вызове CLI ([`README.md:228-242`](../../../README.md:228)).
- Не ставь `--only-embedder`, если `ONESMCP_EMBEDDINGS_RERANK_MODE` не `off`: первый `/rerank` всё равно вызовет скачивание reranker.

## Открытые вопросы

- Стоит ли возвращать ненулевой код выхода при частичном успехе (одна модель скачалась, вторая упала).
- Нужен ли произвольный `--repo` вместо жёстких `choices`.

## См. также

- [`ModelFileFilters`](./model-file-filters.md) — откуда берутся фильтры и почему ONNX не качается.
- [`Settings`](../config-runtime/settings.md) — `HF_HOME`, `AUTO_DOWNLOAD`, идентификаторы моделей.
- [`EmbeddingsEngine`](../engine/embeddings-engine.md) — автозагрузка весов на стороне службы.
- [`DownloadStatus`](../engine/download-status.md) — прогресс скачивания на дашборде.
- [Реестр моделей](../../README.md) — общий каталог моделей данных проекта.
