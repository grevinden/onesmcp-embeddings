# onesmcp-embeddings

HTTP-служба эмбеддингов для [one-s-mcp](https://github.com/) на Linux-машине с GPU.
Говорит тем же протоколом, что встроенный `mcp_embeddings`: `GET /stats`,
`POST /encode`, `POST /encode_hybrid`, `POST /rerank`. Дополнительно есть
`POST /encode_colbert` — все три представления `bge-m3` (dense, sparse и
ColBERT) одним проходом, — OpenAI-совместимые `POST /v1/embeddings`,
`GET /v1/models` и дашборд на `/dashboard`.

Служба нужна, чтобы вынести расчёт отпечатков с Windows-машины на отдельный
компьютер с видеокартой. MCP-сервисы, базы и gateway остаются на Windows;
на Linux работает только расчёт векторов.

## Зачем так сделано

Супервизор one-s-mcp жёстко выставляет своим службам
`ONESMCP_EMBEDDINGS_URL=http://127.0.0.1:60174`. Поэтому на Windows адрес
менять бесполезно. Вместо этого локальный порт `60174` пробрасывается на
Linux-машину, а эта служба слушает его уже там.

```
Windows: 127.0.0.1:60174  ──portproxy──▶  tower:60174 ─▶FlagEmbedding / GPU
```

Сама служба не знает ничего про MCP, базы и лицензии one-s-mcp — только HTTP
и MODEL.

## Возможности

- плотные и разреженные (sparse) векторы `BAAI/bge-m3`;
- мультивектор ColBERT (`POST /encode_colbert`): dense, sparse и токен-векторы
  для late interaction одним проходом модели;
- побайтовое совпадение с живой службой one-s-mcp на CPU-эталоне
  (`dense maxdiff = 0.0`, sparse ids/values равны);
- переранжирование `BAAI/bge-reranker-v2-m3`, если веса доступны;
- автоскачивание моделей при первом старте прямо в кэш Hugging Face;
- те же коды ошибок и пределы, что у оригинала: `too_much`, `gpu_required`,
  `warming_up`, `engine_failed`, `model_files_missing`;
- занятость GPU не отвечает `503`: запросы ждут своей очереди; `503 warming_up`
  приходит, только пока модель прогревается;
- gzip для `/rerank`, обе формы запроса (старая и пакетная);
- OpenAI-совместимые `POST /v1/embeddings` и `GET /v1/models`;
- живой дашборд `/dashboard` (NiceGUI): клиенты и их активные запросы, схема
  потока, доли маршрутов, полосы «клиент × маршрут» и последние отказы;
  обновляется событиями, без перезагрузки страницы; `/` ведёт на него.

## Быстрый старт

Нужны Linux, Python 3.11+ и [uv](https://docs.astral.sh/uv/) — в том числе
uv, установленный как snap (`/snap/bin/uv`, `/snap/bin/uvx`).

Разовый запуск:

```bash
uvx --from git+https://github.com/grevinden/onesmcp-embeddings@v0.1.15 \
    onesmcp-embeddings-linux
```

Для постоянной службы команду лучше установить один раз — тогда systemd
видит процесс как часть юнита, и логи попадают в `journalctl --user -u`:

```bash
uv tool install --from git+https://github.com/grevinden/onesmcp-embeddings@v0.1.15 \
    onesmcp-embeddings-linux
```

При первом запуске служба сама скачает обе модели в `$HF_HOME`
(по умолчанию `~/.cache/huggingface`) и напишет в лог, куда именно. Скачиваются
только файлы, нужные FlagEmbedding и реранкеру: ONNX-дубликат `bge-m3`
(~2.27 ГБ) и картинки из репозиториев не загружаются. Если полный набор файлов
уже есть в кэше, служба берёт его оттуда без повторного скачивания. Все скачивания
можно отключить переменной `ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=0`.

Если хочется скачать заранее и видеть прогресс в терминале:

```bash
uvx --from git+https://github.com/grevinden/onesmcp-embeddings@v0.1.15 \
    onesmcp-embeddings-download-models
```

Проверка:

```bash
curl -s http://127.0.0.1:60174/stats
curl -s http://127.0.0.1:60174/health
curl -s -X POST http://127.0.0.1:60174/encode \
  -H 'Content-Type: application/json' \
  -d '{"texts":["Пример текста"],"batch_size":8}'
curl -s -X POST http://127.0.0.1:60174/encode_colbert \
  -H 'Content-Type: application/json' \
  -d '{"texts":["Пример текста"],"max_length":512}'
curl -s -X POST http://127.0.0.1:60174/rerank \
  -H 'Content-Type: application/json' \
  -d '{"query":"запрос","candidates":[["a","первый текст"],["b","второй текст"]]}'
```

`/stats` показывает `model_loaded`, `reranker_loaded`, `device`, `model_error`,
`warmup_attempts` и `warmup_retry_at`; сразу после старта модель может быть в
`warming_up`. Если прогрев сорвался (сеть, докачка весов), служба повторяет его
с растущей паузой, а не остаётся холодной до перезапуска.

## Дашборд

Страница `http://127.0.0.1:60174/dashboard` (корень `/` перенаправляет на неё)
собрана на NiceGUI и обновляется событиями: как только телеметрия или движок
меняют состояние, панель точечно обновляет нужные элементы — без перезагрузки
страницы по таймеру. Наверху — KPI (запросы, ошибки, p95, активные, клиенты) и
схема потока «клиенты → в работе → GPU → модель» со стрелками, ниже — доли
маршрутов на donut-диаграмме, горизонтальные полосы «клиент × маршрут» и лента
запросов и ошибок за последние 5 минут. Карточки клиентов показывают IP,
User-Agent, активные запросы и разбивку по маршрутам; таблицы перечисляют
клиентов, активные запросы, маршруты и последние отказы с кодом, объёмом тела и
числом текстов. Клиент определяется по `X-Forwarded-For` (если служба стоит за
гейтвеем), иначе по адресу соединения. Заголовок служба не проверяет: авторизации
нет, поэтому на открытом порте любой клиент может приписать себе чужой адрес —
панель показывает адрес, который ей назвали, а не подлинного отправителя.

Источник данных — `GET /metrics?window=300`, где `window` — число секунд от 1
до 3600; ответ содержит блоки `stats` и `telemetry` с группировкой по клиентам.

Телеметрия хранится в памяти (последние 5000 запросов) и сбрасывается при
перезапуске. Служебные опросы `/`, `/dashboard`, `/metrics`, `/health`, `/stats`,
`/v1/models`, `/favicon.ico` и ассеты NiceGUI (`/_nicegui/`, `/socket.io/`) в
статистику не попадают.

## OpenAI-совместимый API

Служба принимает стандартные вызовы клиентов OpenAI — достаточно указать
`base_url`. Ключ не проверяется, но клиенты требуют его наличия:

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:60174/v1",
    api_key="not-needed",
)
response = client.embeddings.create(
    model="BAAI/bge-m3",
    input=["первый текст", "второй текст"],
)
print(len(response.data[0].embedding), response.usage.prompt_tokens)
```

То же через `curl`:

```bash
curl -s http://127.0.0.1:60174/v1/models
curl -s -X POST http://127.0.0.1:60174/v1/embeddings \
  -H 'Content-Type: application/json' \
  -d '{"model":"BAAI/bge-m3","input":["первый текст","второй текст"]}'
```

Ответ `GET /v1/models` содержит не только идентификаторы: у каждой карточки есть
`context_length` (8192 у эмбеддера, 1024 у реранкера), `dimensions` (1024),
`device`, `fp16`, `role` (`embedding` или `reranker`) и вложенный `parameters`.
Значения те же, что в `model_parameters` у `/stats`: клиент видит фактические
параметры службы, а не догадывается о них.

Поддерживаются `input` строкой или массивом строк, `encoding_format=float`
(по умолчанию) и `base64`. Поле `model` в запросе не проверяется: в ответе
возвращается фактически загруженная модель. В `usage.prompt_tokens` и
`usage.total_tokens` — точное число токенов токенизатора `bge-m3`. Ошибки
приходят в стандартном формате OpenAI:

```json
{"error":{"message":"...","type":"invalid_request_error","param":null,"code":"invalid_request_error"}}
```

Действуют те же пределы: 2048 текстов на запрос и 8 МиБ на тело. Отдельного
лимита на длину текста нет: текст сверх `MCP_EMBEDDINGS_MAX_TOKENS` (8192)
токенизатор обрезает — это предел `model_max_length` у bge-m3. Память GPU растёт
с длиной входа, поэтому для текстов близко к пределу уменьшайте `batch_size`:
служба не пересчитывает батч сама и не дробит его по токенам.

## ColBERT: все представления модели

`POST /encode_colbert` — расширение протокола: за один проход `bge-m3` отдаёт
все три представления, которые модель умеет.

- `dense` — плотный вектор 1024 (смысл);
- `sparse_indices` + `sparse_values` — лексические веса BM25;
- `colbert` — вектор на каждый токен для late interaction.

```bash
curl -s -X POST http://127.0.0.1:60174/encode_colbert \
  -H 'Content-Type: application/json' \
  -d '{"texts":["как чинить ошибку проведения документа"],"max_length":512}'
```

Ответ:

```json
{"vectors":[{"dense":[0.011,-0.002],"sparse_indices":[101,2048],"sparse_values":[0.42,0.18],"colbert":[[0.07,-0.01],[0.02,0.05]]}],"max_length":512}
```

`colbert` — список токен-векторов; его длина равна числу токенов после
токенизации, включая служебные. Токен-векторы приходят уже единичной длины:
модель их нормирует, служба только отдаёт. Близость пары
«запрос — документ» считается late interaction:

```
score = Σ_i max_j dot(q_i, d_j)
```

Служба эту близость не считает: она отдаёт представления, а хранение и отбор —
на стороне клиента (косинус для dense, скалярное произведение для sparse,
формула выше для ColBERT; итог — взвешенная сумма или RRF, затем `/rerank`
на верхушке). `/stats` и `/v1/models` сообщают
`capabilities: ["dense", "sparse", "colbert"]`, чтобы клиент не гадал.

Ограничения именно этого маршрута:

- до **512** текстов за запрос: мультивектор тяжёлый, ответ растёт по токенам;
- `max_length` — от 1 до `MCP_EMBEDDINGS_MAX_TOKENS`, по умолчанию **512**.
  Больше обычно не нужно: ColBERT рассчитан на пассажи, а хранение
  токен-векторов растёт линейно от длины (512 токенов — около 2 МБ на текст
  во float32);
- пустой список текстов возвращает пустой `vectors`, как и остальные маршруты.

Родная служба `mcp_embeddings` этого маршрута не знает: его понимает только
эта реализация и её контейнер. Клиент должен быть готов к `404` на старом
звене и либо обновить службу, либо не использовать ColBERT.

## Параметры моделей для клиентов

Когда клиент при настройке спрашивает параметры модели, используйте эту
шпаргалку. В колонке «Псевдонимы» собраны имена, под которыми тот же параметр
может встречаться в разных клиентах. Часть параметров задаётся на сервере и
не меняется запросом.

**Минимальный набор для OpenAI-совместимого клиента:**

| Параметр | Значение |
| --- | --- |
| `base_url` | `http://192.168.1.99:60174/v1` |
| `api_key` | `not-needed` — любая непустая строка, сервер её не проверяет |
| `model` | `BAAI/bge-m3` |
| `dimensions` | `1024`, если клиент обязательно требует это поле |
| `context_length` / `max_tokens` | `8192` — фактический предел этой службы |
| `encoding_format` | `float` |

### Что передаёт клиент

| Каноническое имя | Псевдонимы | Значение или поведение |
| --- | --- | --- |
| `base_url` | `api_base`, `endpoint`, `url`, `api_url` | OpenAI-совместимый API: `http://192.168.1.99:60174/v1`. Собственные маршруты (`/encode`, `/encode_hybrid`, `/encode_colbert`, `/rerank`) работают без `/v1`. |
| `api_key` | `token`, `Authorization`, `api_token` | Любая непустая строка, например `not-needed`. Ключ не проверяется, но большинство клиентов требуют его наличия. |
| `model` | `model_id`, `model_name`, `embedding_model`, `engine`, `deployment` | Для эмбеддингов — `BAAI/bge-m3`, для реранкера — `BAAI/bge-reranker-v2-m3`. В `/v1/embeddings` поле `model` не проверяется и не влияет на результат: в ответе всё равно возвращается фактически загруженная модель. `/v1/models` отдаёт оба идентификатора. |
| `input` | `texts`, `text`, `documents`, `sentences`, `queries`, `inputs` | В `/v1/embeddings` — строка или массив строк. В собственных маршрутах — поле `texts` (массив). Не более 2048 текстов; тело запроса — до 8 МиБ. |
| `dimensions` | `dim`, `d`, `embedding_dim`, `embedding_dimensions`, `vector_size`, `size`, `output_dim`, `n_dims`, `truncate_dim` | Размер плотного вектора — **1024**, фиксирован. Если клиент передаёт `dimensions`, поле игнорируется: урезать вектор нельзя. У sparse-части из `/encode_hybrid` длина переменная (`sparse_indices` + `sparse_values`). |
| `encoding_format` | `format`, `response_format` | `float` (по умолчанию) или `base64`. `base64` — те же float32 в little-endian. Собственные маршруты всегда возвращают числа JSON. |
| `batch_size` | `batch`, `chunk_size` | В `/encode`, `/encode_hybrid` и `/encode_colbert` — положительное целое, по умолчанию `64`. В `/v1/embeddings` жёстко равно `64`, клиентское значение игнорируется. У реранкера батч задаётся на сервере. |
| `bulk` | `is_bulk`, `indexing`, `mode` | Принимается для совместимости и игнорируется: очередь расчёта одна, `bulk` больше не меняет поведение. В `/v1/embeddings` не используется. |
| `task` | `input_type`, `type`, `purpose`, `query/document` | Не поддерживается. Служба не различает запрос и документ и не добавляет префиксы. Оставьте значение по умолчанию или не передавайте поле. |
| `normalize` | `normalize_embeddings`, `l2_normalize` | Плотные вектора уже L2-нормализованы движком FlagEmbedding. Повторно нормализовать не нужно; косинусная близость равна скалярному произведению. Клиентское поле ни на что не влияет. |
| `metric` | `distance`, `similarity`, `similarity_metric` | Служба возвращает вектора, а не результаты поиска. Для сравнения используйте `cosine` (эквивалентно `dot` для нормализованных векторов). Другие метрики сервер не считает. |
| `timeout` | `request_timeout`, `read_timeout` | Рекомендуется от 60 секунд: первая загрузка моделей на GPU может занять несколько минут, а занятость GPU клиент переживает ожиданием в очереди. Пока идёт прогрев, приходит `503` с кодом `warming_up` и `Retry-After: 15` — этот запрос нужно повторить. |
| `concurrency` | `max_concurrency`, `parallel`, `workers` | Фактически один расчёт на GPU одновременно; параллельные запросы ждут своей очереди, а не получают `503`. Для массовой индексации задавайте `batch_size` и очередь на стороне клиента. |

### Что задаётся на сервере

| Параметр | Псевдонимы | Наше значение |
| --- | --- | --- |
| `max_tokens` (эмбеддинги) | `max_length`, `max_seq_len`, `n_ctx`, `context_length`, `max_input_tokens` | `8192` (`MCP_EMBEDDINGS_MAX_TOKENS`). Токенизатор bge-m3 объявляет `model_max_length=8192` (позиционных эмбеддингов 8194), и служба по умолчанию использует этот предел. Запросом изменить нельзя. |
| `max_length` (мультивектор) | `max_length`, `max_seq_len` | Только `/encode_colbert`: 1…`MCP_EMBEDDINGS_MAX_TOKENS`, по умолчанию `512`. Запросом можно уменьшить или увеличить в этих пределах. |
| `max_length` (реранкер) | `rerank_max_length`, `max_seq_len`, `context_length` | `1024` на пару «запрос + документ» (`MCP_EMBEDDINGS_RERANK_MAX_LENGTH`). |
| `device` | `accelerator`, `runtime`, `gpu` | `auto` → `cuda`, если видеокарта доступна. CPU используется только при явной настройке и разрешении заголовком `x-onesmcp-compute-processor`. |
| `dtype` | `precision`, `fp16`, `half`, `compute_dtype` | `fp16` на CUDA, `fp32` на CPU (`MCP_EMBEDDINGS_FP16`). |
| `pooling` | `pooling_method` | `cls` — фиксировано в FlagEmbedding. |
| `query_instruction` | `instruction`, `prefix`, `query_prefix` | Пусто. Модель не ждёт префикса вида «Represent this sentence…»; добавление префикса испортит совместимость векторов. |
| `rerank_model` | `reranker`, `cross_encoder` | `BAAI/bge-reranker-v2-m3`, режим `auto` (только на CUDA), `on` или `off` (`MCP_EMBEDDINGS_RERANK_MODE`). Выбрать реранкер запросом нельзя. |
| `sparse` | `return_sparse`, `hybrid`, `lexical`, `multi_vector` | Доступно в `/encode_hybrid` (dense + sparse) и `/encode_colbert` (dense + sparse + токен-векторы): `dense`, `sparse_indices`, `sparse_values`. В OpenAI-совместимом API отдаётся только плотный вектор. |
| `colbert` | `return_colbert_vecs`, `multi_vector`, `late_interaction` | Только `/encode_colbert` — поле `colbert`: токен-векторы для late interaction. По умолчанию `max_length=512`; в остальных маршрутах не возвращается. |
| `top_k` | `score_threshold`, `min_score`, `limit` | Сервер не фильтрует и не сортирует: `/rerank` возвращает score от `0` до `1` для каждого кандидата. Отбор делайте на стороне клиента. |
| `language` | `lang`, `locale` | Многоязычная модель, отдельного параметра языка нет. |

## systemd (пользовательская служба)

Готовый пример лежит в `onesmcp-embeddings.service`. Установка:

```bash
uv tool install --from git+https://github.com/grevinden/onesmcp-embeddings@v0.1.15 \
    onesmcp-embeddings-linux
mkdir -p ~/.config/systemd/user
cp onesmcp-embeddings.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now onesmcp-embeddings.service
journalctl --user -u onesmcp-embeddings -f
```

Чтобы служба поднималась после перезагрузки без входа в сессию:

```bash
loginctl enable-linger "$USER"
```

Слушатель по умолчанию — `127.0.0.1`, как у оригинальной службы. Для всех
IPv4-адресов сделайте drop-in:

```bash
systemctl --user edit onesmcp-embeddings.service
```

```ini
[Service]
Environment=ONESMCP_EMBEDDINGS_HOST=0.0.0.0
# если веса уже скачаны и сеть к Hugging Face не нужна:
Environment=ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=0
```

Затем:

```bash
systemctl --user daemon-reload
systemctl --user restart onesmcp-embeddings.service
```

Сервер использует IPv4-сокет, поэтому IPv6 не слушается. Адрес `0.0.0.0`
открывает эндпоинты без авторизации — если фаервол включён, ограничьте порт
`60174` доверенными адресами.

### Почему не `uvx` в `ExecStart`

Если uv установлен как snap, `uvx` создаёт transient scope
`snap.astral-uv.uvx-*.scope`: сообщения приложения уходят в
`journalctl --user -t uvx -f`, а не в `journalctl --user -u onesmcp-embeddings`.
Поэтому служба запускает команду, установленную через `uv tool install`:
`ExecStart=%h/.local/bin/onesmcp-embeddings-linux`. Так логи, `MainPID` и
`NRestarts` привязаны к юниту. Ошибки прогрева и отказа реранкера пишутся в
лог с трассировкой. В отличие от оригинала, здесь нет `LoopbackGuard` и двери
расчёта: `ONESMCP_COMPUTE_PASS` принимается в конфигурации, но не проверяется,
а `ONESMCP_COMPUTE_SESSION` не используется. Это осознанно — у службы один
адресат расчёта (своя машина с GPU), а выдавать пропуска некому. В оригинале
эти переменные приходят от серверной двери: `ONESMCP_COMPUTE_PASS` — секрет
в заголовке `x-onesmcp-compute-pass`, `ONESMCP_COMPUTE_SESSION` — публичный
номер сеанса в `x-onesmcp-compute-session`. Заголовок
`x-onesmcp-compute-processor` в нашей реализации просто разрешает счёт CPU,
когда он выставлен; политику «только служебная подготовка» мы не навязываем.

## Docker и деплой на GitHub

Образ один для всех видеокарт NVIDIA: база — последний CUDA 13
(`nvidia/cuda:13.5.0-runtime-ubuntu24.04`). Пакет собирается из исходников
того же коммита, что и образ (контекст сборки), поэтому содержимое
воспроизводимо и не зависит от состояния ветки `main` на момент сборки.

Зависимости собраны в отдельный послойный кэш: тяжёлый слой (torch,
FlagEmbedding) пересобирается только при правке `pyproject.toml` или `uv.lock`,
поэтому правка кода пересобирает только лёгкий слой с пакетом — без повторного
скачивания гигабайтов. `uv` берётся из официального образа `ghcr.io/astral-sh/uv`,
а не скриптом с astral.sh.

При каждом push в `main` и при push тега `v*` workflow
`.github/workflows/docker-publish.yml` публикует готовый образ в GitHub Container Registry:
`ghcr.io/grevinden/onesmcp-embeddings:<version>`, `v<version>`, `latest` и
`sha-<commit>`.

Локальная сборка (необязательна — образ можно сразу тянуть из GHCR):

```bash
docker build -t onesmcp-embeddings:local .
```

Запуск: при первом старте модели скачиваются сами, при последующих —
берутся из кэша без повторной загрузки. `HF_HOME` не задаётся: кэш Hugging Face
сам находится в `~/.cache/huggingface`, поэтому монтируем его в домашний
каталог `root` внутри контейнера:

Контейнер слушает 80-й порт. Запуск с публикацией на локальный 80-й:

```bash
docker run --rm --gpus all -p 127.0.0.1:80:80 \
  -v "$HOME/.cache/huggingface:/root/.cache/huggingface" \
  -v "$HOME/.cache/onesmcp-embeddings:/root/.cache/onesmcp-embeddings" \
  ghcr.io/grevinden/onesmcp-embeddings:0.1.15
```

Внутренний порт можно изменить переменной `ONESMCP_EMBEDDINGS_PORT`. В образе
выставлен `ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=1`: при первом старте модели
скачиваются сами, а если веса уже есть в кэше — повторно не загружаются.
Прогресс скачивания отдаётся блоком `download` в `/stats`. Образ
предназначен только для NVIDIA GPU, запуск требует `nvidia-container-toolkit`
и `--gpus all`; без видеокарты расчёт эмбеддингов запрещён. Для доступа из LAN
замените
`-p 127.0.0.1:80:80` на `-p 80:80`: эндпоинты без авторизации, поэтому порт
лучше ограничить фаерволом. Проверка контейнера:

```bash
curl -s http://127.0.0.1/health
curl -s http://127.0.0.1/v1/models
```

## Переменные окружения

| Переменная | По умолчанию | Что задаёт |
| --- | --- | --- |
| `HF_HOME` | `~/.cache/huggingface` | каталог кэша Hugging Face |
| `ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD` | `1` | скачивать веса при старте |
| `MCP_EMBEDDINGS_MODEL` | `BAAI/bge-m3` | модель эмбеддингов |
| `MCP_EMBEDDINGS_DEVICE` | `auto` | `auto`, `cuda`, `cpu` |
| `MCP_EMBEDDINGS_FP16` | `1` | fp16 на CUDA; на CPU всегда fp32 |
| `MCP_EMBEDDINGS_MAX_TOKENS` | `8192` | предел длины текста (максимум токенизатора bge-m3) |
| `MCP_EMBEDDINGS_RERANK_MODEL` | `BAAI/bge-reranker-v2-m3` | модель реранкера |
| `MCP_EMBEDDINGS_RERANK_MODE` | `auto` | `auto` — только на CUDA, `on`, `off` |
| `MCP_EMBEDDINGS_RERANK_MAX_LENGTH` | `1024` | длина пары для реранкера |
| `MCP_EMBEDDINGS_RERANK_BATCH` | `32` | батч реранкера |
| `ONESMCP_EMBEDDINGS_HOST` | `127.0.0.1` | адрес слушателя |
| `ONESMCP_EMBEDDINGS_PORT` | `60174` | порт слушателя |
| `ONESMCP_EMBEDDINGS_WARMUP` | `1` | выполнять прогрев модели при старте; `0` — только по первому запросу |
| `ONESMCP_EMBEDDINGS_WARMUP_RETRY_SECONDS` | `30` | пауза между повторными прогревами после сбоя; `0` — не повторять |
| `ONESMCP_EMBEDDINGS_GPU_LOCK_TTL` | `1800` | сколько секунд держится замок расчёта, если процесс завис |
| `ONESMCP_EMBEDDINGS_GPU_LOCK_CHECK_INTERVAL` | `0.02` | как часто ждущий запрос проверяет очередь, секунды |
| `ONESMCP_EMBEDDINGS_CACHE_DIR` | `~/.cache/onesmcp-embeddings/calc` | каталог дискового кэша результатов расчёта |
| `ONESMCP_EMBEDDINGS_CACHE_TTL` | `86400` | время жизни записи кэша результатов, секунды; `0` — не читать и не писать кэш |
| `ONESMCP_GPU_REQUIRED` | `0` | запретить CPU без заголовка `x-onesmcp-compute-processor` |
| `ONESMCP_COMPUTE_PASS` | `` | объявлено для совместимости, не проверяется |
| `ONESMCP_COMPUTE_SESSION` | — | не используется: адресат расчёта один |
| `ONESMCP_EMBEDDINGS_LOGLEVEL` | `INFO` | уровень логов |

Чтобы полностью отключить скачивание и работать только с готовым кэшем:

```bash
export ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=0
```

## Ограничения протокола

- не более 2048 текстов на запрос; тело запроса — до 8 МиБ;
- пустой список текстов — не ошибка: `200` и пустой результат, без расчёта на GPU;
- отдельного лимита на длину текста нет: длиннее `max_tokens` (8192) токенизатор обрезает;
- `gzip` разбирается только для `/rerank`;
- занятость GPU запрос не отклоняет: он ждёт своей очереди под cashews-замком;
- пока модель прогревается, ответ `503` с кодом `warming_up` и заголовком
  `Retry-After: 15`; этот запрос нужно повторить;
- при отсутствии GPU и `ONESMCP_GPU_REQUIRED=1` — `503 gpu_required`, в том числе для `/rerank`;
- при нехватке весов в кэше — `500 model_files_missing` (отличается от `engine_failed`).

## Разработка

```bash
uv sync --extra dev
uv run pytest
uv run python -m onesmcp_embeddings_linux
```

В каталоге `scripts/` есть проверки протокола, сверка с эталоном живой
службы и нагрузочная проверка границ [`scripts/load_test.py`](scripts/load_test.py).
Для нового маршрута — [`scripts/verify_colbert.py`](scripts/verify_colbert.py):
он проверяет на живой модели форму трёх представлений, единичную длину
токен-векторов, отказ на `max_length` сверх контекста и то, что late
interaction ставит релевантный пассаж выше шума.
Результаты последнего прогона — в [`docs/LOAD_TEST.md`](docs/LOAD_TEST.md);
эталоны лежат в `tests/fixtures/`.

Версии фиксируются тегами `vX.Y.Z`. Текущая версия — `0.1.15`. Она хранится
только в `onesmcp_embeddings_linux/__init__.py`, а `pyproject.toml` читает её
оттуда через `[tool.hatch.version]`.

## Лицензия

MIT, см. `LICENSE`.
