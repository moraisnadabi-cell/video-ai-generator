"use client";

import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { world, sectionFocus } from "@/lib/world";

// Os dados reais do evento — flutuando no espaço e sendo absorvidos pelo
// núcleo em loop. É o produto em ação: você envia a informação, a IA come.
//
// O texto é desenhado num canvas 2D e vira textura de sprite. NÃO usa
// troika/<Text> do drei — aquele spawna um Web Worker via blob, que a CSP
// estrita do FastAPI bloqueia (derrubava o Canvas inteiro). Canvas-texture
// é 100% main-thread e same-origin.

const ITEMS = [
  { label: "EVENTO", value: "Conferência Anual", offset: 0.0 },
  { label: "DATA", value: "14 JUN 2026", offset: 0.25 },
  { label: "HORÁRIO", value: "19h30", offset: 0.5 },
  { label: "LOCAL", value: "São Paulo — SP", offset: 0.75 },
];

const OUTER = 6.5;
const INNER = 1.3;
const CYCLE = 9; // segundos pra cada dado viajar até o núcleo

function makeLabelTexture(label: string, value: string): THREE.CanvasTexture {
  const W = 512;
  const H = 160;
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d")!;

  ctx.textAlign = "center";
  ctx.textBaseline = "middle";

  // rótulo pequeno ciano
  ctx.fillStyle = "#22d3ee";
  ctx.font = "600 30px Inter, system-ui, sans-serif";
  ctx.fillText(label.toUpperCase(), W / 2, 38);

  // valor grande branco, com leve glow
  ctx.shadowColor = "rgba(34,211,238,0.55)";
  ctx.shadowBlur = 18;
  ctx.fillStyle = "#ffffff";
  ctx.font = "700 64px Inter, system-ui, sans-serif";
  ctx.fillText(value, W / 2, 100);

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  return tex;
}

function InfoChip({
  label,
  value,
  offset,
  index,
}: {
  label: string;
  value: string;
  offset: number;
  index: number;
}) {
  const sprite = useRef<THREE.Sprite>(null!);
  const matRef = useRef<THREE.SpriteMaterial>(null!);
  const texture = useMemo(() => makeLabelTexture(label, value), [label, value]);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    const focus = sectionFocus(1, 1.5);
    const progress = world.reduced ? 0.15 : (t / CYCLE + offset) % 1;

    // espiral de fora pra dentro, afunilando no eixo Y
    const radius = OUTER - (OUTER - INNER) * progress;
    const angle = progress * Math.PI * 1.6 + index * ((Math.PI * 2) / ITEMS.length);
    const k = (radius - INNER) / (OUTER - INNER);

    sprite.current.position.set(
      Math.cos(angle) * radius,
      (index % 2 === 0 ? 1 : -1) * 1.4 * k,
      Math.sin(angle) * radius,
    );

    // some ao ser absorvido e ao sair da estação 1
    const absorb = progress > 0.82 ? 1 - (progress - 0.82) / 0.18 : 1;
    const fadeIn = progress < 0.08 ? progress / 0.08 : 1;
    const opacity = focus * absorb * fadeIn;
    matRef.current.opacity = opacity;
    sprite.current.visible = opacity > 0.02;

    const s = 0.6 + k * 0.5;
    sprite.current.scale.set(s * 2, s, 1); // 512x160 ≈ 3.2:1, sprite 2:1 ok
  });

  return (
    <sprite ref={sprite}>
      <spriteMaterial
        ref={matRef}
        map={texture}
        transparent
        opacity={0}
        depthWrite={false}
        depthTest={false}
      />
    </sprite>
  );
}

export default function InfoOrbit() {
  return (
    <group>
      {ITEMS.map((item, i) => (
        <InfoChip key={item.label} {...item} index={i} />
      ))}
    </group>
  );
}
