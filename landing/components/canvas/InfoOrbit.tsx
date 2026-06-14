"use client";

import { useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Billboard, Text } from "@react-three/drei";
import * as THREE from "three";
import { world, sectionFocus } from "@/lib/world";

// Os dados reais do evento — flutuando no espaço e sendo absorvidos pelo
// núcleo em loop. É o produto em ação: você envia a informação, a IA come.

const ITEMS = [
  { label: "EVENTO", value: "Conferência Anual", offset: 0.0 },
  { label: "DATA", value: "14 JUN 2026", offset: 0.25 },
  { label: "HORÁRIO", value: "19h30", offset: 0.5 },
  { label: "LOCAL", value: "São Paulo — SP", offset: 0.75 },
];

const OUTER = 6.5;
const INNER = 1.3;
const CYCLE = 9; // segundos pra cada dado viajar até o núcleo

function InfoChip({ label, value, offset, index }: { label: string; value: string; offset: number; index: number }) {
  const group = useRef<THREE.Group>(null!);
  const labelRef = useRef<{ fillOpacity: number }>(null!);
  const valueRef = useRef<{ fillOpacity: number }>(null!);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    const focus = sectionFocus(1, 1.5);
    const progress = world.reduced ? 0.15 : ((t / CYCLE + offset) % 1);

    // espiral de fora pra dentro, afunilando no eixo Y
    const radius = OUTER - (OUTER - INNER) * progress;
    const angle = progress * Math.PI * 1.6 + index * ((Math.PI * 2) / ITEMS.length);
    const k = (radius - INNER) / (OUTER - INNER);

    group.current.position.set(
      Math.cos(angle) * radius,
      (index % 2 === 0 ? 1 : -1) * 1.4 * k,
      Math.sin(angle) * radius,
    );

    // some ao ser absorvido e ao sair da estação 1
    const absorb = progress > 0.82 ? 1 - (progress - 0.82) / 0.18 : 1;
    const fadeIn = progress < 0.08 ? progress / 0.08 : 1;
    const opacity = focus * absorb * fadeIn;
    if (labelRef.current) labelRef.current.fillOpacity = opacity * 0.7;
    if (valueRef.current) valueRef.current.fillOpacity = opacity;
    group.current.visible = opacity > 0.02;
    group.current.scale.setScalar(0.55 + k * 0.45);
  });

  return (
    <group ref={group}>
      <Billboard>
        <Text
          ref={labelRef as never}
          fontSize={0.09}
          letterSpacing={0.3}
          color="#22d3ee"
          anchorX="center"
          anchorY="bottom"
          position={[0, 0.06, 0]}
        >
          {label}
        </Text>
        <Text
          ref={valueRef as never}
          fontSize={0.2}
          color="#ffffff"
          anchorX="center"
          anchorY="top"
        >
          {value}
        </Text>
      </Billboard>
    </group>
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
