"use client";

import { useEffect, useRef, useState } from "react";
import { motion, useInView } from "framer-motion";
import { Eyebrow, reveal } from "./ui";

const STATS = [
  { value: 100, prefix: "", suffix: "%", label: "automático — sem edição manual" },
  { value: 4, prefix: "", suffix: "", label: "módulos de IA: roteiro · voz · legendas · trilha" },
  { value: 5, prefix: "<", suffix: " min", label: "da sua ideia ao vídeo pronto" },
  { value: 2, prefix: "", suffix: "", label: "formatos: vertical (Reels/Shorts) e horizontal" },
];

function Counter({ value, prefix, suffix }: { value: number; prefix: string; suffix: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.6 });
  const [display, setDisplay] = useState(0);

  useEffect(() => {
    if (!inView) return;
    const start = performance.now();
    const duration = 1800;
    let raf = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      setDisplay(Math.round((1 - Math.pow(1 - t, 3)) * value));
      if (t < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [inView, value]);

  return (
    <span ref={ref} className="font-display text-4xl font-bold text-white md:text-5xl">
      {prefix}
      {display.toLocaleString("pt-BR")}
      {suffix}
    </span>
  );
}

export default function Stats() {
  return (
    <section className="relative z-10 px-6 py-24 md:px-16">
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, amount: 0.4 }}
        className="mx-auto max-w-5xl text-center"
      >
        <Eyebrow>O que a IA entrega</Eyebrow>
        <div className="mt-6 grid grid-cols-2 gap-8 lg:grid-cols-4">
          {STATS.map((stat, i) => (
            <motion.div key={stat.label} variants={reveal} custom={i} className="flex flex-col items-center gap-2">
              <Counter value={stat.value} prefix={stat.prefix} suffix={stat.suffix} />
              <span className="text-sm text-mist">{stat.label}</span>
            </motion.div>
          ))}
        </div>
      </motion.div>
    </section>
  );
}
