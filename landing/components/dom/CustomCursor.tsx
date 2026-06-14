"use client";

import { useEffect, useRef } from "react";

/**
 * Cursor personalizado: ponto preciso + anel com inércia que cresce sobre
 * elementos interativos. Só ativa em ponteiros finos (desktop) — em touch
 * não renderiza nada.
 */
export default function CustomCursor() {
  const dot = useRef<HTMLDivElement>(null!);
  const ring = useRef<HTMLDivElement>(null!);

  useEffect(() => {
    const fine = window.matchMedia("(pointer: fine)").matches;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!fine || reduced) return;

    document.documentElement.classList.add("custom-cursor");

    let mx = -100;
    let my = -100;
    let rx = -100;
    let ry = -100;
    let hovering = false;
    let raf = 0;

    const onMove = (e: PointerEvent) => {
      mx = e.clientX;
      my = e.clientY;
      const target = e.target as HTMLElement;
      hovering = !!target.closest("a, button, [data-magnetic], input, textarea");
    };

    const loop = () => {
      rx += (mx - rx) * 0.16;
      ry += (my - ry) * 0.16;
      dot.current.style.transform = `translate(${mx}px, ${my}px) translate(-50%, -50%)`;
      const scale = hovering ? 1.8 : 1;
      ring.current.style.transform = `translate(${rx}px, ${ry}px) translate(-50%, -50%) scale(${scale})`;
      ring.current.style.borderColor = hovering ? "rgba(34,211,238,0.9)" : "rgba(34,211,238,0.45)";
      raf = requestAnimationFrame(loop);
    };

    window.addEventListener("pointermove", onMove, { passive: true });
    raf = requestAnimationFrame(loop);

    return () => {
      document.documentElement.classList.remove("custom-cursor");
      window.removeEventListener("pointermove", onMove);
      cancelAnimationFrame(raf);
    };
  }, []);

  return (
    <div className="pointer-events-none fixed inset-0 z-[60] hidden [@media(pointer:fine)]:block" aria-hidden="true">
      <div ref={dot} className="absolute h-1.5 w-1.5 rounded-full bg-neon" />
      <div ref={ring} className="absolute h-9 w-9 rounded-full border transition-[border-color] duration-200" />
    </div>
  );
}
