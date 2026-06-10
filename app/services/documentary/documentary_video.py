"""
Montagem do documentário 16:9 (YouTube) a partir dos CLIPES/FOTOS do usuário.

Diferença central vs longform_video: a fonte de b-roll NÃO é stock (Pexels/Pixabay/IA) —
são os arquivos que o usuário subiu, usados na ordem. Todo o resto (lower-third, mix de
áudio, concat) reaproveita os helpers do longform; o grade quente é inline (sem depender
de _color_grade_filter, que pode nem existir mais em video_editor).

Pipeline:
  1. (orquestrador) roteiro reflexivo → TTS → narração .mp3
  2. distribui os N clipes ao longo da duração da narração (1 clipe por "slot")
  3. por slot: normaliza p/ 1920x1080 (foto = Ken Burns, vídeo = scale+crop) + lower-third
  4. concat → mix narração + música → grade quente filmico
"""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

# Threads do x264 nos encodes. NUNCA deixar em auto: em container (Railway) o
# ffmpeg enxerga os núcleos do HOST (32+), dispara threads demais e morre por
# RAM em frame=0 (slots todos falham). Local pode subir via FFMPEG_THREADS.
_ENC_THREADS = os.getenv("FFMPEG_THREADS", "2")

# Pré-escala do Ken Burns: 1.5× cobre o zoom máx (1.30) sem perda — janela no
# zoom máximo = 2880/1.3 ≈ 2215px > 1920. (2× era desperdício e estourava RAM
# em container com foto de celular grande.)
_PRESCALE = 1.5

# Dieta de memória nos encodes (sem perda visual relevante em crf 18):
# lookahead curto + 1 ref + filtros sem threads paralelas de buffer.
_ENC_OPTS = ["-x264-params", "rc-lookahead=12:ref=1",
             "-filter_complex_threads", "1"]

W, H = 1920, 1080
FPS = 30
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
_MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right"]

# Ritmo: vídeo (movimento) fica mais tempo na tela que foto (imagem parada).
VIDEO_WEIGHT = 2.0
PHOTO_WEIGHT = 1.0

# Crossfade entre clipes (dissolve, não corte seco). Os slots são ESTENDIDOS
# nesse valor p/ a sobreposição não roubar tempo da narração.
XFADE_D = 0.45

# Escala com lanczos (nítido) + conversão de range explícita: foto JPEG entra
# full-range (yuvj420p) e vira limited corretamente, sem clipar highlights.
_SCALE_FLAGS = "flags=lanczos:in_range=auto:out_range=limited"
# Nitidez leve pós-upscale (footage WhatsApp/baixa-res fica "macia" ao esticar).
_SHARPEN = "unsharp=5:5:0.5:5:5:0.0"


def _grade_for(luma: float) -> str:
    """
    Grade quente/fílmico ADAPTATIVO: a força do levante de sombras vem da luma
    média do PRÓPRIO clipe (escuro → levanta mais; claro → quase nada). As curves
    têm "ombro" (0.85→ 1/0.97) que PINA os highlights — janela/luz não estoura
    por causa do grade.
    """
    t = max(0.0, min(1.0, (150.0 - luma) / 100.0))   # 1 = escuro … 0 = claro
    bright = 0.07 * t
    gamma = 1.0 + 0.12 * t
    return (
        f"eq=contrast=1.03:brightness={bright:.3f}:saturation=1.05:gamma={gamma:.2f},"
        "curves=r='0/0.04 0.5/0.56 0.85/0.88 1/0.97'"
        ":g='0/0.03 0.5/0.52 0.85/0.86 1/0.96'"
        ":b='0/0.03 0.5/0.49 0.85/0.83 1/0.94'"
    )


def _clip_luma(src: Path, idx: int, tmp_dir: Path, ffmpeg: str) -> float:
    """Luma média (0-255) de um quadro pequeno do clipe — o 'fotômetro' do grade."""
    jpg = tmp_dir / f"doc_luma_{idx}.jpg"
    pre = [] if _is_image(src) else ["-ss", "1.0"]
    subprocess.run([ffmpeg, "-y", *pre, "-i", str(src), "-frames:v", "1",
                    "-vf", "scale=160:-2", str(jpg)],
                   capture_output=True, text=True, timeout=60)
    if not jpg.exists() and pre:
        subprocess.run([ffmpeg, "-y", "-i", str(src), "-frames:v", "1",
                        "-vf", "scale=160:-2", str(jpg)],
                       capture_output=True, text=True, timeout=60)
    try:
        from PIL import Image, ImageStat
        return float(ImageStat.Stat(Image.open(jpg).convert("L")).mean[0])
    except Exception:
        return 120.0


def _is_image(p: Path) -> bool:
    return p.suffix.lower() in _IMAGE_EXTS


def _plan_slots(clips: list, duration: float) -> list[float]:
    """
    Duração de tela de CADA item (vídeo ganha mais tempo que foto), somando à
    narração inteira. Se houver itens demais p/ a narração, usa só os primeiros
    (o resto fica para outra montagem).
    """
    if not clips or duration <= 0:
        return []
    # Limita o nº de itens p/ não ficar curto demais (média ≥ ~2.5s por item).
    max_usable = max(1, int(duration // 2.5))
    used = clips[:max_usable]
    # Peso: vídeo ganha mais tempo de tela que foto (movimento > imagem parada).
    weights = [VIDEO_WEIGHT if not _is_image(Path(c)) else PHOTO_WEIGHT for c in used]
    total_w = sum(weights) or 1.0
    # Distribui a duração total proporcional aos pesos (soma == duration → narração inteira).
    return [duration * (w / total_w) for w in weights]


# Quanto MAIS de zoom por tipo de plano (plano amplo/distante precisa de mais
# movimento p/ não parecer parado; close já tem detalhe, movimento sutil).
def _zoom_max(shot: str) -> float:
    return {"amplo": 1.30, "medio": 1.16, "close": 1.08}.get(shot, 1.18)


def _ease(frames: int) -> str:
    """Progresso 0→1 com easing (smoothstep): o movimento acelera e ASSENTA,
    em vez do deslizar linear de esteira (que entrega 'slideshow')."""
    p = f"min(on/{frames}\\,1)"
    return f"(3*pow({p}\\,2)-2*pow({p}\\,3))"


def _aim(fx: float, fy: float) -> tuple[str, str]:
    """Expressões x/y de zoompan que CENTRAM a janela no alvo (fx,fy) conforme
    o zoom cresce (em zoom=1 a janela é o quadro inteiro — clamp resolve)."""
    x = f"max(0\\,min(iw-iw/zoom\\,{fx:.4f}*iw-iw/zoom/2))"
    y = f"max(0\\,min(ih-ih/zoom\\,{fy:.4f}*ih-ih/zoom/2))"
    return x, y


def _motion_filter(slot_dur: float, shot: str, idx: int,
                   face: tuple | None = None) -> str:
    """Movimento de câmera p/ FOTO: alterna push-in / pull-out / pan ← / pan →.
    Com `face` (alvo 0-1), o zoom MIRA o rosto (pan vira zoom no rosto);
    close não ganha pan (cortaria rosto); pan usa zoom fixo moderado."""
    frames = max(1, int(round(slot_dur * FPS)))
    e = _ease(frames)
    zmax = _zoom_max(shot)
    kind = _MOTIONS[idx % len(_MOTIONS)]
    if (face or shot == "close") and kind.startswith("pan"):
        kind = "zoom_in" if idx % 2 == 0 else "zoom_out"

    if face:
        cx, cy = _aim(face[0], face[1])
    else:
        cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if kind == "zoom_in":
        z, x, y = f"1+{zmax - 1.0:.3f}*{e}", cx, cy
    elif kind == "zoom_out":
        z, x, y = f"{zmax:.3f}-{zmax - 1.0:.3f}*{e}", cx, cy
    elif kind == "pan_right":
        z, x, y = "1.12", f"(iw-iw/zoom)*{e}", cy
    else:  # pan_left
        z, x, y = "1.12", f"(iw-iw/zoom)*(1-{e})", cy
    return f"zoompan=z='{z}':d={frames + 2}:x='{x}':y='{y}':s={W}x{H}:fps={FPS}"


def _face_in_canvas(face: tuple | None, src: Path) -> tuple | None:
    """
    Converte a posição do rosto (normalizada na MÍDIA ORIGINAL, vinda da visão)
    p/ o canvas do slot. Foto: remapeia exato pelo crop central 16:9. Vídeo:
    o quadro entra inteiro (blur-fill), mas centralizado — puxa o alvo suavemente
    p/ o centro (aproximação segura p/ vertical).
    """
    if not face:
        return None
    fx, fy = float(face[0]), float(face[1])
    if _is_image(src):
        try:
            from PIL import Image
            w0, h0 = Image.open(src).size   # só lê o header — barato
            ar, target = w0 / h0, W / H
            if ar > target:      # corta laterais
                cw = h0 * target
                fx = (fx * w0 - (w0 - cw) / 2) / cw
            elif ar < target:    # corta topo/fundo
                ch = w0 / target
                fy = (fy * h0 - (h0 - ch) / 2) / ch
        except Exception:
            pass
    else:
        fx = 0.5 + (fx - 0.5) * 0.6
        fy = 0.5 + (fy - 0.5) * 0.6
    return (min(0.95, max(0.05, fx)), min(0.95, max(0.05, fy)))


def _normalize_slot(
    src: Path, slot_dur: float, idx: int, tmp_dir: Path, ffmpeg: str,
    shot: str = "amplo", grade: str = "",
    cap_png: Path | None = None, cap_delay: float = 0.0,
    title_png: Path | None = None, title_show: float = 0.0,
    ass_path: Path | None = None, face: tuple | None = None,
) -> Path | None:
    """
    Renderiza o slot COMPLETO em UMA passada (1 encode): normalização 16:9 +
    movimento + nitidez + grade adaptativo + legenda + cartão de título.
    `face` (0-1, já no canvas) faz o movimento MIRAR o sujeito, não o centro.
    Legenda: `ass_path` (karaokê, preferida) OU `cap_png` (estática, fallback).
    Antes eram 2-3 re-encodes ultrafast em cascata → perda geracional visível;
    agora o encode do slot é o encode FINAL (concat e mix são -c copy).
    """
    out = tmp_dir / f"doc_clip_{idx}.mp4"
    grade_f = f"{grade}," if grade else ""
    subs_f = ""
    if ass_path is not None and ass_path.exists():
        from app.services.documentary.subtitles import subtitles_filter
        subs_f = f"{subtitles_filter(ass_path)},"
        cap_png = None   # karaokê substitui a legenda estática

    if _is_image(src):
        # Ken Burns/pan por zoompan com easing. Pré-escala 2× lanczos p/ o zoom
        # não serrilhar; range full→limited explícito (foto JPEG).
        pw, ph = int(W * _PRESCALE), int(H * _PRESCALE)
        chain = (
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase:{_SCALE_FLAGS},"
            f"crop={W}:{H},scale={pw}:{ph}:flags=lanczos,"
            f"{_motion_filter(slot_dur, shot, idx, face=face)},setsar=1,"
            f"{_SHARPEN},{grade_f}{subs_f}setpts=PTS-STARTPTS[base]"
        )
        inputs = [ffmpeg, "-y", "-loop", "1", "-i", str(src)]
    else:
        # Vídeo do usuário: fundo desfocado preenche laterais (vertical entra
        # inteiro), tpad congela último quadro se curto, amplo ganha push-in c/ easing.
        pushin = ""
        if shot == "amplo":
            frames = max(1, int(round(slot_dur * FPS)))
            if face:
                px, py = _aim(face[0], face[1])
            else:
                px, py = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
            pushin = (f"zoompan=z='1+0.18*{_ease(frames)}':d=1:"
                      f"x='{px}':y='{py}':s={W}x{H}:fps={FPS},")
        chain = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase:{_SCALE_FLAGS},"
            f"crop={W}:{H},boxblur=20:2,eq=brightness=-0.06[bgb];"
            f"[fg]scale={W}:{H}:force_original_aspect_ratio=decrease:{_SCALE_FLAGS}[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,"
            f"tpad=stop_mode=clone:stop_duration={slot_dur:.3f},"
            f"fps={FPS},{pushin}{_SHARPEN},{grade_f}{subs_f}setpts=PTS-STARTPTS[base]"
        )
        inputs = [ffmpeg, "-y", "-t", f"{slot_dur:.3f}", "-i", str(src)]

    # Overlays opcionais no MESMO grafo (legenda depois do grade = cor do texto pura)
    label, n, parts = "[base]", 1, [chain]
    if cap_png and cap_png.exists():
        show = f":enable='gte(t,{cap_delay:.2f})'" if cap_delay > 0 else ""
        parts.append(f"[{n}:v]format=rgba[cap];{label}[cap]overlay=0:0{show}[c{n}]")
        label = f"[c{n}]"
        inputs += ["-loop", "1", "-i", str(cap_png)]
        n += 1
    if title_png and title_png.exists() and title_show > 0:
        fo = min(0.5, title_show / 3)
        parts.append(
            f"[{n}:v]format=rgba,fade=t=in:st=0:d=0.35:alpha=1,"
            f"fade=t=out:st={title_show - fo:.2f}:d={fo:.2f}:alpha=1[ttl];"
            f"{label}[ttl]overlay=0:0:enable='lte(t,{title_show:.2f})'[t{n}]"
        )
        label = f"[t{n}]"
        inputs += ["-loop", "1", "-i", str(title_png)]
        n += 1
    parts.append(f"{label}format=yuv420p[v]")

    r = subprocess.run(inputs + [
        "-filter_complex", ";".join(parts), "-map", "[v]", "-t", f"{slot_dur:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-threads", _ENC_THREADS,
        *_ENC_OPTS, "-an", str(out),
    ], capture_output=True, text=True, timeout=300)
    if r.returncode != 0 or not out.exists():
        logger.warning(f"[Doc] Slot {idx} falhou (rc={r.returncode}): {r.stderr[-400:]}")
        return None
    return out


def _slot_audio(src: Path, slot_dur: float, idx: int, tmp_dir: Path, ffmpeg: str) -> Path:
    """
    Faixa de áudio do slot (estéreo 44100, exatamente slot_dur):
    vídeo → áudio do clipe aparado no slot e preenchido com silêncio se curto;
    foto / vídeo sem áudio → silêncio.
    """
    out = tmp_dir / f"doc_amb_{idx}.wav"
    silence = [
        ffmpeg, "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-t", f"{slot_dur:.3f}", "-c:a", "pcm_s16le", str(out),
    ]
    if _is_image(src):
        subprocess.run(silence, capture_output=True, text=True, timeout=60)
        return out

    r = subprocess.run([
        ffmpeg, "-y", "-t", f"{slot_dur:.3f}", "-i", str(src),
        "-vn", "-af", "aresample=44100,apad", "-t", f"{slot_dur:.3f}",
        "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(out),
    ], capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not out.exists() or out.stat().st_size < 1000:
        # vídeo sem trilha de áudio (ou falha) → silêncio
        subprocess.run(silence, capture_output=True, text=True, timeout=60)
    return out


def _mix_with_ambient(
    video_only: Path, narration: Path, ambient_wav: Path | None,
    music_path: Path | None, music_volume: float, ambient_volume: float,
    out_path: Path, ffmpeg: str,
) -> None:
    """
    Mixa narração (sempre limpa, por cima) + ambiente (baixo) + música com
    DUCKING: a trilha abaixa sozinha enquanto a narração fala e volta nos
    respiros (sidechaincompress guiado pela voz).
    """
    has_music = bool(music_path and Path(music_path).exists())
    inputs: list = [video_only, narration]
    # com música, a voz vira também o sinal de sidechain (asplit)
    filters = ["[1:a]volume=1.0,asplit=2[voc][sc]" if has_music
               else "[1:a]volume=1.0[voc]"]
    labels = ["[voc]"]
    idx = 2
    if ambient_wav and Path(ambient_wav).exists():
        inputs.append(ambient_wav)
        filters.append(f"[{idx}:a]volume={ambient_volume:.2f}[amb]")
        labels.append("[amb]")
        idx += 1
    if has_music:
        inputs.append(music_path)
        filters.append(f"[{idx}:a]volume={music_volume:.2f}[mus]")
        filters.append("[mus][sc]sidechaincompress="
                       "threshold=0.015:ratio=10:attack=120:release=600[duck]")
        labels.append("[duck]")

    fc = (
        ";".join(filters) + ";" + "".join(labels)
        + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,"
        "alimiter=limit=0.95[aout]"
    )
    cmd = [ffmpeg, "-y"]
    for ip in inputs:
        cmd += ["-i", str(ip)]
    cmd += [
        "-filter_complex", fc, "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
        "-shortest", "-movflags", "+faststart", str(out_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=400)
    if r.returncode != 0:
        logger.warning(f"[Doc] mix com ambiente falhou: {r.stderr[-200:]} — sem ambiente")
        from app.services.longform.longform_video import _mix_audio
        _mix_audio(video_only, narration, music_path, music_volume, out_path, ffmpeg)


def _xfade_join(clips: list[Path], durs: list[float], out: Path, ffmpeg: str) -> bool:
    """
    Junta os slots com DISSOLVE (xfade) em vez de corte seco. Os offsets saem
    das durações reais: cada fade começa XFADE_D antes do fim do acumulado.
    Retorna False em falha (caller cai no concat de corte seco).
    """
    if len(clips) == 1:
        import shutil
        shutil.copy2(clips[0], out)
        return out.exists()

    cmd = [ffmpeg, "-y"]
    for c in clips:
        cmd += ["-i", str(c)]
    parts, label, acc = [], "[0:v]", durs[0]
    for k in range(1, len(clips)):
        off = max(0.0, acc - XFADE_D)
        nl = f"[x{k}]"
        parts.append(f"{label}[{k}:v]xfade=transition=fade:"
                     f"duration={XFADE_D:.2f}:offset={off:.3f}{nl}")
        label, acc = nl, off + durs[k]
    parts.append(f"{label}format=yuv420p[v]")

    r = subprocess.run(cmd + [
        "-filter_complex", ";".join(parts), "-map", "[v]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-threads", _ENC_THREADS,
        *_ENC_OPTS, "-an", str(out),
    ], capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not out.exists() or out.stat().st_size < 10_000:
        logger.warning(f"[Doc] xfade falhou (rc={r.returncode}): {r.stderr[-300:]} — corte seco")
        return False
    return True


def _acrossfade_join(parts_wav: list[Path], out: Path, ffmpeg: str) -> bool:
    """Junta as faixas de ambiente com acrossfade (mesma duração do xfade do
    vídeo) — o som acompanha o dissolve. False em falha (caller usa concat)."""
    if len(parts_wav) == 1:
        import shutil
        shutil.copy2(parts_wav[0], out)
        return out.exists()

    cmd = [ffmpeg, "-y"]
    for p in parts_wav:
        cmd += ["-i", str(p)]
    parts, label = [], "[0:a]"
    for k in range(1, len(parts_wav)):
        nl = f"[a{k}]"
        parts.append(f"{label}[{k}:a]acrossfade=d={XFADE_D:.2f}:c1=tri:c2=tri{nl}")
        label = nl

    r = subprocess.run(cmd + [
        "-filter_complex", ";".join(parts), "-map", label,
        "-c:a", "pcm_s16le", str(out),
    ], capture_output=True, text=True, timeout=300)
    if r.returncode != 0 or not out.exists():
        logger.warning(f"[Doc] acrossfade falhou: {r.stderr[-160:]}")
        return False
    return True


def _slow_narration(mp3_path: Path, factor: float, ffmpeg: str) -> Path:
    """Desacelera a narração por `factor` (atempo). 1.0 = sem mudança. Mantém o pitch."""
    factor = max(0.5, min(float(factor), 1.0))
    if factor >= 0.995:
        return mp3_path
    out = mp3_path.with_name(mp3_path.stem + "_paced.mp3")
    r = subprocess.run([
        ffmpeg, "-y", "-i", str(mp3_path), "-filter:a", f"atempo={factor:.3f}",
        "-c:a", "libmp3lame", "-q:a", "2", str(out),
    ], capture_output=True, text=True, timeout=180)
    if r.returncode == 0 and out.exists() and out.stat().st_size > 1000:
        return out
    logger.warning(f"[Doc] atempo falhou: {r.stderr[-160:]} — mantém ritmo original")
    return mp3_path


# Palavras sem peso p/ escolha da keyword da legenda (não destacar artigo/preposição).
_STOPWORDS = {
    "para", "pela", "pelo", "pelas", "pelos", "como", "mais", "menos", "muito",
    "muita", "esse", "essa", "este", "esta", "isso", "isto", "aquele", "aquela",
    "quando", "onde", "entre", "sobre", "depois", "antes", "ainda", "também",
    "porque", "então", "cada", "todo", "toda", "todos", "todas", "gente",
    "estava", "estavam", "foram", "sendo", "tinha", "tinham", "pode", "podem",
}


def _pick_keyword(words: list[str]) -> str:
    """A palavra mais 'forte' do trecho (longa e que não é conectivo) p/ destacar."""
    best = ""
    for w in words:
        clean = w.strip(".,;:!?…\"'()").lower()
        if len(clean) >= 5 and clean not in _STOPWORDS and len(clean) > len(best):
            best = clean
    return best


def _render_doc_caption(text: str, out_path: Path) -> None:
    """
    Legenda estilo documentário (redesenho): SEM faixa de tela inteira e SEM barra
    amarela — texto bold centralizado embaixo, gradiente suave só atrás do texto,
    e a palavra-chave do trecho destacada em âmbar.
    """
    from PIL import Image, ImageDraw
    import textwrap

    from app.services.video_editor import _get_font

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    display = text.strip()
    if len(display) > 110:
        display = display[:107] + "..."

    font = _get_font(48, "body")
    lines = textwrap.wrap(display, width=52)[:2]
    if not lines:
        img.save(str(out_path), "PNG", compress_level=1)
        return
    keyword = _pick_keyword(display.split())

    line_h = 62
    text_h = line_h * len(lines)
    base_y = H - text_h - 88

    # Gradiente vertical suave (transparente → escuro) só na zona do texto,
    # p/ legibilidade sobre footage clara sem parecer "tarja".
    grad_top = base_y - 50
    for gy in range(grad_top, H):
        alpha = int(120 * (gy - grad_top) / max(1, H - grad_top))
        draw.line([(0, gy), (W, gy)], fill=(0, 0, 0, alpha))

    def _w(s: str) -> int:
        try:
            return int(draw.textlength(s, font=font))
        except Exception:
            return len(s) * 24

    y = base_y
    for line in lines:
        words = line.split()
        space_w = _w(" ")
        total_w = sum(_w(w) for w in words) + space_w * max(0, len(words) - 1)
        x = (W - total_w) // 2
        for w in words:
            is_kw = keyword and w.strip(".,;:!?…\"'()").lower() == keyword
            color = (255, 200, 90) if is_kw else (248, 248, 248)
            draw.text((x + 2, y + 3), w, font=font, fill=(0, 0, 0, 210))
            draw.text((x, y), w, font=font, fill=color)
            x += _w(w) + space_w
        y += line_h

    img.save(str(out_path), "PNG", compress_level=1)


def _render_title_card(title: str, out_path: Path) -> None:
    """
    Cartão de título (hook de abertura): quadro RGBA com leve escurecimento de tela
    inteira + título grande centralizado + linha fina. É sobreposto ao 1º clipe com
    fade, então a footage do usuário continua viva atrás.
    """
    from PIL import Image, ImageDraw
    import textwrap

    from app.services.video_editor import _get_font

    img = Image.new("RGBA", (W, H), (0, 0, 0, 110))
    draw = ImageDraw.Draw(img)

    display = title.strip().upper()
    if len(display) > 70:
        display = display[:67] + "..."
    font = _get_font(96, "impact")
    lines = textwrap.wrap(display, width=24)[:2]
    line_h = 116
    block_h = line_h * len(lines)
    y = (H - block_h) // 2 - 40

    for line in lines:
        try:
            tw = int(draw.textlength(line, font=font))
        except Exception:
            tw = len(line) * 50
        x = (W - tw) // 2
        draw.text((x + 3, y + 4), line, font=font, fill=(0, 0, 0, 230))
        draw.text((x, y), line, font=font, fill=(250, 248, 242))
        y += line_h

    # Linha fina de assinatura sob o título (branco quente, não amarelo)
    ln_w = 260
    draw.rectangle([((W - ln_w) // 2, y + 18), ((W + ln_w) // 2, y + 22)],
                   fill=(250, 248, 242, 220))

    img.save(str(out_path), "PNG", compress_level=1)


def _split_caption_text(narration: str, slots: list[float]) -> list[str]:
    """Divide a narração em trechos PROPORCIONAIS à duração de cada slot (1 por slot)."""
    n = len(slots)
    words = narration.split()
    if not words or n <= 0:
        return [""] * max(n, 0)
    total = sum(slots) or 1.0
    chunks, idx = [], 0
    for k, sd in enumerate(slots):
        if k == n - 1:
            chunks.append(" ".join(words[idx:]).strip())
        else:
            cnt = max(1, round(len(words) * sd / total))
            chunks.append(" ".join(words[idx:idx + cnt]).strip())
            idx += cnt
    return chunks


def create_documentary_video(
    clips: list[Path],
    narration_text: str,
    audio_path: Path,
    output_path: Path,
    tmp_dir: Path,
    ffmpeg: str,
    music_path: Path | None = None,
    music_mood: str = "",
    music_volume: float = 0.18,
    captions: bool = True,
    warm_grade: bool = True,
    ambient: bool = True,
    ambient_volume: float = 0.22,
    clip_shots: list | None = None,
    clip_faces: list | None = None,
    title: str = "",
) -> Path | None:
    """
    Monta o documentário 16:9. Pressupõe que `audio_path` (narração) já existe.
    `clips` = caminhos dos arquivos do usuário (fotos e/ou vídeos), na ordem desejada.
    Retorna o Path do MP4 final ou None em falha.
    """
    from app.services.tts import get_audio_duration

    tmp_dir.mkdir(parents=True, exist_ok=True)
    clips = [Path(c) for c in clips if Path(c).exists()]
    if not clips:
        logger.error("[Doc] Nenhum clipe válido fornecido")
        return None

    try:
        duration = get_audio_duration(audio_path)
    except Exception:
        duration = len(narration_text.split()) / 2.4
    if duration <= 0:
        logger.error("[Doc] Narração sem duração")
        return None

    base = _plan_slots(clips, duration)
    used = len(base)
    clips = clips[:used]
    # Slots ESTENDIDOS em XFADE_D (exceto o último): a sobreposição do dissolve
    # devolve o tempo extra e o total visível continua == narração. `starts` é o
    # início REAL de cada clipe na linha do tempo final (cumsum da base) — é a
    # âncora das legendas karaokê (na zona de overlap os dois clipes queimam
    # eventos idênticos, então o blend é invisível).
    slots = [b + (XFADE_D if used > 1 and i < used - 1 else 0.0)
             for i, b in enumerate(base)]
    starts = [sum(base[:i]) for i in range(used)]
    logger.info(f"[Doc] {used} itens (narração {duration:.1f}s); "
                f"durações {[round(s, 1) for s in slots]}")
    caps = _split_caption_text(narration_text, base) if captions else [""] * used

    # ── Karaokê: timestamps por palavra da narração REAL (Groq Whisper) ──────
    # Se funcionar, a legenda vira .ass palavra-a-palavra; senão, PNG estático.
    karaoke_words: list = []
    if captions:
        try:
            from app.services.whisper_timing import get_word_timings
            karaoke_words = get_word_timings(audio_path) or []
        except Exception as exc:
            logger.warning(f"[Doc] karaokê indisponível ({exc}) — legenda estática")
        if karaoke_words:
            logger.info(f"[Doc] Legenda karaokê: {len(karaoke_words)} palavras")

    # ── Cartão de título (PNG; entra no passe único do 1º slot) ─────────────
    title_png, title_show = None, 0.0
    if title.strip():
        title_png = tmp_dir / "doc_title.png"
        try:
            _render_title_card(title, title_png)
            title_show = min(2.7, slots[0] * 0.8)
        except Exception as exc:
            logger.warning(f"[Doc] cartão de título falhou: {exc}")
            title_png = None

    # ── Renderiza cada slot em 1 passada (+ áudio ambiente alinhado) ─────────
    final_clips: list[Path] = []
    rendered_durs: list[float] = []
    ambient_parts: list[Path] = []
    for i, src in enumerate(clips):
        sd = slots[i]
        shot = (clip_shots[i] if clip_shots and i < len(clip_shots) else "amplo") or "amplo"
        face = _face_in_canvas(
            clip_faces[i] if clip_faces and i < len(clip_faces) else None, src)
        grade = _grade_for(_clip_luma(src, i, tmp_dir, ffmpeg)) if warm_grade else ""
        is_first = i == 0 and title_png is not None
        # No 1º slot a legenda espera o cartão de título sair de cena.
        cap_delay = (title_show + 0.2) if is_first else 0.0

        ass_path, cap_png = None, None
        if captions and karaoke_words:
            from app.services.documentary.subtitles import build_slot_ass
            ass_path = build_slot_ass(
                karaoke_words, starts[i], starts[i] + sd,
                tmp_dir / f"doc_sub_{i}.ass", min_start=cap_delay,
            )
        if captions and ass_path is None and caps[i].strip():
            cap_png = tmp_dir / f"doc_cap_{i}.png"
            try:
                _render_doc_caption(caps[i], cap_png)
            except Exception as exc:
                logger.warning(f"[Doc] legenda {i} falhou: {exc}")
                cap_png = None

        clip = _normalize_slot(
            src, sd, i, tmp_dir, ffmpeg, shot=shot, grade=grade,
            cap_png=cap_png, cap_delay=cap_delay,
            title_png=title_png if is_first else None,
            title_show=title_show,
            ass_path=ass_path, face=face,
        )
        if not clip:
            continue
        final_clips.append(clip)
        rendered_durs.append(sd)
        if ambient:
            ambient_parts.append(_slot_audio(src, sd, i, tmp_dir, ffmpeg))
        logger.info(f"[Doc] Slot {i + 1}/{used} ({sd:.1f}s) pronto")

    if not final_clips:
        logger.error("[Doc] Nenhum slot renderizado")
        return None

    # ── Junta os slots: DISSOLVE (xfade); fallback = corte seco (concat) ─────
    video_only = tmp_dir / "doc_video.mp4"
    if not _xfade_join(final_clips, rendered_durs, video_only, ffmpeg):
        list_txt = tmp_dir / "doc_list.txt"
        # Caminhos ABSOLUTOS: o concat demuxer resolve relativos à pasta do txt.
        list_txt.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in final_clips),
                            encoding="utf-8")
        subprocess.run([
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(list_txt),
            "-c", "copy", "-movflags", "+faststart", str(video_only),
        ], capture_output=True, text=True, timeout=300)
    if not video_only.exists():
        logger.error("[Doc] Junção dos slots falhou")
        return None

    # ── Trilha de ambiente (acrossfade acompanha o dissolve do vídeo) ────────
    ambient_wav = None
    if ambient and ambient_parts:
        ambient_wav = tmp_dir / "doc_ambient.wav"
        if not _acrossfade_join(ambient_parts, ambient_wav, ffmpeg):
            amb_list = tmp_dir / "doc_amb_list.txt"
            amb_list.write_text(
                "\n".join(f"file '{p.resolve().as_posix()}'" for p in ambient_parts),
                encoding="utf-8")
            subprocess.run([
                ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(amb_list),
                "-c:a", "pcm_s16le", str(ambient_wav),
            ], capture_output=True, text=True, timeout=180)
        if not ambient_wav.exists():
            ambient_wav = None

    # ── Trilha musical (preset de humor; nunca bloqueia a geração) ───────────
    if not music_path and music_mood:
        from app.services.documentary.music import pick_music
        music_path = pick_music(music_mood, duration, ffmpeg, tmp_dir)

    # ── Mix de áudio (narração limpa + ambiente + música com ducking) ────────
    if ambient_wav or (music_path and Path(music_path).exists()):
        _mix_with_ambient(video_only, audio_path, ambient_wav, music_path,
                          music_volume, ambient_volume, output_path, ffmpeg)
    else:
        from app.services.longform.longform_video import _mix_audio
        _mix_audio(video_only, audio_path, music_path, music_volume, output_path, ffmpeg)

    # (grade agora é aplicado por slot, adaptativo — sem re-encode final)
    if output_path.exists() and output_path.stat().st_size > 50_000:
        logger.info(f"[Doc] Documentário pronto: {output_path.name} "
                    f"({output_path.stat().st_size // 1024} KB)")
        return output_path
    logger.error("[Doc] Saída final inválida")
    return None


def _hook_score(p: dict | None) -> float:
    """Quão forte um clipe é como ABERTURA: rostos + plano fechado + movimento."""
    if not p:
        return 0.0
    s = 2.0 if p.get("faces") else 0.0
    s += {"close": 2.0, "medio": 1.0, "amplo": 0.0}.get(p.get("shot"), 0.0)
    if not p.get("is_image"):
        s += 0.5
    return s


def _reorder_for_hook(clips: list, perceptions: list):
    """Conservador: só leva o melhor plano p/ a frente se a abertura atual for FRACA
    (amplo, sem rostos) e houver um claramente melhor. Senão mantém a ordem (cronologia)."""
    if not perceptions or len(clips) < 2:
        return clips, perceptions
    best_i = max(range(len(perceptions)), key=lambda i: _hook_score(perceptions[i]))
    if best_i != 0 and _hook_score(perceptions[0]) < 2.0 \
            and _hook_score(perceptions[best_i]) >= _hook_score(perceptions[0]) + 1.5:
        order = [best_i] + [i for i in range(len(clips)) if i != best_i]
        clips = [clips[i] for i in order]
        perceptions = [perceptions[i] for i in order]
        logger.info(f"[Doc] Abertura promovida: clipe {best_i} → frente (hook mais forte)")
    return clips, perceptions


def generate_documentary(
    theme: str,
    clip_paths: list[Path | str],
    out_dir: Path,
    target_seconds: int = 60,
    mode: str = "vida",
    facts: str = "",
    special: str = "",
    special_audio: Path | str | None = None,
    pace: float = 0.90,
    voice: str = "masculina",
    narrator: str = "",
    voice_mode: str = "api",
    music_path: Path | None = None,
    music_mood: str = "",
    ambient: bool = True,
    narration_override: str | None = None,
    event_override: dict | None = None,
    perceptions_override: list | None = None,
) -> dict | None:
    """
    Orquestrador ponta a ponta: roteiro → TTS → montagem com os clipes do usuário.

    Retorna dict {video_path, title, description, narration, duration_words} ou None.
    Use `narration_override` para pular o LLM e narrar um texto seu.

    Fluxo em 2 passos (tela "O que eu entendi"): `perceptions_override` reaproveita
    a percepção já feita no /analyze (sem repagar visão), e `event_override` é o
    perfil CONFIRMADO/CORRIGIDO pelo usuário ({} = ele mandou ignorar o evento).
    """
    import time

    from app.services.audio_pipeline import generate_audio_for_video, resolve_voice_mode
    from app.services.documentary.documentary_script import (
        DocumentaryScript,
        generate_documentary_script,
    )
    from app.services.video_editor import _find_ffmpeg

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = _find_ffmpeg()
    vid = f"doc_{int(time.time())}"
    tmp_dir = out_dir / f"tmp_{vid}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    # ── 0. O Vídeo que Escuta: nota de voz → texto "o que foi especial" ──────
    special = (special or "").strip()
    if special_audio and not special:
        from app.services.documentary.listening import transcribe_voice_note
        special = transcribe_voice_note(special_audio)

    # ── 1. Percepção visual → reordena p/ abrir forte → roteiro fiel ──────────
    clip_list = [Path(c) for c in clip_paths]
    clip_shots = None
    clip_faces = None
    profile = None
    if narration_override and narration_override.strip():
        script = DocumentaryScript(theme=theme, title=theme, narration=narration_override.strip())
    else:
        from app.services.documentary.event_profile import (
            EventProfile, build_event_profile, event_block,
        )
        from app.services.documentary.vision import perceive_clips
        if perceptions_override is not None and len(perceptions_override) == len(clip_list):
            perceptions = perceptions_override
        else:
            perceptions = perceive_clips(clip_list, ffmpeg)
        clip_list, perceptions = _reorder_for_hook(clip_list, perceptions)
        clip_shots = [(p["shot"] if p else "amplo") for p in perceptions]
        clip_faces = [(p.get("face_pos") if p else None) for p in perceptions]
        media_descriptions = [p["desc"] for p in perceptions if p]
        if event_override is not None:
            # Veio da tela "O que eu entendi": {} = ignorar; campos = confirmado
            if any(str(v).strip() for v in event_override.values()):
                import dataclasses
                allowed = {f.name for f in dataclasses.fields(EventProfile)}
                profile = EventProfile(**{k: str(v).strip() for k, v in event_override.items()
                                          if k in allowed and v is not None})
                profile.confidence = "alta"   # confirmado por humano
        else:
            try:
                profile = build_event_profile(perceptions, clip_list, theme, facts=facts)
            except Exception as exc:
                logger.warning(f"[Doc] perfil de evento falhou: {exc}")
        script = generate_documentary_script(
            theme, target_seconds, mode=mode, facts=facts,
            media_descriptions=media_descriptions,
            event_block=event_block(profile),
            special=special,
        )

    # ── 2. Narração TTS ───────────────────────────────────────────────────────
    # Limpa o texto pré-TTS com o MESMO otimizador dos Shorts: o XTTS verbaliza
    # "..." e ponto final ("ponto ponto ponto") se receber texto cru. As LEGENDAS
    # continuam usando o texto original (script.narration), só o TTS é limpo.
    from app.services.script_optimizer import optimize as _optimize_script

    def _spoken(t: str) -> str:
        try:
            return _optimize_script(t).spoken or t
        except Exception:
            return t

    tts_script = _spoken(script.narration)
    tts_segments = (
        [{"text": _spoken(s["text"]), "tone": s.get("tone", "neutro")} for s in script.segments]
        if script.segments else None
    )

    audio_path = tmp_dir / f"{vid}.mp3"
    result = generate_audio_for_video(
        script=tts_script,
        output_mp3=audio_path,
        voice_mode=resolve_voice_mode(voice_mode),
        language="pt-BR",
        voice=voice,
        speed="normal",
        narrator=narrator,          # "" = honra o gênero em `voice` (sem sobrescrever)
        target_duration=target_seconds,
        ffmpeg=ffmpeg,
        segments=tts_segments,      # controle de tom por trecho (só modo local/XTTS)
    )
    if not (result and Path(result).exists()):
        logger.error("[Doc] TTS falhou")
        return None

    # Desacelera levemente a narração: fala mais calma (documentário) + alonga os
    # clipes p/ respirarem. pace=1.0 desliga; <1.0 = mais lento/calmo.
    narration = _slow_narration(Path(result), pace, ffmpeg)

    # ── 3. Montagem ───────────────────────────────────────────────────────────
    output_path = out_dir / f"{vid}.mp4"
    final = create_documentary_video(
        clips=clip_list,
        narration_text=script.narration,
        audio_path=narration,
        output_path=output_path,
        tmp_dir=tmp_dir,
        ffmpeg=ffmpeg,
        music_path=music_path,
        music_mood=music_mood,
        ambient=ambient,
        clip_shots=clip_shots,
        clip_faces=clip_faces,
        title=script.title or theme,
    )
    if not final:
        return None

    return {
        "video_path": str(final),
        "title": script.title,
        "description": script.description,
        "narration": script.narration,
        "word_count": script.word_count,
        "event": profile.as_dict() if profile else None,
        "special": special,
    }
