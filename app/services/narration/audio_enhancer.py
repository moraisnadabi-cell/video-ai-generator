"""
Audio Enhancement Layer — pós-processamento do áudio gerado pelo TTS.

Pipeline FFmpeg:
  1. Equalização vocal (presença, clareza, corpo)
  2. Compressão dinâmica (remove picos, nivela volume)
  3. Normalização loudness (padrão streaming: -16 LUFS)
  4. Opcionais: ambiência leve, reverb sutil

Resultado: áudio mais profissional, cinemático e consistente.
"""
import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


def pitch_shift_to_male(
    input_path: Path,
    output_path: Path,
    ffmpeg: str,
    semitones: float = -4.0,
) -> Path:
    """
    Faz pitch-shift do áudio para criar voz masculina natural.
    Usa Francisca (mais expressiva) e baixa o pitch.

    semitones=-4: masculino médio
    semitones=-5: masculino grave
    semitones=-6: masculino muito grave (dark channels)
    """
    ratio = 2 ** (semitones / 12)     # ex: -4 semitones → ~0.794
    speed_correction = 1.0 / ratio    # corrige duração após pitch shift

    af = (
        f"asetrate=44100*{ratio:.4f},"
        f"aresample=44100,"
        f"atempo={min(speed_correction, 2.0):.4f}"   # atempo max = 2.0
    )

    ext = Path(output_path).suffix.lower()
    audio_codec = "libmp3lame" if ext == ".mp3" else "aac"

    cmd = [
        ffmpeg, "-y", "-i", str(input_path),
        "-af", af,
        "-c:a", audio_codec, "-b:a", "128k",
        "-ar", "44100", "-ac", "2",
        str(output_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        logger.warning(f"Pitch shift falhou: {r.stderr[-150:]}")
        import shutil
        shutil.copy2(input_path, output_path)
    else:
        logger.info(f"Pitch shift: {semitones:+.1f} semitones → {output_path.name}")
    return output_path


def enhance_audio(
    input_path: Path,
    output_path: Path,
    ffmpeg: str,
    profile_key: str = "apresentador",
    ambience: bool = False,
) -> Path:
    """
    Aplica EQ + compressão + normalização no áudio TTS.

    Args:
        input_path: MP3 bruto do TTS.
        output_path: MP3 processado.
        ffmpeg: Caminho do executável FFmpeg.
        profile_key: Narrador — determina a curva de EQ.
        ambience: Adiciona reverb sutil (espaço) ao áudio.

    Returns:
        Path do arquivo processado.
    """
    eq_chain = _get_eq_chain(profile_key)

    # Compressão dinâmica: suaviza picos e levanta partes baixas
    compand = (
        "compand=attacks=0.01:decays=0.15:"
        "points=-80/-80|-45/-30|-27/-20|-15/-12|0/-6:gain=2"
    )

    # Loudness normalization (padrão Spotify/YouTube: -14 LUFS)
    loudnorm = "loudnorm=I=-14:LRA=7:TP=-1.5"

    # Limita picos antes do encoder e converte para s16 para evitar assertion
    # failure no libmp3lame (psymodel.c: calc_energy assertion el >= 0)
    safe_out = "alimiter=limit=0.98:attack=5:release=50,aformat=sample_fmts=s16:sample_rates=44100:channel_layouts=stereo"

    filters = [eq_chain, compand, loudnorm, safe_out]

    if ambience:
        # Reverb sutil para espaço cinemático
        reverb = "aecho=0.6:0.5:60:0.08"
        filters.append(reverb)

    af = ",".join(f for f in filters if f)

    ext = Path(output_path).suffix.lower()
    audio_codec = "libmp3lame" if ext == ".mp3" else "aac"

    cmd = [
        ffmpeg, "-y", "-i", str(input_path),
        "-af", af,
        "-c:a", audio_codec, "-b:a", "128k",
        "-ar", "44100", "-ac", "2",
        str(output_path),
    ]

    r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if r.returncode != 0:
        logger.warning(f"Audio enhance falhou, usando bruto: {r.stderr[-200:]}")
        import shutil
        shutil.copy2(input_path, output_path)
    else:
        orig_kb     = input_path.stat().st_size // 1024
        enhanced_kb = output_path.stat().st_size // 1024
        logger.info(f"Audio enhanced: {orig_kb}KB → {enhanced_kb}KB ({profile_key})")

    return output_path


def _get_eq_chain(profile_key: str) -> str:
    """Retorna a cadeia de equalização para cada perfil de narrador."""
    EQ_PROFILES = {
        "suspense": (
            # Corta agudos, reforça graves e médio-grave → voz mais sombria
            "equalizer=f=100:t=o:w=80:g=4,"
            "equalizer=f=400:t=o:w=200:g=2,"
            "equalizer=f=4000:t=o:w=1000:g=-3,"
            "equalizer=f=8000:t=o:w=2000:g=-5"
        ),
        "cinematico": (
            # Graves presentes, médios limpos, corte de chiado
            "equalizer=f=80:t=o:w=60:g=3,"
            "equalizer=f=500:t=o:w=200:g=-1,"
            "equalizer=f=2500:t=o:w=500:g=2,"
            "equalizer=f=10000:t=o:w=3000:g=-2"
        ),
        "vendedor": (
            # Brilho e presença — voz comercial clara e energética
            "equalizer=f=200:t=o:w=100:g=1,"
            "equalizer=f=2000:t=o:w=500:g=3,"
            "equalizer=f=5000:t=o:w=1000:g=4,"
            "equalizer=f=10000:t=o:w=3000:g=2"
        ),
        "motivacional": (
            # Presença alta, energia, clareza
            "equalizer=f=150:t=o:w=100:g=2,"
            "equalizer=f=3000:t=o:w=500:g=3,"
            "equalizer=f=7000:t=o:w=2000:g=3"
        ),
        "documentario": (
            # Neutro, voz jornalística limpa
            "equalizer=f=100:t=o:w=80:g=-1,"
            "equalizer=f=250:t=o:w=100:g=-2,"
            "equalizer=f=3000:t=o:w=500:g=2,"
            "equalizer=f=8000:t=o:w=2000:g=1"
        ),
    }
    # Padrão: EQ vocal básico (presença + clareza)
    default = (
        "equalizer=f=200:t=o:w=100:g=2,"
        "equalizer=f=3000:t=o:w=500:g=3,"
        "equalizer=f=6000:t=o:w=2000:g=1"
    )
    return EQ_PROFILES.get(profile_key, default)
