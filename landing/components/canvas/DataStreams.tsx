"use client";

import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { world, sectionFocus } from "@/lib/world";

const INNER = 1.4; // raio onde a partícula "entra" no núcleo
const OUTER = 9;

/**
 * Fluxos de dados: partículas espiralam de fora pra dentro do núcleo.
 * Ficam mais visíveis na seção 1 ("o vídeo nasce aqui").
 */
export default function DataStreams({ quality = 1 }: { quality?: number }) {
  const count = Math.round(450 * quality);
  const matRef = useRef<THREE.PointsMaterial>(null!);
  const attrRef = useRef<THREE.BufferAttribute>(null!);

  // estado polar de cada partícula: [ângulo, raio, y, velocidade]
  const seeds = useMemo(() => {
    const arr = new Float32Array(count * 4);
    for (let i = 0; i < count; i++) {
      arr[i * 4 + 0] = Math.random() * Math.PI * 2;
      arr[i * 4 + 1] = INNER + Math.random() * (OUTER - INNER);
      arr[i * 4 + 2] = (Math.random() - 0.5) * 5;
      arr[i * 4 + 3] = 0.4 + Math.random() * 1.1;
    }
    return arr;
  }, [count]);

  // posições iniciais já distribuídas — evita flash de partículas no centro
  const positions = useMemo(() => {
    const arr = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const angle = seeds[i * 4 + 0];
      const radius = seeds[i * 4 + 1];
      const k = (radius - INNER) / (OUTER - INNER);
      arr[i * 3 + 0] = Math.cos(angle) * radius;
      arr[i * 3 + 1] = seeds[i * 4 + 2] * k;
      arr[i * 3 + 2] = Math.sin(angle) * radius;
    }
    return arr;
  }, [count, seeds]);

  useFrame((_, delta) => {
    if (world.reduced) return;
    const focus = sectionFocus(1, 1.4);
    const rush = 1 - world.intro; // durante a intro, tudo converge pro núcleo
    const speedMul = 0.5 + focus * 2.2 + rush * 5;

    for (let i = 0; i < count; i++) {
      let angle = seeds[i * 4 + 0];
      let radius = seeds[i * 4 + 1];
      const baseY = seeds[i * 4 + 2];
      const speed = seeds[i * 4 + 3];

      radius -= speed * speedMul * delta;
      angle += speed * 0.6 * delta;
      if (radius < INNER) {
        radius = OUTER;
        angle = Math.random() * Math.PI * 2;
      }
      seeds[i * 4 + 0] = angle;
      seeds[i * 4 + 1] = radius;

      // y converge pra 0 conforme se aproxima do núcleo (funil)
      const k = (radius - INNER) / (OUTER - INNER);
      positions[i * 3 + 0] = Math.cos(angle) * radius;
      positions[i * 3 + 1] = baseY * k;
      positions[i * 3 + 2] = Math.sin(angle) * radius;
    }
    attrRef.current.needsUpdate = true;
    matRef.current.opacity = Math.min(1, 0.25 + focus * 0.65 + rush * 0.6);
  });

  return (
    <points frustumCulled={false}>
      <bufferGeometry>
        <bufferAttribute ref={attrRef} attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <pointsMaterial
        ref={matRef}
        color="#67e8f9"
        size={0.045}
        sizeAttenuation
        transparent
        opacity={0.35}
        blending={THREE.AdditiveBlending}
        depthWrite={false}
      />
    </points>
  );
}
