"""
Narration Engine — orquestrador principal da camada de narração emocional.

Fluxo completo:
  texto → EmotionEngine → SSMLEngine → Humanization → TTS → AudioEnhancer → MP3

Compatível com múltiplos provedores TTS via adaptadores.
"""
import logging
import subprocess
import sys
from pathlib import Path

from app.services.narration.emotion_engine import analyze_emotions
from app.services.narration.ssml_engine import SSMLEngine
from app.services.narration.humanization import humanize
from app.services.narration.narrator_profiles import get_profile, NARRATOR_PROFILES
from app.services.narration.audio_enhancer import enhance_audio, pitch_shift_to_male

logger = logging.getLogger(__name__)

_VOICES = {
    "pt-BR": {"feminina": "pt-BR-FranciscaNeural", "masculina": "pt-BR-AntonioNeural"},
    "en":    {"feminina": "en-US-JennyNeural",      "masculina": "en-US-GuyNeural"},
    "es":    {"feminina": "es-ES-ElviraNeural",      "masculina": "es-ES-AlvaroNeural"},
}


def generate_narration(
    text: str,
    output_path: Path,
    narrator_key: str = "apresentador",
    language: str = "pt-BR",
    ffmpeg: str = "ffmpeg",
    enhance: bool = True,
) -> Path:
    """
    Pipeline completo de narração emocional.

    Args:
        text: Roteiro a narrar.
        output_path: Caminho do MP3 final.
        narrator_key: Chave do perfil (cinematico, suspense, vendedor, etc.)
        language: pt-BR | en | es
        ffmpeg: Caminho do executável FFmpeg.
        enhance: Se True, aplica pós-processamento de áudio.

    Returns:
        Path do MP3 gerado.
    """
    import os as _os
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # ── Áudio local (bypass de todas as APIs) ─────────────────────────────────
    if _os.getenv("USE_LOCAL_AUDIO", "").strip().lower() == "true":
        from app.services.tts import _use_local_audio
        return _use_local_audio(output_path)

    profile  = get_profile(narrator_key)
    use_ssml = profile.get("use_ssml", False)

    voice_gender = profile.get("voice_gender", "feminina")
    voices_lang  = _VOICES.get(language, _VOICES["pt-BR"])
    voice_name   = voices_lang.get(voice_gender, voices_lang["feminina"])

    # ── ElevenLabs (prioridade máxima quando API key configurada) ─────────────
    if _os.getenv("ELEVENLABS_API_KEY", "").strip().strip("'\""):
        try:
            from app.services.tts import _elevenlabs_tts
            logger.info(f"NarrationEngine | ElevenLabs | narrador={narrator_key}")
            return _elevenlabs_tts(text, output_path, narrator=narrator_key, voice_gender=voice_gender, language=language)
        except Exception as _el_err:
            logger.warning(f"ElevenLabs falhou ({_el_err}), usando edge-tts SSML...")

    logger.info(f"NarrationEngine | narrador={narrator_key} | voz={voice_name} | ssml={use_ssml}")

    if use_ssml:
        audio_path = _generate_ssml_audio(text, narrator_key, profile, voice_name, output_path, enhance, ffmpeg)
    else:
        audio_path = _generate_plain_audio(text, profile, voice_name, output_path, enhance, ffmpeg)

    return audio_path


def _generate_ssml_audio(
    text: str,
    narrator_key: str,
    profile: dict,
    voice_name: str,
    output_path: Path,
    enhance: bool,
    ffmpeg: str,
) -> Path:
    """Gera áudio usando SSML emocional completo."""
    # 1. Análise emocional
    emotions = analyze_emotions(text, narrator_style=profile.get("script_style", "neutral"))
    logger.info(f"Emoções detectadas: {[e.emotion for e in emotions]}")

    # 2. Geração do SSML
    engine = SSMLEngine(voice_name=voice_name, narrator_profile=profile)
    ssml   = engine.build(emotions)

    # 3. Humanização
    # Extrai inner body do SSML para humanizar sem quebrar tags XML
    ssml = humanize(ssml, profile)

    # 4. TTS com SSML via edge-tts
    raw_path = output_path.with_stem(output_path.stem + "_raw")
    try:
        _call_edge_tts_ssml(ssml, str(raw_path))
    except Exception as ssml_err:
        logger.warning(f"SSML TTS falhou ({ssml_err}), usando plain TTS como fallback...")
        return _generate_plain_audio(text, profile, voice_name, output_path, enhance, ffmpeg, narrator_key)

    # 5. Pitch-shift (se o perfil pede masculino via Francisca)
    pitch_semitones = profile.get("pitch_shift")
    shifted_path    = raw_path.with_stem(raw_path.stem + "_shifted")
    if pitch_semitones and raw_path.exists():
        pitch_shift_to_male(raw_path, shifted_path, ffmpeg, semitones=pitch_semitones)
        raw_path.unlink(missing_ok=True)
        raw_path = shifted_path

    # 6. Pós-processamento de áudio (EQ + compressão)
    if enhance and raw_path.exists():
        enhance_audio(raw_path, output_path, ffmpeg, narrator_key)
        raw_path.unlink(missing_ok=True)
    elif raw_path.exists():
        import shutil
        shutil.move(str(raw_path), str(output_path))

    return output_path


def _generate_plain_audio(
    text: str,
    profile: dict,
    voice_name: str,
    output_path: Path,
    enhance: bool,
    ffmpeg: str,
    narrator_key: str = "apresentador",
) -> Path:
    """Gera áudio simples (sem SSML) — para narradores como Apresentador."""
    rate  = profile.get("rate_offset", "+0%")
    pitch = profile.get("pitch_offset", "+0Hz")

    raw_path = output_path.with_stem(output_path.stem + "_raw")
    cmd = [
        sys.executable, "-m", "edge_tts",
        "--text", text,
        "--voice", voice_name,
        f"--rate={rate}",
        f"--pitch={pitch}",
        "--write-media", str(raw_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not raw_path.exists() or raw_path.stat().st_size < 500:
        logger.warning(f"edge-tts falhou (code {r.returncode}), tentando gTTS...")
        try:
            from app.services.tts import _gtts_fallback
            lang = "-".join(voice_name.split("-")[:2]) if "-" in voice_name else "pt-BR"
            _gtts_fallback(text, raw_path, language=lang)
        except Exception as gtts_err:
            raise RuntimeError(f"edge-tts falhou: {r.stderr} | gTTS também falhou: {gtts_err}")

    pitch_semitones = profile.get("pitch_shift")
    if pitch_semitones and raw_path.exists():
        shifted = raw_path.with_stem(raw_path.stem + "_shifted")
        pitch_shift_to_male(raw_path, shifted, ffmpeg, semitones=pitch_semitones)
        raw_path.unlink(missing_ok=True)
        raw_path = shifted

    if enhance and raw_path.exists():
        enhance_audio(raw_path, output_path, ffmpeg, narrator_key)
        raw_path.unlink(missing_ok=True)
    elif raw_path.exists():
        import shutil
        shutil.move(str(raw_path), str(output_path))

    return output_path


def _call_edge_tts_ssml(ssml: str, output_path: str) -> None:
    """
    Chama edge-tts com SSML via Python async API com timeout de 120s.
    edge-tts 7.x envolve qualquer texto em <speak><voice><prosody>, então extraímos
    o voice name e o body interno do nosso SSML para evitar encapsulamento duplo.
    """
    import asyncio
    import re
    try:
        import edge_tts
    except ImportError:
        raise RuntimeError("Pacote edge-tts não instalado. Execute: pip install edge-tts")

    # Extrai voice name do atributo name="..." na tag <voice>
    voice_match = re.search(r'<voice\s+name="([^"]+)"', ssml)
    voice_name = voice_match.group(1) if voice_match else "pt-BR-FranciscaNeural"

    # Extrai conteúdo interno entre <voice ...> e </voice>
    body_match = re.search(r'<voice[^>]+>(.*?)</voice\s*>', ssml, re.DOTALL)
    if body_match:
        inner_body = body_match.group(1).strip()
    else:
        # Remove wrapper <speak>...</speak> e usa o conteúdo restante
        inner_body = re.sub(r'</?speak[^>]*>', '', ssml).strip()

    async def _run():
        communicate = edge_tts.Communicate(text=inner_body, voice=voice_name)
        await asyncio.wait_for(communicate.save(output_path), timeout=120)

    try:
        asyncio.run(_run())
    except asyncio.TimeoutError:
        raise RuntimeError("edge-tts SSML: timeout após 120s — serviço não respondeu")
    except RuntimeError as e:
        if "cannot run nested" in str(e).lower() or "running event loop" in str(e).lower():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                try:
                    pool.submit(asyncio.run, _run()).result(timeout=150)
                except concurrent.futures.TimeoutError:
                    raise RuntimeError("edge-tts SSML: timeout no ThreadPoolExecutor")
        else:
            raise

    if not Path(output_path).exists() or Path(output_path).stat().st_size < 500:
        raise RuntimeError("edge-tts SSML não gerou arquivo de áudio válido.")
