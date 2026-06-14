"use client";

import { motion, type Variants } from "framer-motion";
import type { ReactNode } from "react";

export const reveal: Variants = {
  hidden: { opacity: 0, y: 36 },
  visible: (i: number = 0) => ({
    opacity: 1,
    y: 0,
    transition: { duration: 0.7, delay: i * 0.12, ease: [0.22, 1, 0.36, 1] },
  }),
};

export function Eyebrow({ children }: { children: ReactNode }) {
  return (
    <motion.p
      variants={reveal}
      className="mb-4 font-display text-xs font-medium uppercase tracking-[0.35em] text-neon/80"
    >
      {children}
    </motion.p>
  );
}

export function SectionTitle({ children }: { children: ReactNode }) {
  return (
    <motion.h2
      variants={reveal}
      custom={1}
      className="font-display text-4xl font-bold leading-tight text-white md:text-6xl"
    >
      {children}
    </motion.h2>
  );
}

export function SectionText({ children }: { children: ReactNode }) {
  return (
    <motion.p variants={reveal} custom={2} className="mt-5 max-w-xl text-base leading-relaxed text-mist md:text-lg">
      {children}
    </motion.p>
  );
}

/**
 * Estação: uma tela inteira de conteúdo flutuando sobre o universo 3D.
 * `align` desloca o conteúdo pra deixar o núcleo visível do outro lado.
 */
export function Station({
  id,
  align = "left",
  children,
}: {
  id: string;
  align?: "left" | "right" | "center";
  children: ReactNode;
}) {
  const alignClass =
    align === "center"
      ? "items-center text-center"
      : align === "right"
        ? "items-end md:pl-[40%]"
        : "items-start md:pr-[40%]";

  return (
    <section
      id={id}
      data-station
      className="relative z-10 flex min-h-screen items-center px-6 py-24 md:px-16 lg:px-24"
    >
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, amount: 0.35 }}
        className={`flex w-full flex-col ${alignClass}`}
      >
        {children}
      </motion.div>
    </section>
  );
}

export function GlassCard({ className = "", children }: { className?: string; children: ReactNode }) {
  return (
    <div
      className={`glass smart-glow relative overflow-hidden rounded-2xl ${className}`}
      onMouseMove={(e) => {
        const el = e.currentTarget;
        const rect = el.getBoundingClientRect();
        el.style.setProperty("--glow-x", `${e.clientX - rect.left}px`);
        el.style.setProperty("--glow-y", `${e.clientY - rect.top}px`);
      }}
    >
      {children}
    </div>
  );
}

/** linha de varredura holográfica que cruza o card */
export function Scanline() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden rounded-2xl">
      <div className="h-1/3 w-full animate-scanline bg-gradient-to-b from-transparent via-neon/10 to-transparent" />
    </div>
  );
}
