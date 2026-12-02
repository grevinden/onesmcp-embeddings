FROM nvidia/cuda:13.5.0-runtime-ubuntu24.04

# Образ только для NVIDIA GPU: база — последний CUDA 13, отдельные варианты
# под разные видеокарты не нужны. Пакет ставится из исходников этого же
# коммита (контекст сборки), а не из ветки main: образ воспроизводим.
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PATH="/root/.local/bin:$PATH" \
    ONESMCP_EMBEDDINGS_HOST=0.0.0.0 \
    ONESMCP_EMBEDDINGS_PORT=80 \
    ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 python3-venv ca-certificates curl libgomp1 \
 && rm -rf /var/lib/apt/lists/*

RUN curl -LsSf https://astral.sh/uv/0.12.21/install.sh | sh

WORKDIR /src
COPY . /src
RUN uv tool install --from /src onesmcp-embeddings-linux \
 && uv cache clean

# HF_HOME намеренно не задаём: Hugging Face сам находит кэш в ~/.cache.
VOLUME ["/root/.cache/huggingface"]
EXPOSE 80

# Не liveness, а готовность: контейнер «здоров», когда модель посчиталась
# (или ещё качается). Сломанные веса (model_error) — сразу unhealthy.
HEALTHCHECK --interval=30s --timeout=3s --start-period=1800s --retries=3 \
  CMD ["python3", "-c", "import json,os,sys,urllib.request as u; d=json.load(u.urlopen('http://127.0.0.1:'+os.environ.get('ONESMCP_EMBEDDINGS_PORT','80')+'/stats',timeout=2)); a=any(x.get('status') in ('pending','checking','downloading') for x in (d.get('download') or [])); sys.exit(0 if not d.get('model_error') and (d.get('model_loaded') or a) else 1)"]

CMD ["onesmcp-embeddings-linux"]
