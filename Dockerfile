# ── Estágio 1: build da landing 3D (Next.js export estático) ─────────────────
# Node só existe neste estágio; a imagem final (Python) não carrega Node.
# Ordem das camadas: package*.json → npm ci (cacheável) → código → build.
# Deploys que só mexem em app/ reaproveitam o cache e não rebuildam a landing.
FROM node:22-slim AS landing-builder
WORKDIR /landing
COPY landing/package.json landing/package-lock.json ./
RUN npm ci
COPY landing/ ./
RUN npm run build


# ── Estágio 2: aplicação FastAPI ─────────────────────────────────────────────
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

# Landing 3D buildada → /app/landing/out (mesmo caminho relativo que o
# main.py espera: BASE_DIR.parent / "landing" / "out").
COPY --from=landing-builder /landing/out ./landing/out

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
