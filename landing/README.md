# Landing 3D — Video AI Generator

Landing page cinematográfica em Next.js 15 + React Three Fiber. Universo 3D fixo
atrás do conteúdo; a câmera viaja pelo ambiente conforme o scroll.

## Rodar local

```bash
cd landing
npm install
npm run dev      # http://localhost:3000
```

## Build / deploy

```bash
npm run build    # gera export estático em out/
```

`out/` é 100% estático. Os CTAs (login/cadastro) usam `NEXT_PUBLIC_APP_URL`,
definido em `.env.development` (→ `localhost:8000`) e `.env.production`
(→ Railway). Pra trocar de domínio, edite `.env.production` e rebuilde.

### Em produção: servida pelo próprio FastAPI (mesma URL do app)

O deploy é **automático no `git push`** — não há passo manual de build da
landing. O `Dockerfile` na raiz é multi-stage:

1. **Estágio Node** (`node:22-slim`): `npm ci` + `npm run build` → `out/`.
2. **Estágio Python**: copia `out/` para `/app/landing/out`.

Em runtime, `app/main.py` serve a landing 3D na raiz `/` (com fallback pra
`landing.html` se o `out/` não existir) e monta os chunks em `/_next`.
Cache: o HTML vai `no-store` (sempre fresco); os chunks `/_next` têm hash
imutável (cache longo). Deploys que só mexem em `app/` reaproveitam o cache
do estágio Node — a landing não rebuilda à toa.

> Layer caching: o `npm ci` só refaz quando `package*.json` muda; o
> `next build` só refaz quando algo em `landing/` muda.

## Arquitetura

```
lib/world.ts                  # estado compartilhado scroll/mouse (sem re-render)
components/ScrollManager.tsx  # GSAP ScrollTrigger + pointermove → world
components/canvas/
  SceneLoader.tsx             # dynamic import ssr:false (three só no cliente)
  Scene.tsx                   # Canvas fixo, fog, qualidade adaptativa mobile
  CameraRig.tsx               # keyframes de câmera por seção + paralaxe do mouse
  AICore.tsx                  # núcleo de IA: esfera distorcida + circuitos + anéis
  Nebula.tsx                  # estrelas + sprites de nebulosa aditivos
  DataStreams.tsx             # partículas espiralando pro núcleo (seção 1)
  Agents.tsx                  # constelação dos 5 agentes (seção 5)
  Effects.tsx                 # Bloom + DoF (desktop) + Vignette
components/dom/               # navbar, hero, estações 1–5, fechamento (framer-motion)
```

## Performance

- Three.js carrega via `next/dynamic` (`ssr: false`) — o HTML crítico e o copy
  ficam no export estático (SEO ok, First Load JS 194 kB sem o three).
- Mobile: metade das partículas, DPR 1.5, sem Depth of Field.
- `prefers-reduced-motion` desliga as animações pesadas.
- Partículas usam um único `Points` (um draw call) e `Sparkles` (instancing).
