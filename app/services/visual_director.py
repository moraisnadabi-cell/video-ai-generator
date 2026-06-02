"""
Fase 2 — Visual Director Agent

Determina para cada cena:
  - transition  : corte entre clipes (cut | fade | zoom_in | zoom_out)
  - camera_motion: movimento de câmera Ken Burns (static | zoom_in | zoom_out | pan_left | pan_right)
  - emphasis    : cena de alto impacto (boolean)
  - clip_speed  : velocidade de reprodução (0.8 slow-mo … 1.3 rápido)
  - overlay_type: tipo de overlay visual (none | stat | cta | highlight | intro)
  - stat_text   : texto de estatística extraído da cena (para overlay tipo "stat")

Usa Groq como cérebro; fallback por regras se API indisponível.
"""
from __future__ import annotations

import json
import logging
import os
import re

logger = logging.getLogger(__name__)

_DIRECTOR_PROMPT = """\
Você é um diretor de vídeo por IA especializado em Reels e TikToks virais de alto CTR.

Analise cada cena abaixo e defina direção visual para máximo impacto.

Cenas:
{scenes_json}

Para cada cena retorne JSON com:
- id           : número da cena (int)
- transition   : "cut" | "fade" | "zoom_in" | "zoom_out"  (entrada desta cena)
- camera_motion: "static" | "zoom_in" | "zoom_out" | "pan_left" | "pan_right"
- emphasis     : true se cena de clímax/impacto, false caso contrário
- clip_speed   : float 0.75–1.4 (0.85 = slow-mo suave, 1.0 = normal, 1.25 = acelerado)
- overlay_type : "none" | "stat" | "cta" | "highlight" | "intro"
- stat_text    : string com número/estatística extraída OU null

Diretrizes:
- intro      → transition=fade, camera_motion=zoom_in, clip_speed=0.9, overlay_type=intro
- cta        → transition=cut, camera_motion=static, clip_speed=1.0, overlay_type=cta
- statistic  → camera_motion=zoom_in, emphasis=true, clip_speed=0.85, overlay_type=stat, extraia stat_text
- emotion    → transition=fade, camera_motion=pan_left ou pan_right, clip_speed=0.80
- action     → transition=cut, camera_motion=zoom_out, clip_speed=1.15
- mood=energetic → clip_speed += 0.10
- mood=calm  → clip_speed -= 0.10

Responda SOMENTE com array JSON válido, sem markdown, sem texto extra."""


def _build_ken_burns_filter(camera_motion: str, duration: float, w: int = 1080, h: int = 1920) -> str:
    """Gera o filtro FFmpeg zoompan para movimento de câmera."""
    fps = 30
    d = max(int(fps * duration), 2)

    if camera_motion == "zoom_in":
        return (
            f"zoompan=z='min(zoom+0.0018,1.45)':d={d}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}"
        )
    if camera_motion == "zoom_out":
        return (
            f"zoompan=z='if(lte(zoom,1.0),1.45,max(1.001,zoom-0.0018))':d={d}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}"
        )
    if camera_motion == "pan_left":
        return (
            f"zoompan=z=1.25:d={d}:"
            f"x='iw/zoom/2+(iw/2-iw/zoom/2)*on/{d}':y='ih/2-(ih/zoom/2)':s={w}x{h}"
        )
    if camera_motion == "pan_right":
        return (
            f"zoompan=z=1.25:d={d}:"
            f"x='iw-(iw/zoom/2)-(iw/2-iw/zoom/2)*on/{d}':y='ih/2-(ih/zoom/2)':s={w}x{h}"
        )
    return ""  # static — sem zoompan


def build_clip_vf(camera_motion: str, clip_speed: float, duration: float,
                  w: int = 1080, h: int = 1920, add_fade: bool = True) -> str:
    """
    Monta o filtro vf completo para um clipe:
    scale → zoompan (Ken Burns) → setpts (velocidade) → fade in/out opcional.
    """
    scale = (
        f"scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},setsar=1,format=yuv420p"
    )
    kb = _build_ken_burns_filter(camera_motion, duration, w, h)

    speed_filter = ""
    if abs(clip_speed - 1.0) > 0.05:
        pts_factor = round(1.0 / max(clip_speed, 0.1), 4)
        speed_filter = f"setpts={pts_factor}*PTS"

    fps_filter = "fps=30"

    fade_filter = ""
    if add_fade and duration > 0.5:
        fade_dur = min(0.25, duration * 0.15)
        out_start = max(0.0, duration - fade_dur)
        fade_filter = (
            f"fade=t=in:st=0:d={fade_dur:.2f},"
            f"fade=t=out:st={out_start:.2f}:d={fade_dur:.2f}"
        )

    parts = [scale]
    if kb:
        parts.append(kb)
    if speed_filter:
        parts.append(speed_filter)
    parts.append(fps_filter)
    parts.append("setpts=PTS-STARTPTS")
    if fade_filter:
        parts.append(fade_filter)

    return ",".join(parts)


# ── Visual Director ────────────────────────────────────────────────────────────

class VisualDirector:
    """
    Fase 2: determina ritmo, impacto visual e narrativa das cenas.
    """

    def direct_scenes(self, scenes: list) -> list:
        """
        Recebe list[VisualScene] e preenche os campos de direção em cada cena.
        Tenta Groq; cai para regras se falhar.
        """
        return self._groq_direction(scenes) if os.getenv("GROQ_API_KEY") else self._rule_direction(scenes)

    def _groq_direction(self, scenes: list) -> list:
        try:
            from groq import Groq
            scene_input = [
                {"id": i, "text": s.text, "scene_type": s.scene_type, "mood": s.mood}
                for i, s in enumerate(scenes)
            ]
            prompt = _DIRECTOR_PROMPT.format(
                scenes_json=json.dumps(scene_input, ensure_ascii=False, indent=2)
            )
            client = Groq(api_key=os.getenv("GROQ_API_KEY"))
            resp = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1200,
                temperature=0.25,
            )
            raw = resp.choices[0].message.content.strip()
            m = re.search(r'\[.*\]', raw, re.DOTALL)
            if not m:
                raise ValueError("JSON array não encontrado na resposta")
            results = {int(r["id"]): r for r in json.loads(m.group()) if "id" in r}
            for i, scene in enumerate(scenes):
                r = results.get(i, {})
                scene.transition = r.get("transition", "cut")
                scene.camera_motion = r.get("camera_motion", "static")
                scene.emphasis = bool(r.get("emphasis", False))
                scene.clip_speed = float(r.get("clip_speed", 1.0))
                scene.overlay_type = r.get("overlay_type", "none")
                scene.stat_text = r.get("stat_text") or None
            logger.info(f"[VisualDirector] Groq dirigiu {len(scenes)} cenas")
            return scenes
        except Exception as exc:
            logger.warning(f"[VisualDirector] Groq falhou ({exc}) — usando regras")
            return self._rule_direction(scenes)

    def _rule_direction(self, scenes: list) -> list:
        for i, scene in enumerate(scenes):
            t = scene.scene_type
            m = scene.mood

            if t == "intro":
                scene.transition = "fade"
                scene.camera_motion = "zoom_in"
                scene.clip_speed = 0.90
                scene.overlay_type = "intro"
            elif t == "cta":
                scene.transition = "cut"
                scene.camera_motion = "static"
                scene.clip_speed = 1.00
                scene.overlay_type = "cta"
            elif t == "statistic":
                scene.transition = "zoom_in"
                scene.camera_motion = "zoom_in"
                scene.emphasis = True
                scene.clip_speed = 0.85
                scene.overlay_type = "stat"
                nums = re.findall(r'[\d]+[\.,]?[\d]*\s*%?', scene.text)
                scene.stat_text = nums[0].strip() if nums else None
            elif t == "emotion":
                scene.transition = "fade"
                scene.camera_motion = "pan_left" if i % 2 == 0 else "pan_right"
                scene.clip_speed = 0.82
            elif t == "action":
                scene.transition = "cut"
                scene.camera_motion = "zoom_out"
                scene.clip_speed = 1.12
            else:
                scene.transition = "cut"
                scene.camera_motion = "static"
                scene.clip_speed = 1.00
                scene.overlay_type = "none"

            # Ajuste por mood
            if m == "energetic":
                scene.clip_speed = min(scene.clip_speed + 0.10, 1.40)
            elif m == "calm":
                scene.clip_speed = max(scene.clip_speed - 0.08, 0.75)
            elif m == "dramatic":
                scene.emphasis = True
                scene.clip_speed = max(scene.clip_speed - 0.05, 0.80)

        logger.info(f"[VisualDirector] Regras aplicadas a {len(scenes)} cenas")
        return scenes
