"use client";

import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Float, Sparkles } from "@react-three/drei";
import * as THREE from "three";
import { world, sectionFocus } from "@/lib/world";
import { createCoreMaterial } from "./coreMaterial";

/**
 * O cérebro digital: esfera com shader vivo (noise + fresnel + bandas de
 * energia), casca de circuitos, núcleo interno giratório, anéis orbitais e
 * ondas de energia expandindo. Reage ao mouse (inclinação), ao scroll
 * (velocidade vira pulso) e à intro (a esfera "nasce" das partículas).
 */
export default function AICore({ quality = 1 }: { quality?: number }) {
  const root = useRef<THREE.Group>(null!);
  const shell = useRef<THREE.Mesh>(null!);
  const inner = useRef<THREE.Mesh>(null!);
  const ring1 = useRef<THREE.Mesh>(null!);
  const ring2 = useRef<THREE.Mesh>(null!);
  const ring3 = useRef<THREE.Mesh>(null!);
  const wave1 = useRef<THREE.Mesh>(null!);
  const wave2 = useRef<THREE.Mesh>(null!);
  const light = useRef<THREE.PointLight>(null!);

  const coreMaterial = useMemo(() => createCoreMaterial(), []);
  const waveMat1 = useRef<THREE.MeshBasicMaterial>(null!);
  const waveMat2 = useRef<THREE.MeshBasicMaterial>(null!);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const ingest = sectionFocus(1, 1.3); // absorvendo dados na estação 1
    const speed = Math.abs(world.velocity);
    const pulse = ingest * 0.9 + speed * 0.5 + (1 - world.intro) * 0.6;

    coreMaterial.uniforms.uTime.value = world.reduced ? 0 : t;
    coreMaterial.uniforms.uPulse.value = THREE.MathUtils.damp(
      coreMaterial.uniforms.uPulse.value,
      pulse,
      4,
      delta,
    );

    // nascimento na intro + leve respiração contínua
    const birth = world.reduced ? 1 : world.intro;
    const breathe = 1 + Math.sin(t * 2.2) * 0.03;
    root.current.scale.setScalar(Math.max(0.001, birth) * breathe);

    // inclinação em direção ao mouse — o núcleo "olha" pra você
    if (!world.reduced) {
      root.current.rotation.y = THREE.MathUtils.damp(root.current.rotation.y, world.mouse.x * 0.4, 3, delta);
      root.current.rotation.x = THREE.MathUtils.damp(root.current.rotation.x, world.mouse.y * 0.25, 3, delta);
    }

    shell.current.rotation.y = t * 0.12;
    shell.current.rotation.x = Math.sin(t * 0.2) * 0.15;
    inner.current.rotation.y = -t * 0.9;
    inner.current.rotation.z = t * 0.5;

    ring1.current.rotation.z = t * 0.25;
    ring2.current.rotation.z = -t * 0.18;
    ring3.current.rotation.z = t * 0.1;

    // ondas de energia expandindo do núcleo
    const cycle = (offset: number) => ((t * 0.45 + offset) % 1);
    const w1 = cycle(0);
    const w2 = cycle(0.5);
    wave1.current.scale.setScalar(1.2 + w1 * 2.6);
    wave2.current.scale.setScalar(1.2 + w2 * 2.6);
    waveMat1.current.opacity = (1 - w1) * 0.25 * (0.5 + pulse * 0.5);
    waveMat2.current.opacity = (1 - w2) * 0.25 * (0.5 + pulse * 0.5);

    light.current.intensity = 12 + Math.sin(t * 2.2) * 4 + pulse * 22;
  });

  return (
    <Float speed={1.2} rotationIntensity={0.1} floatIntensity={0.4}>
      <group ref={root}>
        {/* esfera viva — shader próprio */}
        <mesh material={coreMaterial}>
          <icosahedronGeometry args={[1.1, 48]} />
        </mesh>

        {/* núcleo interno giratório (visível pelas frestas do fresnel) */}
        <mesh ref={inner}>
          <icosahedronGeometry args={[0.55, 1]} />
          <meshBasicMaterial
            color="#a5f3fc"
            wireframe
            transparent
            opacity={0.5}
            blending={THREE.AdditiveBlending}
            depthWrite={false}
          />
        </mesh>

        {/* casca de circuitos */}
        <mesh ref={shell}>
          <icosahedronGeometry args={[1.55, 2]} />
          <meshBasicMaterial
            color="#38bdf8"
            wireframe
            transparent
            opacity={0.14}
            blending={THREE.AdditiveBlending}
            depthWrite={false}
          />
        </mesh>

        {/* ondas de energia */}
        <mesh ref={wave1} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[1, 0.02, 8, 64]} />
          <meshBasicMaterial ref={waveMat1} color="#22d3ee" transparent opacity={0} blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>
        <mesh ref={wave2} rotation={[Math.PI / 2.6, 0.4, 0]}>
          <torusGeometry args={[1, 0.015, 8, 64]} />
          <meshBasicMaterial ref={waveMat2} color="#3b82f6" transparent opacity={0} blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>

        {/* anéis orbitais */}
        <mesh ref={ring1} rotation={[Math.PI / 2.4, 0.3, 0]}>
          <torusGeometry args={[2.0, 0.008, 8, 128]} />
          <meshBasicMaterial color="#22d3ee" transparent opacity={0.55} blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>
        <mesh ref={ring2} rotation={[Math.PI / 1.8, -0.5, 0.4]}>
          <torusGeometry args={[2.45, 0.006, 8, 128]} />
          <meshBasicMaterial color="#3b82f6" transparent opacity={0.4} blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>
        <mesh ref={ring3} rotation={[Math.PI / 3, 0.8, -0.2]}>
          <torusGeometry args={[2.9, 0.005, 8, 128]} />
          <meshBasicMaterial color="#818cf8" transparent opacity={0.3} blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>

        {/* partículas orbitando o núcleo */}
        <Sparkles
          count={Math.round(110 * quality)}
          scale={5.5}
          size={2.2}
          speed={world.reduced ? 0 : 0.35}
          color="#67e8f9"
          opacity={0.8}
        />

        <pointLight ref={light} color="#22d3ee" intensity={12} distance={18} decay={2} />
      </group>
    </Float>
  );
}
