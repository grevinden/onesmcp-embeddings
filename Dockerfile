# uv берётся из официального образа, а не скриптом с astral.sh: сборка не
# зависит от доступности этого хоста (на машине разработки он недоступен),
# а версия фиксирована тем же тегом, что стояла в install.sh.
FROM ghcr.io/astral-sh/uv:0.12.21 AS uvbin

# Образ только для NVIDIA GPU: база — последний CUDA 13, отдельные варианты
# под разные видеокарты не нужны.
FROM nvidia/cuda:13.5.0-runtime-ubuntu24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PATH="/root/.local/bin:$PATH" \
    ONESMCP_EMBEDDINGS_HOST=0.0.0.0 \
    ONESMCP_EMBEDDINGS_PORT=80 \
    ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=1 \
    ONESMCP_EMBEDDINGS_CACHE_DIR=/root/.cache/onesmcp-embeddings/calc

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 python3-venv ca-certificates curl libgomp1 \
 && rm -rf /var/lib/apt/lists/*

COPY --from=uvbin /uv /usr/local/bin/uv

# Тяжёлый слой ставится в отдельный каталог, чтобы `COPY . /src` ниже его не
# инвалидировал: окружение проекта лежит вне /src.
ENV UV_PROJECT_ENVIRONMENT=/opt/onesmcp

WORKDIR /src

# Тяжёлый слой: только зависимости, по запертому uv.lock. Пересобирается лишь
# при правке pyproject.toml или uv.lock — правки кода, README и docs его не
# касаются, docker и кэш Buildx в CI (type=gha) отдают его готовым, и torch
# с FlagEmbedding не качаются заново. --no-install-project: сам пакет здесь
# не строится, исходники для этого слоя не нужны.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project \
 && uv cache clean

# Лёгкий слой: пакет из исходников этого же коммита (контекст сборки), а не
# из ветки main: образ воспроизводим. --no-deps: зависимости уже в /opt/onesmcp,
# здесь собирается и ставится только сам пакет — секунды вместо гигабайтов.
COPY . /src
RUN uv pip install --python /opt/onesmcp/bin/python --no-deps . \
 && uv cache clean

# Консольные EntryPoint (onesmcp-embeddings-linux, onesmcp-embeddings-download-models)
# лежат в bin виртуального окружения.
ENV PATH="/opt/onesmcp/bin:$PATH"

# HF_HOME намеренно не задаём: Hugging Face сам находит кэш в ~/.cache.
# Дисковый кэш результатов расчёта живёт отдельно в /root/.cache/onesmcp-embeddings.
VOLUME ["/root/.cache/huggingface", "/root/.cache/onesmcp-embeddings"]
EXPOSE 80

# Не liveness, а готовность: контейнер «здоров», когда модель посчиталась
# (или ещё качается). Сломанные веса (model_error) — сразу unhealthy.
HEALTHCHECK --interval=30s --timeout=3s --start-period=1800s --retries=3 \
  CMD ["python3", "-c", "import json,os,sys,urllib.request as u; d=json.load(u.urlopen('http://127.0.0.1:'+os.environ.get('ONESMCP_EMBEDDINGS_PORT','80')+'/stats',timeout=2)); a=any(x.get('status') in ('pending','checking','downloading') for x in (d.get('download') or [])); sys.exit(0 if not d.get('model_error') and (d.get('model_loaded') or a) else 1)"]

CMD ["onesmcp-embeddings-linux"]
