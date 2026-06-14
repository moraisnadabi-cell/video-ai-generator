"use client";

import { useEffect, useRef } from "react";
import gsap from "gsap";
import { world } from "@/lib/world";

/**
 * O momento "caramba" dos 3 primeiros segundos: tela escura, as partículas
 * convergem (DataStreams lê world.intro), a esfera é montada (AICore escala
 * com world.intro) e um flash de energia revela o título.
 */
export default function IntroFX() {
  const dark = useRef<HTMLDivElement>(null!);
  const flash = useRef<HTMLDivElement>(null!);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      world.intro = 1;
      gsap.set([dark.current, flash.current], { autoAlpha: 0 });
      return;
    }

    world.intro = 0;
    const tl = gsap.timeline();
    // partículas convergindo no escuro → esfera nasce
    tl.to(world, { intro: 1, duration: 2.0, ease: "power2.inOut" }, 0);
    tl.to(dark.current, { autoAlpha: 0, duration: 1.4, ease: "power1.out" }, 0.3);
    // explosão de energia no instante em que a esfera completa
    tl.fromTo(
      flash.current,
      { autoAlpha: 0, scale: 0.6 },
      { autoAlpha: 0.9, scale: 1.6, duration: 0.25, ease: "power3.in" },
      1.7,
    );
    tl.to(flash.current, { autoAlpha: 0, scale: 2.4, duration: 0.7, ease: "power2.out" }, 1.95);

    return () => {
      tl.kill();
      world.intro = 1;
    };
  }, []);

  return (
    <div className="pointer-events-none fixed inset-0 z-40" aria-hidden="true">
      <div ref={dark} className="absolute inset-0 bg-void" />
      <div
        ref={flash}
        className="absolute inset-0 opacity-0"
        style={{
          background:
            "radial-gradient(ellipse 45% 38% at 50% 46%, rgba(165,243,252,0.85), rgba(34,211,238,0.35) 45%, transparent 72%)",
        }}
      />
    </div>
  );
}
