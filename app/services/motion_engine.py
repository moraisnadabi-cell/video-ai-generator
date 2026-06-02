"""
Motion Engine — movimento cinematográfico em cada cena (fim da imagem parada).

Gera expressões para o filtro ``zoompan`` do FFmpeg, transformando um frame
estático (gradiente PIL) num clip com movimento. Cada segmento recebe um tipo
de movimento e segmentos consecutivos nunca repetem o mesmo, criando ritmo
visual (zoom in/out, pan nas 4 direções, push cinematográfico).

As expressões são independentes da duração: o movimento sempre começa e termina
nos mesmos extremos (z_start→z_end), qualquer que seja o tempo da cena.

Uso:
    from app.services.motion_engine import pick_motion, zoompan_filter
    motion = pick_motion(seg_idx, prev_motion)
    vf = zoompan_filter(motion, dur_frames, width, height, fps)
"""
from __future__ import annotations

import os

# Ordem de rotação dos movimentos — dá variedade previsível e equilibrada.
MOTIONS = (
    "zoom_in",
    "pan_right",
    "zoom_out",
    "pan_up",
    "push",
    "pan_left",
    "zoom_in",
    "pan_down",
)

# Intensidades (fração de zoom). 0.12 = 12% de aproximação ao longo da cena.
_ZOOM_AMT = 0.12
_PUSH_AMT = 0.18
_PAN_ZOOM = 1.12   # zoom fixo durante pans (cria margem para deslocar)


def motion_enabled() -> bool:
    """ENABLE_MOTION=0 desliga o motion engine (volta ao frame estático)."""
    return os.getenv("ENABLE_MOTION", "1").strip().lower() not in ("0", "false", "no")


def pick_motion(seg_idx: int, prev: str | None = None) -> str:
    """Escolhe o movimento da cena garantindo que não repete o anterior."""
    m = MOTIONS[seg_idx % len(MOTIONS)]
    if m == prev:
        m = MOTIONS[(seg_idx + 3) % len(MOTIONS)]
    return m


def zoompan_filter(
    motion: str,
    frames: int,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> str:
    """
    Retorna a string completa do filtro FFmpeg (zoompan + format + setpts)
    para o tipo de movimento dado.

    ``frames`` = número total de frames da cena (dur * fps).
    """
    d = max(1, int(frames))
    s = f"{width}x{height}"

    # Centros (para movimentos sem deslocamento naquele eixo)
    cx = "iw/2-(iw/zoom/2)"
    cy = "ih/2-(ih/zoom/2)"

    if motion == "zoom_in":
        z = f"1+{_ZOOM_AMT}*on/{d}"
        x, y = cx, cy
    elif motion == "zoom_out":
        z = f"1+{_ZOOM_AMT}*(1-on/{d})"
        x, y = cx, cy
    elif motion == "push":   # zoom forte e cinematográfico
        z = f"1+{_PUSH_AMT}*on/{d}"
        x, y = cx, cy
    elif motion == "pan_right":
        z = f"{_PAN_ZOOM}"
        x, y = f"(iw-iw/zoom)*on/{d}", cy
    elif motion == "pan_left":
        z = f"{_PAN_ZOOM}"
        x, y = f"(iw-iw/zoom)*(1-on/{d})", cy
    elif motion == "pan_down":
        z = f"{_PAN_ZOOM}"
        x, y = cx, f"(ih-ih/zoom)*on/{d}"
    elif motion == "pan_up":
        z = f"{_PAN_ZOOM}"
        x, y = cx, f"(ih-ih/zoom)*(1-on/{d})"
    else:   # fallback seguro: zoom in suave
        z = f"1+{_ZOOM_AMT}*on/{d}"
        x, y = cx, cy

    # 'zoom' é clampado implicitamente pelas expressões on/d ∈ [0,1].
    return (
        f"zoompan=z='{z}':x='{x}':y='{y}':d={d}:s={s}:fps={fps}"
        f",format=yuv420p,setpts=PTS-STARTPTS"
    )
