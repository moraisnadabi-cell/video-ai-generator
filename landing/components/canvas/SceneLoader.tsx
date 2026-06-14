"use client";

import dynamic from "next/dynamic";

// Three.js só carrega no cliente, depois do HTML crítico — o texto e o SEO
// não esperam a GPU. O fallback é um gradiente que imita a cena.
const Scene = dynamic(() => import("./Scene"), {
  ssr: false,
  loading: () => (
    <div
      className="fixed inset-0 z-0"
      aria-hidden="true"
      style={{
        background:
          "radial-gradient(ellipse 60% 50% at 50% 45%, rgba(34,211,238,0.12), transparent 70%), #02040a",
      }}
    />
  ),
});

export default function SceneLoader() {
  return <Scene />;
}
