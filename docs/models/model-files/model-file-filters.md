# ModelFileFilters

> **Категория:** данные · **Слой:** файлы модели · **Исходник:** [`_MODEL_FILES`](../../../onesmcp_embeddings_linux/model_files.py:18)

## Назначение

Справочник файлов, которые реально нужны моделям службы, в виде аргументов `snapshot_download` (`allow_patterns` / `ignore_patterns`). Без фильтров `snapshot_download` тянет весь репозиторий: в `BAAI/bge-m3` вместе с нужным `pytorch_model.bin` (~2.27 ГБ) скачивается ещё и `onnx/model.onnx_data` (~2.27 ГБ), который FlagEmbedding не использует ([`model_files.py:2-7`](../../../onesmcp_embeddings_linux/model_files.py:2)).

## Область применения

- Автозагрузка весов при старте службы: [`prepare_models`](../../../onesmcp_embeddings_linux/engine.py:457) вызывает [`snapshot_kwargs`](../../../onesmcp_embeddings_linux/engine.py:484) для каждого репозитория из [`_model_repos`](../../../onesmcp_embeddings_linux/engine.py:451).
- Предзагрузка кэша вручную через CLI: [`download.main`](../../../onesmcp_embeddings_linux/download.py:51) (см. [`./download-cli.md`](./download-cli.md)).
- Разработка: добавление новой модели требует явной записи в `_MODEL_FILES` ([`model_files.py:12-16`](../../../onesmcp_embeddings_linux/model_files.py:12)).

## Атрибуты

Запись справочника — `dict` с двумя ключами; значение [`snapshot_kwargs`](../../../onesmcp_embeddings_linux/model_files.py:30) — тот же `dict`, прокидываемый в `snapshot_download(**filters)`.

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| ключ `repo` | `str` | обязательно | — | `BAAI/bge-m3`, `BAAI/bge-reranker-v2-m3` | ключи фиксированы кодом ([`model_files.py:19-26`](../../../onesmcp_embeddings_linux/model_files.py:19)) | идентификатор репозитория Hugging Face |
| `allow_patterns` | `list[str]` | обязательно в записи | — | fnmatch-шаблоны | пустой список = ничего не скачать | что разрешено скачивать |
| `ignore_patterns` | `list[str]` | обязательно в записи | — | fnmatch-шаблоны | применяется вместе с allow | что исключить из скачивания |

Фильтры по репозиториям:

| Репозиторий | `allow_patterns` | `ignore_patterns` | Обоснование |
| --- | --- | --- | --- |
| `BAAI/bge-m3` | `*.json`, `*.model`, `*.bin`, `*.safetensors`, `*.pt`, `1_Pooling/*` ([`:20`](../../../onesmcp_embeddings_linux/model_files.py:20)) | `onnx/*`, `imgs/*` ([`:21`](../../../onesmcp_embeddings_linux/model_files.py:21)) | веса FlagEmbedding + токенизатор + pooling; без ONNX-дубликата и картинок |
| `BAAI/bge-reranker-v2-m3` | `*.json`, `*.model`, `*.bin`, `*.safetensors` ([`:24`](../../../onesmcp_embeddings_linux/model_files.py:24)) | `assets/*` ([`:25`](../../../onesmcp_embeddings_linux/model_files.py:25)) | только модель и токенизатор |
| любой другой `repo` | — (записи нет) | — | `{}`: поведение huggingface_hub по умолчанию — скачать всё ([`:33-34`](../../../onesmcp_embeddings_linux/model_files.py:33)) |

Какие файлы попадают под allow (проверено тестами):

| Путь в репозитории | Шаблон | Тест |
| --- | --- | --- |
| `config.json`, `tokenizer.json` | `*.json` | [`test_model_files.py:14-15`](../../../tests/test_model_files.py:14) |
| `sentencepiece.bpe.model` | `*.model` | [`test_model_files.py:16`](../../../tests/test_model_files.py:16) |
| `pytorch_model.bin` | `*.bin` | [`test_model_files.py:17`](../../../tests/test_model_files.py:17) |
| `colbert_linear.pt`, `sparse_linear.pt` | `*.pt` | [`test_model_files.py:18-19`](../../../tests/test_model_files.py:18) |
| `1_Pooling/config.json` | `*.json`, `1_Pooling/*` | [`test_model_files.py:20-22`](../../../tests/test_model_files.py:20) |
| `model.safetensors` (reranker) | `*.safetensors` | [`test_model_files.py:30-31`](../../../tests/test_model_files.py:30) |

Исключаемые пути: `onnx/model.onnx_data`, `imgs/mkqa.jpg` ([`test_model_files.py:23-24`](../../../tests/test_model_files.py:23)), `assets/BEIR-bge-en-v1.5.png` ([`test_model_files.py:32`](../../../tests/test_model_files.py:32)).

## Валидация

Проверок входа нет: `snapshot_kwargs` не валидирует `repo` и не поднимает исключений. Гарантии:

| Инвариант | Где обеспечен |
| --- | --- |
| Неизвестный `repo` → `{}` (скачивается всё) | [`model_files.py:36-37`](../../../onesmcp_embeddings_linux/model_files.py:36), тест [`test_unknown_repo_keeps_default_behavior`](../../../tests/test_model_files.py:35) |
| Вызывающий код получает копии списков, мутация не портит справочник | [`model_files.py:37`](../../../onesmcp_embeddings_linux/model_files.py:37) |
| Семантика шаблонов — `fnmatch` от полного относительного пути | [`tests/test_model_files.py:6-7`](../../../tests/test_model_files.py:6) |

## Жизненный цикл

1. Вызывающий код (движок или CLI) передаёт `repo` из конфигурации: [`engine.py:482-484`](../../../onesmcp_embeddings_linux/engine.py:482), [`download.py:51`](../../../onesmcp_embeddings_linux/download.py:51).
2. `settings = _MODEL_FILES.get(repo)` — поиск записи ([`model_files.py:36`](../../../onesmcp_embeddings_linux/model_files.py:36)).
3. `{key: list(value) for key, value in settings.items()}` — поверхностная копия списков ([`model_files.py:37`](../../../onesmcp_embeddings_linux/model_files.py:37)).
4. Результат распаковывается в `snapshot_download(..., **filters)`: пробный `local_files_only=True` ([`engine.py:486`](../../../onesmcp_embeddings_linux/engine.py:486), [`download.py:53`](../../../onesmcp_embeddings_linux/download.py:53)) и полная загрузка ([`engine.py:501-503`](../../../onesmcp_embeddings_linux/engine.py:501), [`download.py:56`](../../../onesmcp_embeddings_linux/download.py:56)).
5. Жизненного цикла у записи нет: справочник — модульная константа, меняется только выпуском новой версии.

## Бизнес-правила и логика создания и изменения

- Добавление модели = новая запись в `_MODEL_FILES` с явным перечислением файлов — прямое требование разработчикам ([`model_files.py:12-16`](../../../onesmcp_embeddings_linux/model_files.py:12)).
- Отсутствие записи — сознательный выбор «скачать всё»; так ведёт себя любой репозиторий, кроме двух штатных ([`model_files.py:31-35`](../../../onesmcp_embeddings_linux/model_files.py:31)).
- Экономия: фильтры существуют ради исключения ONNX-дубликата `onnx/model.onnx_data` порядка 2.27 ГБ ([`model_files.py:4-6`](../../../onesmcp_embeddings_linux/model_files.py:4)); `ignore_patterns` довершает защиту (`onnx/*`, `imgs/*`, `assets/*`).
- Один и тот же результат используется двумя путями загрузки — автозагрузкой движка и CLI; расхождение между ними невозможно, пока оба вызывают `snapshot_kwargs`.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | вызывает `snapshot_kwargs` в `prepare_models` ([`:484`](../../../onesmcp_embeddings_linux/engine.py:484)) | потребитель |
| [`DownloadCli`](./download-cli.md) | вызывает `snapshot_kwargs` в цикле загрузки ([`:51`](../../../onesmcp_embeddings_linux/download.py:51)) | потребитель |
| [`Settings`](../config-runtime/settings.md) | поставляет `model` и `rerank_model`, из которых строится `repo` | входит |
| [`DownloadStatus`](../engine/download-status.md) | статусы `checking`/`ready`/`error`, которые обновляет загрузка с фильтрами | исходя |

## Примеры использования

Прямой вызов в Python:

```python
from onesmcp_embeddings_linux.model_files import snapshot_kwargs

snapshot_kwargs("BAAI/bge-m3")
# {"allow_patterns": ["*.json", "*.model", "*.bin", "*.safetensors", "*.pt", "1_Pooling/*"],
#  "ignore_patterns": ["onnx/*", "imgs/*"]}
snapshot_kwargs("some/other-model")  # {}
```

Загрузка по фильтрам вручную:

```python
from huggingface_hub import snapshot_download
snapshot_download(repo_id="BAAI/bge-m3", **snapshot_kwargs("BAAI/bge-m3"))
```

Проверка тестом:

```python
filters = snapshot_kwargs("BAAI/bge-m3")
assert any(fnmatch("1_Pooling/config.json", p) for p in filters["allow_patterns"])
assert any(fnmatch("onnx/model.onnx_data", p) for p in filters["ignore_patterns"])
```

## Известные ограничения и ловушки

- Неизвестный `repo` не фильтруется вовсе ([`model_files.py:37`](../../../onesmcp_embeddings_linux/model_files.py:37)): добавленная в `Settings` модель без записи в справочнике потянет весь репозиторий, включая ONNX-дубликаты.
- Сопоставление — `fnmatch` по полному относительному пути ([`tests/test_model_files.py:6-7`](../../../tests/test_model_files.py:6)), где `*` покрывает и `/`: `*.json` матчит `1_Pooling/config.json` без отдельного шаблона (это и подтверждает [`test_model_files.py:20-22`](../../../tests/test_model_files.py:20)); шаблоны вида `onnx/*` — страховка, а не единственный барьер.
- Фильтры не проверяют полноту набора: если в репозитории переименуют веса (например, `pytorch_model.bin` → `model.gguf`), скачивание «успешно» пройдёт без весов, а ошибка проявится только при инициализации модели движком.
- Списки возвращаются копиями, но шаблоны не валидируются: опечатка в шаблоне тихо отфильтрует нужный файл.
- Ключи `_MODEL_FILES` должны совпадать со значениями `Settings.model`/`rerank_model` символ-в-символ; сравнение — обычное равенство строк через `dict.get`.

## Рекомендации по интеграции

- Перед сменой `ONESMCP_EMBEDDINGS_MODEL` добавьте запись в `_MODEL_FILES` или осознанно примите скачивание полного репозитория.
- Для настройки кэша используйте [`./download-cli.md`](./download-cli.md) — он применяет те же фильтры, что и автозагрузка, поэтому предзагруженный кэш будет признан полным.
- Не копируйте шаблоны в собственный код: берите их через `snapshot_kwargs`, чтобы добавочные файлы (например, новые `.pt`-головы) учитывались централизованно.

## Открытые вопросы

- Нужен ли `1_Pooling/*` при работающем `*.json`, или шаблон оставлен как документация намерения.
- Стоит ли логировать предупреждение при `snapshot_kwargs` → `{}` для репозитория из `Settings` — сейчас «скачать всё» происходит молча.

## См. также

- [`DownloadCli`](./download-cli.md) — ручная предзагрузка кэша с теми же фильтрами.
- [`Settings`](../config-runtime/settings.md) — откуда берутся `model` и `rerank_model`.
- [`EmbeddingsEngine`](../engine/embeddings-engine.md) — автозагрузка весов при старте.
- [`DownloadStatus`](../engine/download-status.md) — наблюдаемые статусы загрузки.
- [Реестр моделей](../../README.md) — общий каталог моделей данных проекта.
