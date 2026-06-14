"use client";

import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Stars } from "@react-three/drei";
import * as THREE from "three";
import { world } from "@/lib/world";

function makeGlowTexture(color: string): THREE.CanvasTexture {
  const size = 256;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  const grad = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grad.addColorStop(0, color);
  grad.addColorStop(0.4, color.replace("1)", "0.25)"));
  grad.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, size, size);
  return new THREE.CanvasTexture(canvas);
}

const NEBULAS: { color: string; pos: [number, number, number]; scale: number }[] = [
  { color: "rgba(34,211,238,1)", pos: [-9, 4, -14], scale: 22 },
  { color: "rgba(59,130,246,1)", pos: [10, -5, -18], scale: 28 },
  { color: "rgba(129,140,248,1)", pos: [2, 7, -22], scale: 26 },
];

/** Fundo do universo: estrelas + manchas de nebulosa em sprites aditivos. */
export default function Nebula({ quality = 1 }: { quality?: number }) {
  const group = useRef<THREE.Group>(null!);
  const textures = useMemo(() => NEBULAS.map((n) => makeGlowTexture(n.color)), []);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    if (!world.reduced) {
      group.current.rotation.z = Math.sin(t * 0.03) * 0.05;
      group.current.rotation.y = t * 0.004 + world.mouse.x * 0.02;
    }
  });

  return (
    <group ref={group}>
      <Stars radius={70} depth={45} count={Math.round(3800 * quality)} factor={4} saturation={0} fade speed={world.reduced ? 0 : 0.5} />
      {NEBULAS.map((n, i) => (
        <sprite key={i} position={n.pos} scale={[n.scale, n.scale, 1]}>
          <spriteMaterial
            map={textures[i]}
            transparent
            opacity={0.14}
            blending={THREE.AdditiveBlending}
            depthWrite={false}
          />
        </sprite>
      ))}
    </group>
  );
}
