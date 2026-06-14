"use client";

import { useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Line } from "@react-three/drei";
import * as THREE from "three";
import { sectionFocus, world } from "@/lib/world";

// Cada agente tem geometria e animação próprias — não são clones.
type AgentDef = {
  color: string;
  label: string;
  geometry: "octahedron" | "icosahedron" | "box" | "tetrahedron" | "torusKnot";
  spin: [number, number]; // velocidade de rotação x/y
};

const AGENTS: AgentDef[] = [
  { color: "#3b82f6", label: "roteiro", geometry: "icosahedron", spin: [0.3, 0.7] },
  { color: "#22d3ee", label: "narração", geometry: "torusKnot", spin: [0.5, 0.4] },
  { color: "#818cf8", label: "edição", geometry: "box", spin: [0.8, 0.3] },
  { color: "#2dd4bf", label: "legendas", geometry: "octahedron", spin: [0.4, 0.9] },
  { color: "#e2e8f0", label: "publicação", geometry: "tetrahedron", spin: [0.6, 0.6] },
];

const RADIUS = 3.2;
const STATION = 8;

function agentPosition(i: number): [number, number, number] {
  const angle = (i / AGENTS.length) * Math.PI * 2;
  return [Math.cos(angle) * RADIUS, Math.sin(i * 2.4) * 0.6, Math.sin(angle) * RADIUS];
}

function AgentGeometry({ kind }: { kind: AgentDef["geometry"] }) {
  switch (kind) {
    case "icosahedron":
      return <icosahedronGeometry args={[0.2, 0]} />;
    case "torusKnot":
      return <torusKnotGeometry args={[0.13, 0.045, 48, 8]} />;
    case "box":
      return <boxGeometry args={[0.26, 0.26, 0.26]} />;
    case "tetrahedron":
      return <tetrahedronGeometry args={[0.24, 0]} />;
    default:
      return <octahedronGeometry args={[0.2, 0]} />;
  }
}

function AgentNode({ agent, index }: { agent: AgentDef; index: number }) {
  const mesh = useRef<THREE.Mesh>(null!);
  const halo = useRef<THREE.Mesh>(null!);
  const pos = agentPosition(index);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    if (!world.reduced) {
      mesh.current.rotation.x = t * agent.spin[0];
      mesh.current.rotation.y = t * agent.spin[1];
    }
    // cada agente "trabalha" no seu ritmo
    const work = 1 + Math.sin(t * 2 + index * 1.3) * 0.12;
    mesh.current.scale.setScalar(work);
    halo.current.scale.setScalar(work * (1.1 + Math.sin(t * 3 + index) * 0.15));
  });

  return (
    <group position={pos}>
      <mesh ref={mesh}>
        <AgentGeometry kind={agent.geometry} />
        <meshStandardMaterial color={agent.color} emissive={agent.color} emissiveIntensity={2.2} roughness={0.3} />
      </mesh>
      <mesh ref={halo}>
        <sphereGeometry args={[0.34, 16, 16]} />
        <meshBasicMaterial color={agent.color} transparent opacity={0.1} blending={THREE.AdditiveBlending} depthWrite={false} />
      </mesh>
    </group>
  );
}

/**
 * Constelação dos 5 agentes: nós holográficos com animações próprias,
 * conectados ao núcleo e entre si por feixes de energia (colaboração).
 * Materializa-se na estação dos agentes.
 */
export default function Agents() {
  const group = useRef<THREE.Group>(null!);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const focus = sectionFocus(STATION, 1.3);
    const s = THREE.MathUtils.damp(group.current.scale.x, 0.001 + focus, 4, delta);
    group.current.scale.setScalar(s);
    group.current.visible = focus > 0.02;
    if (!world.reduced) group.current.rotation.y = t * 0.15;
  });

  return (
    <group ref={group}>
      {AGENTS.map((agent, i) => (
        <AgentNode key={agent.label} agent={agent} index={i} />
      ))}

      {/* feixes agente → núcleo */}
      {AGENTS.map((agent, i) => (
        <Line
          key={`core-${agent.label}`}
          points={[agentPosition(i), [0, 0, 0]]}
          color={agent.color}
          lineWidth={1}
          transparent
          opacity={0.25}
        />
      ))}

      {/* feixes agente → agente (colaboração em anel) */}
      {AGENTS.map((agent, i) => (
        <Line
          key={`peer-${agent.label}`}
          points={[agentPosition(i), agentPosition((i + 1) % AGENTS.length)]}
          color="#67e8f9"
          lineWidth={0.5}
          transparent
          opacity={0.14}
        />
      ))}
    </group>
  );
}
