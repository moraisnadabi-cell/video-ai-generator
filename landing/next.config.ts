import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Export estático: o build gera `out/` — dá pra servir no Vercel,
  // num CDN ou montar direto no FastAPI como arquivos estáticos.
  output: "export",
  images: { unoptimized: true },
};

export default nextConfig;
