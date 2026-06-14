"use client";

import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { world, SECTION_COUNT } from "@/lib/world";

// Caminho cinematográfico: as posições por estação viram uma curva
// Catmull-Rom contínua — a câmera viaja por dentro do sistema em vez de
// pular entre keyframes. O FOV reage à velocidade do scroll (sensação de
// mergulho) e o paralaxe do mouse dá a profundidade.

const POSITIONS: [number, number, number][] = [
  [0, 0, 6.5],      // 0 hero — câmera mais perto (planeta maior)
  [2.6, 0.8, 5.0],  // 1 entrada — aproxima pela lateral, dados entrando
  [-2.8, 1.4, 4.4], // 2 processamento — rede neural
  [1.6, -1.3, 4.2], // 3 roteiro — ângulo baixo, perto da superfície
  [-2.3, -1.0, 4.8],// 4 narração
  [2.7, 1.3, 5.2],  // 5 legendas
  [-1.9, -0.5, 5.6],// 6 montagem
  [2.4, 0.4, 6.0],  // 7 resultado — player holográfico
  [0, 3.0, 7.0],    // 8 agentes — vista de cima da constelação
  [0, 0.2, 9.5],    // 9 CTA — afasta, visão do todo
];

const LOOKS: [number, number, number][] = [
  [0, 0.25, 0], // 0 hero (o deslocamento lateral é aplicado responsivo no frame)
  [0, 0, 0], [0, 0.2, 0], [0, 0.1, 0], [0, 0, 0],
  [0, 0.2, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0],
];

export default function CameraRig() {
  const target = useRef(new THREE.Vector3());
  const lookAt = useRef(new THREE.Vector3());
  const a = useRef(new THREE.Vector3());
  const b = useRef(new THREE.Vector3());

  const path = useMemo(
    () => new THREE.CatmullRomCurve3(POSITIONS.map((p) => new THREE.Vector3(...p)), false, "centripetal"),
    [],
  );

  useFrame((state, delta) => {
    const s = THREE.MathUtils.clamp(world.section, 0, SECTION_COUNT - 1);
    const u = s / (SECTION_COUNT - 1);

    path.getPoint(u, target.current);

    // paralaxe do mouse — leve, pra dar profundidade sem enjoar
    if (!world.reduced) {
      target.current.x += world.mouse.x * 0.35;
      target.current.y += -world.mouse.y * 0.25;
    }

    // look-at interpolado entre estações
    const i = Math.min(Math.floor(s), LOOKS.length - 2);
    const t = s - i;
    a.current.fromArray(LOOKS[i]);
    b.current.fromArray(LOOKS[i + 1]);
    lookAt.current.lerpVectors(a.current, b.current, t);

    // Deslocamento lateral do herói: olhar pra esquerda do núcleo faz o
    // planeta aparecer à DIREITA (texto à esquerda). Responsivo — no mobile o
    // texto é centralizado, então o offset é menor. Some até a seção 1.
    const heroWeight = Math.max(0, 1 - s);
    if (heroWeight > 0) {
      const offsetX = state.size.width < 1024 ? 0.7 : 2.2;
      lookAt.current.x -= heroWeight * offsetX;
    }

    // amortecimento exponencial — suaviza e age como motion blur de câmera
    const lambda = 1 - Math.exp(-3.5 * delta);
    state.camera.position.lerp(target.current, lambda);
    state.camera.lookAt(lookAt.current);

    // FOV respira com a velocidade do scroll — sensação de mergulho
    const cam = state.camera as THREE.PerspectiveCamera;
    const targetFov = 45 + Math.min(Math.abs(world.velocity), 1) * 8;
    cam.fov = THREE.MathUtils.damp(cam.fov, targetFov, 3, delta);
    cam.updateProjectionMatrix();
  });

  return null;
}
