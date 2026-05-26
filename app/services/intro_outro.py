"""
Geração de intro animado e outro com call-to-action.
Usa PIL para criar frames e FFmpeg para renderizar.
"""
import logging
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

WIDTH  = 1080
HEIGHT = 1920
FPS    = 30

ACCENT = (255, 210, 0)
WHITE  = (255, 255, 255)
BLACK  = (0, 0, 0)
DARK   = (6, 6, 18)


def _get_font(size: int) -> ImageFont.FreeTypeFont:
    for path in [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _lerp_color(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def _centered_text(draw, text, font, y, color, shadow=True):
    """Desenha texto centralizado horizontalmente."""
    try:
        bbox = font.getbbox(text)
        tw   = bbox[2] - bbox[0]
    except Exception:
        tw = len(text) * (font.size // 2 if hasattr(font, 'size') else 20)
    x = (WIDTH - tw) // 2
    if shadow:
        draw.text((x + 3, y + 3), text, font=font, fill=BLACK)
    draw.text((x, y), text, font=font, fill=color)
    return tw


# ── INTRO ─────────────────────────────────────────────────────────────────────

_INTRO_THEMES = {
    "dark":         {"top": (4,  0,  8),  "bot": (20,  5, 35),  "accent": (180,   0, 255), "text": (220, 180, 255)},
    "neon":         {"top": (0, 10, 20),  "bot": (0,  30, 50),  "accent": (0,   255, 200), "text": (200, 255, 250)},
    "fire":         {"top": (30,  5,  0), "bot": (80, 20,  0),  "accent": (255, 100,   0), "text": (255, 220, 160)},
    "motivacional": {"top": (5,  20,  5), "bot": (10, 55, 20),  "accent": (80,  255,  80), "text": (200, 255, 200)},
    "educativo":    {"top": (5,  15, 40), "bot": (10, 35, 90),  "accent": (60,  160, 255), "text": (200, 230, 255)},
    "viral":        {"top": (40, 10,  5), "bot": (90, 25, 10),  "accent": (255, 210,   0), "text": (255, 245, 180)},
    "comedia":      {"top": (30, 25,  0), "bot": (70, 55,  0),  "accent": (255, 230,   0), "text": (255, 255, 200)},
    "epico":        {"top": (10,  5, 30), "bot": (30, 10, 70),  "accent": (200, 150, 255), "text": (230, 210, 255)},
    "casual":       {"top": (5,  25, 20), "bot": (10, 60, 45),  "accent": (0,   220, 150), "text": (190, 255, 230)},
}
_INTRO_DEFAULT = _INTRO_THEMES["viral"]


def _make_intro_frame(
    channel_name: str,
    topic: str,
    progress: float,
    style: str = "viral",
) -> Image.Image:
    """Cria um frame do intro com esquema de cores variado por estilo."""
    import math
    theme  = _INTRO_THEMES.get(style.lower(), _INTRO_DEFAULT)
    top    = theme["top"]
    bot    = theme["bot"]
    accent = theme["accent"]
    txt    = theme["text"]

    img  = Image.new("RGB", (WIDTH, HEIGHT), top)
    draw = ImageDraw.Draw(img)

    for y in range(0, HEIGHT, 3):
        t = y / HEIGHT
        r = int(top[0] + (bot[0] - top[0]) * t)
        g = int(top[1] + (bot[1] - top[1]) * t)
        b = int(top[2] + (bot[2] - top[2]) * t)
        draw.rectangle([(0, y), (WIDTH, y + 3)], fill=(r, g, b))

    # Brilho suave no centro (pulsa com progress)
    glow_size = int(280 + 100 * math.sin(math.pi * progress))
    cx, cy    = WIDTH // 2, HEIGHT // 2
    glow      = tuple(max(0, min(255, int(c * 0.15))) for c in accent)
    draw.ellipse([(cx - glow_size, cy - glow_size), (cx + glow_size, cy + glow_size)], fill=glow)

    draw.rectangle([(0, 0),          (WIDTH, 8)],      fill=accent)
    draw.rectangle([(0, HEIGHT - 8), (WIDTH, HEIGHT)], fill=accent)

    text_alpha  = min(1.0, progress * 2.0)
    topic_alpha = max(0.0, progress * 2 - 1)

    channel_font = _get_font(90)
    ch_color     = _lerp_color((10, 10, 15), accent, text_alpha)
    ch_y         = HEIGHT // 2 - 160
    _centered_text(draw, channel_name.upper(), channel_font, ch_y, ch_color)

    line_color = tuple(int(c * text_alpha) for c in accent)
    draw.rectangle(
        [(WIDTH // 2 - 200, HEIGHT // 2 - 30),
         (WIDTH // 2 + 200, HEIGHT // 2 - 24)],
        fill=line_color,
    )

    topic_font    = _get_font(52)
    topic_display = topic[:50] + "..." if len(topic) > 50 else topic
    tp_color      = _lerp_color((10, 10, 15), txt, topic_alpha)
    _centered_text(draw, topic_display, topic_font, HEIGHT // 2 + 10, tp_color)

    draw.rectangle([(0, HEIGHT - 8), (int(WIDTH * progress), HEIGHT)], fill=accent)

    return img


def generate_intro(
    channel_name: str,
    topic: str,
    output_path: Path,
    ffmpeg: str,
    duration: float = 2.5,
    style: str = "viral",
) -> Path:
    """Gera o vídeo de intro animado com cores variadas por estilo."""
    n_frames  = 6
    frame_dur = duration / n_frames

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        clip_paths = []

        for i in range(n_frames):
            progress  = (i + 1) / n_frames
            img       = _make_intro_frame(channel_name, topic, progress, style=style)
            jpg_path  = tmp / f"intro_{i:03d}.jpg"
            img.save(str(jpg_path), "JPEG", quality=92)

            clip_path = tmp / f"clip_{i:03d}.mp4"
            clip_cmd  = [
                ffmpeg, "-y",
                "-loop", "1", "-i", str(jpg_path),
                "-t", f"{frame_dur:.3f}",
                "-r", str(FPS),
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
                "-threads", "1",
                "-pix_fmt", "yuv420p", "-an",
                str(clip_path),
            ]
            r_clip = subprocess.run(clip_cmd, capture_output=True, text=True, timeout=30)
            if r_clip.returncode == 0 and clip_path.exists() and clip_path.stat().st_size > 1000:
                clip_paths.append(clip_path)
            else:
                logger.error(f"Intro clip {i} falhou: {r_clip.stderr[-200:]}")

        if not clip_paths:
            raise RuntimeError("Intro falhou: nenhum clipe gerado")

        list_path = tmp / "clips.txt"
        list_path.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in clip_paths),
            encoding="utf-8",
        )
        concat_path = tmp / "concat.mp4"
        r_concat = subprocess.run(
            [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(list_path),
             "-c", "copy", str(concat_path)],
            capture_output=True, text=True, timeout=60,
        )
        if r_concat.returncode != 0:
            raise RuntimeError(f"Intro concat falhou: {r_concat.stderr[-300:]}")

        r_audio = subprocess.run(
            [ffmpeg, "-y",
             "-i", str(concat_path),
             "-f", "lavfi", "-i", "aevalsrc=0:s=44100",
             "-t", str(duration),
             "-c:v", "copy", "-c:a", "aac", "-b:a", "96k",
             str(output_path)],
            capture_output=True, text=True, timeout=60,
        )
        if r_audio.returncode != 0:
            raise RuntimeError(f"Intro audio falhou: {r_audio.stderr[-300:]}")

    logger.info(f"Intro gerado: {output_path.name}")
    return output_path


# ── OUTRO ─────────────────────────────────────────────────────────────────────

def _make_outro_frame(
    cta_text: str,
    sub_text: str,
    pulse: float,          # 0.0 → 1.0 → 0.0 (pulsação)
) -> Image.Image:
    """Cria um frame do outro com call-to-action pulsante."""
    img  = Image.new("RGB", (WIDTH, HEIGHT), DARK)
    draw = ImageDraw.Draw(img)

    # Fundo gradiente (tons de roxo/azul escuro)
    for y in range(0, HEIGHT, 3):
        t = y / HEIGHT
        r = int(10 + 15 * t)
        g = int(5  + 10 * t)
        b = int(30 + 50 * t)
        draw.rectangle([(0, y), (WIDTH, y + 3)], fill=(r, g, b))

    # Brilho dourado no centro (pulsa)
    glow_size = int(400 + 80 * pulse)
    glow_col  = tuple(int(c * 0.12) for c in ACCENT)
    cx, cy = WIDTH // 2, HEIGHT // 2
    draw.ellipse(
        [(cx - glow_size, cy - glow_size), (cx + glow_size, cy + glow_size)],
        fill=glow_col,
    )

    # Bordas decorativas
    draw.rectangle([(0, 0),          (WIDTH, 10)], fill=ACCENT)
    draw.rectangle([(0, HEIGHT - 10), (WIDTH, HEIGHT)], fill=ACCENT)

    # Caixa central
    box_pad = 60
    box_h   = 480
    box_y   = (HEIGHT - box_h) // 2
    box_border_bright = int(150 + 100 * pulse)
    draw.rounded_rectangle(
        [(box_pad - 4, box_y - 4), (WIDTH - box_pad + 4, box_y + box_h + 4)],
        radius=34, fill=(0, 0, 0),
    )
    draw.rounded_rectangle(
        [(box_pad, box_y), (WIDTH - box_pad, box_y + box_h)],
        radius=30, fill=(8, 8, 22),
    )
    draw.rounded_rectangle(
        [(box_pad, box_y), (WIDTH - box_pad, box_y + box_h)],
        radius=30, outline=(255, box_border_bright, 0), width=5,
    )

    # Ícone / emoji textual
    icon_font = _get_font(100)
    icon_y    = box_y + 40
    _centered_text(draw, "❤", icon_font, icon_y, ACCENT, shadow=False)

    # Texto principal CTA
    cta_font = _get_font(72)
    cta_y    = icon_y + 120
    _centered_text(draw, cta_text, cta_font, cta_y, WHITE)

    # Linha separadora
    draw.rectangle(
        [(WIDTH // 2 - 180, cta_y + 90), (WIDTH // 2 + 180, cta_y + 96)],
        fill=ACCENT,
    )

    # Subtexto
    sub_font = _get_font(52)
    sub_y    = cta_y + 110
    _centered_text(draw, sub_text, sub_font, sub_y, (200, 200, 220))

    # Seta para baixo animada
    arrow_font = _get_font(80)
    arrow_y    = box_y + box_h - 110 + int(10 * pulse)
    _centered_text(draw, "▼", arrow_font, arrow_y, ACCENT, shadow=False)

    return img


def generate_outro(
    cta_text: str,
    sub_text: str,
    output_path: Path,
    ffmpeg: str,
    duration: float = 4.0,
) -> Path:
    """Gera o vídeo de outro com call-to-action pulsante."""
    import math
    n_frames  = 8
    frame_dur = duration / n_frames

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        clip_paths = []

        for i in range(n_frames):
            pulse     = math.sin(math.pi * i / (n_frames - 1))
            img       = _make_outro_frame(cta_text, sub_text, pulse)
            jpg_path  = tmp / f"outro_{i:03d}.jpg"
            img.save(str(jpg_path), "JPEG", quality=92)

            clip_path = tmp / f"clip_{i:03d}.mp4"
            clip_cmd  = [
                ffmpeg, "-y",
                "-loop", "1", "-i", str(jpg_path),
                "-t", f"{frame_dur:.3f}",
                "-r", str(FPS),
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
                "-threads", "1",
                "-pix_fmt", "yuv420p", "-an",
                str(clip_path),
            ]
            r_clip = subprocess.run(clip_cmd, capture_output=True, text=True, timeout=30)
            if r_clip.returncode == 0 and clip_path.exists() and clip_path.stat().st_size > 1000:
                clip_paths.append(clip_path)
            else:
                logger.error(f"Outro clip {i} falhou: {r_clip.stderr[-200:]}")

        if not clip_paths:
            raise RuntimeError("Outro falhou: nenhum clipe gerado")

        list_path = tmp / "clips.txt"
        list_path.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in clip_paths),
            encoding="utf-8",
        )
        concat_path = tmp / "concat.mp4"
        r_concat = subprocess.run(
            [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(list_path),
             "-c", "copy", str(concat_path)],
            capture_output=True, text=True, timeout=60,
        )
        if r_concat.returncode != 0:
            raise RuntimeError(f"Outro concat falhou: {r_concat.stderr[-300:]}")

        r_audio = subprocess.run(
            [ffmpeg, "-y",
             "-i", str(concat_path),
             "-f", "lavfi", "-i", "aevalsrc=0:s=44100",
             "-t", str(duration),
             "-c:v", "copy", "-c:a", "aac", "-b:a", "96k",
             str(output_path)],
            capture_output=True, text=True, timeout=60,
        )
        if r_audio.returncode != 0:
            raise RuntimeError(f"Outro audio falhou: {r_audio.stderr[-300:]}")

    logger.info(f"Outro gerado: {output_path.name}")
    return output_path


# ── Concatenar intro + video + outro ─────────────────────────────────────────

def concat_with_intro_outro(
    intro_path: Path | None,
    main_path: Path,
    outro_path: Path | None,
    output_path: Path,
    ffmpeg: str,
) -> Path:
    """
    Concatena intro + vídeo principal + outro em um único MP4.
    Partes sem áudio recebem faixa silenciosa automaticamente.
    """
    parts = []
    if intro_path and intro_path.exists():
        parts.append(intro_path)
    parts.append(main_path)
    if outro_path and outro_path.exists():
        parts.append(outro_path)

    if len(parts) == 1:
        import shutil
        shutil.copy2(main_path, output_path)
        return output_path

    # Todas as partes já têm áudio (intro/outro incluem silêncio)
    # Usa filter_complex concat para unir tudo
    inputs = []
    for p in parts:
        inputs += ["-i", str(p)]

    n = len(parts)
    streams = "".join(f"[{i}:v][{i}:a]" for i in range(n))
    filter_str = f"{streams}concat=n={n}:v=1:a=1[v][a]"

    cmd = [ffmpeg, "-y"] + inputs + [
        "-filter_complex", filter_str,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
        "-threads", "1",
        "-c:a", "aac", "-b:a", "128k",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output_path),
    ]

    logger.info(f"Concatenando {len(parts)} partes: {[p.name for p in parts]}")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        logger.error(f"Concat falhou: {r.stderr[-400:]}")
        import shutil
        shutil.copy2(main_path, output_path)

    return output_path
