# Video AI Generator

Plataforma de geração automática de vídeos com IA, **focada em português brasileiro** — Shorts verticais (TikTok/Reels/YouTube Shorts) e vídeos longos 16:9 (canal "dark" narrado). Roteiro, narração, direção visual, legendas e publicação em um único pipeline.

> **Diferencial econômico:** custo direto de **~US$0,005 por vídeo** (Groq no plano gratuito + TTS open-source), contra US$0,50–5,00 de ferramentas concorrentes que dependem de APIs de voz/vídeo pagas. Margem bruta ~99%.

---

## O que o sistema faz

- **Roteiro com IA** — gera 3 variantes de roteiro por tema via Groq (Llama 3.3 70B), com diretrizes pró-retenção (hook nos 7s, arco narrativo, ângulo original).
- **Narração** — duas vias: voz clonada XTTS v2 (via HuggingFace Space) ou TTS gratuito (edge-tts → gTTS). PT-BR nativo.
- **Direção visual automática** — divide o roteiro em cenas, busca b-roll (Pexels → Pixabay → Pollinations), aplica Ken Burns, legendas sincronizadas (timing por Whisper) e color grade.
- **Dois formatos** — Short vertical 1080×1920 e long-form 16:9 1920×1080 com capítulos clicáveis para YouTube.
- **Channel Factory** — produção em série: planeja N temas distintos de um nicho, gera em lote e agenda por cadência (diária/semanal).
- **Monetização (SaaS)** — Stripe integrado, planos Free/Starter/Pro, enforcement de cota mensal, wizard de onboarding.
- **White-label / API B2B** — chaves de API (`/api/v1`), marca do cliente aplicada no vídeo, portal do desenvolvedor.
- **Publicação** — OAuth YouTube e TikTok, com metadados SEO (título, descrição, tags, capítulos).
- **Guarda de monetização** — pontua a elegibilidade do vídeo para o YouTube Partner Program e detecta repetição no canal.

## Stack

| Camada | Tecnologia |
|---|---|
| Backend | FastAPI (Python 3.12), async SQLAlchemy |
| Renderização | FFmpeg + Pillow (frames PIL) |
| IA de texto | Groq / Llama 3.3 70B |
| Voz | XTTS v2 (HF Space) · edge-tts · gTTS |
| Banco | SQLite (dev) / PostgreSQL (prod) |
| Auth | Supabase (Google OAuth, PKCE) |
| Pagamento | Stripe |
| Storage | Cloudflare R2 (opcional) · disco local (fallback) |
| Deploy | Docker · Railway · docker-compose |

---

## Início rápido (≈10 minutos)

O caminho mínimo para gerar um vídeo precisa de **apenas uma chave gratuita** (Groq). A narração usa edge-tts (gratuito, sem cadastro).

### Opção A — Docker (recomendado)

```bash
git clone <repo> video_ai_generator && cd video_ai_generator
cp .env.example .env
# Edite .env e preencha GROQ_API_KEY (gratuito: https://console.groq.com/keys)
docker compose up --build
```

Acesse **http://localhost:8000**. O SQLite persiste num volume nomeado; os vídeos em `app/static/outputs` (montado como volume).

### Opção B — Local (Python 3.12)

```bash
# Requer Python 3.12 estável e FFmpeg no PATH
cp .env.example .env          # preencha GROQ_API_KEY
py -3.12 -m pip install -r requirements.txt
py -3.12 -m uvicorn app.main:app --reload
```

> **FFmpeg** é obrigatório. Windows: https://github.com/BtbN/FFmpeg-Builds/releases (adicione `bin` ao PATH). Linux/Mac: `apt install ffmpeg` / `brew install ffmpeg`.

### Variáveis de ambiente

Todas estão documentadas em [`.env.example`](.env.example). Resumo do que cada bloco habilita:

| Bloco | Necessário para |
|---|---|
| `GROQ_API_KEY` | **Geração de roteiro (obrigatório)** |
| `VOICE_MODE` / `HF_SPACE_URL` + `HF_TOKEN` | Voz clonada XTTS (opcional — sem isso usa edge-tts) |
| `SUPABASE_*` | Login de usuários (opcional para testar geração) |
| `STRIPE_*` | Cobrança de assinaturas (opcional) |
| `YOUTUBE_*` / `TIKTOK_*` | Publicação automática (opcional) |
| `R2_*` | Storage persistente em nuvem (opcional — fallback é disco) |
| `PEXELS_API_KEY` | B-roll de stock real (opcional) |

Componentes opcionais degradam de forma graciosa: ausência de Stripe/R2/Supabase/HF **não impede o boot** nem a geração de vídeo.

---

## Arquitetura (visão geral)

```
Browser (UI 3 fases)
  → POST /video/scripts        # 3 variantes de roteiro (Groq)
  → GET  /video/progress/{jid} # SSE de progresso (5 etapas)
  → POST /video/generate       # pipeline principal (threadpool)
       ├── AudioPipeline        # XTTS (HF) ou edge-tts → MP3
       ├── direção visual       # cenas → b-roll → Ken Burns → legenda
       ├── create_video         # PIL → FFmpeg → MP4 (yuv420p)
       ├── intro/outro + logo
       └── cloud_storage        # R2 se configurado, senão disco local
```

Detalhes de convenções (nomes de arquivo, SSE, rate limit, limpeza) estão em [`CLAUDE.md`](CLAUDE.md).

## Componente separado: voz clonada (`hf_space/`)

A clonagem de voz XTTS v2 roda num HuggingFace Space próprio (`hf_space/`, com seu próprio `requirements.txt` incluindo torch/coqui-tts). **Não está versionado neste repositório** (deploy independente). Para o modo de voz API (edge-tts), ele não é necessário. Entregue à parte no handover.

## Deploy

- **Railway**: `railway.toml` usa o Dockerfile. Defina `ENV=production`, `BASE_URL`, `ALLOWED_ORIGINS`, `DATABASE_URL` (PostgreSQL) e os blocos opcionais nas Variables.
- **Docker**: `docker compose up --build` (ver acima).
- **Supabase**: adicione `{BASE_URL}/auth/callback` às Redirect URLs.

## Status do projeto (transparência)

- **Renderização**: 2–5 min por vídeo (CPU-bound, FFmpeg). `MAX_CONCURRENT_VIDEOS=3` por padrão.
- **Rate limit**: janela deslizante em memória (instância única; não escala horizontalmente sem Redis).
- **Pré-receita**: a base de monetização (Stripe, cotas, white-label) está implementada e funcional; o painel de aquisição mostra métricas reais (hoje zeradas).

## Licença

Proprietário. Todos os direitos reservados ao autor até a transferência.
