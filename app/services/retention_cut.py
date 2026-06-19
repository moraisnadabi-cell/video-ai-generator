"""
Retention Cut — editor de retenção a partir da MÍDIA PRÓPRIA do usuário.

Diferente do pipeline de geração (roteiro→voz→frames), aqui o usuário sobe os
PRÓPRIOS clipes (vlog falado, b-roll, gravação de tela) e o sistema entrega um
corte apertado, formatado vertical e legendado — o tipo de edição que segura a
audiência (retenção) e, por consequência, dá chance real de viralizar.

As alavancas de retenção implementadas (todas em FFmpeg, custo de CPU ≈ zero):

  1. AUTO-CUT DE SILÊNCIO  — remove pausas/tempo morto (silencedetect). É a maior
     alavanca: vlog cru perde audiência em 2-3s de pausa.
  2. FORMATO VERTICAL 9:16 — 1080×1920, preenchendo com fundo desfocado (sem
     perder enquadramento) ou recorte "cover".
  3. COLOR GRADE           — look cinematográfico (warm / cinematic / clean).
  4. LEGENDA KARAOKÊ        — sincronizada com a fala REAL (Groq Whisper, palavra
     a palavra). 85% assiste no mudo → legenda = retenção. Ver [[whisper_timing]].
  5. TRILHA OPCIONAL        — bed de música com ducking (abaixa sob a voz).

Reusa: whisper_timing (timing real), documentary/music (bed), video_editor
(_find_ffmpeg). Não reordena nem inventa conteúdo — só edita o que o usuário deu.

Entrada principal: ``make_retention_cut(inputs, output_path, ...)``.
"""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

WIDTH, HEIGHT, FPS = 1080, 1920, 30

# ── Color grades (cadeia de filtros FFmpeg, sem o format final) ────────────────
COLOR_GRADES: dict[str, str] = {
    # Quente/dourado — vlog acolhedor, pele bonita
    "warm": (
        "eq=contrast=1.06:saturation=1.18:gamma=0.98,"
        "curves=r='0/0.03 0.5/0.55 1/0.98':b='0/0 0.5/0.45 1/0.92'"
    ),
    # Teal & orange — look de cinema/trailer
    "cinematic": (
        "eq=contrast=1.10:saturation=1.08:gamma=0.96,"
        "curves=b='0/0.06 0.5/0.45 1/0.94':r='0/0 0.5/0.53 1/1'"
    ),
    # Limpo — só realça leve, mantém cores fiéis
    "clean": "eq=contrast=1.04:saturation=1.06",
    # Sem grade
    "none": "",
}

_SILENCE_RE = re.compile(r"silence_(start|end):\s*([0-9.]+)")


# ── FFmpeg / ffprobe ───────────────────────────────────────────────────────────

def _ffmpeg() -> str:
    from app.services.video_editor import _find_ffmpeg
    return _find_ffmpeg()


def _ffprobe(ffmpeg: str) -> str:
    exe = shutil.which("ffprobe")
    if exe:
        return exe
    cand = Path(ffmpeg).with_name("ffprobe.exe")
    if cand.exists():
        return str(cand)
    cand = Path(ffmpeg).with_name("ffprobe")
    return str(cand) if cand.exists() else "ffprobe"


def _run(cmd: list[str], timeout: int = 600, cwd: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, capture_output=True, encoding="utf-8", errors="replace",
        timeout=timeout, cwd=cwd,
    )


def _probe_duration(path: Path, ffprobe: str) -> float:
    r = _run([
        ffprobe, "-v", "quiet", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ], timeout=30)
    try:
        return float(r.stdout.strip())
    except (ValueError, AttributeError):
        return 0.0


def _has_audio(path: Path, ffprobe: str) -> bool:
    r = _run([
        ffprobe, "-v", "quiet", "-select_streams", "a",
        "-show_entries", "stream=index", "-of", "csv=p=0", str(path),
    ], timeout=30)
    return bool(r.stdout.strip())


# ── Detecção de silêncio → intervalos de fala ──────────────────────────────────

def _detect_silence(
    path: Path, ffmpeg: str, noise_db: int, min_silence: float,
) -> list[tuple[float, float]]:
    """Roda silencedetect e devolve a lista de períodos de silêncio (start, end)."""
    r = _run([
        ffmpeg, "-i", str(path),
        "-af", f"silencedetect=noise={noise_db}dB:d={min_silence}",
        "-f", "null", "-",
    ], timeout=300)

    silences: list[tuple[float, float]] = []
    start: float | None = None
    for kind, val in _SILENCE_RE.findall(r.stderr or ""):
        t = float(val)
        if kind == "start":
            start = t
        elif kind == "end" and start is not None:
            silences.append((start, t))
            start = None
    return silences


def _speech_intervals(
    silences: list[tuple[float, float]],
    total: float,
    pad: float,
    min_speech: float,
) -> list[tuple[float, float]]:
    """Complemento dos silêncios = trechos com fala. Aplica padding e mescla."""
    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for s, e in sorted(silences):
        if s - cursor >= min_speech:
            keep.append((cursor, s))
        cursor = max(cursor, e)
    if total - cursor >= min_speech:
        keep.append((cursor, total))

    if not keep:                       # tudo silêncio (ou sem fala) → mantém íntegro
        return [(0.0, total)]

    # Padding (não corta o ataque/cauda das palavras) + merge de sobreposições
    padded: list[tuple[float, float]] = []
    for s, e in keep:
        s = max(0.0, s - pad)
        e = min(total, e + pad)
        if padded and s <= padded[-1][1] + 0.05:
            padded[-1] = (padded[-1][0], max(padded[-1][1], e))
        else:
            padded.append((s, e))
    return padded


# ── Formatação vertical + grade (filter_complex → [vout]) ──────────────────────

def _vertical_filter(fit: str, grade: str) -> str:
    """Monta o filter_complex que normaliza para 1080×1920 e aplica a grade."""
    grade_chain = COLOR_GRADES.get(grade, COLOR_GRADES["warm"])
    tail = (("," + grade_chain) if grade_chain else "") + ",format=yuv420p"

    if fit == "cover":
        # Preenche a tela cortando o excedente (full-bleed, bom p/ vídeo já vertical)
        return (
            f"[0:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT},setsar=1{tail}[vout]"
        )
    # "blur" (padrão): fundo desfocado preenche, vídeo inteiro no centro (nada perdido)
    return (
        f"[0:v]split=2[bg][fg];"
        f"[bg]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={WIDTH}:{HEIGHT},boxblur=22:6[bgb];"
        f"[fg]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease[fgs];"
        f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1{tail}[vout]"
    )


def _extract_segment(
    src: Path, start: float, dur: float, out: Path,
    ffmpeg: str, fit: str, grade: str, with_audio: bool,
) -> bool:
    """Extrai [start, start+dur] de src já normalizado em 1080×1920 + grade."""
    cmd = [
        ffmpeg, "-y", "-i", str(src),
        "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
        "-filter_complex", _vertical_filter(fit, grade),
        "-map", "[vout]",
    ]
    if with_audio:
        cmd += ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
    else:
        cmd += ["-an"]
    cmd += [
        "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", str(out),
    ]
    r = _run(cmd, timeout=300)
    ok = r.returncode == 0 and out.exists() and out.stat().st_size > 2000
    if not ok:
        logger.warning(f"[retention_cut] extração falhou ({start:.2f}+{dur:.2f}): {(r.stderr or '')[-200:]}")
    return ok


def _concat(clips: list[Path], out: Path, ffmpeg: str) -> bool:
    """Concatena clipes de parâmetros idênticos via concat demuxer (stream copy)."""
    lst = out.with_suffix(".txt")
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in clips), encoding="utf-8")
    r = _run([
        ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
        "-c", "copy", "-movflags", "+faststart", str(out),
    ], timeout=300)
    lst.unlink(missing_ok=True)
    return r.returncode == 0 and out.exists() and out.stat().st_size > 5000


# ── Legenda karaokê (ASS, sweep da palavra falada) ─────────────────────────────

def _group_word_blocks(
    timings, max_words: int = 4, max_chars: int = 28, max_gap: float = 0.6,
) -> list[list]:
    """Agrupa WordTiming em blocos curtos (estilo viral: 3-4 palavras por vez)."""
    blocks: list[list] = []
    cur: list = []
    for i, wt in enumerate(timings):
        cur.append(wt)
        text = " ".join(w.word for w in cur)
        ends_strong = wt.word.rstrip()[-1:] in ".!?:;" if wt.word.strip() else False
        gap_next = (timings[i + 1].start - wt.end) if i + 1 < len(timings) else 0.0
        if (
            (ends_strong and len(cur) >= 2)
            or len(cur) >= max_words
            or len(text) >= max_chars
            or gap_next > max_gap
        ):
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    return blocks


def _ass_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    cs = int(round((t - int(t)) * 100))
    if cs == 100:
        cs = 0
        s += 1
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_escape(word: str) -> str:
    return word.replace("{", "(").replace("}", ")").replace("\n", " ").strip()


def _build_ass(timings, path: Path) -> bool:
    """
    Gera um .ass com legenda karaokê: palavra falada acende em amarelo (\\kf),
    bloco grande, contorno grosso, posicionado no terço inferior. Estilo
    OpusClip/Captions.ai — o que melhor segura a atenção em vertical.
    """
    blocks = _group_word_blocks(timings)
    if not blocks:
        return False

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {WIDTH}\nPlayResY: {HEIGHT}\n"
        "WrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        # Primary (falada) = amarelo; Secondary (a falar) = branco; contorno preto
        "Style: Viral,Arial,104,&H0000FFFF,&H00FFFFFF,&H00000000,&H64000000,"
        "-1,0,0,0,100,100,0,0,1,7,4,2,90,90,560,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    lines: list[str] = [header]
    for block in blocks:
        start = block[0].start
        end = block[-1].end + 0.12
        parts: list[str] = []
        for i, wt in enumerate(block):
            nxt = block[i + 1].start if i + 1 < len(block) else wt.end
            k_cs = max(1, int(round((nxt - wt.start) * 100)))
            word = _ass_escape(wt.word).upper()
            if word:
                parts.append(f"{{\\kf{k_cs}}}{word} ")
        text = "".join(parts).rstrip()
        lines.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Viral,,0,0,0,,{text}\n"
        )

    path.write_text("".join(lines), encoding="utf-8")
    return True


def _burn_captions(video: Path, ass: Path, out: Path, ffmpeg: str) -> bool:
    """
    Queima a legenda ASS. Roda com cwd=tmp e nomes relativos para evitar o
    inferno de escape de path do filtro subtitles/ass no Windows (drive ':').
    """
    cmd = [
        ffmpeg, "-y", "-i", video.name,
        "-vf", f"ass={ass.name}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "copy",
        "-movflags", "+faststart", out.name,
    ]
    r = _run(cmd, timeout=600, cwd=str(video.parent))
    ok = r.returncode == 0 and out.exists() and out.stat().st_size > 5000
    if not ok:
        logger.warning(f"[retention_cut] burn de legenda falhou: {(r.stderr or '')[-250:]}")
    return ok


# ── Trilha opcional com ducking ────────────────────────────────────────────────

def _add_music(
    video: Path, mood: str, dur: float, out: Path, ffmpeg: str,
    tmp: Path, music_volume: float,
) -> bool:
    """Mistura um bed de música abaixo da voz com ducking (sidechaincompress)."""
    try:
        from app.services.documentary.music import pick_music
        bed = pick_music(mood, dur, ffmpeg, tmp)
    except Exception as exc:
        logger.info(f"[retention_cut] música indisponível ({exc})")
        bed = None
    if not bed:
        return False

    cmd = [
        ffmpeg, "-y", "-i", str(video), "-i", str(bed),
        "-filter_complex",
        (
            f"[1:a]volume={music_volume:.2f}[bed];"
            "[bed][0:a]sidechaincompress=threshold=0.04:ratio=8:attack=12:release=320[ducked];"
            "[0:a][ducked]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        ),
        "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", str(out),
    ]
    r = _run(cmd, timeout=300)
    return r.returncode == 0 and out.exists() and out.stat().st_size > 5000


# ── Pipeline principal ─────────────────────────────────────────────────────────

def make_retention_cut(
    inputs: list[Path] | list[str] | Path | str,
    output_path: Path | str,
    *,
    fit: str = "blur",              # "blur" (nada perdido) | "cover" (full-bleed)
    grade: str = "warm",            # warm | cinematic | clean | none
    captions: bool = True,          # legenda karaokê da fala real
    cut_silence: bool = True,       # remove pausas/tempo morto
    noise_db: int = -30,            # limiar de silêncio (dB)
    min_silence: float = 0.45,      # pausa mínima p/ cortar (s)
    pad: float = 0.10,              # margem mantida em volta da fala (s)
    min_speech: float = 0.25,       # descarta trechos de fala mais curtos (s)
    music_mood: str | None = None,  # celebracao|gratidao|institucional|documentario
    music_volume: float = 0.22,
) -> dict:
    """
    Edita a mídia própria do usuário num corte de retenção pronto para postar.

    Retorna dict: {output, duration, segments_kept, time_removed, captioned, music}.
    Lança RuntimeError se a edição não puder ser concluída.
    """
    paths = [Path(p) for p in (inputs if isinstance(inputs, (list, tuple)) else [inputs])]
    paths = [p for p in paths if p.exists() and p.stat().st_size > 0]
    if not paths:
        raise RuntimeError("Nenhum arquivo de entrada válido.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg = _ffmpeg()
    ffprobe = _ffprobe(ffmpeg)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        segments: list[Path] = []
        total_in = 0.0
        seg_idx = 0

        # ── 1. Por arquivo: detecta silêncio, extrai trechos de fala normalizados ──
        for src in paths:
            dur = _probe_duration(src, ffprobe)
            if dur <= 0:
                logger.warning(f"[retention_cut] duração inválida: {src.name}")
                continue
            total_in += dur
            has_aud = _has_audio(src, ffprobe)

            if cut_silence and has_aud:
                silences = _detect_silence(src, ffmpeg, noise_db, min_silence)
                keeps = _speech_intervals(silences, dur, pad, min_speech)
            else:
                keeps = [(0.0, dur)]

            for s, e in keeps:
                seg_dur = e - s
                if seg_dur < 0.1:
                    continue
                clip = tmp / f"seg_{seg_idx:04d}.mp4"
                if _extract_segment(src, s, seg_dur, clip, ffmpeg, fit, grade, has_aud):
                    segments.append(clip)
                    seg_idx += 1

        if not segments:
            raise RuntimeError("Falha ao extrair qualquer trecho aproveitável.")

        # ── 2. Concatena o corte apertado ─────────────────────────────────────
        tight = tmp / "tight.mp4"
        if len(segments) == 1:
            shutil.copy2(segments[0], tight)
        elif not _concat(segments, tight, ffmpeg):
            raise RuntimeError("Falha ao concatenar os trechos.")

        final_dur = _probe_duration(tight, ffprobe)
        current = tight
        was_captioned = False

        # ── 3. Legenda karaokê da fala real ───────────────────────────────────
        if captions and _has_audio(tight, ffprobe):
            try:
                from app.services.whisper_timing import get_word_timings
                timings = get_word_timings(tight)
            except Exception as exc:
                logger.warning(f"[retention_cut] whisper falhou ({exc})")
                timings = []
            if timings:
                ass = tmp / "subs.ass"
                if _build_ass(timings, ass):
                    capped = tmp / "captioned.mp4"
                    if _burn_captions(tight, ass, capped, ffmpeg):
                        current = capped
                        was_captioned = True

        # ── 4. Trilha opcional com ducking ────────────────────────────────────
        has_music = False
        if music_mood:
            musicked = tmp / "musicked.mp4"
            if _add_music(current, music_mood, final_dur, musicked, ffmpeg, tmp, music_volume):
                current = musicked
                has_music = True

        # ── 5. Entrega ─────────────────────────────────────────────────────────
        if current.resolve() == output_path.resolve():
            pass
        else:
            shutil.copy2(current, output_path)

    time_removed = max(0.0, total_in - final_dur)
    logger.info(
        f"[retention_cut] pronto: {output_path.name} | {len(segments)} cenas | "
        f"{final_dur:.1f}s (−{time_removed:.1f}s de tempo morto) | "
        f"legenda={was_captioned} música={has_music}"
    )
    return {
        "output": str(output_path),
        "duration": round(final_dur, 2),
        "segments_kept": len(segments),
        "time_removed": round(time_removed, 2),
        "captioned": was_captioned,
        "music": has_music,
    }
