# Video AI Generator — Dossiê de Aquisição

**Ativo:** plataforma SaaS de geração automática de vídeos com IA, focada em **português brasileiro**.
**Tipo:** código-fonte + IP completo (codebase, arquitetura, pipeline proprietário).
**Estágio:** pré-receita, pronto para operar ou rebrandar.

---

## Resumo em uma linha

Pipeline ponta-a-ponta que transforma um **tema** em um **vídeo publicável** (roteiro → narração PT-BR → direção visual → legendas → MP4 → publicação no YouTube/TikTok), em formato Short vertical **e** long-form 16:9 — a um custo direto de **~US$0,005 por vídeo**.

## O diferencial (por que vale)

| | Este ativo | Concorrentes típicos |
|---|---|---|
| Foco de idioma | **PT-BR nativo** (voz, roteiro, legenda) | English-first (Sora/Veo/HeyGen) |
| Custo direto / vídeo | **~US$0,005** | US$0,50–5,00 (APIs de voz/vídeo pagas) |
| Margem bruta | **~99%** | 40–80% |
| Stack de monetização | **Incluso** (Stripe, cotas, white-label) | Geralmente ausente |
| Formatos | Short **+** long-form com capítulos | Geralmente só um |

O fosso não é "gerar vídeo" (isso virou commodity) — é **PT-BR de qualidade + custo marginal quase-zero + workflow faceless completo**, num mercado onde os gigantes são English-first.

## O que está incluído

- **Geração de vídeo**: Shorts 1080×1920 e long-form 1920×1080, direção visual automática (b-roll Pexels/Pixabay/Pollinations, Ken Burns, legendas sincronizadas por Whisper, color grade).
- **IA de roteiro**: Groq / Llama 3.3 70B, 3 variantes por tema, diretrizes pró-retenção.
- **Narração PT-BR**: voz clonada XTTS v2 (componente HuggingFace à parte) + fallback gratuito edge-tts/gTTS.
- **Channel Factory**: produção em série automatizada (planeja temas, gera em lote, agenda por cadência).
- **Monetização (SaaS)**: Stripe integrado, planos Free/Starter/Pro, enforcement de cota, onboarding.
- **White-label / API B2B**: chaves de API versionadas (`/api/v1`), marca do cliente no vídeo, portal do desenvolvedor.
- **Publicação**: OAuth YouTube + TikTok com metadados SEO e capítulos clicáveis.
- **Guarda de monetização**: pontua elegibilidade YPP e detecta repetição de conteúdo no canal.
- **Infra**: Dockerfile (non-root), docker-compose, config Railway, storage Cloudflare R2 opcional com fallback em disco, auth Supabase, painel admin com RBAC e audit logs.

## Saúde do código

- **162 arquivos Python**, arquitetura modular FastAPI async. Sobe com um comando (`docker compose up`).
- **Auditável**: o ativo foi enxugado de ~280 arquivos de código experimental não-essencial (preservados em branch de arquivo) — o que resta é o pipeline de produção, coeso e sem vaporware.
- Dependências enxutas (sem torch/coqui no app principal — isolados no componente de voz).
- Boot verificado; segurança endurecida (headers, rate limit, path-traversal, container non-root).

## Status honesto (transparência total)

- **Pré-receita.** A base de cobrança (Stripe, cotas, white-label) está implementada e funcional; o painel de aquisição mostra métricas reais, hoje zeradas.
- **Render**: 2–5 min/vídeo (CPU-bound). Concorrência padrão de 3 simultâneos. Otimizável.
- **Rate limit** em memória (instância única; escala horizontal exige Redis).
- O comprador adquire **um produto técnico completo e operável**, não uma operação com tração — e por isso a precificação reflete estágio pré-receita.

## Oportunidade para o comprador

1. **Operar canais próprios** (Channel Factory + AdSense/afiliados) — COGS quase-zero, 100% da receita.
2. **Lançar como SaaS vertical PT-BR** — toda a stack de cobrança já está pronta; falta só distribuição.
3. **Revender white-label** para agências — API keys + marca no vídeo + portal já existem.

## O que o comprador recebe / precisa para operar

- Repositório completo + este dossiê + README de handover.
- Componente de voz (HuggingFace Space) entregue à parte.
- Para operar: chave Groq (plano gratuito disponível) é o único requisito mínimo; demais integrações (Supabase, Stripe, YouTube/TikTok, R2) são opcionais e plug-and-play via `.env`.

## Precificação indicativa

Estágio pré-receita, micro-SaaS com codebase limpo e stack de monetização completa.
**Faixa sugerida: US$10.000–20.000** (asking ~**US$15.000**). A margem ~99% e o diferencial PT-BR são os principais argumentos de valor; a ausência de MRR é o principal desconto.

---

*Documento honesto por design — a confiança do comprador técnico é o ativo mais valioso da negociação. Versão em inglês disponível sob demanda para listagem internacional (Acquire / Flippa / MicroAcquire).*
