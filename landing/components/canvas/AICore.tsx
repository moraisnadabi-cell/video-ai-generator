"use client";

import { useMemo, useRef, type ComponentRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Float, Sparkles, MeshDistortMaterial } from "@react-three/drei";
import * as THREE from "three";
import { world, sectionFocus } from "@/lib/world";

// glow radial suave (atmosfera do "planeta") — desenhado em canvas 2D
function makeGlowTexture(): THREE.CanvasTexture {
  const size = 256;
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const ctx = c.getContext("2d")!;
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  g.addColorStop(0, "rgba(103,232,249,0.9)");
  g.addColorStop(0.25, "rgba(34,211,238,0.45)");
  g.addColorStop(0.55, "rgba(59,130,246,0.16)");
  g.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);
  return new THREE.CanvasTexture(c);
}

/**
 * O cérebro digital / "planeta": esfera energética distorcida + casca de
 * circuitos, núcleo interno giratório, anéis orbitais, ondas de energia e
 * partículas. Reage ao mouse (inclinação) e ao scroll (velocidade vira pulso).
 *
 * IMPORTANTE: a visibilidade do núcleo NÃO depende de nenhum estado externo
 * (world.intro etc.). O "nascimento" usa o relógio do próprio render — assim
 * o núcleo é sempre visível, mesmo que a timeline da intro não rode.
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
  const coreMat = useRef<ComponentRef<typeof MeshDistortMaterial>>(null!);
  const waveMat1 = useRef<THREE.MeshBasicMaterial>(null!);
  const waveMat2 = useRef<THREE.MeshBasicMaterial>(null!);
  const halo = useRef<THREE.Sprite>(null!);
  const glowTex = useMemo(() => makeGlowTexture(), []);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const ingest = sectionFocus(1, 1.3); // absorvendo dados na estação 1
    const speed = Math.abs(world.velocity);
    const pulse = ingest * 0.9 + speed * 0.5;

    // nascimento à prova de falha: cresce de 0→1 em ~1.1s pelo relógio do
    // render. smoothstep pra suavizar. Nunca fica preso em invisível.
    const p = Math.min(1, t / 1.1);
    const birth = p * p * (3 - 2 * p);
    const breathe = 1 + Math.sin(t * 2.2) * 0.03;
    root.current.scale.setScalar(Math.max(0.04, birth) * breathe);

    // inclinação em direção ao mouse — o núcleo "olha" pra você
    if (!world.reduced) {
      root.current.rotation.y = THREE.MathUtils.damp(root.current.rotation.y, world.mouse.x * 0.4, 3, delta);
      root.current.rotation.x = THREE.MathUtils.damp(root.current.rotation.x, world.mouse.y * 0.25, 3, delta);
    }

    if (coreMat.current) {
      coreMat.current.emissiveIntensity = 1.4 + Math.sin(t * 2.2) * 0.4 + pulse * 1.2;
    }

    shell.current.rotation.y = t * 0.12;
    shell.current.rotation.x = Math.sin(t * 0.2) * 0.15;
    inner.current.rotation.y = -t * 0.9;
    inner.current.rotation.z = t * 0.5;

    ring1.current.rotation.z = t * 0.25;
    ring2.current.rotation.z = -t * 0.18;
    ring3.current.rotation.z = t * 0.1;

    // ondas de energia expandindo do núcleo
    const cycle = (offset: number) => (t * 0.45 + offset) % 1;
    const w1 = cycle(0);
    const w2 = cycle(0.5);
    wave1.current.scale.setScalar(1.2 + w1 * 2.6);
    wave2.current.scale.setScalar(1.2 + w2 * 2.6);
    waveMat1.current.opacity = (1 - w1) * 0.25 * (0.5 + pulse * 0.5);
    waveMat2.current.opacity = (1 - w2) * 0.25 * (0.5 + pulse * 0.5);

    light.current.intensity = 12 + Math.sin(t * 2.2) * 4 + pulse * 22;

    // atmosfera do planeta — respira junto com o núcleo
    const haloScale = 4.6 + Math.sin(t * 2.2) * 0.18 + pulse * 0.6;
    halo.current.scale.setScalar(haloScale);
    (halo.current.material as THREE.SpriteMaterial).opacity = 0.5 + Math.sin(t * 2.2) * 0.06 + pulse * 0.2;
  });

  return (
    <Float speed={1.2} rotationIntensity={0.1} floatIntensity={0.4}>
      <group ref={root}>
        {/* atmosfera/halo luminoso atrás do núcleo */}
        <sprite ref={halo} position={[0, 0, -0.4]}>
          <spriteMaterial
            map={glowTex}
            transparent
            opacity={0.5}
            depthWrite={false}
            depthTest={false}
            blending={THREE.AdditiveBlending}
          />
        </sprite>

        {/* esfera energética distorcida (o "planeta") */}
        <mesh>
          <icosahedronGeometry args={[1.1, 24]} />
          <MeshDistortMaterial
            ref={coreMat}
            color="#0c4a6e"
            emissive="#22d3ee"
            emissiveIntensity={1.4}
            roughness={0.18}
            metalness={0.35}
            distort={0.38}
            speed={world.reduced ? 0 : 2}
          />
        </mesh>

        {/* núcleo interno giratório */}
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
