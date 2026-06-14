"use client";

import { motion, useReducedMotion, type Variants } from "framer-motion";
import Magnetic from "./Magnetic";

const APP_URL = process.env.NEXT_PUBLIC_APP_URL ?? "";

export default function Hero() {
  const reduced = useReducedMotion();
  // o texto entra logo após o flash da intro (esfera montada aos ~2s)
  const base = reduced ? 0 : 1.9;

  const enter: Variants = {
    hidden: { opacity: 0, y: 36 },
    visible: (i: number = 0) => ({
      opacity: 1,
      y: 0,
      transition: { duration: 0.7, delay: base + i * 0.14, ease: [0.22, 1, 0.36, 1] },
    }),
  };

  return (
    <section
      id="inicio"
      data-station
      className="relative z-10 flex min-h-screen flex-col items-center justify-center px-6 text-center lg:items-start lg:px-20 lg:text-left"
    >
      <div className="grid-overlay pointer-events-none absolute inset-0" />

      {/* scrim de leitura. Mobile: escurece o miolo (texto centralizado).
          Desktop: escurece a esquerda (texto) e libera a direita pro planeta. */}
      <div
        className="pointer-events-none absolute inset-0 lg:hidden"
        style={{
          background:
            "radial-gradient(ellipse 52% 46% at 50% 50%, rgba(2,4,10,0.74), rgba(2,4,10,0.34) 48%, transparent 72%)",
        }}
      />
      <div
        className="pointer-events-none absolute inset-0 hidden lg:block"
        style={{
          background:
            "linear-gradient(105deg, rgba(2,4,10,0.86) 0%, rgba(2,4,10,0.62) 34%, rgba(2,4,10,0.2) 56%, transparent 72%)",
        }}
      />

      <motion.div initial="hidden" animate="visible" className="relative max-w-4xl lg:max-w-[42rem]">
        <motion.div
          variants={enter}
          className="mx-auto mb-8 inline-flex items-center gap-2 rounded-full glass px-4 py-2 text-xs font-medium tracking-wide text-neon lg:mx-0"
        >
          <span className="h-1.5 w-1.5 animate-pulse-glow rounded-full bg-neon" />
          INTELIGÊNCIA ARTIFICIAL GENERATIVA DE VÍDEO
        </motion.div>

        <motion.h1
          variants={enter}
          custom={1}
          className="font-display text-4xl font-bold leading-[1.08] tracking-tight md:text-7xl"
        >
          <span className="text-white">Transforme qualquer ideia em um </span>
          <span className="text-gradient">vídeo profissional</span>
          <span className="text-white"> com Inteligência Artificial.</span>
        </motion.h1>

        <motion.p variants={enter} custom={2} className="mx-auto mt-6 max-w-2xl text-lg text-mist md:text-xl lg:mx-0">
          Da informação ao vídeo final em minutos. Roteiro, narração com voz clonada,
          legendas e trilha sonora — tudo gerado automaticamente, sem edição manual.
        </motion.p>

        <motion.div variants={enter} custom={3} className="mt-10 flex flex-col items-center justify-center gap-4 sm:flex-row lg:justify-start">
          <Magnetic>
            <a
              href={`${APP_URL}/register`}
              className="glow-cta inline-block rounded-2xl bg-gradient-to-r from-neon to-electric px-8 py-4 font-display text-base font-bold text-void transition-transform hover:scale-[1.05]"
            >
              Criar meu primeiro vídeo grátis
            </a>
          </Magnetic>
          <Magnetic strength={0.2}>
            <a
              href="#entrada"
              className="glass inline-block rounded-2xl px-8 py-4 font-display text-base font-semibold text-white transition-colors hover:border-neon/40"
            >
              Ver a IA em ação ↓
            </a>
          </Magnetic>
        </motion.div>

        <motion.p variants={enter} custom={4} className="mt-6 text-sm text-mist/70">
          Sem cartão de crédito · Primeiro vídeo em minutos
        </motion.p>
      </motion.div>

      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: base + 1.2, duration: 1 }}
        className="absolute bottom-10 flex flex-col items-center gap-2 text-xs tracking-[0.3em] text-mist/60"
      >
        ROLE PARA ENTRAR NA IA
        <motion.span
          animate={{ y: [0, 8, 0] }}
          transition={{ repeat: Infinity, duration: 1.8, ease: "easeInOut" }}
          className="text-neon"
        >
          ↓
        </motion.span>
      </motion.div>
    </section>
  );
}
