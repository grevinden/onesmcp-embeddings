FROM nvidia/cuda:13.5.0-runtime-ubuntu24.04

# Образ только для NVIDIA GPU: база — последний CUDA 13, отдельные варианты
# под разные видеокарты не нужны. Исходники не собираются: uv tool install
# берёт последнюю версию из основной ветки git-репозитория.
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PATH="/root/.local/bin:$PATH" \
    ONESMCP_EMBEDDINGS_HOST=0.0.0.0 \
    ONESMCP_EMBEDDINGS_PORT=80 \
    ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 python3-venv python3-pip git ca-certificates curl libgomp1 \
 && rm -rf /var/lib/apt/lists/*

RUN curl -LsSf https://astral.sh/uv/0.12.21/install.sh | sh

RUN uv tool install \
      --from "git+https://github.com/grevinden/onesmcp-embeddings@main" \
      onesmcp-embeddings-linux \
 && uv cache clean

# HF_HOME намеренно не задаём: Hugging Face сам находит кэш в ~/.cache.
VOLUME ["/root/.cache/huggingface"]
EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s --start-period=1800s --retries=3 \
  CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:80/health', timeout=2)"]

CMD ["onesmcp-embeddings-linux"]
