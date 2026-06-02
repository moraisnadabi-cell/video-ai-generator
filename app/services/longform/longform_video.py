"""
Montagem de vídeo LONGO 16:9 (1920x1080) — formato canal dark monetizável.

Reusa o motor de cenas (AIVisualDirectorEngine) para segmentação + queries de b-roll,
mas renderiza horizontal com legenda lower-third (estilo documentário), não o caption
central gigante dos Shorts.

Pipeline:
  1. TTS do roteiro completo (audio_pipeline)
  2. analyze_and_direct → cenas semânticas com pexels_query + camera_motion
  3. agrupa em blocos visuais de ~9-12s (mantém nº de clipes gerenciável)
  4. por bloco: b-roll 16:9 (Pexels→Pixabay→IA) + Ken Burns + legenda lower-third
  5. concat → mix de áudio + música → color grade cinematográfico
"""
from __future__ import annotations

import logging
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)

W, H = 1920, 1080
FPS = 30
ACCENT = (255, 210, 0)


def create_longform_video(
    full_text: str,
    topic: str,
    output_path: Path,
    audio_path: Path,
    tmp_dir: Path,
    ffmpeg: str,
    pexels_key: str = "",
    video_id: str = "",
    music_path: Path | None = None,
    music_volume: float = 0.12,
    color_grade: str = "cinematic",
) -> Path | None:
    """
    Monta o vídeo longo 16:9. Pressupõe que `audio_path` já existe (narração).
    Retorna o Path do MP4 final ou None em falha.
    """
    from app.services.tts import get_audio_duration

    tmp_dir.mkdir(parents=True, exist_ok=True)

    # ── 1. Duração real do áudio ──────────────────────────────────────────────
    try:
        duration = get_audio_duration(audio_path)
    except Exception:
        duration = len(full_text.split()) / 2.4
    logger.info(f"[LongForm] Duração da narração: {duration:.1f}s")

    # ── 2. Cenas semânticas via motor (Fase 1+2) ─────────────────────────────
    from app.services.ai_visual_director_engine import AIVisualDirectorEngine
    engine = AIVisualDirectorEngine()
    scenes = engine.analyze_and_direct(full_text, duration, topic, video_id)

    # ── 3. Agrupa cenas em blocos visuais de ~9-12s ──────────────────────────
    blocks = _group_scenes(scenes, target_block_s=10.0)
    logger.info(f"[LongForm] {len(scenes)} cenas → {len(blocks)} blocos visuais")

    # ── 4. Renderiza cada bloco (b-roll 16:9 + Ken Burns + legenda) ──────────
    from app.services.background import _search_videos, _download_file
    from app.services.visual_director import build_clip_vf
    from app.services.pixabay_client import search_videos as pixabay_search

    pixabay_key = __import__("os").getenv("PIXABAY_API_KEY", "")
    clip_paths: list[Path] = []

    for i, blk in enumerate(blocks):
        blk_dur = blk["end"] - blk["start"]
        query = blk["pexels_query"] or "dark atmospheric cinematic"

        raw = tmp_dir / f"lf_raw_{i}.mp4"
        got = False

        # Pexels
        if pexels_key:
            for url in _search_videos(query, pexels_key, n=3):
                try:
                    _download_file(url, raw); got = True; break
                except Exception:
                    continue
        # Pixabay
        if not got and pixabay_key:
            for url in pixabay_search(query, pixabay_key, n=3):
                try:
                    _download_file(url, raw); got = True; break
                except Exception:
                    continue
        # IA (Pollinations) como último recurso
        if not got:
            from app.services.ai_image_generator import AIImageGenerator
            from types import SimpleNamespace
            fake_scene = SimpleNamespace(
                duration=blk_dur, pexels_query=query, visual_keywords=[],
                mood="dramatic", camera_motion=blk["camera_motion"],
            )
            gen = AIImageGenerator().generate_for_scene(fake_scene, tmp_dir, ffmpeg, blk["camera_motion"])
            if gen and gen.exists():
                raw = gen; got = True

        if not got:
            logger.warning(f"[LongForm] Bloco {i}: sem mídia, pulando")
            continue

        # Ken Burns + scale 16:9
        vf = build_clip_vf(blk["camera_motion"], 1.0, blk_dur, w=W, h=H, add_fade=True)
        bg_clip = tmp_dir / f"lf_bg_{i}.mp4"
        r = subprocess.run([
            ffmpeg, "-y", "-stream_loop", "-1", "-t", f"{blk_dur * 1.05:.3f}",
            "-i", str(raw), "-vf", vf, "-t", f"{blk_dur:.3f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25",
            "-pix_fmt", "yuv420p", "-threads", "1", "-an", str(bg_clip),
        ], capture_output=True, text=True, timeout=120)
        if r.returncode != 0 or not bg_clip.exists():
            logger.warning(f"[LongForm] Bloco {i} ken burns falhou: {r.stderr[-150:]}")
            continue

        # Legenda lower-third
        cap_png = tmp_dir / f"lf_cap_{i}.png"
        _render_lower_third(blk["text"], cap_png)
        final_clip = tmp_dir / f"lf_clip_{i}.mp4"
        r2 = subprocess.run([
            ffmpeg, "-y", "-i", str(bg_clip), "-loop", "1", "-i", str(cap_png),
            "-filter_complex",
            "[0:v]setpts=PTS-STARTPTS[bg];[1:v]format=rgba[cap];"
            "[bg][cap]overlay=0:0,format=yuv420p,setpts=PTS-STARTPTS",
            "-t", f"{blk_dur:.3f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-threads", "1", "-an", str(final_clip),
        ], capture_output=True, text=True, timeout=120)
        if r2.returncode == 0 and final_clip.exists():
            clip_paths.append(final_clip)
        raw.unlink(missing_ok=True)
        bg_clip.unlink(missing_ok=True)
        logger.info(f"[LongForm] Bloco {i+1}/{len(blocks)} pronto ({blk_dur:.1f}s)")

    if not clip_paths:
        logger.error("[LongForm] Nenhum bloco renderizado")
        return None

    # ── 5. Concat dos blocos ──────────────────────────────────────────────────
    list_txt = tmp_dir / "lf_list.txt"
    list_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in clip_paths), encoding="utf-8")
    video_only = tmp_dir / "lf_video.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(list_txt),
        "-c", "copy", "-movflags", "+faststart", str(video_only),
    ], capture_output=True, text=True, timeout=300)

    if not video_only.exists():
        logger.error("[LongForm] Concat falhou")
        return None

    # ── 6. Mix de áudio (narração + música) ──────────────────────────────────
    _mix_audio(video_only, audio_path, music_path, music_volume, output_path, ffmpeg)

    # ── 7. Color grade ────────────────────────────────────────────────────────
    if color_grade and color_grade != "none":
        from app.services.video_editor import _color_grade_filter
        vf_grade = _color_grade_filter(color_grade)
        if vf_grade:
            graded = tmp_dir / "lf_graded.mp4"
            r = subprocess.run([
                ffmpeg, "-y", "-i", str(output_path),
                "-vf", f"{vf_grade},format=yuv420p",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-threads", "1",
                "-c:a", "copy", "-movflags", "+faststart", str(graded),
            ], capture_output=True, text=True, timeout=400)
            if r.returncode == 0 and graded.exists() and graded.stat().st_size > 50_000:
                import shutil; shutil.copy2(graded, output_path)

    if output_path.exists() and output_path.stat().st_size > 50_000:
        logger.info(f"[LongForm] Vídeo pronto: {output_path.name} ({output_path.stat().st_size//1024} KB)")
        return output_path
    return None


# ── Helpers ─────────────────────────────────────────────────────────────────

def _group_scenes(scenes: list, target_block_s: float = 10.0) -> list[dict]:
    """Agrupa cenas semânticas em blocos de ~target_block_s para reduzir nº de clipes."""
    blocks: list[dict] = []
    cur = None
    for s in scenes:
        if cur is None:
            cur = {
                "start": s.start_time, "end": s.end_time,
                "text": s.text, "pexels_query": getattr(s, "pexels_query", ""),
                "camera_motion": getattr(s, "camera_motion", "zoom_in"),
            }
            continue
        if (s.end_time - cur["start"]) <= target_block_s:
            cur["end"] = s.end_time
            cur["text"] = (cur["text"] + " " + s.text).strip()
        else:
            blocks.append(cur)
            cur = {
                "start": s.start_time, "end": s.end_time,
                "text": s.text, "pexels_query": getattr(s, "pexels_query", ""),
                "camera_motion": getattr(s, "camera_motion", "zoom_in"),
            }
    if cur:
        blocks.append(cur)
    return blocks


def _render_lower_third(text: str, out_path: Path) -> None:
    """Legenda estilo documentário: faixa inferior semitransparente + texto branco."""
    from app.services.video_editor import _get_font

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Encurta o texto exibido (legenda mostra ~2 linhas do trecho do bloco)
    display = text.strip()
    if len(display) > 140:
        display = display[:137] + "..."

    font = _get_font(46, "body")
    lines = textwrap.wrap(display, width=68)[:2]
    line_h = 58
    box_h = line_h * len(lines) + 50
    box_y = H - box_h - 60

    # Faixa inferior (gradiente escuro)
    draw.rectangle([(0, box_y), (W, H)], fill=(0, 0, 0, 150))
    # Barra de destaque
    draw.rectangle([(0, box_y), (12, H)], fill=(*ACCENT, 230))

    y = box_y + 25
    for line in lines:
        try:
            tw = font.getbbox(line)[2]
        except Exception:
            tw = len(line) * 22
        x = (W - tw) // 2
        draw.text((x + 2, y + 2), line, font=font, fill=(0, 0, 0, 200))
        draw.text((x, y), line, font=font, fill=(245, 245, 245))
        y += line_h

    img.save(str(out_path), "PNG", compress_level=1)


def _mix_audio(video_only, audio_path, music_path, music_volume, out_path, ffmpeg) -> None:
    has_music = bool(music_path and Path(music_path).exists())
    if has_music:
        cmd = [
            ffmpeg, "-y", "-i", str(video_only), "-i", str(audio_path), "-i", str(music_path),
            "-filter_complex",
            f"[1:a]volume=1.0[voc];[2:a]volume={music_volume:.2f}[mus];"
            "[voc][mus]amix=inputs=2:duration=first:dropout_transition=3[aout]",
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
            "-shortest", "-movflags", "+faststart", str(out_path),
        ]
    else:
        cmd = [
            ffmpeg, "-y", "-i", str(video_only), "-i", str(audio_path),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
            "-shortest", "-movflags", "+faststart", str(out_path),
        ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=400)
    if r.returncode != 0:
        logger.warning(f"[LongForm] Mix falhou: {r.stderr[-200:]}")
        import shutil; shutil.copy2(video_only, out_path)
