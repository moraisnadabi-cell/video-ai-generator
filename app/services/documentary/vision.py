"""
Percepção visual leve — dá OLHOS à IA.

1 chamada de visão (Groq llama-4-scout, multimodal) por clipe, num quadro
representativo. Assim a IA SABE o que aparece nas fotos/vídeos do usuário e pode:
  - escrever roteiro FIEL ao que se vê (não inventa, não repete);
  - (futuro) decidir edição (punch-in em plano amplo, abrir no plano com rostos…).

Custo: ~1 imagem por clipe (não por frame) → barato. Falha graciosamente: se a
visão não funcionar, devolve None e o pipeline segue sem ela.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

_VISION_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}

_PROMPT = (
    "Você analisa UM quadro de foto/vídeo de um usuário. Responda SOMENTE com JSON válido:\n"
    '{"desc":"1 frase curta em PT-BR do que aparece (cena, pessoas, ação, lugar)",'
    '"shot":"close|medio|amplo","faces":true,"face_pos":[0.5,0.4],"texto_visivel":""}\n'
    "Regras: shot=\"close\" se há rostos/objeto em primeiro plano; \"medio\" se dá pra ver "
    "as pessoas de corpo; \"amplo\" se é cena distante / multidão vista de longe. "
    "faces=true se dá pra ver rostos com clareza. face_pos = posição [x,y] do rosto/sujeito "
    "PRINCIPAL na imagem, normalizada de 0 a 1 (x=0 esquerda, y=0 topo); omita se não houver "
    "um sujeito claro. texto_visivel = texto LEGÍVEL que aparece na imagem (faixa, banner, "
    "letreiro, camiseta, cartaz), transcrito fielmente; \"\" se não houver. "
    "Seja específico e concreto, sem inventar."
)


def _is_image(p) -> bool:
    return Path(p).suffix.lower() in _IMAGE_EXTS


def _frame_for_vision(media: Path, ffmpeg: str, tmp_dir: Path, idx: int) -> Path | None:
    """Gera um JPEG pequeno (~720px) representativo: a foto, ou um quadro do vídeo."""
    out = tmp_dir / f"vis_{idx}.jpg"
    if _is_image(media):
        cmd = [ffmpeg, "-y", "-i", str(media), "-vf", "scale=720:-2", "-q:v", "4", str(out)]
    else:
        # ~1s evita o preto inicial e costuma ter conteúdo
        cmd = [ffmpeg, "-y", "-ss", "1.0", "-i", str(media), "-frames:v", "1",
               "-vf", "scale=720:-2", "-q:v", "4", str(out)]
    subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if not out.exists() and not _is_image(media):
        # fallback: primeiro quadro
        subprocess.run([ffmpeg, "-y", "-i", str(media), "-frames:v", "1",
                        "-vf", "scale=720:-2", "-q:v", "4", str(out)],
                       capture_output=True, text=True, timeout=60)
    return out if out.exists() else None


def perceive_clip(media: Path, ffmpeg: str, tmp_dir: Path, idx: int, client) -> dict | None:
    frame = _frame_for_vision(media, ffmpeg, tmp_dir, idx)
    if not frame:
        return None
    b64 = base64.b64encode(frame.read_bytes()).decode()
    try:
        r = client.chat.completions.create(
            model=_VISION_MODEL,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": _PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            ]}],
            max_tokens=180, temperature=0.2,
        )
        raw = r.choices[0].message.content.strip()
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        data = json.loads(m.group()) if m else {}
    except Exception as e:
        logger.warning(f"[vision] clipe {idx} falhou: {type(e).__name__}: {e}")
        return None

    desc = str(data.get("desc", "")).strip()
    if not desc:
        return None
    shot = data.get("shot", "amplo")
    if shot not in ("close", "medio", "amplo"):
        shot = "amplo"
    face_pos = None
    fp = data.get("face_pos")
    if isinstance(fp, (list, tuple)) and len(fp) == 2:
        try:
            fx, fy = float(fp[0]), float(fp[1])
            if 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0:
                face_pos = (fx, fy)
        except (TypeError, ValueError):
            pass
    return {"desc": desc, "shot": shot, "faces": bool(data.get("faces", False)),
            "face_pos": face_pos,
            "visible_text": str(data.get("texto_visivel", "") or "").strip(),
            "is_image": _is_image(media)}


def perceive_clips(clip_paths: list, ffmpeg: str) -> list:
    """
    Percebe cada clipe (na ordem). Retorna lista alinhada a clip_paths com dicts
    {desc, shot, faces, is_image} ou None (quando a visão falhou para o item).
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        logger.warning("[vision] sem GROQ_API_KEY — percepção desativada")
        return [None] * len(clip_paths)

    from groq import Groq
    client = Groq(api_key=api_key)
    tmp_dir = Path(tempfile.mkdtemp(prefix="docvis_"))
    out: list = []
    try:
        for i, c in enumerate(clip_paths):
            info = perceive_clip(Path(c), ffmpeg, tmp_dir, i, client)
            out.append(info)
            if info:
                logger.info(f"[vision] {i}: [{info['shot']}|faces={info['faces']}] {info['desc'][:70]}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return out
