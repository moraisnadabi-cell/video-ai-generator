"""
Fase 6 — Geração de Imagens por IA

Cria imagens quando não há mídia adequada disponível no Pexels/Pixabay.
Pipeline de fallback (em ordem de qualidade/custo):

  1. Pollinations.ai — Flux/SDXL 100% GRATUITO, sem chave, sem limite (recomendado)
  2. fal.ai          — Flux Schnell, ~$0.003/imagem (requer FAL_KEY)
  3. Unsplash        — fotos profissionais (requer UNSPLASH_ACCESS_KEY)
  4. PIL             — gradiente procedural (sempre disponível, zero dependência)

Converte a imagem gerada em vídeo curto com Ken Burns via FFmpeg.
"""
from __future__ import annotations

import logging
import os
import subprocess
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)

W, H = 1080, 1920


class AIImageGenerator:
    """
    Fase 6: gera imagens/vídeos quando o Pexels não tem mídia adequada.
    """

    def generate_for_scene(
        self,
        scene,
        tmp_dir: Path,
        ffmpeg: str,
        camera_motion: str = "zoom_in",
    ) -> Path | None:
        """
        Gera um clipe de vídeo para a cena.
        Tenta fal.ai → Unsplash → PIL gradiente.

        Returns:
            Path do MP4 gerado ou None se tudo falhar.
        """
        duration = scene.duration
        query = scene.pexels_query or " ".join(scene.visual_keywords[:3]) or "abstract"
        scene_id = f"{id(scene)}_{int(time.time())}"
        img_path = tmp_dir / f"gen_img_{scene_id}.jpg"
        out_path = tmp_dir / f"gen_clip_{scene_id}.mp4"

        # Tenta cada fonte em ordem (Pollinations.ai primeiro — 100% gratuito)
        img = (
            self._try_pollinations(query, img_path)
            or self._try_fal_ai(query, img_path)
            or self._try_unsplash(query, img_path)
            or self._generate_pil(query, img_path, scene)
        )

        if not img:
            return None

        return self._image_to_video(img, duration, out_path, ffmpeg, camera_motion)

    # ── Fonte 1: Pollinations.ai (100% gratuito, sem chave) ──────────────────

    def _try_pollinations(self, query: str, output_path: Path) -> Path | None:
        """
        Pollinations.ai — Flux/SDXL geração de imagem completamente gratuita.
        Não requer API key, sem rate limit para uso razoável.
        Endpoint: https://image.pollinations.ai/prompt/{encoded_prompt}
        """
        import urllib.parse
        try:
            prompt = (
                f"cinematic vertical photo, {query}, "
                "9:16 aspect ratio, high quality, photorealistic, "
                "professional photography, no text, no watermark"
            )
            encoded = urllib.parse.quote(prompt)
            url = (
                f"https://image.pollinations.ai/prompt/{encoded}"
                f"?width={W}&height={H}&nologo=true&enhance=true&model=flux"
            )
            r = requests.get(url, timeout=45)
            if r.status_code == 200 and len(r.content) > 10_000:
                output_path.write_bytes(r.content)
                logger.info(f"[AIImageGen] Pollinations.ai gerou imagem para '{query[:40]}'")
                return output_path
            return None
        except Exception as exc:
            logger.debug(f"[AIImageGen] Pollinations.ai falhou: {exc}")
            return None

    # ── Fonte 2: fal.ai (Flux Schnell) ───────────────────────────────────────

    def _try_fal_ai(self, query: str, output_path: Path) -> Path | None:
        fal_key = os.getenv("FAL_KEY") or os.getenv("FAL_API_KEY")
        if not fal_key:
            return None
        try:
            prompt = (
                f"cinematic vertical portrait video frame, {query}, "
                "9:16 aspect ratio, high quality, photorealistic, no text"
            )
            resp = requests.post(
                "https://fal.run/fal-ai/flux/schnell",
                headers={"Authorization": f"Key {fal_key}", "Content-Type": "application/json"},
                json={"prompt": prompt, "image_size": "portrait_4_3", "num_images": 1},
                timeout=30,
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            img_url = data.get("images", [{}])[0].get("url")
            if not img_url:
                return None
            r = requests.get(img_url, timeout=20)
            output_path.write_bytes(r.content)
            logger.info(f"[AIImageGen] fal.ai gerou imagem para '{query}'")
            return output_path
        except Exception as exc:
            logger.debug(f"[AIImageGen] fal.ai falhou: {exc}")
            return None

    # ── Fonte 2: Unsplash ─────────────────────────────────────────────────────

    def _try_unsplash(self, query: str, output_path: Path) -> Path | None:
        key = os.getenv("UNSPLASH_ACCESS_KEY")
        if not key:
            return None
        try:
            resp = requests.get(
                "https://api.unsplash.com/photos/random",
                params={"query": query, "orientation": "portrait", "content_filter": "high"},
                headers={"Authorization": f"Client-ID {key}"},
                timeout=10,
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            img_url = data.get("urls", {}).get("regular")
            if not img_url:
                return None
            r = requests.get(img_url, timeout=20)
            output_path.write_bytes(r.content)
            logger.info(f"[AIImageGen] Unsplash encontrou imagem para '{query}'")
            return output_path
        except Exception as exc:
            logger.debug(f"[AIImageGen] Unsplash falhou: {exc}")
            return None

    # ── Fonte 3: PIL procedural ───────────────────────────────────────────────

    def _generate_pil(self, query: str, output_path: Path, scene=None) -> Path | None:
        try:
            img = Image.new("RGB", (W, H))
            draw = ImageDraw.Draw(img)

            # Gradiente vertical baseado no mood/tipo
            c1, c2 = _palette_for_scene(scene)
            for y in range(H):
                t = y / H
                r = int(c1[0] + (c2[0] - c1[0]) * t)
                g = int(c1[1] + (c2[1] - c1[1]) * t)
                b = int(c1[2] + (c2[2] - c1[2]) * t)
                draw.line([(0, y), (W, y)], fill=(r, g, b))

            # Bokeh circles decorativos
            import random
            rng = random.Random(hash(query) % 2**32)
            for _ in range(8):
                cx = rng.randint(100, W - 100)
                cy = rng.randint(100, H - 100)
                radius = rng.randint(60, 200)
                alpha_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                alpha_draw = ImageDraw.Draw(alpha_img)
                alpha_draw.ellipse(
                    [(cx - radius, cy - radius), (cx + radius, cy + radius)],
                    fill=(*c2, 40),
                )
                img = Image.alpha_composite(img.convert("RGBA"), alpha_img).convert("RGB")
                draw = ImageDraw.Draw(img)

            img.save(str(output_path), "JPEG", quality=90)
            logger.info(f"[AIImageGen] PIL gerou gradiente para '{query}'")
            return output_path
        except Exception as exc:
            logger.warning(f"[AIImageGen] PIL falhou: {exc}")
            return None

    # ── Conversor imagem → vídeo com Ken Burns ────────────────────────────────

    def _image_to_video(
        self,
        img_path: Path,
        duration: float,
        output_path: Path,
        ffmpeg: str,
        camera_motion: str = "zoom_in",
    ) -> Path | None:
        from app.services.visual_director import _build_ken_burns_filter

        fps = 30
        d = max(int(fps * duration), 1)

        # Escala e ajusta para portrait
        scale_vf = (
            f"scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},setsar=1,format=yuv420p"
        )
        kb = _build_ken_burns_filter(camera_motion, duration, W, H)
        vf = f"{scale_vf},{kb},fps={fps},setpts=PTS-STARTPTS" if kb else f"{scale_vf},fps={fps}"

        cmd = [
            ffmpeg, "-y",
            "-loop", "1",
            "-framerate", str(fps),
            "-i", str(img_path),
            "-vf", vf,
            "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
            "-threads", "1", "-pix_fmt", "yuv420p", "-an",
            str(output_path),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and output_path.exists() and output_path.stat().st_size > 500:
            logger.info(f"[AIImageGen] Vídeo gerado: {output_path.name}")
            return output_path
        logger.warning(f"[AIImageGen] image→video falhou: {r.stderr[-200:]}")
        return None


# ── Helpers ───────────────────────────────────────────────────────────────────

_MOOD_PALETTES = {
    "energetic":   ((80, 10, 10),  (180, 40, 80)),
    "calm":        ((5, 30, 60),   (10, 70, 120)),
    "dramatic":    ((8, 4, 30),    (30, 10, 80)),
    "inspiring":   ((50, 30, 5),   (120, 75, 10)),
    "neutral":     ((15, 5, 60),   (50, 15, 110)),
}


def _palette_for_scene(scene) -> tuple[tuple, tuple]:
    if scene is None:
        return _MOOD_PALETTES["neutral"]
    mood = getattr(scene, "mood", "neutral")
    return _MOOD_PALETTES.get(mood, _MOOD_PALETTES["neutral"])
