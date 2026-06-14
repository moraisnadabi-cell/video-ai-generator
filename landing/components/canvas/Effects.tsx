"use client";

import { EffectComposer, Bloom, DepthOfField, Vignette } from "@react-three/postprocessing";

/**
 * Pós-processamento cinematográfico. DoF só em desktop — em mobile o
 * custo de GPU não compensa.
 */
export default function Effects({ enableDof = true }: { enableDof?: boolean }) {
  if (!enableDof) {
    return (
      <EffectComposer multisampling={0}>
        <Bloom intensity={1.15} luminanceThreshold={0.18} luminanceSmoothing={0.3} mipmapBlur />
        <Vignette eskil={false} offset={0.16} darkness={0.85} />
      </EffectComposer>
    );
  }
  return (
    <EffectComposer multisampling={0}>
      <Bloom intensity={1.15} luminanceThreshold={0.18} luminanceSmoothing={0.3} mipmapBlur />
      <DepthOfField focusDistance={0.014} focalLength={0.045} bokehScale={3} />
      <Vignette eskil={false} offset={0.16} darkness={0.85} />
    </EffectComposer>
  );
}
