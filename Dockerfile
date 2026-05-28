FROM python:3.11-slim

LABEL description="Video AI Generator — FastAPI + FFmpeg + IA"

# Sem prompts interativos; Python sem buffer para logs em tempo real
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    COQUI_TTS_AGREED=1

WORKDIR /app

# ── Dependências do sistema ────────────────────────────────────────────────
# ffmpeg       : codificação/decodificação de vídeo e áudio
# libsndfile1  : leitura/escrita de WAV, FLAC, OGG — usado por scipy e soundfile
# libgomp1     : OpenMP runtime para numpy/scipy
# build-essential, gcc, g++ : compilação de extensões C (scipy, coqui-tts)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    libsndfile1-dev \
    libgomp1 \
    build-essential \
    gcc \
    g++ \
    git \
    curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# ── PyTorch CPU ────────────────────────────────────────────────────────────
# Instalado ANTES do requirements.txt: o coqui-tts não especifica versão de torch,
# então pip reutiliza este wheel em vez de baixar a versão CUDA (>2 GB).
# Camada separada para aproveitar o cache do Docker nas demais dependências.
RUN pip install --no-cache-dir \
    "torch==2.4.0+cpu" \
    "torchaudio==2.4.0+cpu" \
    --index-url https://download.pytorch.org/whl/cpu

# ── Dependências Python ────────────────────────────────────────────────────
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

# Cria usuário sem privilégios — se o container for comprometido, o atacante
# não tem acesso root ao host via escape de container.
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
