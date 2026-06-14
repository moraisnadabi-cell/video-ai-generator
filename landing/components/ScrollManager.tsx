"use client";

import { useEffect } from "react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { world, SECTION_COUNT } from "@/lib/world";

/**
 * Liga o mundo DOM ao mundo 3D. A seção atual é medida pelos elementos
 * [data-station] reais (não pelo progresso bruto) — assim a câmera fica
 * exatamente sincronizada com o conteúdo, mesmo com seções de alturas
 * diferentes. Nenhum estado React — o canvas lê em useFrame.
 */
export default function ScrollManager() {
  useEffect(() => {
    gsap.registerPlugin(ScrollTrigger);

    let centers: number[] = [];

    const measure = () => {
      const stations = Array.from(document.querySelectorAll<HTMLElement>("[data-station]"));
      centers = stations.map((el) => {
        const rect = el.getBoundingClientRect();
        return rect.top + window.scrollY + rect.height / 2;
      });
    };

    const syncSection = () => {
      if (centers.length < 2) return;
      const sc = window.scrollY + window.innerHeight / 2;
      if (sc <= centers[0]) {
        world.section = 0;
        return;
      }
      const last = centers.length - 1;
      if (sc >= centers[last]) {
        world.section = Math.min(last, SECTION_COUNT - 1);
        return;
      }
      for (let i = 0; i < last; i++) {
        if (sc >= centers[i] && sc <= centers[i + 1]) {
          const frac = (sc - centers[i]) / (centers[i + 1] - centers[i]);
          world.section = i + frac;
          return;
        }
      }
    };

    // mede depois do primeiro layout (fontes/imagens podem deslocar alturas)
    measure();
    syncSection();
    const remeasure = () => {
      measure();
      syncSection();
    };
    window.addEventListener("resize", remeasure);
    const settleTimer = window.setTimeout(remeasure, 1200);

    const trigger = ScrollTrigger.create({
      start: 0,
      end: () => document.documentElement.scrollHeight - window.innerHeight,
      onUpdate: (self) => {
        world.scroll = self.progress;
        world.velocity = gsap.utils.clamp(-1, 1, self.getVelocity() / 4000);
        syncSection();
      },
    });

    const onPointerMove = (e: PointerEvent) => {
      world.mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
      world.mouse.y = (e.clientY / window.innerHeight) * 2 - 1;
    };
    window.addEventListener("pointermove", onPointerMove, { passive: true });

    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const syncReduced = () => {
      world.reduced = mq.matches;
    };
    syncReduced();
    mq.addEventListener("change", syncReduced);

    return () => {
      trigger.kill();
      window.clearTimeout(settleTimer);
      window.removeEventListener("resize", remeasure);
      window.removeEventListener("pointermove", onPointerMove);
      mq.removeEventListener("change", syncReduced);
    };
  }, []);

  return null;
}
