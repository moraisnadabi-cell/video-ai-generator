// Estado mutável compartilhado entre o DOM (scroll/mouse) e o canvas 3D.
// Atualizado fora do React para não causar re-render a cada frame —
// os componentes R3F leem direto dentro de useFrame.

// Estações da jornada (elementos [data-station] na ordem do documento):
// 0 hero · 1 entrada · 2 processamento · 3 roteiro · 4 narração
// 5 legendas · 6 montagem · 7 resultado · 8 agentes · 9 CTA final
export const SECTION_COUNT = 10;

type World = {
  /** progresso total da página, 0..1 */
  scroll: number;
  /** índice fracionário da estação visível, 0..SECTION_COUNT-1 (medido no DOM) */
  section: number;
  /** velocidade do scroll normalizada (-1..1 aprox) — usada no FOV da câmera */
  velocity: number;
  /** progresso da intro "wow" (partículas convergem e montam a esfera), 0..1 */
  intro: number;
  /** posição do mouse normalizada, -1..1 */
  mouse: { x: number; y: number };
  /** prefers-reduced-motion */
  reduced: boolean;
};

const createWorld = (): World => ({
  scroll: 0,
  section: 0,
  velocity: 0,
  intro: 0,
  mouse: { x: 0, y: 0 },
  reduced: false,
});

// Fixado no globalThis: o canvas 3D é carregado por dynamic import (chunk
// separado). Se o bundler duplicasse este módulo, o DOM (ScrollManager) e o
// canvas (CameraRig/AICore) escreveriam/leriam objetos DIFERENTES e a sincronia
// quebraria (câmera parada, núcleo invisível). O singleton global garante uma
// única instância em qualquer chunk.
const g = globalThis as unknown as { __landingWorld?: World };
export const world: World = (g.__landingWorld ??= createWorld());

/** fator 0..1 de proximidade da estação `target` (1 = centralizada na tela) */
export function sectionFocus(target: number, spread = 1): number {
  const d = Math.abs(world.section - target) / spread;
  return Math.max(0, 1 - d);
}

export function damp(current: number, target: number, lambda: number, dt: number): number {
  return current + (target - current) * (1 - Math.exp(-lambda * dt));
}
