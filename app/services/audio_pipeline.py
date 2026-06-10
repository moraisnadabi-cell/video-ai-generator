"""
Audio Pipeline — orquestra geração e conversão de áudio para o video generator.

Ordem de prioridade:
  1. LOCAL  (voice_mode=local) — XTTS v2 via HF Space → WAV → MP3
  2. API    (voice_mode=api)   — ElevenLabs → edge-tts → gTTS (fallback em cascata)

VOICE_MODE env var sobrescreve qualquer valor do request (útil em produção/Railway).
"""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ── Env override: define LOCAL para forçar XTTS em todos os requests ─────────
_ENV_VOICE_MODE = os.getenv("VOICE_MODE", "").strip().upper()  # LOCAL | API | ""


def resolve_voice_mode(request_mode: str) -> str:
    """Retorna 'local' ou 'api' levando env override em conta."""
    if _ENV_VOICE_MODE in ("LOCAL", "API"):
        return _ENV_VOICE_MODE.lower()
    if os.getenv("USE_LOCAL_AUDIO", "").strip().lower() == "true":
        return "local"
    return request_mode or "api"


def convert_wav_to_mp3(
    wav_path: Path,
    mp3_path: Path,
    ffmpeg: str = "ffmpeg",
    bitrate: str = "192k",
    sample_rate: int = 44100,
) -> bool:
    """
    Converte WAV (24kHz mono do XTTS) para MP3 44.1kHz estéreo.

    Usa -c:a libmp3lame explicitamente — sem ele, FFmpeg no Windows retorna
    exit 0 mas não cria o arquivo em algumas instalações.
    Fallback sem codec explícito caso libmp3lame não esteja disponível.

    Returns True em sucesso, False em falha.
    """
    wav_path = Path(wav_path)
    mp3_path = Path(mp3_path)

    if not wav_path.exists() or wav_path.stat().st_size < 1000:
        logger.error(f"[AudioPipeline] WAV inexistente ou vazio: {wav_path}")
        return False

    # ── Tentativa 1: codec explícito libmp3lame ────────────────────────────
    cmd = [
        ffmpeg, "-y",
        "-i", str(wav_path),
        "-c:a", "libmp3lame",
        "-ar", str(sample_rate),
        "-ac", "2",
        "-b:a", bitrate,
        str(mp3_path),
    ]
    result = _run_ffmpeg(cmd, label="WAV→MP3 (libmp3lame)")

    if result and mp3_path.exists() and mp3_path.stat().st_size > 1000:
        logger.info(f"[AudioPipeline] MP3 gerado: {mp3_path.stat().st_size // 1024}KB")
        return True

    # ── Tentativa 2: sem codec explícito (FFmpeg escolhe automaticamente) ──
    logger.warning("[AudioPipeline] libmp3lame falhou — tentando sem codec explícito")
    cmd2 = [
        ffmpeg, "-y",
        "-i", str(wav_path),
        "-ar", str(sample_rate),
        "-ac", "2",
        "-b:a", bitrate,
        str(mp3_path),
    ]
    result2 = _run_ffmpeg(cmd2, label="WAV→MP3 (auto codec)")

    if result2 and mp3_path.exists() and mp3_path.stat().st_size > 1000:
        logger.info(f"[AudioPipeline] MP3 gerado (fallback): {mp3_path.stat().st_size // 1024}KB")
        return True

    logger.error(f"[AudioPipeline] Conversão WAV→MP3 falhou em ambas as tentativas: {mp3_path}")
    return False


def generate_local_audio(
    script: str,
    output_mp3: Path,
    language: str = "pt",
    ffmpeg: str = "ffmpeg",
    segments: list | None = None,
) -> bool:
    """
    Gera narração via XTTS v2 (HF Space) e converte para MP3.
    Retorna True se o MP3 final foi criado com sucesso.

    `segments` (opcional): lista de {"text","tone"} para controle de tom por
    trecho. Sem isso, narra `script` como texto puro.
    """
    from app.services.tts import gerar_narracao_hf_space

    output_mp3 = Path(output_mp3)
    wav_path = output_mp3.with_suffix(".wav")

    try:
        logger.info(f"[AudioPipeline] Chamando HF Space XTTS | {len(script)} chars | lang={language}"
                    f"{' | com tom' if segments else ''}")
        gerar_narracao_hf_space(script, wav_path, language=language, segments=segments)
    except Exception as e:
        logger.error(f"[AudioPipeline] HF Space falhou: {type(e).__name__}: {e}")
        return False

    if not wav_path.exists() or wav_path.stat().st_size < 1000:
        logger.error(f"[AudioPipeline] WAV não foi criado: {wav_path}")
        return False

    logger.info(f"[AudioPipeline] WAV recebido: {wav_path.stat().st_size // 1024}KB, convertendo...")
    ok = convert_wav_to_mp3(wav_path, output_mp3, ffmpeg=ffmpeg)
    wav_path.unlink(missing_ok=True)

    if ok:
        logger.info(f"[AudioPipeline] LOCAL concluído: {output_mp3.stat().st_size // 1024}KB")
    return ok


def generate_api_audio(
    script: str,
    output_mp3: Path,
    language: str = "pt-BR",
    voice: str = "feminina",
    speed: str = "normal",
    narrator: str = "",
    target_duration: int = 0,
) -> bool:
    """
    Gera narração via APIs externas (edge-tts → gTTS).
    ElevenLabs desativado — chave expirada. edge-tts é o motor primário.
    Retorna True se o MP3 final foi criado com sucesso.
    """
    from app.services.tts import generate_audio
    # Garante que ElevenLabs não é tentado independente da configuração
    import os as _os
    _el_key_original = _os.environ.pop("ELEVENLABS_API_KEY", None)

    output_mp3 = Path(output_mp3)
    try:
        generate_audio(
            text=script,
            output_path=output_mp3,
            language=language,
            voice=voice,
            speed=speed,
            narrator=narrator,
            target_duration=target_duration,
        )
        if output_mp3.exists() and output_mp3.stat().st_size > 1000:
            logger.info(f"[AudioPipeline] API concluído: {output_mp3.stat().st_size // 1024}KB")
            return True
        logger.warning("[AudioPipeline] API gerou arquivo vazio")
        return False
    except Exception as e:
        logger.error(f"[AudioPipeline] API falhou: {type(e).__name__}: {e}")
        return False
    finally:
        # Restaura a variável de ambiente original se existia
        if _el_key_original is not None:
            _os.environ["ELEVENLABS_API_KEY"] = _el_key_original


def _audio_post_enabled() -> bool:
    """ENABLE_AUDIO_POST=0 desliga a normalização (volta ao áudio cru)."""
    return os.getenv("ENABLE_AUDIO_POST", "1").strip().lower() not in ("0", "false", "no")


# Cadeia de mastering "padrão podcast" para voz:
#   1. trim de silêncio nas pontas (leading/trailing) — conservador (-50dB)
#   2. high-pass 80Hz — remove ronco/rumble
#   3. compressão suave — nivela picos, deixa a voz consistente
#   4. realce leve de presença (~3kHz) — clareza/inteligibilidade
#   5. loudnorm -14 LUFS — volume alvo de TikTok/YouTube/Reels
_VOICE_MASTER_FILTER = (
    "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.1,"
    "areverse,"
    "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.1,"
    "areverse,"
    "highpass=f=80,"
    "acompressor=threshold=-18dB:ratio=3:attack=5:release=120,"
    "equalizer=f=3000:width_type=q:w=1.2:g=2,"
    "loudnorm=I=-14:TP=-1.5:LRA=11"
)


def normalize_audio(audio_mp3: Path, ffmpeg: str = "ffmpeg") -> bool:
    """
    Aplica mastering de voz (loudness + compressão + EQ + trim) IN-PLACE.

    Gera um arquivo temporário e só substitui o original em caso de sucesso.
    Retorna True se normalizou, False se manteve o original (fail-safe).
    """
    audio_mp3 = Path(audio_mp3)
    if not _audio_post_enabled():
        return False
    if not audio_mp3.exists() or audio_mp3.stat().st_size < 1000:
        return False

    tmp_out = audio_mp3.with_name(audio_mp3.stem + "_norm.mp3")
    cmd = [
        ffmpeg, "-y",
        "-i", str(audio_mp3),
        "-af", _VOICE_MASTER_FILTER,
        "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        str(tmp_out),
    ]
    ok = _run_ffmpeg(cmd, label="voice mastering")
    if ok and tmp_out.exists() and tmp_out.stat().st_size > 1000:
        try:
            tmp_out.replace(audio_mp3)
            logger.info(f"[AudioPipeline] Voz normalizada (-14 LUFS): {audio_mp3.stat().st_size // 1024}KB")
            return True
        except Exception as e:
            logger.warning(f"[AudioPipeline] Falha ao substituir áudio normalizado: {e}")
            tmp_out.unlink(missing_ok=True)
            return False

    # Falhou — remove temp e mantém o original intacto
    tmp_out.unlink(missing_ok=True)
    logger.warning("[AudioPipeline] Mastering falhou — usando áudio sem normalização")
    return False


def generate_audio_for_video(
    script: str,
    output_mp3: Path,
    voice_mode: str = "api",
    language: str = "pt-BR",
    voice: str = "feminina",
    speed: str = "normal",
    narrator: str = "",
    target_duration: int = 0,
    ffmpeg: str = "ffmpeg",
    segments: list | None = None,
) -> Optional[Path]:
    """
    Ponto de entrada principal. Escolhe LOCAL ou API e retorna o Path do MP3
    gerado, ou None se tudo falhou.

    Cascade de fallback:
      LOCAL  → se falha → tenta API
      API    → se falha → retorna None (o caller aplica fallback_narration)

    `segments` (opcional, só usado no modo LOCAL/XTTS): controle de tom por trecho.
    """
    output_mp3 = Path(output_mp3)
    effective_mode = resolve_voice_mode(voice_mode)
    lang_short = language.split("-")[0]  # "pt-BR" → "pt"

    logger.info(f"[AudioPipeline] mode={effective_mode} | lang={language} | narrator={narrator or 'default'}")

    if effective_mode == "local":
        ok = generate_local_audio(script, output_mp3, language=lang_short, ffmpeg=ffmpeg, segments=segments)
        if ok and output_mp3.exists() and output_mp3.stat().st_size > 1000:
            normalize_audio(output_mp3, ffmpeg=ffmpeg)
            return output_mp3
        logger.warning("[AudioPipeline] LOCAL falhou — tentando API como fallback")

    # API path (ou fallback do LOCAL)
    ok = generate_api_audio(
        script=script,
        output_mp3=output_mp3,
        language=language,
        voice=voice,
        speed=speed,
        narrator=narrator,
        target_duration=target_duration,
    )
    if ok and output_mp3.exists() and output_mp3.stat().st_size > 1000:
        normalize_audio(output_mp3, ffmpeg=ffmpeg)
        return output_mp3

    logger.error("[AudioPipeline] Todos os métodos de TTS falharam")
    return None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _run_ffmpeg(cmd: list, label: str = "ffmpeg") -> bool:
    """Executa FFmpeg, loga stderr e retorna True se exit code == 0."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            logger.error(f"[AudioPipeline] {label} falhou (rc={r.returncode}): {r.stderr[-400:]}")
            return False
        return True
    except subprocess.TimeoutExpired:
        logger.error(f"[AudioPipeline] {label} timeout (>120s)")
        return False
    except FileNotFoundError:
        logger.error(f"[AudioPipeline] FFmpeg não encontrado no PATH: {cmd[0]}")
        return False
