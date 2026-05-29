FROM python:3.12-slim

LABEL description="Video AI Generator — FastAPI + FFmpeg + IA"

# Sem prompts interativos; Python sem buffer para logs em tempo real
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# ── Dependências do sistema ────────────────────────────────────────────────
# ffmpeg    : codificação/decodificação de vídeo e áudio (obrigatório)
# libsndfile1: leitura de WAV/FLAC — transitiva de scipy/soundfile
# libgomp1  : OpenMP runtime para numpy/scipy
# curl      : health check alternativo em pipelines CI
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    libgomp1 \
    curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# ── Dependências Python ────────────────────────────────────────────────────
# Todos os pacotes têm wheels pré-compilados para Python 3.12:
# scipy, asyncpg, pydantic-core, Pillow, numpy.
# coqui-tts/torch NÃO estão aqui — ficam somente no hf_space/.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Código da aplicação ────────────────────────────────────────────────────
COPY app/ ./app/

# Garante que os diretórios de runtime existam (volumes os sobrepõem em produção)
RUN mkdir -p \
    app/static/outputs \
    app/static/logos \
    app/static/music \
    app/static/audio \
    app/static/tts_local

# Cria usuário sem privilégios — previne escape de container
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
