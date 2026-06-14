import { ImageResponse } from "next/og";

// Share card 1200×630 gerada estaticamente no build (compatível com
// output: export). Aparece como preview ao compartilhar o link (WhatsApp,
// X, LinkedIn…). Twitter usa og:image como fallback, então cobre os dois.
export const alt =
  "Video AI Generator — vídeos profissionais gerados por IA em minutos";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// Obrigatório com output: export — gera a PNG no build, não sob demanda.
export const dynamic = "force-static";

export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "72px",
          backgroundColor: "#02040a",
          backgroundImage:
            "radial-gradient(1100px 700px at 78% 42%, rgba(34,211,238,0.22), transparent 60%), radial-gradient(700px 500px at 12% 90%, rgba(59,130,246,0.18), transparent 60%)",
          fontFamily: "sans-serif",
        }}
      >
        {/* topo: marca */}
        <div style={{ display: "flex", alignItems: "center", gap: "18px" }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              width: "60px",
              height: "60px",
              borderRadius: "16px",
              background: "linear-gradient(135deg, #22d3ee, #3b82f6)",
              color: "#02040a",
              fontSize: "26px",
              fontWeight: 800,
            }}
          >
            AI
          </div>
          <div
            style={{
              display: "flex",
              color: "#e2e8f0",
              fontSize: "30px",
              fontWeight: 700,
              letterSpacing: "0.5px",
            }}
          >
            Video AI Generator
          </div>
        </div>

        {/* meio: título */}
        <div style={{ display: "flex", flexDirection: "column", maxWidth: "880px" }}>
          <div
            style={{
              display: "flex",
              color: "#22d3ee",
              fontSize: "24px",
              fontWeight: 600,
              letterSpacing: "6px",
              marginBottom: "24px",
            }}
          >
            INTELIGÊNCIA ARTIFICIAL DE VÍDEO
          </div>
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              color: "#ffffff",
              fontSize: "68px",
              fontWeight: 800,
              lineHeight: 1.08,
            }}
          >
            Transforme qualquer ideia em um vídeo profissional com IA.
          </div>
        </div>

        {/* base: subtítulo + domínio */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", color: "#94a3b8", fontSize: "28px" }}>
            Roteiro · narração · legendas · trilha — tudo automático.
          </div>
          <div
            style={{
              display: "flex",
              color: "#67e8f9",
              fontSize: "24px",
              fontWeight: 600,
            }}
          >
            videoaigenerator.app
          </div>
        </div>
      </div>
    ),
    { ...size },
  );
}
