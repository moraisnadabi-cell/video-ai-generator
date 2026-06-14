"use client";

import { useEffect, useRef, useState } from "react";
import { motion, useInView } from "framer-motion";
import { Eyebrow, SectionTitle, SectionText, Station, GlassCard, Scanline, reveal } from "./ui";
import Magnetic from "./Magnetic";

const APP_URL = process.env.NEXT_PUBLIC_APP_URL ?? "";

/* ------------------------------------------------------------------ */
/* CENA 1 — Informações entrando (o 3D mostra os dados sendo absorvidos) */
/* ------------------------------------------------------------------ */

export function SectionInput() {
  return (
    <Station id="entrada" align="left">
      <Eyebrow>Cena 01 — Entrada</Eyebrow>
      <SectionTitle>Você envia. O núcleo absorve.</SectionTitle>
      <SectionText>
        Nome do evento, data, horário e local — olhe ao redor: os dados estão
        orbitando e entrando no núcleo agora. É tudo o que a IA precisa para
        começar a produzir seu vídeo.
      </SectionText>
      <motion.p variants={reveal} custom={3} className="mt-8 inline-flex items-center gap-3 rounded-full glass px-5 py-2.5 text-sm text-neon">
        <span className="h-1.5 w-1.5 animate-pulse-glow rounded-full bg-neon" />
        absorvendo informações em tempo real…
      </motion.p>
    </Station>
  );
}

/* ------------------------------------------------------------------ */
/* CENA 2 — Processamento (rede neural no 3D + log de análise no DOM)  */
/* ------------------------------------------------------------------ */

const ANALYSIS_LOG = [
  { text: "analisando contexto do evento…", done: false },
  { text: "evento identificado: Conferência Anual ✓", done: true },
  { text: "data identificada: 14 JUN 2026 ✓", done: true },
  { text: "horário identificado: 19h30 ✓", done: true },
  { text: "local identificado: São Paulo — SP ✓", done: true },
  { text: "definindo tom, público e duração…", done: false },
];

export function SectionProcessing() {
  return (
    <Station id="processamento" align="right">
      <Eyebrow>Cena 02 — Processamento</Eyebrow>
      <SectionTitle>A rede neural entende tudo sozinha.</SectionTitle>
      <SectionText>
        Sem formulários intermináveis. A IA analisa o que você enviou e extrai
        cada detalhe que importa — as sinapses ao lado estão disparando agora.
      </SectionText>

      <motion.div variants={reveal} custom={3} className="mt-8 w-full max-w-md">
        <GlassCard className="p-5 font-mono text-sm">
          <Scanline />
          <p className="mb-3 text-[10px] tracking-[0.3em] text-neon/70">NÚCLEO · ANÁLISE</p>
          {ANALYSIS_LOG.map((line, i) => (
            <motion.p
              key={line.text}
              initial={{ opacity: 0, x: -8 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ delay: 0.3 + i * 0.35, duration: 0.35 }}
              className={line.done ? "text-emerald-300/90" : "text-slate-400"}
            >
              <span className="mr-2 text-neon/50">›</span>
              {line.text}
            </motion.p>
          ))}
        </GlassCard>
      </motion.div>
    </Station>
  );
}

/* ------------------------------------------------------------------ */
/* CENA 3 — Roteiro sendo escrito (typewriter, como se a IA pensasse)  */
/* ------------------------------------------------------------------ */

const SCRIPT_LINES = [
  "Neste sábado, 14 de junho, às 19h30,",
  "São Paulo recebe a Conferência Anual.",
  "Uma noite preparada para você.",
  "Garanta sua presença. Participe.",
];

function Typewriter({ lines }: { lines: string[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.5 });
  const [pos, setPos] = useState({ line: 0, chars: 0 });

  useEffect(() => {
    if (!inView) return;
    const id = setInterval(() => {
      setPos((p) => {
        if (p.line >= lines.length) {
          clearInterval(id);
          return p;
        }
        if (p.chars < lines[p.line].length) return { ...p, chars: p.chars + 1 };
        return { line: p.line + 1, chars: 0 };
      });
    }, 38);
    return () => clearInterval(id);
  }, [inView, lines]);

  const finished = pos.line >= lines.length;

  return (
    <div ref={ref} className="space-y-2">
      {lines.map((line, i) => {
        if (i < pos.line) {
          return (
            <p key={i} className="text-slate-200">
              <span className="mr-2 text-neon/60">›</span>
              {line}
            </p>
          );
        }
        if (i === pos.line && !finished) {
          return (
            <p key={i} className="type-caret text-slate-200">
              <span className="mr-2 text-neon/60">›</span>
              {line.slice(0, pos.chars)}
            </p>
          );
        }
        return null;
      })}
      {finished && <p className="pt-2 text-xs text-emerald-300/80">roteiro aprovado pela IA ✓</p>}
    </div>
  );
}

export function SectionScript() {
  return (
    <Station id="roteiro" align="left">
      <Eyebrow>Cena 03 — Roteiro</Eyebrow>
      <SectionTitle>O roteiro se escreve sozinho.</SectionTitle>
      <SectionText>
        A IA pensa como um roteirista: gancho, contexto e chamada pra ação —
        no tom certo para o seu público.
      </SectionText>

      <motion.div variants={reveal} custom={3} className="mt-8 w-full max-w-md">
        <GlassCard className="p-5 text-sm">
          <p className="mb-3 text-[10px] tracking-[0.3em] text-neon/70">ROTEIRO · GERANDO</p>
          <Typewriter lines={SCRIPT_LINES} />
        </GlassCard>
      </motion.div>
    </Station>
  );
}

/* ------------------------------------------------------------------ */
/* CENA 4 — Narração (waveform espelhado, voz sendo sintetizada)       */
/* ------------------------------------------------------------------ */

function Waveform({ bars = 36, mirror = false }: { bars?: number; mirror?: boolean }) {
  return (
    <div className={`flex ${mirror ? "h-6 items-start" : "h-10 items-end"} gap-[3px]`}>
      {Array.from({ length: bars }).map((_, i) => (
        <span
          key={i}
          className={`w-[3px] rounded-full bg-gradient-to-t from-electric to-neon ${
            mirror ? "origin-top opacity-40" : "origin-bottom"
          } animate-eq`}
          style={{ height: `${28 + ((i * 37) % 72)}%`, animationDelay: `${(i % 9) * 0.11}s` }}
        />
      ))}
    </div>
  );
}

export function SectionVoice() {
  return (
    <Station id="narracao" align="right">
      <Eyebrow>Cena 04 — Narração</Eyebrow>
      <SectionTitle>Uma voz humana, construída por IA.</SectionTitle>
      <SectionText>
        Clonagem de voz com entonação natural em português. A onda sonora que
        você vê é a narração do seu vídeo sendo sintetizada.
      </SectionText>

      <motion.div variants={reveal} custom={3} className="mt-8 w-full max-w-md">
        <GlassCard className="glass-strong p-6">
          <Scanline />
          <div className="mb-4 flex items-center justify-between text-xs">
            <span className="tracking-[0.3em] text-neon/70">SÍNTESE DE VOZ</span>
            <span className="text-mist">0:08 / 0:32</span>
          </div>
          <Waveform />
          <Waveform mirror />
          <div className="mt-4 flex gap-2">
            <span className="rounded-full bg-neon/15 px-3 py-1 text-xs font-medium text-neon">Sua voz clonada</span>
            <span className="rounded-full bg-white/5 px-3 py-1 text-xs text-mist">Voz IA padrão</span>
          </div>
        </GlassCard>
      </motion.div>
    </Station>
  );
}

/* ------------------------------------------------------------------ */
/* CENA 5 — Legendas (karaokê em loop, sincronização viva)             */
/* ------------------------------------------------------------------ */

const CAPTION_WORDS = ["Uma", "noite", "preparada", "para", "você."];

export function SectionCaptions() {
  const cycle = CAPTION_WORDS.length * 0.45;
  return (
    <Station id="legendas" align="left">
      <Eyebrow>Cena 05 — Legendas</Eyebrow>
      <SectionTitle>Cada palavra, no tempo exato.</SectionTitle>
      <SectionText>
        Legendas estilo karaokê sincronizadas com a narração, palavra por
        palavra — iguais às dos vídeos virais, sem você digitar nada.
      </SectionText>

      <motion.div variants={reveal} custom={3} className="mt-8 w-full max-w-md">
        <GlassCard className="p-6 text-center">
          <p className="mb-4 text-left text-[10px] tracking-[0.3em] text-neon/70">SINCRONIZANDO</p>
          <p className="font-display text-2xl font-bold">
            {CAPTION_WORDS.map((word, i) => (
              <motion.span
                key={i}
                animate={{
                  color: ["#475569", "#22d3ee", "#ffffff", "#475569"],
                  scale: [1, 1.12, 1, 1],
                }}
                transition={{
                  duration: 0.9,
                  times: [0, 0.2, 0.5, 1],
                  delay: i * 0.45,
                  repeat: Infinity,
                  repeatDelay: cycle - 0.9,
                }}
                className="mr-2 inline-block"
              >
                {word}
              </motion.span>
            ))}
          </p>
          <div className="mx-auto mt-5 h-1 max-w-[200px] overflow-hidden rounded-full bg-white/10">
            <motion.div
              animate={{ x: ["-100%", "100%"] }}
              transition={{ duration: cycle, repeat: Infinity, ease: "linear" }}
              className="h-full w-full bg-gradient-to-r from-transparent via-neon to-transparent"
            />
          </div>
        </GlassCard>
      </motion.div>
    </Station>
  );
}

/* ------------------------------------------------------------------ */
/* CENA 6 — Vídeo sendo montado (timeline com clipes entrando)         */
/* ------------------------------------------------------------------ */

const TRACKS = [
  { name: "VÍDEO", color: "from-sky-500/70 to-sky-400/50", clips: [22, 30, 18, 24] },
  { name: "VOZ", color: "from-cyan-500/70 to-cyan-400/50", clips: [40, 32, 22] },
  { name: "LEGENDAS", color: "from-teal-500/70 to-teal-400/50", clips: [12, 14, 12, 14, 12, 14] },
  { name: "TRILHA", color: "from-indigo-500/70 to-indigo-400/50", clips: [94] },
];

export function SectionAssembly() {
  return (
    <Station id="montagem" align="right">
      <Eyebrow>Cena 06 — Montagem</Eyebrow>
      <SectionTitle>A edição acontece diante de você.</SectionTitle>
      <SectionText>
        Clipes, voz, legendas e trilha entram na timeline na ordem certa, com
        transições e ritmo — o trabalho de um editor, feito em segundos.
      </SectionText>

      <motion.div variants={reveal} custom={3} className="mt-8 w-full max-w-lg">
        <GlassCard className="p-5">
          <div className="mb-3 flex items-center justify-between text-xs">
            <span className="tracking-[0.3em] text-neon/70">TIMELINE · AUTOMÁTICA</span>
            <span className="animate-pulse-glow text-neon">● montando</span>
          </div>

          <div className="relative space-y-2">
            {/* playhead */}
            <div
              className="absolute bottom-0 top-0 z-10 w-px bg-neon/80 shadow-[0_0_8px_#22d3ee]"
              style={{ animation: "playhead 6s linear infinite" }}
            />
            {TRACKS.map((track, ti) => (
              <div key={track.name} className="flex items-center gap-3">
                <span className="w-16 shrink-0 text-right text-[9px] tracking-widest text-mist/70">
                  {track.name}
                </span>
                <div className="flex h-7 flex-1 gap-1 overflow-hidden rounded-md bg-white/[0.03] p-0.5">
                  {track.clips.map((width, ci) => (
                    <motion.span
                      key={ci}
                      initial={{ opacity: 0, x: 40 }}
                      whileInView={{ opacity: 1, x: 0 }}
                      viewport={{ once: true }}
                      transition={{ delay: 0.4 + ti * 0.25 + ci * 0.12, duration: 0.4 }}
                      className={`h-full rounded-sm bg-gradient-to-r ${track.color}`}
                      style={{ width: `${width}%` }}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </GlassCard>
      </motion.div>
    </Station>
  );
}

/* ------------------------------------------------------------------ */
/* CENA 7 — Resultado final (player holográfico + CTA principal)       */
/* ------------------------------------------------------------------ */

function RenderCounter() {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.6 });
  const [value, setValue] = useState(0);

  useEffect(() => {
    if (!inView) return;
    const start = performance.now();
    const duration = 2600;
    let raf = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      setValue(Math.round((1 - Math.pow(1 - t, 3)) * 100));
      if (t < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [inView]);

  return (
    <span ref={ref} className="font-display text-sm font-bold text-neon">
      {value < 100 ? `RENDERIZANDO ${value}%` : "VÍDEO PRONTO ✓"}
    </span>
  );
}

export function SectionResult() {
  return (
    <Station id="resultado" align="center">
      <Eyebrow>Cena 07 — Resultado</Eyebrow>
      <SectionTitle>Seu vídeo. Pronto. Sem editar nada.</SectionTitle>

      <motion.div variants={reveal} custom={2} className="mt-10 w-full max-w-2xl">
        <GlassCard className="glass-strong p-6">
          <Scanline />
          <div className="relative aspect-video overflow-hidden rounded-xl border border-neon/20 bg-gradient-to-br from-space via-panel to-void">
            <div className="absolute inset-0 hud-ring opacity-60" />
            <div className="absolute inset-0 flex items-center justify-center">
              <motion.span
                animate={{ scale: [1, 1.12, 1], opacity: [0.7, 1, 0.7] }}
                transition={{ repeat: Infinity, duration: 2.4 }}
                className="flex h-20 w-20 items-center justify-center rounded-full border border-neon/50 bg-neon/10 text-3xl text-neon"
              >
                ▶
              </motion.span>
            </div>
            <div className="absolute bottom-3 left-4 right-4">
              <div className="h-1 overflow-hidden rounded-full bg-white/10">
                <motion.div
                  initial={{ width: "0%" }}
                  whileInView={{ width: "100%" }}
                  viewport={{ once: true }}
                  transition={{ duration: 2.6, ease: "easeOut" }}
                  className="h-full rounded-full bg-gradient-to-r from-neon to-plasma"
                />
              </div>
            </div>
          </div>

          <div className="mt-4 flex items-center justify-between">
            <RenderCounter />
            <span className="text-xs text-mist">conferencia_anual_1080p.mp4</span>
          </div>
        </GlassCard>
      </motion.div>

      <motion.div variants={reveal} custom={3} className="mt-10">
        <Magnetic>
          <a
            href={`${APP_URL}/register`}
            className="glow-cta inline-block rounded-2xl bg-gradient-to-r from-neon to-electric px-10 py-5 font-display text-lg font-bold text-void transition-transform hover:scale-[1.05]"
          >
            Gerar meu vídeo agora
          </a>
        </Magnetic>
      </motion.div>
    </Station>
  );
}

/* ------------------------------------------------------------------ */
/* CENA 8 — Agentes holográficos trabalhando simultaneamente           */
/* ------------------------------------------------------------------ */

const AGENT_CARDS = [
  { name: "Roteirista IA", color: "#3b82f6", icon: "✍", states: ["escrevendo o gancho…", "ajustando o tom…", "roteiro aprovado ✓"] },
  { name: "Narrador IA", color: "#22d3ee", icon: "🎙", states: ["clonando voz…", "sintetizando áudio…", "narração pronta ✓"] },
  { name: "Editor IA", color: "#818cf8", icon: "🎬", states: ["selecionando cenas…", "cortando no ritmo…", "montagem pronta ✓"] },
  { name: "Legendas IA", color: "#2dd4bf", icon: "💬", states: ["transcrevendo…", "sincronizando 00:12…", "legendas prontas ✓"] },
  { name: "Publicador IA", color: "#e2e8f0", icon: "🚀", states: ["formatando 9:16…", "exportando 1080p…", "pronto pra publicar ✓"] },
];

function AgentCard({ agent, active }: { agent: (typeof AGENT_CARDS)[number]; active: boolean }) {
  const [stateIndex, setStateIndex] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setStateIndex((s) => (s + 1) % agent.states.length), 2200);
    return () => clearInterval(id);
  }, [agent.states.length]);

  return (
    <GlassCard
      className={`h-full p-5 text-left transition-all duration-500 ${
        active ? "scale-[1.04] border-neon/40" : ""
      }`}
    >
      {active && <Scanline />}
      <div className="flex items-center gap-3">
        <span
          className="flex h-9 w-9 items-center justify-center rounded-xl text-base"
          style={{ background: `${agent.color}1f`, boxShadow: active ? `0 0 18px ${agent.color}66` : "none" }}
        >
          {agent.icon}
        </span>
        <span
          className="h-2 w-2 animate-pulse-glow rounded-full"
          style={{ background: agent.color, boxShadow: `0 0 12px ${agent.color}` }}
        />
      </div>
      <p className="mt-3 font-display text-sm font-bold text-white">{agent.name}</p>
      <p className="mt-2 h-8 font-mono text-[11px] leading-relaxed text-neon/80">
        › {agent.states[stateIndex]}
      </p>
    </GlassCard>
  );
}

export function SectionAgents() {
  const [activeAgent, setActiveAgent] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setActiveAgent((a) => (a + 1) % AGENT_CARDS.length), 2200);
    return () => clearInterval(id);
  }, []);

  return (
    <Station id="agentes" align="center">
      <Eyebrow>A equipe — Agentes de IA</Eyebrow>
      <SectionTitle>Cinco agentes. Trabalhando agora.</SectionTitle>
      <SectionText>
        Olhe a constelação ao redor: cada agente domina uma etapa e passa o
        trabalho ao próximo pelos feixes de energia. É a sua equipe de produção
        — sem folha de pagamento.
      </SectionText>

      <div className="mt-12 grid w-full max-w-5xl grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {AGENT_CARDS.map((agent, i) => (
          <motion.div key={agent.name} variants={reveal} custom={3 + i}>
            <AgentCard agent={agent} active={activeAgent === i} />
          </motion.div>
        ))}
      </div>
    </Station>
  );
}
