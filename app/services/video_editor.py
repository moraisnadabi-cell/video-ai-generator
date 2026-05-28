"""
Serviço de criação de vídeo vertical 1080x1920 estilo TikTok.
- Fundo animado: gradiente com cores vivas que muda suavemente
- Captions de 3 palavras por frame (estilo CapCut/viral)
- PIL gera todos os frames (rápido, sem composição complexa)
- Áudio (voz + música) mixados pelo FFmpeg
"""
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

WIDTH  = 1080
HEIGHT = 1920
FPS    = 30
WORDS_PER_FRAME = 3

_LOGO_SIZES = {"small": 100, "medium": 180, "large": 260}

_LOGO_POSITIONS = {
    "topright":    "W-w-30:50",
    "topleft":     "30:50",
    "bottomright": "W-w-30:H-h-50",
    "bottomleft":  "30:H-h-50",
}

# Paletas base: (topo, base) em HSV-like tone pairs
_PALETTES = [
    ((15, 5,  60),  (50, 15, 110)),   # roxo
    ((5,  20, 65),  (10, 60, 130)),   # azul
    ((60, 8,  8),   (120, 22, 22)),   # vermelho
    ((5,  50, 30),  (12, 110, 60)),   # verde
    ((55, 32, 5),   (120, 75, 10)),   # laranja
    ((5,  35, 55),  (12, 85, 120)),   # teal
]
ACCENT = (255, 210, 0)
WHITE  = (255, 255, 255)
BLACK  = (0, 0, 0)


def _find_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if winget.exists():
        for p in winget.glob("Gyan.FFmpeg*/**/ffmpeg.exe"):
            os.environ["PATH"] = str(p.parent) + os.pathsep + os.environ.get("PATH", "")
            return str(p)
    raise RuntimeError(
        "FFmpeg não encontrado.\n"
        "WINDOWS: winget install Gyan.FFmpeg\n"
        "LINUX:   sudo apt install ffmpeg"
    )


def _get_font(size: int, style: str = "impact") -> ImageFont.FreeTypeFont:
    """
    Retorna fonte otimizada para vídeos virais.
    style: 'impact' (bold condensed - padrão viral) | 'body' (legível secundário)
    """
    _BASE = Path(__file__).parent.parent / "static" / "fonts"

    if style == "impact":
        candidates = [
            str(_BASE / "Anton-Regular.ttf"),   # Google Fonts - ideal para viral
            "C:/Windows/Fonts/impact.ttf",       # Impact - condensed, impactante
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
    else:  # body
        candidates = [
            str(_BASE / "Oswald-Bold.ttf"),
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]

    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _lerp(a: int, b: int, t: float) -> int:
    """Interpolação linear entre dois inteiros."""
    return int(a + (b - a) * t)


def _draw_highlighted_words(
    draw: ImageDraw.ImageDraw,
    text: str,
    box_y: int,
    box_h: int,
    anim_t: float = 1.0,
) -> None:
    """
    Desenha as palavras com destaque e animação de entrada.
    - 1ª palavra: GRANDE + DOURADA (palavra ativa) com Anton/Impact
    - demais: brancas, menores, com Oswald/Arial
    - anim_t 0.0→1.0 anima a entrada do texto (scale + brightness)
    """
    words = text.split()
    if not words:
        return

    # Animação: começa menor/mais escuro e cresce até o tamanho final
    scale        = 0.80 + 0.20 * min(anim_t * 2, 1.0)   # 80% → 100% nos primeiros 50% do segmento
    active_size  = int(112 * scale)
    passive_size = int(76  * scale)
    f_active  = _get_font(active_size,  "impact")
    f_passive = _get_font(passive_size, "body")

    # Calcula altura total do bloco
    line_active  = active_size  + 12
    line_passive = passive_size + 10
    passive_words = words[1:]
    total_h = line_active + (len(textwrap.wrap(" ".join(passive_words), width=18)) * line_passive if passive_words else 0)
    start_y = box_y + (box_h - total_h) // 2

    # ── Palavra ativa (1ª) — DOURADA e grande ────────────────────────────
    active_word = words[0]
    try:
        bbox = f_active.getbbox(active_word)
        tw   = bbox[2] - bbox[0]
    except Exception:
        tw = len(active_word) * (active_size // 2)
    tx = (WIDTH - tw) // 2
    draw.text((tx + 3, start_y + 3), active_word, font=f_active, fill=BLACK)
    draw.text((tx, start_y),          active_word, font=f_active, fill=ACCENT)
    current_y = start_y + line_active + 4

    # ── Palavras passivas — brancas e menores ────────────────────────────
    if passive_words:
        passive_text = " ".join(passive_words)
        for line in textwrap.wrap(passive_text, width=18):
            try:
                bbox = f_passive.getbbox(line)
                tw   = bbox[2] - bbox[0]
            except Exception:
                tw = len(line) * (passive_size // 2)
            tx = (WIDTH - tw) // 2
            draw.text((tx + 2, current_y + 2), line, font=f_passive, fill=(0, 0, 0, 180))
            draw.text((tx, current_y),          line, font=f_passive, fill=(220, 220, 220))
            current_y += line_passive


def _centered_x(draw_or_font, text: str, font, fallback_size: int) -> int:
    try:
        bbox = font.getbbox(text)
        return (WIDTH - (bbox[2] - bbox[0])) // 2
    except Exception:
        return (WIDTH - len(text) * (fallback_size // 2)) // 2


def _draw_minimal(draw: ImageDraw.ImageDraw, text: str, frame_idx: int, total_frames: int) -> None:
    """Estilo minimalista: texto branco simples, sombra suave, sem caixa."""
    font = _get_font(88, "impact")
    y    = int(HEIGHT * 0.68)

    for line in textwrap.wrap(text, width=20):
        x = _centered_x(None, line, font, 88)
        # Sombra
        for ox, oy in [(3, 3), (-3, 3), (3, -3), (-3, -3)]:
            draw.text((x + ox, y + oy), line, font=font, fill=(0, 0, 0, 160))
        draw.text((x, y), line, font=font, fill=WHITE)
        y += 100

    # Barra de progresso fina
    prog = (frame_idx + 1) / max(total_frames, 1)
    draw.rectangle([(0, HEIGHT - 8), (WIDTH, HEIGHT)], fill=(255, 255, 255, 40))
    draw.rectangle([(0, HEIGHT - 8), (int(WIDTH * prog), HEIGHT)], fill=WHITE)


def _draw_neon(draw: ImageDraw.ImageDraw, text: str, frame_idx: int, total_frames: int) -> None:
    """Estilo neon: texto cyan com brilho, caixa escura semi-transparente."""
    NEON  = (0, 255, 220)      # cyan
    GLOW  = (0, 180, 160, 80)  # glow suave

    font_big  = _get_font(108, "impact")
    font_rest = _get_font(72,  "body")
    words     = text.split()
    if not words:
        return

    box_pad = 55
    box_h   = 320
    box_y   = (HEIGHT - box_h) // 2

    # Caixa semi-transparente
    draw.rounded_rectangle(
        [(box_pad, box_y), (WIDTH - box_pad, box_y + box_h)],
        radius=28, fill=(0, 0, 20, 210),
    )
    draw.rounded_rectangle(
        [(box_pad, box_y), (WIDTH - box_pad, box_y + box_h)],
        radius=28, outline=(*NEON, 200), width=3,
    )

    # Palavra ativa com glow (múltiplas camadas offset)
    active = words[0]
    fa     = font_big
    ax     = _centered_x(None, active, fa, 108)
    ay     = box_y + 30
    for off in range(8, 0, -2):
        draw.text((ax, ay), active, font=fa, fill=(*NEON, 30 + off * 8))
    draw.text((ax + 2, ay + 2), active, font=fa, fill=(0, 0, 0, 120))
    draw.text((ax, ay), active, font=fa, fill=NEON)

    # Restante
    if words[1:]:
        rest  = " ".join(words[1:])
        ry    = ay + 120
        for line in textwrap.wrap(rest, width=20):
            rx = _centered_x(None, line, font_rest, 72)
            draw.text((rx + 2, ry + 2), line, font=font_rest, fill=BLACK)
            draw.text((rx, ry), line, font=font_rest, fill=(200, 255, 250))
            ry += 82

    # Barra de progresso neon
    prog = (frame_idx + 1) / max(total_frames, 1)
    draw.rectangle([(0, HEIGHT - 10), (WIDTH, HEIGHT)], fill=(0, 0, 0, 160))
    draw.rectangle([(0, HEIGHT - 10), (int(WIDTH * prog), HEIGHT)], fill=NEON)
    draw.rectangle([(0, 0), (WIDTH, 6)], fill=NEON)


def _draw_cinema(draw: ImageDraw.ImageDraw, text: str, frame_idx: int, total_frames: int) -> None:
    """Estilo cinema: barra preta full-width na base, texto branco centralizado."""
    bar_h  = 180
    bar_y  = HEIGHT - bar_h
    font   = _get_font(62, "impact")
    CREAM  = (255, 255, 230)

    # Barras pretas (letterbox topo e base)
    draw.rectangle([(0, 0),     (WIDTH, 60)],        fill=(0, 0, 0, 230))
    draw.rectangle([(0, bar_y), (WIDTH, HEIGHT)],     fill=(0, 0, 0, 230))

    # Texto centralizado na barra inferior
    lines = textwrap.wrap(text, width=28)[:2]
    y = bar_y + (bar_h - len(lines) * 72) // 2
    for line in lines:
        x = _centered_x(None, line, font, 62)
        draw.text((x + 1, y + 1), line, font=font, fill=(0, 0, 0, 180))
        draw.text((x, y), line, font=font, fill=CREAM)
        y += 72

    # Barra de progresso fina no topo
    prog = (frame_idx + 1) / max(total_frames, 1)
    draw.rectangle([(0, 0), (int(WIDTH * prog), 6)], fill=(200, 200, 200, 200))


def _draw_visual_effects(
    draw: ImageDraw.ImageDraw,
    seg_idx: int,
    total_segs: int,
    effects: list,
    pulse: float = 0.5,
) -> None:
    """
    Desenha efeitos visuais de âncora sobre o frame:
      countdown  — contador 3-2-1 nos primeiros segmentos
      like       — badge ❤ CURTIU? SALVA! em ~70% do vídeo
      follow     — badge ⭐ SEGUE! no último segmento
    """
    if not effects:
        return

    # ── Countdown 3-2-1 (primeiros 3 segmentos) ───────────────────────────────
    if "countdown" in effects and seg_idx < 3:
        number  = str(3 - seg_idx)
        font_cd = _get_font(130)
        # Círculo de fundo
        cx, cy  = WIDTH - 120, 180
        r       = 80
        glow    = int(60 + 40 * pulse)
        draw.ellipse([(cx - r - 6, cy - r - 6), (cx + r + 6, cy + r + 6)],
                     fill=(0, 0, 0, 160))
        draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)],
                     fill=(6, 6, 18))
        draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)],
                     outline=(255, glow, 0), width=4)
        # Número
        try:
            bbox = font_cd.getbbox(number)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        except Exception:
            tw = th = 80
        draw.text((cx - tw // 2 + 2, cy - th // 2 + 2), number, font=font_cd, fill=(0, 0, 0, 140))
        draw.text((cx - tw // 2, cy - th // 2), number, font=font_cd, fill=ACCENT)

    # ── Like badge ~70% do vídeo ──────────────────────────────────────────────
    if "like" in effects:
        like_thresh = max(1, int(total_segs * 0.65))
        like_end    = like_thresh + max(2, int(total_segs * 0.20))
        if like_thresh <= seg_idx < like_end:
            badge_w, badge_h = 580, 90
            bx = (WIDTH - badge_w) // 2
            by = int(HEIGHT * 0.70)
            # Sombra
            draw.rounded_rectangle([(bx - 6, by - 6), (bx + badge_w + 6, by + badge_h + 6)],
                                   radius=44, fill=(0, 0, 0, 150))
            draw.rounded_rectangle([(bx, by), (bx + badge_w, by + badge_h)],
                                   radius=40, fill=(20, 0, 10))
            draw.rounded_rectangle([(bx, by), (bx + badge_w, by + badge_h)],
                                   radius=40, outline=(255, 60, 80), width=5)
            # Texto
            f_badge = _get_font(44)
            draw.text((bx + 22, by + 20), "CURTIU?  SALVA AGORA!", font=f_badge, fill=(255, 80, 100))

    # ── Follow badge no último segmento ──────────────────────────────────────
    if "follow" in effects and seg_idx >= total_segs - 1:
        badge_w, badge_h = 300, 72
        bx = (WIDTH - badge_w) // 2
        by = int(HEIGHT * 0.78)
        glow_f = int(120 + 100 * pulse)
        draw.rounded_rectangle([(bx - 4, by - 4), (bx + badge_w + 4, by + badge_h + 4)],
                               radius=36, fill=(0, 0, 0, 140))
        draw.rounded_rectangle([(bx, by), (bx + badge_w, by + badge_h)],
                               radius=32, fill=(6, 6, 18))
        draw.rounded_rectangle([(bx, by), (bx + badge_w, by + badge_h)],
                               radius=32, outline=(255, glow_f, 0), width=4)
        f_follow = _get_font(36)
        draw.text((bx + 20, by + 17), ">> SEGUE O CANAL!", font=f_follow, fill=ACCENT)


def _make_frame(
    text: str,
    frame_idx: int,
    total_frames: int,
    palette_idx: int,
    anim_t: float,          # 0.0 → 1.0 dentro do segmento
    caption_style: str = "capcut",
    seg_idx: int = 0,
    total_segs: int = 1,
    visual_effects: list | None = None,
) -> Image.Image:
    """
    Cria um frame completo (fundo + legenda).
    anim_t anima suavemente as cores do fundo dentro do segmento.
    """
    top0, bot0 = _PALETTES[palette_idx % len(_PALETTES)]
    # Pulsa levemente para a paleta seguinte
    next_idx = (palette_idx + 1) % len(_PALETTES)
    top1, bot1 = _PALETTES[next_idx]

    pulse = math.sin(math.pi * anim_t)   # 0 → 1 → 0 dentro do segmento

    top = tuple(_lerp(top0[i], top1[i], pulse * 0.35) for i in range(3))
    bot = tuple(_lerp(bot0[i], bot1[i], pulse * 0.35) for i in range(3))

    img  = Image.new("RGB", (WIDTH, HEIGHT), top)
    draw = ImageDraw.Draw(img)

    # ── Gradiente de fundo (30 bandas — muito mais rápido que 640 linhas) ─
    BANDS = 30
    for i in range(BANDS):
        t_band = i / BANDS
        r = _lerp(top[0], bot[0], t_band)
        g = _lerp(top[1], bot[1], t_band)
        b = _lerp(top[2], bot[2], t_band)
        y0 = int(i * HEIGHT / BANDS)
        y1 = int((i + 1) * HEIGHT / BANDS)
        draw.rectangle([(0, y0), (WIDTH, y1)], fill=(r, g, b))

    # Brilho nos cantos
    glow_r = min(255, bot[2] + 40)
    draw.ellipse([(WIDTH - 360, -180), (WIDTH + 60,  230)], fill=(glow_r // 4, glow_r // 8, glow_r))
    draw.ellipse([(-60, HEIGHT - 230), (360, HEIGHT + 180)], fill=(glow_r // 4, glow_r // 8, glow_r))

    # ── Legenda conforme estilo ────────────────────────────────────────
    if caption_style == "minimal":
        _draw_minimal(draw, text, frame_idx, total_frames)
    elif caption_style == "neon":
        _draw_neon(draw, text, frame_idx, total_frames)
    elif caption_style == "cinema":
        _draw_cinema(draw, text, frame_idx, total_frames)
    else:
        # CapCut Bold (padrão)
        box_pad = 55
        box_h   = 340
        box_y   = (HEIGHT - box_h) // 2
        draw.rounded_rectangle(
            [(box_pad - 8, box_y - 8), (WIDTH - box_pad + 8, box_y + box_h + 8)],
            radius=36, fill=(0, 0, 0),
        )
        draw.rounded_rectangle(
            [(box_pad, box_y), (WIDTH - box_pad, box_y + box_h)],
            radius=30, fill=(6, 6, 18),
        )
        border_bright = int(180 + 70 * pulse)
        draw.rounded_rectangle(
            [(box_pad, box_y), (WIDTH - box_pad, box_y + box_h)],
            radius=30, outline=(255, border_bright, 0), width=4,
        )
        _draw_highlighted_words(draw, text, box_y, box_h, anim_t)
        prog = (frame_idx + 1) / max(total_frames, 1)
        draw.rectangle([(0, HEIGHT - 14), (WIDTH, HEIGHT)], fill=(0, 0, 0))
        draw.rectangle([(0, HEIGHT - 14), (int(WIDTH * prog), HEIGHT)], fill=ACCENT)
        draw.rectangle([(0, 0), (WIDTH, 6)], fill=ACCENT)

    # Efeitos visuais de âncora (countdown, like, follow)
    if visual_effects:
        _draw_visual_effects(draw, seg_idx, total_segs, visual_effects, math.sin(math.pi * anim_t))

    return img


def _make_word_segments(script: str, duration: float) -> list[dict]:
    words = script.split()
    if not words:
        return [{"text": script, "start": 0.0, "end": float(duration)}]
    tpw = duration / len(words)
    segs = []
    for i in range(0, len(words), WORDS_PER_FRAME):
        group = words[i: i + WORDS_PER_FRAME]
        segs.append({
            "text":  " ".join(group),
            "start": round(i * tpw, 3),
            "end":   round(min((i + len(group)) * tpw, duration), 3),
        })
    return segs


def _generate_ambient_music(output_path: Path, duration: float, ffmpeg: str) -> Path | None:
    expr = (
        "sin(73.42*2*PI*t)*0.055+sin(110*2*PI*t)*0.045"
        "+sin(174.61*2*PI*t)*0.035+sin(220*2*PI*t)*0.025"
    )
    fade = max(0, duration - 2)
    cmd = [
        ffmpeg, "-y", "-f", "lavfi", "-i", f"aevalsrc={expr}:s=44100",
        "-t", str(duration + 1),
        "-af", f"aecho=0.6:0.7:800:0.25,lowpass=f=1200,afade=t=out:st={fade:.1f}:d=2",
        "-c:a", "aac", "-b:a", "96k", str(output_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return output_path if r.returncode == 0 else None


def _make_caption_overlay(
    words: str,
    frame_idx: int,
    total_frames: int,
) -> Image.Image:
    """Cria overlay RGBA transparente com apenas a caixa de texto — para uso sobre vídeo real."""
    img  = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    box_pad = 55
    box_h   = 340
    box_y   = (HEIGHT - box_h) // 2

    # Sombra
    draw.rounded_rectangle(
        [(box_pad - 8, box_y - 8), (WIDTH - box_pad + 8, box_y + box_h + 8)],
        radius=36, fill=(0, 0, 0, 100),
    )
    # Caixa semiopaca
    draw.rounded_rectangle(
        [(box_pad, box_y), (WIDTH - box_pad, box_y + box_h)],
        radius=30, fill=(6, 6, 18, 210),
    )
    draw.rounded_rectangle(
        [(box_pad, box_y), (WIDTH - box_pad, box_y + box_h)],
        radius=30, outline=(*ACCENT, 230), width=4,
    )

    _draw_highlighted_words(draw, words, box_y, box_h, 1.0)

    prog = (frame_idx + 1) / max(total_frames, 1)
    draw.rectangle([(0, HEIGHT - 14), (WIDTH, HEIGHT)], fill=(0, 0, 0, 160))
    draw.rectangle([(0, HEIGHT - 14), (int(WIDTH * prog), HEIGHT)], fill=(*ACCENT, 255))
    draw.rectangle([(0, 0), (WIDTH, 6)], fill=(*ACCENT, 255))
    return img


def create_preview(
    script: str,
    output_path: Path,
    preview_duration: float = 5.0,
) -> Path:
    """
    Gera um preview rápido de até 5s do vídeo.

    Usa metade da resolução (540×960), 10 FPS, CRF 32 e sem áudio
    para terminar em ~8s enquanto o usuário ainda está na Fase 2.
    """
    ffmpeg   = _find_ffmpeg()
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    PW, PH  = 540, 960    # metade de 1080×1920
    PF      = 10          # FPS baixo para velocidade

    segments = _make_word_segments(script, preview_duration)
    logger.info(f"Preview: {len(segments)} segmentos | {preview_duration}s | {PW}×{PH}")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp   = Path(tmp_dir)
        lines = []

        for seg_i, seg in enumerate(segments):
            seg_dur = max(seg["end"] - seg["start"], 0.1)

            # Gera frame em resolução reduzida
            img = _make_frame(seg["text"], seg_i, len(segments),
                              seg_i % len(_PALETTES), 0.5)
            # Redimensiona para 540×960 (Pillow 10+ usa Image.Resampling)
            resample = getattr(Image, 'Resampling', Image).NEAREST
            img = img.resize((PW, PH), resample=resample)

            p = tmp / f"f{seg_i:04d}.bmp"
            img.save(str(p), "BMP")
            lines += [f"file '{p.as_posix()}'", f"duration {round(seg_dur, 4)}"]

        # Repete último frame
        lines.append(f"file '{(tmp / f'f{len(segments)-1:04d}.bmp').as_posix()}'")

        list_path = tmp / "list.txt"
        list_path.write_text("\n".join(lines), encoding="utf-8")

        cmd = [
            ffmpeg, "-y",
            "-f", "concat", "-safe", "0", "-i", str(list_path),
            "-vf", f"fps={PF},scale={PW}:{PH}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "32",
            "-threads", "1",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-an",
            str(out_path),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"Preview falhou: {r.stderr[-300:]}")

    logger.info(f"Preview pronto: {out_path.name} ({out_path.stat().st_size // 1024} KB)")
    return out_path


def export_multi_platform(video_path: Path, ffmpeg: str) -> dict:
    """
    Gera versões 1:1 e 16:9 em paralelo via ThreadPoolExecutor.

    1:1  (1080×1080) — crop central, para feed do Instagram.
    16:9 (1920×1080) — fundo desfocado (blurred bg), para YouTube.

    Retorna dict com chaves 'sq' e 'wide', valores são Path ou None.
    """
    from concurrent.futures import ThreadPoolExecutor

    stem = video_path.stem
    out  = video_path.parent

    sq_path   = out / f"{stem}_sq.mp4"
    wide_path = out / f"{stem}_16x9.mp4"

    def _run_sq():
        cmd = [
            ffmpeg, "-y", "-i", str(video_path),
            "-vf", "crop=1080:1080:0:420,setsar=1",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
            "-threads", "1",
            "-c:a", "copy", "-movflags", "+faststart",
            str(sq_path),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if r.returncode == 0:
            logger.info(f"Exportado 1:1: {sq_path.name}")
            return sq_path
        logger.warning(f"Exportação 1:1 falhou: {r.stderr[-200:]}")
        return None

    def _run_wide():
        cmd = [
            ffmpeg, "-y", "-i", str(video_path),
            "-filter_complex",
            (
                "[0:v]scale=608:1080,setsar=1[fg];"
                "[0:v]scale=1920:1080,boxblur=25:8,setsar=1[bg];"
                "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1"
            ),
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
            "-threads", "1",
            "-c:a", "copy", "-movflags", "+faststart",
            str(wide_path),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if r.returncode == 0:
            logger.info(f"Exportado 16:9: {wide_path.name}")
            return wide_path
        logger.warning(f"Exportação 16:9 falhou: {r.stderr[-200:]}")
        return None

    with ThreadPoolExecutor(max_workers=2) as ex:
        f_sq   = ex.submit(_run_sq)
        f_wide = ex.submit(_run_wide)
        return {"sq": f_sq.result(), "wide": f_wide.result()}


def extract_thumbnail(video_path: Path, ffmpeg: str) -> Path | None:
    """
    Extrai um frame do vídeo no segundo 1 como thumbnail JPEG 270×480.
    Salva como thumb_{stem}.jpg no mesmo diretório do vídeo.
    """
    out = video_path.parent / f"thumb_{video_path.stem}.jpg"
    cmd = [
        ffmpeg, "-y",
        "-ss", "1",
        "-i", str(video_path),
        "-vframes", "1",
        "-vf", "scale=270:-1",
        "-q:v", "3",
        str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if r.returncode == 0 and out.exists():
        return out
    return None


def apply_logo_overlay(
    video_path: Path,
    logo_path: Path,
    output_path: Path,
    position: str = "bottomright",
    size: str = "medium",
) -> Path:
    """
    Composita um logo sobre o vídeo usando FFmpeg.
    Redimensiona o logo para a largura definida em _LOGO_SIZES mantendo proporção.
    """
    ffmpeg  = _find_ffmpeg()
    logo_w  = _LOGO_SIZES.get(size, 180)
    overlay = _LOGO_POSITIONS.get(position, "W-w-30:H-h-50")

    cmd = [
        ffmpeg, "-y",
        "-i", str(video_path),
        "-i", str(logo_path),
        "-filter_complex",
        f"[1:v]scale={logo_w}:-1,format=rgba[logo];[0:v][logo]overlay={overlay}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
        "-threads", "1",
        "-c:a", "copy", "-movflags", "+faststart",
        str(output_path),
    ]

    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        raise RuntimeError(f"Logo overlay falhou: {r.stderr[-400:]}")

    logger.info(f"Logo aplicado: posição={position} tamanho={size}px largura")
    return output_path


def create_video(
    script: str,
    output_path: Path,
    duration: int = 30,
    audio_path: Path | None = None,
    add_music: bool = True,
    bg_video_path: Path | None = None,
    caption_style: str = "capcut",
    custom_music_path: Path | None = None,
    music_volume: float = 0.18,
    visual_effects: list | None = None,
) -> Path:
    """
    Cria vídeo vertical 1080x1920 estilo TikTok.
    - Se bg_video_path: composita captions sobre vídeo real de fundo (Pexels)
    - Caso contrário: gradiente animado gerado pelo PIL
    """
    ffmpeg   = _find_ffmpeg()
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    dur      = float(duration)
    segments = _make_word_segments(script, dur)
    logger.info(f"Segmentos: {len(segments)} | Duração: {dur}s | fundo_real={bg_video_path is not None}")

    # 2 keyframes por segmento: início e fim com cor ligeiramente diferente
    KEYFRAMES = 2

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)

        use_bg_video = bg_video_path and Path(bg_video_path).exists()

        # ── 1. Renderizar vídeo ───────────────────────────────────────────
        logger.info("Renderizando vídeo...")
        video_only = tmp / "video.mp4"

        if use_bg_video:
            # ── Modo Pexels: 1 clip por segmento (bg seek + overlay PNG) ──
            # Processa cada segmento separadamente para evitar OOM Railway.
            logger.info("Gerando clips por segmento (Pexels + captions)...")
            bg_clip_paths: list[Path] = []

            for seg_i, seg in enumerate(segments):
                seg_start = seg["start"]
                seg_dur   = max(seg["end"] - seg["start"], 0.1)

                img      = _make_caption_overlay(seg["text"], seg_i, len(segments))
                img_path = tmp / f"seg_{seg_i:04d}.png"
                img.save(str(img_path), "PNG", compress_level=1)

                clip_path = tmp / f"bgclip_{seg_i:04d}.mp4"
                clip_cmd  = [
                    ffmpeg, "-y",
                    "-ss", f"{seg_start:.3f}", "-t", f"{seg_dur + 0.15:.3f}",
                    "-i", str(bg_video_path),
                    "-loop", "1", "-i", str(img_path),
                    "-filter_complex", (
                        "[0:v]setpts=PTS-STARTPTS[bg];"
                        "[1:v]format=rgba[cap];"
                        "[bg][cap]overlay=0:0,format=yuv420p,setpts=PTS-STARTPTS"
                    ),
                    "-t", f"{seg_dur:.3f}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
                    "-threads", "1", "-pix_fmt", "yuv420p", "-an",
                    str(clip_path),
                ]
                r_clip = subprocess.run(clip_cmd, capture_output=True, text=True, timeout=60)
                img_path.unlink(missing_ok=True)

                if r_clip.returncode == 0 and clip_path.exists() and clip_path.stat().st_size > 1000:
                    bg_clip_paths.append(clip_path)
                else:
                    logger.warning(f"Composite seg {seg_i} falhou (code {r_clip.returncode}): {r_clip.stderr[-150:]}")

            if bg_clip_paths:
                clips_txt = tmp / "bg_clips.txt"
                clips_txt.write_text(
                    "\n".join(f"file '{p.as_posix()}'" for p in bg_clip_paths),
                    encoding="utf-8",
                )
                r_concat = subprocess.run([
                    ffmpeg, "-y",
                    "-f", "concat", "-safe", "0", "-i", str(clips_txt),
                    "-c", "copy", "-movflags", "+faststart",
                    str(video_only),
                ], capture_output=True, text=True, timeout=300)
                if r_concat.returncode != 0 or not video_only.exists() or video_only.stat().st_size < 5000:
                    logger.warning(f"Composite concat falhou (code {r_concat.returncode}), usando gradiente...")
                    use_bg_video = False
            else:
                logger.warning("Nenhum clip composite gerado, usando gradiente...")
                use_bg_video = False

        if not use_bg_video:
            # ── Modo gradiente: gera JPEGs + 1 único processo FFmpeg ───────
            logger.info(f"Gerando frames (PIL)... {len(segments)} segmentos | dur={dur:.1f}s")
            lines: list[str] = []
            last_img: str | None = None

            for seg_i, seg in enumerate(segments):
                palette_idx = seg_i % len(_PALETTES)
                seg_dur     = max(seg["end"] - seg["start"], 0.1)

                img = _make_frame(
                    seg["text"], seg_i, len(segments), palette_idx,
                    0.5, caption_style, seg_i, len(segments), visual_effects,
                ).convert("RGB")

                img_path = tmp / f"seg_{seg_i:04d}.jpg"
                img.save(str(img_path), "JPEG", quality=85)

                lines.append(f"file '{img_path.as_posix()}'")
                lines.append(f"duration {round(seg_dur, 4)}")
                last_img = img_path.as_posix()

            if not last_img:
                raise RuntimeError("Nenhum frame gerado para o gradiente")

            # Repete o último frame (exigido pelo concat demuxer)
            lines.append(f"file '{last_img}'")

            list_path = tmp / "clips.txt"
            list_path.write_text("\n".join(lines), encoding="utf-8")

            logger.info("Renderizando vídeo...")
            r = subprocess.run([
                ffmpeg, "-y",
                "-f", "concat", "-safe", "0", "-i", str(list_path),
                "-vf", f"fps={FPS},scale={WIDTH}:{HEIGHT}",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
                "-threads", "1",
                "-pix_fmt", "yuv420p", "-an",
                str(video_only),
            ], capture_output=True, encoding="utf-8", errors="replace", timeout=300)

            if r.returncode != 0:
                err = r.stderr
                diag = (err[:800] + "\n...\n" + err[-800:]) if len(err) > 1600 else err
                raise RuntimeError(f"Erro FFmpeg gradiente (code {r.returncode}):\n{diag}")

            if not video_only.exists() or video_only.stat().st_size < 5000:
                raise RuntimeError("Vídeo gradiente gerado está vazio ou corrompido")

        # ── 3. Música ─────────────────────────────────────────────────────
        music_path = None
        if custom_music_path and Path(custom_music_path).exists():
            music_path = custom_music_path   # usa música do usuário
        elif add_music:
            music_path = tmp / "music.aac"
            music_path = _generate_ambient_music(music_path, dur, ffmpeg)
            if not music_path:
                logger.warning("Música ambiente falhou — continuando sem música")

        # ── 4. Mixar áudio ────────────────────────────────────────────────
        has_voice = bool(audio_path and Path(audio_path).exists())
        has_music = bool(music_path and Path(music_path).exists())
        logger.info(f"Áudio: voz={has_voice} música={has_music}")

        if has_voice and has_music:
            logger.info("Mixando voz + música...")
            # [voc] e [mus] são labels de áudio; evita conflito com label [v] de vídeo
            cmd_mix = [
                ffmpeg, "-y",
                "-i", str(video_only), "-i", str(audio_path), "-i", str(music_path),
                "-filter_complex",
                f"[1:a]volume=1.0[voc];[2:a]volume={music_volume:.2f}[mus];[voc][mus]amix=inputs=2:duration=first:dropout_transition=3[aout]",
                "-map", "0:v:0", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                "-ar", "44100", "-ac", "2",
                "-shortest", "-movflags", "+faststart", str(out_path),
            ]
        elif has_voice:
            logger.info("Mixando voz (sem música)...")
            cmd_mix = [
                ffmpeg, "-y",
                "-i", str(video_only), "-i", str(audio_path),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                "-ar", "44100", "-ac", "2",
                "-shortest", "-movflags", "+faststart", str(out_path),
            ]
        elif has_music:
            logger.info("Mixando música ambiente (sem voz)...")
            cmd_mix = [
                ffmpeg, "-y",
                "-i", str(video_only), "-i", str(music_path),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "96k",
                "-ar", "44100", "-ac", "2",
                "-shortest", "-movflags", "+faststart", str(out_path),
            ]
        else:
            logger.warning("Sem voz e sem música — adicionando faixa silenciosa")
            cmd_mix = [
                ffmpeg, "-y",
                "-i", str(video_only),
                "-f", "lavfi", "-i", "aevalsrc=0:s=44100",
                "-t", str(dur + 1),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "96k",
                "-movflags", "+faststart", str(out_path),
            ]

        r2 = subprocess.run(cmd_mix, capture_output=True, text=True, timeout=300)
        if r2.stderr:
            logger.info(f"Mix ffmpeg: {r2.stderr[-400:]}")
        if r2.returncode != 0:
            logger.warning(f"Mix falhou (code {r2.returncode}) — tentando fallback silencioso")
            r_silent = subprocess.run([
                ffmpeg, "-y",
                "-i", str(video_only),
                "-f", "lavfi", "-i", "aevalsrc=0:s=44100",
                "-t", str(dur + 1),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "96k",
                "-movflags", "+faststart", str(out_path),
            ], capture_output=True, text=True, timeout=120)
            if r_silent.returncode != 0:
                shutil.copy2(video_only, out_path)
        elif has_voice:
            # Verifica se o áudio foi realmente gravado no arquivo de saída
            r_probe = subprocess.run([
                ffmpeg, "-i", str(out_path),
            ], capture_output=True, text=True, timeout=10)
            probe_out = r_probe.stderr
            if "Audio:" not in probe_out:
                logger.error(f"Mix reportou sucesso mas saída não tem áudio! Remixando sem filter_complex...")
                r_plain = subprocess.run([
                    ffmpeg, "-y",
                    "-i", str(video_only), "-i", str(audio_path),
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                    "-ar", "44100", "-ac", "2",
                    "-shortest", "-movflags", "+faststart", str(out_path),
                ], capture_output=True, text=True, timeout=300)
                if r_plain.returncode != 0:
                    logger.error(f"Remix também falhou: {r_plain.stderr[-300:]}")
            else:
                logger.info("Áudio verificado no arquivo de saída ✓")

    kb = out_path.stat().st_size // 1024
    logger.info(f"Vídeo pronto: {out_path.name} ({kb} KB)")
    return out_path
