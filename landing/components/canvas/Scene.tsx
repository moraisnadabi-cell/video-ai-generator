"use client";

import { Suspense, useEffect, useState } from "react";
import { Canvas } from "@react-three/fiber";
import CameraRig from "./CameraRig";
import AICore from "./AICore";
import Nebula from "./Nebula";
import DataStreams from "./DataStreams";
import InfoOrbit from "./InfoOrbit";
import NeuralNet from "./NeuralNet";
import Agents from "./Agents";
import DepthLayers from "./DepthLayers";
import Effects from "./Effects";

/**
 * Canvas 3D fixo atrás de todo o conteúdo. As seções DOM rolam por cima;
 * a câmera viaja pelo ambiente conforme o progresso do scroll (lib/world).
 */
export default function Scene() {
  const [isMobile, setIsMobile] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 768px)");
    const sync = () => setIsMobile(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  const quality = isMobile ? 0.45 : 1;

  return (
    <div className="fixed inset-0 z-0" aria-hidden="true">
      <Canvas
        camera={{ position: [0, 0, 7.2], fov: 45 }}
        dpr={[1, isMobile ? 1.5 : 1.75]}
        gl={{ antialias: false, powerPreference: "high-performance" }}
      >
        <color attach="background" args={["#02040a"]} />
        <fog attach="fog" args={["#02040a", 9, 28]} />
        <ambientLight intensity={0.15} />
        <Suspense fallback={null}>
          <CameraRig />
          <Nebula quality={quality} />
          <DepthLayers quality={quality} />
          <AICore quality={quality} />
          <DataStreams quality={quality} />
          <InfoOrbit />
          <NeuralNet />
          <Agents />
          <Effects enableDof={!isMobile} />
        </Suspense>
      </Canvas>
    </div>
  );
}
