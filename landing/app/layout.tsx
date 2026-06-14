import type { Metadata } from "next";
import { Inter, Space_Grotesk } from "next/font/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  display: "swap",
});

const spaceGrotesk = Space_Grotesk({
  variable: "--font-space-grotesk",
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  // Origem pública real (Railway). Vira o prefixo absoluto do og:image.
  // Trocar junto com .env.production se migrar pra domínio próprio.
  metadataBase: new URL("https://video-ai-generator-production.up.railway.app"),
  title: "Video AI Generator — Vídeos profissionais gerados por IA em minutos",
  description:
    "Transforme qualquer ideia em um vídeo profissional com Inteligência Artificial. Roteiro, narração com clonagem de voz, legendas e trilha sonora — tudo automático, sem edição manual.",
  keywords: [
    "gerador de vídeo com IA",
    "vídeo automático",
    "narração por IA",
    "clonagem de voz",
    "legendas automáticas",
    "vídeos para igrejas",
    "vídeos para empresas",
  ],
  openGraph: {
    type: "website",
    locale: "pt_BR",
    siteName: "Video AI Generator",
    title: "Video AI Generator — da informação ao vídeo final em minutos",
    description:
      "IA que escreve o roteiro, narra, legenda, escolhe imagens e trilha sonora. Você só envia as informações.",
  },
  twitter: {
    card: "summary_large_image",
    title: "Video AI Generator — vídeos profissionais com IA",
    description: "Da informação ao vídeo final em minutos. Sem edição manual.",
  },
  robots: { index: true, follow: true },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="pt-BR"
      className={`${inter.variable} ${spaceGrotesk.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-void text-slate-200">{children}</body>
    </html>
  );
}
