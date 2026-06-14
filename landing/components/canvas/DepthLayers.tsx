"use client";

import { useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Sparkles } from "@react-three/drei";
import * as THREE from "three";
import { world } from "@/lib/world";

/**
 * Camadas de profundidade: poeira em primeiro plano (paralaxe forte,
 * desfocada pelo DoF) e partículas distantes (paralaxe quase nula).
 * Junto com as estrelas/nebulosas do fundo, cria espaço real.
 */
export default function DepthLayers({ quality = 1 }: { quality?: number }) {
  const foreground = useRef<THREE.Group>(null!);
  const far = useRef<THREE.Group>(null!);

  useFrame((_, delta) => {
    if (world.reduced) return;
    // primeiro plano se move CONTRA o mouse — paralaxe invertido = profundidade
    foreground.current.position.x = THREE.MathUtils.damp(foreground.current.position.x, -world.mouse.x * 1.1, 2.5, delta);
    foreground.current.position.y = THREE.MathUtils.damp(foreground.current.position.y, world.mouse.y * 0.8, 2.5, delta);
    far.current.position.x = THREE.MathUtils.damp(far.current.position.x, world.mouse.x * 0.15, 2.5, delta);
  });

  return (
    <>
      <group ref={foreground} position={[0, 0, 4]}>
        <Sparkles count={Math.round(36 * quality)} scale={[10, 7, 3]} size={6} speed={0.25} color="#7dd3fc" opacity={0.35} />
      </group>
      <group ref={far} position={[0, 0, -10]}>
        <Sparkles count={Math.round(80 * quality)} scale={[28, 18, 8]} size={1.6} speed={0.12} color="#475569" opacity={0.5} />
      </group>
    </>
  );
}
