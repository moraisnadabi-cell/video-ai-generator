# Prontidão para Escala — Video AI Generator

Guia honesto do que escala sozinho, do que tem limite externo e do que precisa de
trabalho de infraestrutura **antes** de tráfego pesado. Serve para operar e para
mostrar a um comprador que o caminho de crescimento é conhecido.

---

## Modelo operacional (o que é manual x automático)

| Camada | Quem faz | Quando |
|---|---|---|
| Config de plataforma (R2, HF, chaves OAuth, Supabase, Groq, VOICE_MODE) | Você (owner) | **Uma vez** no Railway — serve todos |
| Login do usuário (Google) | Usuário | Self-service, automático |
| Conectar canal YouTube do usuário | Usuário | Self-service (botão "Conectar") — **não é manual por você** |
| Geração / galeria / billing | Usuário | Self-service, isolado por conta |

**Conclusão:** o fluxo do usuário **não é manual um-por-um**. O que limita escala são
limites externos (Google) e capacidade de compute — abaixo.

---

## 🔴 Gargalo 1 — Verificação do app no Google (YouTube) — PRIORIDADE

**Problema:** enquanto o OAuth estiver em modo **"Testing"**, só **e-mails adicionados
manualmente como test users (máx. 100)** conseguem conectar o YouTube. Acima disso, vira
manual e trava. Os escopos do YouTube são **sensíveis/restritos** → exigem revisão do Google.

**O que fazer (Google Cloud Console → APIs & Services → OAuth consent screen):**
1. Preencher tudo: nome do app, logo, domínio, política de privacidade (já existe `/privacy`)
   e termos (`/terms`), domínios autorizados.
2. Mudar o status de **Testing → In production** (Publish app).
3. Submeter para **verificação** (Google revisa; escopos de YouTube podem pedir vídeo de
   demonstração do fluxo e, em alguns casos, avaliação de segurança de terceiros).
4. Registrar o redirect URI de produção:
   `https://<seu-domínio>/social/youtube/callback`.

**Prazo realista:** dias a semanas. **Comece cedo** — é o item de maior lead time.

---

## 🔴 Gargalo 2 — Cota da YouTube Data API

**Problema:** cota padrão **10.000 unidades/dia**. Upload de vídeo custa **~1.600 unidades**
→ apenas **~6 uploads/dia somando TODOS os usuários**.

**O que fazer:**
1. Google Cloud → YouTube Data API v3 → **Quotas** → solicitar aumento (formulário de
   "audit & quota extension"; exige descrever o uso e conformidade com os Termos da API).
2. Enquanto não aumenta: limitar uploads/dia por plano (já há `usage_limiter` por cota
   de vídeos — dá para estender para uploads) e/ou enfileirar publicações.

---

## 🟠 Gargalo 3 — Voz (HF Space XTTS)

**Problema:** o HF Space grátis **hiberna** sem uso e é **instância única** → não aguenta
muitas gerações de voz simultâneas; a 1ª chamada após hibernar é lenta.

**Opções por volume:**
- **Baixo:** manter HF Space grátis (ok para poucos/dia).
- **Médio/alto:** HF Space **pago (hardware dedicado, sem sleep)** ou migrar a inferência
  XTTS para um endpoint próprio (GPU sob demanda) / provedor de TTS.
- **Fallback já existe:** edge-tts (grátis, robótico) — pode ser o plano Free, deixando a
  voz clonada (XTTS) como recurso de plano pago. Isso vira **monetização + alívio de carga**.

---

## 🟠 Gargalo 4 — Render de vídeo (CPU-bound)

**Problema:** geração é pesada em CPU/FFmpeg; `MAX_CONCURRENT_VIDEOS=3` numa instância.
Muitos usuários ao mesmo tempo formam fila/tempo de espera alto.

**Caminho de escala:**
1. **Fila de jobs** (Redis + RQ/Celery) em vez de gerar no request — desacopla geração da web.
2. **Workers separados** (serviço Railway dedicado a render) escaláveis horizontalmente.
3. Ajustar `MAX_CONCURRENT_VIDEOS` por vCPU do worker.
4. Considerar render distribuído / instâncias spot para picos.

---

## 🟡 Gargalo 5 — Estado em memória (não escala horizontal)

- **Rate limit** é em memória → por-instância. Com múltiplas instâncias, migrar para **Redis**.
- **PKCE / OAuth states** (`_pending_states`, `_pkce_store`) em memória → idem (Redis) se
  rodar com >1 instância web.

---

## 🟡 Gargalo 6 — Banco e conexões

- Postgres do Railway: monitorar **pool de conexões** (async SQLAlchemy). Sob carga, ajustar
  pool size e usar PgBouncer se necessário.
- Índices: `videos.user_id` e `created_at` já indexados; revisar conforme crescer.

---

## 🟢 Já resolvido (não é gargalo)

- **Storage**: arquivos no **R2** + metadados no **Postgres** → persistem a redeploys. ✅
- **Isolamento por usuário** (vídeos, canais, stats). ✅
- **Acesso por convite** (allowlist) — controla quem entra durante o beta. ✅
- **Segurança**: HTTPS, HSTS, CSP, cookies seguros, headers. ✅

---

## Custos a observar no volume

| Item | Custo | Observação |
|---|---|---|
| Groq (roteiro) | ~US$0,005/vídeo | barato; cota gratuita generosa |
| TTS edge-tts | grátis | robótico (plano Free) |
| TTS XTTS (HF pago) | $$ por hora de GPU | só se oferecer voz clonada em escala |
| R2 storage | ~US$0,015/GB/mês | 10GB grátis; egress grátis no r2.dev |
| Railway (web+worker+PG) | $$/mês | escala com instâncias |
| YouTube API | grátis (com cota) | precisa aumento de cota |

**Vantagem mantida:** o COGS por vídeo continua baixíssimo (~US$0,005 de API) — a margem
só é pressionada por compute de voz/render, que é controlável por plano (Free=edge-tts).

---

## Ordem recomendada (por faixa de usuários)

- **0–100 (beta por convite):** está pronto. Apenas adicione test users no Google se for
  testar YouTube com terceiros.
- **100–1.000:** publicar/verificar OAuth do Google (Gargalo 1) + aumento de cota (2) +
  HF Space pago ou XTTS como recurso pago (3).
- **1.000+:** fila de render + workers (4), Redis para rate-limit/estado (5), tuning de
  pool do Postgres (6), monitoramento (Sentry já integrável via `SENTRY_DSN`).

---

*Resumo: o produto escala no fluxo do usuário (self-service, isolado, persistente). Os
limites são externos (verificação + cota do Google) e de compute (voz/render) — todos com
caminho claro e custo controlável por plano.*
