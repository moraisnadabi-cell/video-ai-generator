# Video AI Generator — Acquisition Dossier

**Asset:** SaaS platform for automated AI video generation, **specialized in Brazilian Portuguese (PT-BR)**.
**Type:** full source code + IP (codebase, architecture, proprietary pipeline).
**Stage:** pre-revenue, ready to operate or rebrand.

---

## One-line summary

An end-to-end pipeline that turns a **topic** into a **publish-ready video** (script → PT-BR narration → visual direction → captions → MP4 → YouTube/TikTok publishing), in both vertical Short **and** 16:9 long-form formats — at a direct cost of **~US$0.005 per video**.

## The moat (why it's worth it)

| | This asset | Typical competitors |
|---|---|---|
| Language focus | **Native PT-BR** (voice, script, captions) | English-first (Sora/Veo/HeyGen) |
| Direct cost / video | **~US$0.005** | US$0.50–5.00 (paid voice/video APIs) |
| Gross margin | **~99%** | 40–80% |
| Monetization stack | **Included** (Stripe, quotas, white-label) | Usually absent |
| Formats | Short **+** long-form with chapters | Usually one |

The moat is not "generating video" (now a commodity) — it's **quality PT-BR + near-zero marginal cost + a complete faceless workflow**, in a market where the incumbents are English-first. Brazil is the world's #2 YouTube market and 5th-largest in Portuguese-speaking population (~260M speakers globally).

## What's included

- **Video generation**: vertical Shorts 1080×1920 and long-form 1920×1080, automatic visual direction (b-roll via Pexels/Pixabay/Pollinations, Ken Burns, Whisper-synced captions, color grade).
- **AI scripting**: Groq / Llama 3.3 70B, 3 variants per topic, retention-oriented guidelines.
- **PT-BR narration**: XTTS v2 cloned voice (separate HuggingFace component) + free edge-tts/gTTS fallback.
- **Channel Factory**: automated series production (plans topics, batch-generates, schedules by cadence).
- **Monetization (SaaS)**: Stripe integrated, Free/Starter/Pro plans, monthly quota enforcement, onboarding wizard.
- **White-label / B2B API**: versioned API keys (`/api/v1`), client branding applied to videos, developer portal.
- **Publishing**: YouTube + TikTok OAuth with SEO metadata and clickable chapters.
- **Monetization guard**: scores YouTube Partner Program eligibility and detects content repetition per channel.
- **Infra**: Dockerfile (non-root), docker-compose, Railway config, optional Cloudflare R2 storage with local-disk fallback, Supabase auth, admin panel with RBAC and audit logs.

## Code health

- **162 Python files**, modular async FastAPI architecture. Boots with a single command (`docker compose up`).
- **Auditable**: the asset was trimmed of ~280 non-essential experimental files (preserved in an archive branch) — what remains is the cohesive production pipeline, with no vaporware.
- Lean dependencies (no torch/coqui in the main app — isolated in the voice component).
- Boot verified; hardened security (headers, rate limiting, path-traversal protection, non-root container).

## Honest status (full transparency)

- **Pre-revenue.** The billing foundation (Stripe, quotas, white-label) is implemented and functional; the acquisition dashboard surfaces real metrics, currently at zero.
- **Render time**: 2–5 min/video (CPU-bound). *Measured on the included demo reel: 123–208s for 16–22s Shorts.* Default concurrency of 3.
- **Rate limiting** is in-memory (single-instance; horizontal scaling requires Redis).
- The buyer acquires a **complete, operable technical product**, not a business with traction — pricing reflects the pre-revenue stage accordingly.

## Demo / proof of quality

A demo reel (3 PT-BR Shorts across finance, tech, and motivation niches) plus a `quality_report.json` (codec, resolution, duration, generation time) is available on request. All outputs are standard h264/AAC MP4, browser- and YouTube-ready.

## Opportunity for the buyer

1. **Operate owned channels** (Channel Factory + AdSense/affiliate) — near-zero COGS, 100% of revenue.
2. **Launch as a PT-BR vertical SaaS** — the entire billing stack is ready; only distribution is missing.
3. **Resell white-label** to agencies — API keys + in-video branding + portal already exist.

## What the buyer receives / needs to operate

- Full repository + this dossier + a handover README.
- The voice component (HuggingFace Space) delivered separately.
- To operate: a Groq API key (free tier available) is the only minimum requirement; all other integrations (Supabase, Stripe, YouTube/TikTok, R2) are optional and plug-and-play via `.env`.

## Indicative pricing

Pre-revenue micro-SaaS with a clean codebase and a complete monetization stack.
**Suggested range: US$10,000–20,000** (asking ~**US$15,000**). The ~99% margin and the PT-BR moat are the core value arguments; the absence of MRR is the main discount.

---

*Honest by design — a technical buyer's trust is the most valuable asset in the negotiation.*
