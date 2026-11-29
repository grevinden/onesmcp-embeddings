# onesmcp-embeddings

HTTP-служба эмбеддингов для [one-s-mcp](https://github.com/) на Linux-машине с GPU.
Говорит тем же протоколом, что встроенный `mcp_embeddings`: `GET /stats`,
`POST /encode`, `POST /encode_hybrid`, `POST /rerank`.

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
- побайтовое совпадение с живой службой one-s-mcp на CPU-эталоне
  (`dense maxdiff = 0.0`, sparse ids/values равны);
- переранжирование `BAAI/bge-reranker-v2-m3`, если веса доступны;
- автоскачивание моделей при первом старте прямо в кэш Hugging Face;
- те же коды ошибок и пределы, что у оригинала: `too_much`, `gpu_required`,
  `warming_up`, `indexing`, `search`, `engine_failed`;
- gzip для `/rerank`, обе формы запроса (старая и пакетная).

## Быстрый старт

Нужны Linux, Python 3.11+ и [uv](https://docs.astral.sh/uv/).

```bash
export HF_HOME=/var/lib/onesmcp-embeddings/hf-cache
uvx --from git+https://github.com/grevinden/onesmcp-embeddings@v0.1.1 \
    onesmcp-embeddings-linux
```

При первом запуске служба сама скачает обе модели в `$HF_HOME`
(по умолчанию `~/.cache/huggingface`) и напишет в лог, куда именно. Никаких
отдельных шагов по загрузке весов не требуется.

Если хочется скачать заранее и видеть прогресс в терминале:

```bash
export HF_HOME=/var/lib/onesmcp-embeddings/hf-cache
uvx --from git+https://github.com/grevinden/onesmcp-embeddings@v0.1.1 \
    onesmcp-embeddings-download-models
```

Проверка:

```bash
curl -s http://127.0.0.1:60174/stats
curl -s http://127.0.0.1:60174/health
curl -s -X POST http://127.0.0.1:60174/encode \
  -H 'Content-Type: application/json' \
  -d '{"texts":["Пример текста"],"batch_size":8,"bulk":false}'
```

## systemd

Пример готового юнита лежит в `onesmcp-embeddings.service`. Путь к `uvx`
зависит от способа установки uv — проверьте `command -v uvx` и поправьте
`ExecStart` при необходимости.

```ini
[Unit]
Description=one-s-mcp embeddings (Linux GPU)
After=network-online.target

[Service]
Type=simple
User=onesmcp
Environment=HF_HOME=/var/lib/onesmcp-embeddings/hf-cache
Environment=ONESMCP_EMBEDDINGS_HOST=127.0.0.1
Environment=ONESMCP_EMBEDDINGS_PORT=60174
Environment=MCP_EMBEDDINGS_DEVICE=cuda
ExecStart=/usr/local/bin/uvx --from git+https://github.com/grevinden/onesmcp-embeddings@v0.1.1 onesmcp-embeddings-linux
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Установка:

```bash
sudo mkdir -p /var/lib/onesmcp-embeddings/hf-cache
sudo chown -R onesmcp:onesmcp /var/lib/onesmcp-embeddings
sudo cp onesmcp-embeddings.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now onesmcp-embeddings
journalctl -u onesmcp-embeddings -f
```

Слушатель по умолчанию — `127.0.0.1`, как у оригинальной службы. Если он
нужен из LAN, задайте `ONESMCP_EMBEDDINGS_HOST=0.0.0.0`. В отличие от
оригинала, в этой службе нет `LoopbackGuard`.

## Переменные окружения

| Переменная | По умолчанию | Что задаёт |
| --- | --- | --- |
| `HF_HOME` | `~/.cache/huggingface` | каталог кэша Hugging Face |
| `ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD` | `1` | скачивать веса при старте |
| `MCP_EMBEDDINGS_MODEL` | `BAAI/bge-m3` | модель эмбеддингов |
| `MCP_EMBEDDINGS_DEVICE` | `auto` | `auto`, `cuda`, `cpu` |
| `MCP_EMBEDDINGS_FP16` | `1` | fp16 на CUDA; на CPU всегда fp32 |
| `MCP_EMBEDDINGS_MAX_TOKENS` | `512` | предел длины текста |
| `MCP_EMBEDDINGS_RERANK_MODEL` | `BAAI/bge-reranker-v2-m3` | модель реранкера |
| `MCP_EMBEDDINGS_RERANK_MODE` | `auto` | `auto` — только на CUDA, `on`, `off` |
| `MCP_EMBEDDINGS_RERANK_MAX_LENGTH` | `1024` | длина пары для реранкера |
| `MCP_EMBEDDINGS_RERANK_BATCH` | `32` | батч реранкера |
| `ONESMCP_EMBEDDINGS_HOST` | `127.0.0.1` | адрес слушателя |
| `ONESMCP_EMBEDDINGS_PORT` | `60174` | порт слушателя |
| `ONESMCP_GPU_REQUIRED` | `0` | запретить CPU без заголовка `x-onesmcp-compute-processor` |
| `ONESMCP_EMBEDDINGS_LOGLEVEL` | `INFO` | уровень логов |

Чтобы полностью отключить скачивание и работать только с готовым кэшем:

```bash
export ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=0
```

## Ограничения протокола

- не более 2048 текстов на запрос;
- не более 2048 байт на текст;
- `gzip` разбирается только для `/rerank`;
- при занятой модели ответ `503` с кодом `warming_up`, `indexing` или `search`;
- при отсутствии GPU и `ONESMCP_GPU_REQUIRED=1` — `503 gpu_required`.

## Разработка

```bash
uv sync --extra dev
uv run pytest
uv run python -m onesmcp_embeddings_linux
```

В каталоге `scripts/` есть проверки протокола и сверка с эталоном живой
службы; эталоны лежат в `tests/fixtures/`.

Версии фиксируются тегами `vX.Y.Z`. Текущая версия — `0.1.1`.

## Лицензия

MIT, см. `LICENSE`.
