"""
Narrator Profiles — 7 narradores completos com personalidade, ritmo e assinatura SSML.

Cada perfil define:
  - voice_gender: feminina | masculina
  - rate_offset: ajuste base de velocidade
  - pitch_offset: ajuste base de tom
  - breath_ms: duração da respiração sintética
  - micro_pause_ms: micro-pausa entre sentenças
  - punchline_break_ms: pausa antes de punchline/revelação
  - script_style: estilo de roteiro preferido
  - emotion_bias: lista de emoções que esse narrador amplifica
  - description: descrição para o usuário
"""

NARRATOR_PROFILES: dict[str, dict] = {

    # ── Cinematográfico ────────────────────────────────────────────────────────
    "cinematico": {
        "label":             "🎬 Cinematográfico",
        "desc":              "Dramático, pausado, profundo. Para storytelling e documentários.",
        "voice_gender":      "feminina",    # Francisca + pitch-shift → masculino natural
        "pitch_shift":       -4.0,          # 4 semitones abaixo → masculino médio-grave
        "rate_offset":       "-15%",
        "pitch_offset":      "-4Hz",
        "breath_ms":         300,
        "micro_pause_ms":    120,
        "punchline_break_ms": 900,
        "script_style":      "epico",
        "emotion_bias":      ["suspense", "impact", "climax", "documentary"],
        "use_ssml":          True,
    },

    # ── Vendedor / Comercial ───────────────────────────────────────────────────
    "vendedor": {
        "label":             "💰 Vendedor",
        "desc":              "Persuasivo, entusiasmado. Para anúncios e conversão.",
        "voice_gender":      "feminina",
        "rate_offset":       "+8%",
        "pitch_offset":      "+5Hz",
        "breath_ms":         100,
        "micro_pause_ms":    60,
        "punchline_break_ms": 400,
        "script_style":      "commercial",
        "emotion_bias":      ["urgency", "commercial", "motivation"],
        "use_ssml":          True,
    },

    # ── Humorístico / Comediante ───────────────────────────────────────────────
    "comediante": {
        "label":             "😂 Comediante",
        "desc":              "Timing perfeito, pausas antes de punchlines.",
        "voice_gender":      "feminina",
        "rate_offset":       "+10%",
        "pitch_offset":      "+4Hz",
        "breath_ms":         80,
        "micro_pause_ms":    60,
        "punchline_break_ms": 800,
        "script_style":      "comedia",
        "emotion_bias":      ["humor", "punchline", "irony"],
        "use_ssml":          True,
    },

    # ── Dramático / Emocional ──────────────────────────────────────────────────
    "dramatico": {
        "label":             "🎭 Dramático",
        "desc":              "Intenso, emocional. Para histórias que tocam o coração.",
        "voice_gender":      "feminina",
        "rate_offset":       "-10%",
        "pitch_offset":      "-3Hz",
        "breath_ms":         250,
        "micro_pause_ms":    100,
        "punchline_break_ms": 700,
        "script_style":      "epico",
        "emotion_bias":      ["sadness", "impact", "climax", "motivation"],
        "use_ssml":          True,
    },

    # ── Suspense / Dark ────────────────────────────────────────────────────────
    "suspense": {
        "label":             "🌑 Suspense",
        "desc":              "Lento, grave, perturbador. Para canais dark e mistério.",
        "voice_gender":      "feminina",    # Francisca + pitch-shift → voz sombria natural
        "pitch_shift":       -5.5,          # 5.5 semitones → masculino muito grave
        "rate_offset":       "-22%",
        "pitch_offset":      "-6Hz",
        "breath_ms":         400,
        "micro_pause_ms":    150,
        "punchline_break_ms": 1000,
        "script_style":      "misterioso",
        "emotion_bias":      ["suspense", "whisper", "impact", "climax"],
        "use_ssml":          True,
    },

    # ── Documentário / Jornalístico ────────────────────────────────────────────
    "documentario": {
        "label":             "📰 Documentário",
        "desc":              "Neutro, autoridade, medido. Para conteúdo informativo.",
        "voice_gender":      "feminina",    # Francisca + pitch-shift leve → autoridade
        "pitch_shift":       -2.5,          # 2.5 semitones → masculino médio
        "rate_offset":       "-5%",
        "pitch_offset":      "-2Hz",
        "breath_ms":         200,
        "micro_pause_ms":    90,
        "punchline_break_ms": 500,
        "script_style":      "educativo",
        "emotion_bias":      ["documentary", "neutral", "impact"],
        "use_ssml":          True,
    },

    # ── Motivacional / Coach ───────────────────────────────────────────────────
    "motivacional": {
        "label":             "⚡ Motivacional",
        "desc":              "Energia alta, inspirador. Para transformação e autoajuda.",
        "voice_gender":      "feminina",
        "rate_offset":       "+12%",
        "pitch_offset":      "+7Hz",
        "breath_ms":         80,
        "micro_pause_ms":    50,
        "punchline_break_ms": 450,
        "script_style":      "motivacional",
        "emotion_bias":      ["motivation", "urgency", "impact"],
        "use_ssml":          True,
    },

    # ── Amigo Casual (mantido do sistema anterior) ─────────────────────────────
    "casual": {
        "label":             "😎 Amigo Casual",
        "desc":              "Descontraído, gírias. Para lifestyle e entretenimento.",
        "voice_gender":      "feminina",
        "rate_offset":       "+5%",
        "pitch_offset":      "+0Hz",
        "breath_ms":         60,
        "micro_pause_ms":    60,
        "punchline_break_ms": 350,
        "script_style":      "casual",
        "emotion_bias":      ["humor", "neutral"],
        "use_ssml":          True,
    },

    # ── Apresentador padrão ────────────────────────────────────────────────────
    "apresentador": {
        "label":             "🎤 Apresentador",
        "desc":              "Neutro e profissional. Conteúdo geral.",
        "voice_gender":      "feminina",
        "rate_offset":       "+0%",
        "pitch_offset":      "+0Hz",
        "breath_ms":         120,
        "micro_pause_ms":    80,
        "punchline_break_ms": 400,
        "script_style":      "",
        "emotion_bias":      ["neutral", "motivation"],
        "use_ssml":          False,   # usa TTS simples para manter velocidade
    },
}


def get_profile(narrator_key: str) -> dict:
    """Retorna o perfil do narrador ou o apresentador como fallback."""
    return NARRATOR_PROFILES.get(narrator_key, NARRATOR_PROFILES["apresentador"])
