"use client";

import { motion } from "framer-motion";
import { Eyebrow, SectionTitle, GlassCard, reveal } from "./ui";
import Magnetic from "./Magnetic";

const APP_URL = process.env.NEXT_PUBLIC_APP_URL ?? "";

const FEATURES = [
  "Geração automática de vídeos",
  "Narração por IA",
  "Clonagem de voz",
  "Legendas automáticas",
  "Análise inteligente de eventos",
  "Identificação de local, data e horário",
  "Roteiros criados automaticamente",
  "Seleção automática de imagens",
  "Trilha sonora escolhida pela IA",
  "Produção completa sem edição manual",
];

const AUDIENCES = [
  { icon: "⛪", title: "Igrejas", desc: "Divulgue cultos, conferências e eventos com vídeos prontos em minutos." },
  { icon: "🏢", title: "Empresas", desc: "Comunicação interna e marketing sem depender de agência de vídeo." },
  { icon: "🎥", title: "Criadores de Conteúdo", desc: "Publique todos os dias sem passar horas editando." },
  { icon: "🚀", title: "Agências", desc: "Escale a produção de vídeo dos seus clientes com IA." },
];

export default function Closing() {
  return (
    <>
      {/* recursos */}
      <section className="relative z-10 px-6 py-24 md:px-16">
        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, amount: 0.3 }}
          className="mx-auto max-w-5xl text-center"
        >
          <Eyebrow>Capacidades do sistema</Eyebrow>
          <SectionTitle>Tudo o que a IA faz por você.</SectionTitle>
          <motion.div variants={reveal} custom={2} className="mt-10 flex flex-wrap justify-center gap-3">
            {FEATURES.map((feature) => (
              <span
                key={feature}
                className="glass rounded-full px-5 py-2.5 text-sm text-slate-200 transition-colors hover:border-neon/40 hover:text-white"
              >
                {feature}
              </span>
            ))}
          </motion.div>
        </motion.div>
      </section>

      {/* público */}
      <section id="publico" className="relative z-10 px-6 py-24 md:px-16">
        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, amount: 0.3 }}
          className="mx-auto max-w-5xl text-center"
        >
          <Eyebrow>Para quem é</Eyebrow>
          <SectionTitle>Feito para quem precisa publicar sempre.</SectionTitle>
          <div className="mt-12 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {AUDIENCES.map((audience, i) => (
              <motion.div key={audience.title} variants={reveal} custom={2 + i}>
                <GlassCard className="h-full p-6 text-left">
                  <span className="text-2xl">{audience.icon}</span>
                  <p className="mt-3 font-display font-bold text-white">{audience.title}</p>
                  <p className="mt-2 text-sm leading-relaxed text-mist">{audience.desc}</p>
                </GlassCard>
              </motion.div>
            ))}
          </div>
        </motion.div>
      </section>

      {/* CTA final */}
      <section data-station className="relative z-10 flex min-h-[80vh] items-center px-6 py-24">
        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, amount: 0.4 }}
          className="mx-auto max-w-3xl text-center"
        >
          <motion.h2
            variants={reveal}
            className="font-display text-4xl font-bold leading-tight md:text-6xl"
          >
            <span className="text-white">Você acabou de ver o </span>
            <span className="text-gradient">cérebro da IA</span>
            <span className="text-white"> por dentro.</span>
          </motion.h2>
          <motion.p variants={reveal} custom={1} className="mx-auto mt-6 max-w-xl text-lg text-mist">
            Agora deixe ele trabalhar para você. Crie seu primeiro vídeo gratuitamente —
            em minutos, sem editar nada.
          </motion.p>
          <motion.div variants={reveal} custom={2} className="mt-10">
            <Magnetic>
              <a
                href={`${APP_URL}/register`}
                className="glow-cta inline-block rounded-2xl bg-gradient-to-r from-neon to-electric px-10 py-5 font-display text-lg font-bold text-void transition-transform hover:scale-[1.05]"
              >
                Começar grátis agora
              </a>
            </Magnetic>
          </motion.div>
          <motion.p variants={reveal} custom={3} className="mt-5 text-sm text-mist/70">
            Plano gratuito disponível · Cancele quando quiser
          </motion.p>
        </motion.div>
      </section>

      {/* footer */}
      <footer className="relative z-10 border-t border-white/5 px-6 py-10">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 text-sm text-mist/60 md:flex-row">
          <p className="font-display font-semibold text-mist">Video AI Generator</p>
          <p>© {new Date().getFullYear()} — Vídeos profissionais gerados por Inteligência Artificial.</p>
        </div>
      </footer>
    </>
  );
}
