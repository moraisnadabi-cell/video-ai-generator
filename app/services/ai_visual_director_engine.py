"""
Fase 8 — AI Visual Director Engine

Motor central que integra todas as fases do roadmap V2:

  Fase 1: VisualContextEngine   → segmentação semântica + entidades por cena
  Fase 2: VisualDirector        → ritmo, Ken Burns, transições, overlay_type
  Fase 3: overlays no editor    → passado via visual_scenes para create_video()
  Fase 4: VisualMemory          → anti-repetição de clipes Pexels
  Fase 5: BRollLibrary          → cache local + seleção inteligente
  Fase 6: AIImageGenerator      → criação de imagem quando Pexels falha
  Fase 7: PerformanceLearner    → boost de queries com bom histórico

Uso típico (routes/video.py):

    engine = AIVisualDirectorEngine()
    visual_scenes = engine.analyze_and_direct(script, duration, topic, video_id)
    bg_path = engine.build_background(visual_scenes, out_path, pexels_key, ffmpeg, tmp, video_id, topic)
    create_video(..., bg_video_path=bg_path, visual_scenes=visual_scenes)
    engine.record_generation(video_id, visual_scenes, topic, user_id)
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

W, H = 1080, 1920


def _get_pixabay_key() -> str:
    import os
    return os.getenv("PIXABAY_API_KEY", "")


class AIVisualDirectorEngine:
    """Fase 8: integra todas as fases V2 em um único motor."""

    def __init__(self):
        from app.services.visual_context import VisualContextEngine
        from app.services.visual_director import VisualDirector
        from app.services.visual_memory import get_visual_memory
        from app.services.broll_library import get_broll_library
        from app.services.ai_image_generator import AIImageGenerator
        from app.services.performance_learner import get_performance_learner

        self._context = VisualContextEngine()       # Fase 1
        self._director = VisualDirector()           # Fase 2
        self._memory = get_visual_memory()          # Fase 4
        self._library = get_broll_library()         # Fase 5
        self._image_gen = AIImageGenerator()        # Fase 6
        self._learner = get_performance_learner()   # Fase 7

    # ── Pipeline de análise ───────────────────────────────────────────────────

    def analyze_and_direct(
        self,
        script: str,
        duration: float,
        topic: str,
        video_id: str = "",
    ) -> list:
        """
        Fases 1 + 2 + 7:
        Segmenta roteiro, extrai entidades e aplica direção visual.
        Retorna list[VisualScene] enriquecido.
        """
        # Fase 1
        scenes = self._context.analyze_script(script, duration, topic)

        # Fase 7: ajusta queries com histórico de desempenho
        for scene in scenes:
            self._learner.boost_scene(scene, topic)

        # Fase 2
        scenes = self._director.direct_scenes(scenes)

        logger.info(
            f"[AIVisualDirector] {len(scenes)} cenas analisadas e dirigidas "
            f"para vídeo {video_id}"
        )
        return scenes

    # ── Pipeline de background ────────────────────────────────────────────────

    def build_background(
        self,
        scenes: list,
        output_path: Path,
        pexels_key: str,
        ffmpeg: str,
        tmp_dir: Path,
        video_id: str = "",
        topic: str = "",
    ) -> "Path | None":
        """
        Fases 3+4+5+6: constrói o vídeo de fundo com clipes contextuais,
        Ken Burns, anti-repetição, cache local e geração por IA se necessário.
        """
        from app.services.background import _search_videos, _download_file
        from app.services.visual_director import build_clip_vf

        processed_clips: list[Path] = []
        global_blacklist = self._memory.get_global_blacklist()

        for i, scene in enumerate(scenes):
            clip_path = self._resolve_clip(
                scene=scene,
                idx=i,
                pexels_key=pexels_key,
                ffmpeg=ffmpeg,
                tmp_dir=tmp_dir,
                video_id=video_id,
                topic=topic,
                global_blacklist=global_blacklist,
            )

            if not clip_path:
                logger.warning(f"[AIVisualDirector] Cena {i}: sem clipe, pulando")
                continue

            # Fase 2: aplica Ken Burns + velocidade
            processed = self._apply_visual_direction(clip_path, scene, i, tmp_dir, ffmpeg)
            if processed:
                processed_clips.append(processed)

        if not processed_clips:
            logger.error("[AIVisualDirector] Nenhum clipe processado")
            return None

        return self._concat_clips(processed_clips, scenes, output_path, ffmpeg, tmp_dir)

    def record_generation(
        self,
        video_id: str,
        scenes: list,
        topic: str,
        user_id: str = "",
    ) -> None:
        """Fase 7: registra a geração para aprendizado futuro."""
        self._learner.record_generation(video_id, scenes, topic, user_id)

    def update_video_metrics(
        self,
        video_id: str,
        ctr: float,
        retention_avg: float,
        likes: int = 0,
        views: int = 0,
    ) -> None:
        """Fase 7: atualiza métricas quando chegar do YouTube Analytics."""
        self._learner.update_metrics(video_id, ctr, retention_avg, likes, views)
        # Propaga para BRollLibrary também
        logger.info(f"[AIVisualDirector] Métricas atualizadas: {video_id}")

    # ── Internos ──────────────────────────────────────────────────────────────

    def _resolve_clip(
        self,
        scene,
        idx: int,
        pexels_key: str,
        ffmpeg: str,
        tmp_dir: Path,
        video_id: str,
        topic: str,
        global_blacklist: set,
    ) -> "Path | None":
        """Resolve o clipe para uma cena: biblioteca → Pexels → IA."""
        from app.services.background import _search_videos, _download_file

        query = getattr(scene, "pexels_query", "") or "abstract motion"

        # Fase 5: checar biblioteca local primeiro
        cached = self._library.search_local(
            query=query,
            niche=topic,
            exclude_urls=global_blacklist,
        )
        if cached:
            clip = cached[0]
            self._library.mark_used(clip.clip_id)
            logger.debug(f"[AIVisualDirector] Cena {idx}: cache local {clip.local_path}")
            scene.cached_clip_path = str(clip.full_path)
            return clip.full_path

        # Fase 4: busca no Pexels com anti-repetição
        raw = tmp_dir / f"raw_{idx}.mp4"
        if pexels_key:
            urls = _search_videos(query, pexels_key, n=6)
            urls = self._memory.filter_urls(query, urls)

            for url in urls[:3]:
                try:
                    _download_file(url, raw)
                    self._memory.mark_used(query, url, video_id)
                    self._library.add_clip(
                        url=url, source_path=raw,
                        query=query, niche=topic, duration=scene.duration,
                    )
                    return raw
                except Exception as exc:
                    logger.debug(f"[AIVisualDirector] Pexels download falhou: {exc}")

        # Pixabay como segunda fonte (completamente gratuita)
        pixabay_key = _get_pixabay_key()
        if pixabay_key:
            from app.services.pixabay_client import search_videos as pixabay_search
            from app.services.background import _download_file as dl
            pb_urls = pixabay_search(query, pixabay_key, n=4)
            pb_urls = self._memory.filter_urls(f"pixabay:{query}", pb_urls)
            for url in pb_urls[:2]:
                try:
                    dl(url, raw)
                    self._memory.mark_used(f"pixabay:{query}", url, video_id)
                    self._library.add_clip(
                        url=url, source_path=raw,
                        query=query, niche=topic, duration=scene.duration,
                    )
                    logger.info(f"[AIVisualDirector] Cena {idx}: Pixabay OK")
                    return raw
                except Exception as exc:
                    logger.debug(f"[AIVisualDirector] Pixabay download falhou: {exc}")

        # Fase 6: gera imagem por IA quando Pexels não tem nada
        logger.info(f"[AIVisualDirector] Cena {idx}: usando geração de imagem por IA")
        return self._image_gen.generate_for_scene(
            scene=scene,
            tmp_dir=tmp_dir,
            ffmpeg=ffmpeg,
            camera_motion=getattr(scene, "camera_motion", "zoom_in"),
        )

    def _apply_visual_direction(
        self,
        clip_path: Path,
        scene,
        idx: int,
        tmp_dir: Path,
        ffmpeg: str,
    ) -> "Path | None":
        """Fase 2: aplica Ken Burns + velocidade ao clipe."""
        from app.services.visual_director import build_clip_vf

        duration = scene.duration
        camera_motion = getattr(scene, "camera_motion", "static")
        clip_speed = getattr(scene, "clip_speed", 1.0)

        out = tmp_dir / f"directed_{idx:04d}.mp4"
        vf = build_clip_vf(
            camera_motion=camera_motion,
            clip_speed=clip_speed,
            duration=duration,
            add_fade=True,
        )

        r = subprocess.run([
            ffmpeg, "-y",
            "-stream_loop", "-1",
            "-t", f"{duration * 1.05:.3f}",  # margem pequena antes do trim
            "-i", str(clip_path),
            "-vf", vf,
            "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
            "-threads", "1", "-pix_fmt", "yuv420p", "-an",
            str(out),
        ], capture_output=True, text=True, timeout=90)

        if r.returncode == 0 and out.exists() and out.stat().st_size > 1000:
            return out

        # Fallback: sem Ken Burns, só scale
        logger.warning(f"[AIVisualDirector] Ken Burns falhou cena {idx}, usando scale simples")
        scale_vf = (
            f"scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},setsar=1,format=yuv420p,fps=30,setpts=PTS-STARTPTS"
        )
        r2 = subprocess.run([
            ffmpeg, "-y",
            "-stream_loop", "-1", "-t", f"{duration:.3f}", "-i", str(clip_path),
            "-vf", scale_vf,
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
            "-threads", "1", "-pix_fmt", "yuv420p", "-an",
            str(out),
        ], capture_output=True, text=True, timeout=60)

        return out if (r2.returncode == 0 and out.exists() and out.stat().st_size > 1000) else None

    def _concat_clips(
        self,
        clips: list[Path],
        scenes: list,
        output_path: Path,
        ffmpeg: str,
        tmp_dir: Path,
    ) -> "Path | None":
        """Concatena os clipes processados em um único arquivo de fundo."""
        clips_txt = tmp_dir / "engine_list.txt"
        clips_txt.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in clips),
            encoding="utf-8",
        )
        total_dur = sum(s.duration for s in scenes)

        r = subprocess.run([
            ffmpeg, "-y",
            "-f", "concat", "-safe", "0", "-i", str(clips_txt),
            "-c", "copy", "-t", f"{total_dur:.3f}", "-movflags", "+faststart",
            str(output_path),
        ], capture_output=True, text=True, timeout=300)

        clips_txt.unlink(missing_ok=True)

        if r.returncode != 0:
            logger.error(f"[AIVisualDirector] Concat falhou: {r.stderr[-400:]}")
            return None

        if not output_path.exists() or output_path.stat().st_size < 50_000:
            logger.warning("[AIVisualDirector] Arquivo de saída inválido")
            return None

        size_kb = output_path.stat().st_size // 1024
        logger.info(
            f"[AIVisualDirector] Fundo pronto: {output_path.name} "
            f"({size_kb} KB, {len(clips)} cenas)"
        )
        return output_path
