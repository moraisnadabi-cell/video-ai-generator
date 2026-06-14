"use client";

import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { world, sectionFocus } from "@/lib/world";

const NODE_COUNT = 28;
const LINK_DIST = 2.1;

/**
 * Rede neural ao redor do núcleo — nós e sinapses pulsando enquanto a IA
 * "pensa". Materializa-se na estação 2 (processamento).
 */
export default function NeuralNet() {
  const group = useRef<THREE.Group>(null!);
  const nodesMat = useRef<THREE.PointsMaterial>(null!);
  const linksMat = useRef<THREE.LineBasicMaterial>(null!);

  const { nodePositions, linkPositions } = useMemo(() => {
    const rng = (min: number, max: number) => min + Math.random() * (max - min);
    const nodes: THREE.Vector3[] = [];
    for (let i = 0; i < NODE_COUNT; i++) {
      const dir = new THREE.Vector3(rng(-1, 1), rng(-1, 1), rng(-1, 1)).normalize();
      nodes.push(dir.multiplyScalar(rng(2.1, 3.3)));
    }
    const nodeArr = new Float32Array(NODE_COUNT * 3);
    nodes.forEach((n, i) => n.toArray(nodeArr, i * 3));

    const links: number[] = [];
    for (let i = 0; i < NODE_COUNT; i++) {
      for (let j = i + 1; j < NODE_COUNT; j++) {
        if (nodes[i].distanceTo(nodes[j]) < LINK_DIST) {
          links.push(...nodes[i].toArray(), ...nodes[j].toArray());
        }
      }
    }
    return { nodePositions: nodeArr, linkPositions: new Float32Array(links) };
  }, []);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const focus = sectionFocus(2, 1.3);

    const s = THREE.MathUtils.damp(group.current.scale.x, 0.001 + focus, 4, delta);
    group.current.scale.setScalar(s);
    group.current.visible = focus > 0.02;
    if (!world.reduced) {
      group.current.rotation.y = t * 0.1;
      group.current.rotation.x = Math.sin(t * 0.3) * 0.1;
    }

    // sinapses disparando
    const fire = 0.5 + Math.sin(t * 5) * 0.25 + Math.sin(t * 11) * 0.15;
    nodesMat.current.opacity = focus * (0.6 + fire * 0.4);
    linksMat.current.opacity = focus * (0.12 + fire * 0.18);
  });

  return (
    <group ref={group}>
      <points frustumCulled={false}>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[nodePositions, 3]} />
        </bufferGeometry>
        <pointsMaterial
          ref={nodesMat}
          color="#67e8f9"
          size={0.09}
          sizeAttenuation
          transparent
          opacity={0}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
        />
      </points>
      <lineSegments frustumCulled={false}>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[linkPositions, 3]} />
        </bufferGeometry>
        <lineBasicMaterial
          ref={linksMat}
          color="#3b82f6"
          transparent
          opacity={0}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
        />
      </lineSegments>
    </group>
  );
}
