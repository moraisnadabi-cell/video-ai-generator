"""
Video Quality Validator — QA automático pós-render.

Antes de entregar o vídeo, faz um check determinístico via ffprobe/ffmpeg e
gera um SCORE 0-100 + lista de problemas. Não bloqueia a entrega (logar é mais
seguro que regenerar), mas expõe regressões de qualidade imediatamente — por
exemplo o gotcha de pix_fmt yuv444p que deixa o vídeo "sem áudio" em players.

Uso:
    from app.services.video_quality_validator import validate_video
    report = validate_video(video_path, srt_path=srt, expected_duration=dur)
    logger.info(report.summary())
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# Pesos de cada checagem (somam 100).
_WEIGHTS = {
    "has_audio":        25,   # crítico — vídeo mudo é inutilizável
    "audio_not_silent": 15,   # tem voz audível, não silêncio
    "av_sync":          15,   # áudio e vídeo com durações próximas
    "pix_fmt_ok":       15,   # yuv420p — senão players não tocam
    "resolution_ok":    10,   # 1080x1920 (vertical) ou export conhecido
    "duration_ok":      10,   # dentro do esperado
    "has_subtitles":    10,   # SRT presente
}

_VERTICAL = (1080, 1920)
_KNOWN_RES = {(1080, 1920), (1080, 1080), (1920, 1080), (540, 960)}


@dataclass
class QAReport:
    score: int = 0
    checks: dict = field(default_factory=dict)   # name -> (ok: bool, detail: str)
    issues: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.score >= 80

    def summary(self) -> str:
        status = "OK" if self.passed else "ATENÇÃO"
        parts = [f"[QA] score={self.score}/100 ({status})"]
        if self.issues:
            parts.append("problemas: " + "; ".join(self.issues))
        return " | ".join(parts)


def _ffprobe() -> str | None:
    exe = shutil.which("ffprobe")
    if exe:
        return exe
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if base.exists():
        for p in base.glob("Gyan.FFmpeg*/**/ffprobe.exe"):
            return str(p)
    return None


def _ffmpeg() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if base.exists():
        for p in base.glob("Gyan.FFmpeg*/**/ffmpeg.exe"):
            return str(p)
    return None


def _probe(path: Path, ffprobe: str) -> dict:
    r = subprocess.run(
        [ffprobe, "-v", "quiet", "-print_format", "json",
         "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, timeout=30,
    )
    return json.loads(r.stdout) if r.stdout else {}


def _mean_volume(path: Path, ffmpeg: str) -> float | None:
    r = subprocess.run(
        [ffmpeg, "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, timeout=60,
    )
    m = re.search(r"mean_volume:\s*(-?[\d.]+)", r.stderr)
    return float(m.group(1)) if m else None


def validate_video(
    video_path: Path,
    srt_path: Path | None = None,
    expected_duration: float | None = None,
) -> QAReport:
    """Valida o vídeo final e retorna um QAReport com score 0-100."""
    report = QAReport()
    video_path = Path(video_path)

    if os.getenv("ENABLE_QA", "1").strip().lower() in ("0", "false", "no"):
        report.score = 100
        return report

    ffprobe, ffmpeg = _ffprobe(), _ffmpeg()
    if not ffprobe or not video_path.exists():
        report.issues.append("ffprobe indisponível ou arquivo ausente")
        return report

    def _set(name: str, ok: bool, detail: str = ""):
        report.checks[name] = (ok, detail)
        if not ok and detail:
            report.issues.append(detail)

    try:
        data = _probe(video_path, ffprobe)
    except Exception as e:   # noqa: BLE001
        report.issues.append(f"probe falhou: {e}")
        return report

    streams = data.get("streams", [])
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})

    try:
        vdur = float(vstream.get("duration") or fmt.get("duration") or 0) if vstream else 0.0
    except (TypeError, ValueError):
        vdur = float(fmt.get("duration", 0) or 0)
    try:
        adur = float(astream.get("duration") or 0) if astream else 0.0
    except (TypeError, ValueError):
        adur = 0.0

    w = int(vstream.get("width", 0)) if vstream else 0
    h = int(vstream.get("height", 0)) if vstream else 0
    pix = vstream.get("pix_fmt", "") if vstream else ""
    report.meta = {"w": w, "h": h, "pix_fmt": pix, "vdur": round(vdur, 2),
                   "adur": round(adur, 2), "has_audio": bool(astream)}

    # ── Checagens ─────────────────────────────────────────────────────────────
    _set("has_audio", bool(astream),
         "" if astream else "vídeo SEM faixa de áudio")

    if astream and ffmpeg:
        mean = _mean_volume(video_path, ffmpeg)
        report.meta["mean_volume"] = mean
        silent = mean is not None and mean < -50
        _set("audio_not_silent", not silent,
             f"áudio quase mudo (mean {mean}dB)" if silent else "")
    else:
        _set("audio_not_silent", False, "sem áudio para medir volume")

    if astream and vdur > 0 and adur > 0:
        diff = abs(vdur - adur)
        _set("av_sync", diff <= 0.7,
             f"dessincronia A/V de {diff:.2f}s" if diff > 0.7 else "")
    else:
        _set("av_sync", False, "não foi possível medir sincronia A/V")

    # yuv420p e yuvj420p (full-range, vindo de JPEG) ambos tocam em qualquer
    # player. O perigo real é yuv444p/yuv422p, que browsers/YouTube não tocam.
    pix_ok = pix in ("yuv420p", "yuvj420p")
    _set("pix_fmt_ok", pix_ok,
         f"pix_fmt={pix} (incompatível — esperado 4:2:0)" if not pix_ok else "")

    _set("resolution_ok", (w, h) in _KNOWN_RES,
         f"resolução {w}x{h} inesperada" if (w, h) not in _KNOWN_RES else "")

    if expected_duration and vdur > 0:
        lo, hi = expected_duration * 0.6, expected_duration * 1.6
        ok_dur = lo <= vdur <= hi
        _set("duration_ok", ok_dur,
             f"duração {vdur:.1f}s fora do esperado (~{expected_duration:.0f}s)" if not ok_dur else "")
    else:
        _set("duration_ok", vdur > 1, "duração inválida" if vdur <= 1 else "")

    has_srt = bool(srt_path and Path(srt_path).exists())
    _set("has_subtitles", has_srt, "" if has_srt else "legenda SRT ausente")

    # ── Score ─────────────────────────────────────────────────────────────────
    score = sum(_WEIGHTS[name] for name, (ok, _) in report.checks.items() if ok)
    report.score = int(score)
    return report
