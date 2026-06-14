"use client";

import { motion } from "framer-motion";

const APP_URL = process.env.NEXT_PUBLIC_APP_URL ?? "";

export default function Navbar() {
  return (
    <motion.header
      initial={{ opacity: 0, y: -16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.8, delay: 0.2 }}
      className="fixed inset-x-0 top-0 z-50"
    >
      <nav className="mx-auto mt-4 flex max-w-6xl items-center justify-between rounded-2xl glass px-5 py-3 md:px-8 mx-4 md:mx-auto">
        <a href="#inicio" className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-neon to-electric font-display text-sm font-bold text-void">
            AI
          </span>
          <span className="font-display text-sm font-bold tracking-wide text-white md:text-base">
            Video AI Generator
          </span>
        </a>

        <div className="hidden items-center gap-8 text-sm text-mist md:flex">
          <a href="#entrada" className="transition-colors hover:text-white">Como funciona</a>
          <a href="#agentes" className="transition-colors hover:text-white">Agentes</a>
          <a href="#publico" className="transition-colors hover:text-white">Para quem</a>
        </div>

        <div className="flex items-center gap-3">
          <a
            href={`${APP_URL}/auth/login`}
            className="hidden rounded-xl px-4 py-2 text-sm text-mist transition-colors hover:text-white md:block"
          >
            Entrar
          </a>
          <a
            href={`${APP_URL}/register`}
            className="rounded-xl bg-gradient-to-r from-neon to-electric px-4 py-2 text-sm font-semibold text-void transition-transform hover:scale-[1.04]"
          >
            Começar grátis
          </a>
        </div>
      </nav>
    </motion.header>
  );
}
