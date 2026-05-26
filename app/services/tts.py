"""
Serviço de Text-to-Speech.
Ordem de prioridade: ElevenLabs (se configurado) → edge-tts → gTTS (fallback)
"""
import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

# ── Personas de narrador ──────────────────────────────────────────────────────
# Cada persona define: voice (feminina/masculina), rate, pitch, script_style
NARRATOR_PROFILES = {
    "comediante": {
        "label": "😂 Comediante",
        "desc":  "Humor, timing e punchlines com pausas",
        "voice": "feminina",
        "rate":  "+8%",
        "pitch": "+4Hz",
        "script_hint": "comedia",
        "use_ssml":   True,
    },
    "apresentador": {
        "label": "🎤 Apresentador",
        "desc":  "Voz neutra e profissional",
        "voice": "feminina",
        "rate":  "+0%",
        "pitch": "+0Hz",
        "script_hint": "",          # usa o estilo padrão
    },
    "dark": {
        "label": "🌑 Narrador Dark",
        "desc":  "Grave, lento e sombrio",
        "voice": "masculina",
        "rate":  "-20%",
        "pitch": "-10Hz",
        "script_hint": "misterioso",
    },
    "coach": {
        "label": "⚡ Coach Energético",
        "desc":  "Animado, rápido e motivador",
        "voice": "feminina",
        "rate":  "+20%",
        "pitch": "+8Hz",
        "script_hint": "motivacional",
    },
    "casual": {
        "label": "😎 Amigo Casual",
        "desc":  "Descontraído, com gírias",
        "voice": "feminina",
        "rate":  "+5%",
        "pitch": "+0Hz",
        "script_hint": "casual",
    },
    "epico": {
        "label": "🎭 Narrador Épico",
        "desc":  "Grandioso, dramático, profundo",
        "voice": "masculina",
        "rate":  "-30%",
        "pitch": "-18Hz",
        "script_hint": "epico",
    },
}

_VOICES = {
    "pt-BR": {
        "feminina":  "pt-BR-FranciscaNeural",
        "masculina": "pt-BR-AntonioNeural",
    },
    "en": {
        "feminina":  "en-US-JennyNeural",
        "masculina": "en-US-GuyNeural",
    },
    "es": {
        "feminina":  "es-ES-ElviraNeural",
        "masculina": "es-ES-AlvaroNeural",
    },
}

# Mantém compatibilidade com código legado (speed string)
_SPEED_MAP = {
    "lento":        "-25%",
    "normal":       "+0%",
    "rapido":       "+25%",
    "muito_rapido": "+50%",
}


def _text_to_comedy_ssml(text: str, voice_name: str, rate: str, pitch: str) -> str:
    """
    Converte roteiro de comédia para SSML, transformando '...' em pausas
    e aplicando prosody para a punchline após cada pausa.
    """
    import html as _html
    parts = text.split("...")
    ssml_parts = []
    for i, part in enumerate(parts):
        safe = _html.escape(part.strip())
        if not safe:
            continue
        if i > 0:
            # Pausa antes da punchline + destaque na entrega
            ssml_parts.append('<break time="750ms"/>')
            ssml_parts.append(f'<prosody pitch="+1st" rate="-5%">{safe}</prosody>')
        else:
            ssml_parts.append(safe)

    inner = " ".join(ssml_parts)
    return (
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        f'xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="pt-BR">'
        f'<voice name="{voice_name}">'
        f'<prosody rate="{rate}" pitch="{pitch}">'
        f'{inner}'
        f'</prosody></voice></speak>'
    )


def _find_ffprobe() -> str:
    import shutil, os
    probe = shutil.which("ffprobe")
    if probe:
        return probe
    winget_base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if winget_base.exists():
        for p in winget_base.glob("Gyan.FFmpeg*/**/ffprobe.exe"):
            return str(p)
    raise FileNotFoundError("ffprobe não encontrado.")


# ── ElevenLabs voice IDs ─────────────────────────────────────────────────────
# eleven_multilingual_v2 suporta pt-BR nativamente

# Mapeamento direto: narrator_key → voice ID (cobre todos os 9 narradores)
_EL_NARRATOR_VOICES: dict[str, str] = {
    "apresentador":  "21m00Tcm4TlvDq8ikWAM",  # Rachel — neutra, profissional
    "cinematico":    "pNInz6obpgDQGcFmaJgB",   # Adam — grave, cinemático
    "vendedor":      "MF3mGyEYCl7XYWbV9V6O",   # Elli — energética, comercial
    "comediante":    "EXAVITQu4vr4xnSDxMaL",   # Bella — animada, versátil
    "dramatico":     "VR6AewLTigWG4xSOukaG",   # Arnold — dramático, intenso
    "suspense":      "pNInz6obpgDQGcFmaJgB",   # Adam — grave, sombrio
    "documentario":  "ErXwobaYiN019PkySvjV",   # Antoni — neutro, autoritativo
    "motivacional":  "MF3mGyEYCl7XYWbV9V6O",   # Elli — alta energia
    "casual":        "EXAVITQu4vr4xnSDxMaL",   # Bella — natural, descontraída
}

# Nomes de exibição para o frontend
_EL_VOICE_DISPLAY_NAMES: dict[str, str] = {
    "21m00Tcm4TlvDq8ikWAM": "Rachel",
    "EXAVITQu4vr4xnSDxMaL": "Bella",
    "MF3mGyEYCl7XYWbV9V6O": "Elli",
    "ErXwobaYiN019PkySvjV":  "Antoni",
    "VR6AewLTigWG4xSOukaG":  "Arnold",
    "pNInz6obpgDQGcFmaJgB":  "Adam",
    "TxGEqnHWrfWFTfGW9XjX":  "Josh",
}

# Fallback por gênero quando narrator não está no mapa
_EL_VOICES = {
    "feminina":  {"default": "EXAVITQu4vr4xnSDxMaL"},   # Bella
    "masculina": {"default": "ErXwobaYiN019PkySvjV"},    # Antoni
}

_EL_SETTINGS = {
    "apresentador":  {"stability": 0.60, "similarity_boost": 0.80, "style": 0.0},
    "cinematico":    {"stability": 0.72, "similarity_boost": 0.82, "style": 0.2},
    "vendedor":      {"stability": 0.35, "similarity_boost": 0.75, "style": 0.5},
    "comediante":    {"stability": 0.30, "similarity_boost": 0.70, "style": 0.4},
    "dramatico":     {"stability": 0.68, "similarity_boost": 0.78, "style": 0.35},
    "suspense":      {"stability": 0.78, "similarity_boost": 0.85, "style": 0.15},
    "documentario":  {"stability": 0.65, "similarity_boost": 0.80, "style": 0.05},
    "motivacional":  {"stability": 0.30, "similarity_boost": 0.72, "style": 0.55},
    "casual":        {"stability": 0.45, "similarity_boost": 0.70, "style": 0.3},
}


_EL_LANG_MAP = {
    "pt-BR": "pt", "pt": "pt",
    "en-US": "en", "en": "en",
    "es-ES": "es", "es": "es",
    "fr":    "fr", "de": "de",
    "it":    "it", "ja": "ja",
}


def _elevenlabs_tts(
    text: str,
    output_path: Path,
    narrator: str = "",
    voice_gender: str = "feminina",
    language: str = "pt-BR",
) -> Path:
    """Gera narração via ElevenLabs API com 1 retry."""
    import requests as _req

    # Strip aspas caso a variável no Railway/env tenha sido salva com aspas
    api_key = os.getenv("ELEVENLABS_API_KEY", "").strip().strip("'\"")
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY não configurada")

    voice_id = (
        os.getenv("ELEVENLABS_VOICE_ID")
        or _EL_NARRATOR_VOICES.get(narrator)
        or _EL_VOICES.get(voice_gender, _EL_VOICES["feminina"]).get("default")
    )

    model_id = os.getenv("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2")
    lang_code = _EL_LANG_MAP.get(language, "pt")

    settings = _EL_SETTINGS.get(narrator, {"stability": 0.55, "similarity_boost": 0.75, "style": 0.0})
    payload = {
        "text": text,
        "model_id": model_id,
        "language_code": lang_code,   # obrigatório no eleven_v3; ignorado em v2
        "voice_settings": {
            "stability":        settings["stability"],
            "similarity_boost": settings["similarity_boost"],
            "style":            settings.get("style", 0.0),
            "use_speaker_boost": True,
        },
    }
    headers = {"Accept": "audio/mpeg", "Content-Type": "application/json", "xi-api-key": api_key}
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

    last_err: Exception | None = None
    for attempt in range(2):
        try:
            resp = _req.post(url, headers=headers, json=payload, timeout=90)
            if resp.status_code == 401:
                raise RuntimeError(f"ElevenLabs: API key inválida ou expirada (401). Verifique ELEVENLABS_API_KEY.")
            if resp.status_code == 429:
                raise RuntimeError(f"ElevenLabs: cota esgotada (429). Usando fallback.")
            resp.raise_for_status()
            mp3_path = output_path.with_suffix(".mp3")
            mp3_path.write_bytes(resp.content)
            if mp3_path.stat().st_size < 1000:
                raise RuntimeError("ElevenLabs retornou áudio vazio")
            logger.info(f"ElevenLabs TTS: {mp3_path.name} ({mp3_path.stat().st_size // 1024} KB)")
            return mp3_path
        except RuntimeError:
            raise
        except Exception as e:
            last_err = e
            if attempt == 0:
                logger.warning(f"ElevenLabs tentativa 1 falhou ({e}), retrying...")
                import time as _t; _t.sleep(2)

    raise RuntimeError(f"ElevenLabs falhou após 2 tentativas: {last_err}")


def _edge_tts_ssml_async(ssml: str, output_path: Path, timeout: int = 120) -> None:
    """Chama edge-tts Python API com SSML e timeout para evitar trava."""
    import asyncio
    import edge_tts as _etts

    async def _run():
        comm = _etts.Communicate(text=ssml)
        await asyncio.wait_for(comm.save(str(output_path)), timeout=timeout)

    try:
        asyncio.run(_run())
    except asyncio.TimeoutError:
        raise RuntimeError(f"edge-tts SSML timeout após {timeout}s")
    except RuntimeError as e:
        if "cannot run nested" in str(e).lower() or "running event loop" in str(e).lower():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                try:
                    pool.submit(asyncio.run, _run()).result(timeout=timeout + 30)
                except concurrent.futures.TimeoutError:
                    raise RuntimeError("edge-tts SSML timeout no executor")
        else:
            raise


def _gtts_fallback(text: str, output_path: Path, language: str = "pt-BR") -> Path:
    """gTTS fallback quando edge-tts é bloqueado pelo servidor (ex: Railway)."""
    import socket
    from gtts import gTTS
    _lang_map = {
        "pt-BR": ("pt", "com.br"),
        "pt":    ("pt", "com.br"),
        "en":    ("en", "com"),
        "en-US": ("en", "com"),
        "es":    ("es", "es"),
        "es-ES": ("es", "es"),
    }
    lang_code, tld = _lang_map.get(language, ("pt", "com.br"))
    # gTTS não expõe timeout nativo — seta timeout de socket globalmente por 60s
    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(60)
    try:
        tts = gTTS(text=text, lang=lang_code, tld=tld, slow=False)
        mp3_path = output_path.with_suffix(".mp3")
        tts.save(str(mp3_path))
    finally:
        socket.setdefaulttimeout(old_timeout)
    if not mp3_path.exists() or mp3_path.stat().st_size < 1000:
        raise RuntimeError("gTTS gerou arquivo vazio")
    logger.info(f"gTTS: {mp3_path.name} ({mp3_path.stat().st_size // 1024} KB)")
    return mp3_path


def generate_audio(
    text: str,
    output_path: Path,
    language: str = "pt-BR",
    voice: str = "feminina",
    speed: str = "normal",
    narrator: str = "",
    pitch: str = "+0Hz",
) -> Path:
    """
    Gera narração MP3 usando edge-tts.

    Se `narrator` for passado, usa o perfil de persona correspondente
    (sobrescreve voice, speed e pitch do perfil).
    """
    output_path = Path(output_path).with_suffix(".mp3")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Resolve perfil de narrador
    profile = NARRATOR_PROFILES.get(narrator)
    if profile:
        voice_gender = profile["voice"]
        rate_str     = profile["rate"]
        pitch_str    = profile["pitch"]
        logger.info(f"Narrador persona: {narrator} ({profile['label']})")
    else:
        voice_gender = voice
        rate_str     = _SPEED_MAP.get(speed, "+0%")
        pitch_str    = pitch

    voices_for_lang = _VOICES.get(language, _VOICES["pt-BR"])
    voice_name = voices_for_lang.get(voice_gender, voices_for_lang["feminina"])

    logger.info(f"TTS | voz={voice_name} | rate={rate_str} | pitch={pitch_str} | {len(text.split())} palavras")

    # ── ElevenLabs (prioridade máxima quando configurado) ─────────────────
    if os.getenv("ELEVENLABS_API_KEY", "").strip().strip("'\""):
        try:
            return _elevenlabs_tts(text, output_path, narrator=narrator, voice_gender=voice_gender, language=language)
        except Exception as el_err:
            logger.warning(f"ElevenLabs falhou: {el_err} — tentando edge-tts...")

    use_ssml = profile.get("use_ssml", False) if profile else False

    if use_ssml:
        # edge-tts 7.x CLI não tem --ssml; usa a API Python com timeout
        ssml = _text_to_comedy_ssml(text, voice_name, rate_str, pitch_str)
        try:
            _edge_tts_ssml_async(ssml, output_path)
        except Exception as ssml_err:
            logger.warning(f"edge-tts SSML falhou ({ssml_err}), tentando gTTS...")
            try:
                return _gtts_fallback(text, output_path, language)
            except Exception as gtts_err:
                raise RuntimeError(f"SSML falhou: {ssml_err} | gTTS também falhou: {gtts_err}")
        if not output_path.exists() or output_path.stat().st_size < 500:
            logger.warning("edge-tts SSML gerou arquivo vazio, usando gTTS...")
            return _gtts_fallback(text, output_path, language)
        return output_path
    else:
        cmd = [
            sys.executable, "-m", "edge_tts",
            "--text",  text,
            "--voice", voice_name,
            f"--rate={rate_str}",
            f"--pitch={pitch_str}",
            "--write-media", str(output_path),
        ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

    if result.returncode != 0:
        logger.warning(f"edge-tts falhou (code {result.returncode}), tentando gTTS...")
        try:
            return _gtts_fallback(text, output_path, language)
        except Exception as gtts_err:
            raise RuntimeError(f"edge-tts falhou: {result.stderr} | gTTS também falhou: {gtts_err}")

    if not output_path.exists() or output_path.stat().st_size < 1000:
        raise RuntimeError("Arquivo de áudio gerado está vazio ou corrompido.")

    logger.info(f"Áudio gerado: {output_path.name} ({output_path.stat().st_size // 1024} KB)")
    return output_path


def get_audio_duration(audio_path: Path) -> float:
    try:
        ffprobe = _find_ffprobe()
    except FileNotFoundError:
        return 30.0

    result = subprocess.run(
        [ffprobe, "-v", "quiet",
         "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1",
         str(audio_path)],
        capture_output=True, text=True,
    )
    try:
        d = float(result.stdout.strip())
        return d if d > 0 else 30.0
    except ValueError:
        return 30.0
