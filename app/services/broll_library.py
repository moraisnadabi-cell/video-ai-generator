"""
Fase 5 — Biblioteca Inteligente de B-Rolls

Mantém um catálogo local de clipes Pexels baixados, classificados por:
  - nicho / tema
  - qualidade (resolução, duração)
  - desempenho (uso em vídeos com bom CTR — alimentado pela Fase 7)

Antes de chamar o Pexels, consulta a biblioteca local.
Após download, salva automaticamente.
"""
from __future__ import annotations

import json
import logging
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from threading import Lock

logger = logging.getLogger(__name__)

_LIBRARY_DIR = Path(__file__).parent.parent / "static" / "brolls"
_CATALOG_FILE = _LIBRARY_DIR / "catalog.json"
_MAX_LIBRARY_GB = 2.0   # Tamanho máximo da biblioteca em GB
_CLIP_MAX_AGE_DAYS = 90


@dataclass
class CachedClip:
    clip_id: str              # hash MD5 da URL (único)
    url: str
    local_path: str           # relativo a _LIBRARY_DIR
    query: str
    niche: str
    duration: float
    width: int
    height: int
    added_at: float = field(default_factory=time.time)
    use_count: int = 0
    performance_score: float = 0.5   # 0-1; alimentado pela Fase 7
    last_used_at: float = 0.0

    @property
    def full_path(self) -> Path:
        return _LIBRARY_DIR / self.local_path

    @property
    def exists(self) -> bool:
        return self.full_path.exists()


class BRollLibrary:
    """
    Fase 5: catálogo local de clipes com seleção inteligente.
    """

    def __init__(self, library_dir: Path | None = None):
        self._dir = library_dir or _LIBRARY_DIR
        self._dir.mkdir(parents=True, exist_ok=True)
        self._catalog_file = self._dir / "catalog.json"
        self._lock = Lock()
        self._catalog: dict[str, CachedClip] = self._load()

    # ── Persistência ──────────────────────────────────────────────────────────

    def _load(self) -> dict[str, CachedClip]:
        if self._catalog_file.exists():
            try:
                raw = json.loads(self._catalog_file.read_text(encoding="utf-8"))
                return {k: CachedClip(**v) for k, v in raw.items()}
            except Exception as exc:
                logger.warning(f"[BRollLibrary] Catálogo corrompido, resetando: {exc}")
        return {}

    def _save(self) -> None:
        try:
            data = {k: asdict(v) for k, v in self._catalog.items()}
            self._catalog_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as exc:
            logger.warning(f"[BRollLibrary] Falha ao salvar catálogo: {exc}")

    # ── API pública ───────────────────────────────────────────────────────────

    def add_clip(
        self,
        url: str,
        source_path: Path,
        query: str,
        niche: str = "",
        duration: float = 0.0,
        width: int = 1080,
        height: int = 1920,
    ) -> CachedClip | None:
        """
        Registra e copia o clipe para a biblioteca local.
        Retorna o CachedClip ou None se falhar.
        """
        clip_id = _url_to_id(url)
        dest_path = self._dir / f"{clip_id}.mp4"

        with self._lock:
            if clip_id in self._catalog and dest_path.exists():
                return self._catalog[clip_id]

            try:
                if source_path != dest_path and source_path.exists():
                    shutil.copy2(source_path, dest_path)
            except Exception as exc:
                logger.warning(f"[BRollLibrary] Falha ao copiar clipe: {exc}")
                return None

            clip = CachedClip(
                clip_id=clip_id,
                url=url,
                local_path=dest_path.name,
                query=_norm(query),
                niche=niche.lower(),
                duration=duration,
                width=width,
                height=height,
            )
            self._catalog[clip_id] = clip
            self._save()
            logger.debug(f"[BRollLibrary] Adicionado: {dest_path.name} (query='{query}')")
            return clip

    def search_local(
        self,
        query: str,
        niche: str = "",
        min_performance: float = 0.0,
        exclude_urls: set[str] | None = None,
        limit: int = 3,
    ) -> list[CachedClip]:
        """
        Busca clipes locais relevantes para a query.
        Ordena por performance_score desc.
        """
        q = _norm(query)
        q_words = set(q.split())
        exclude_urls = exclude_urls or set()

        results: list[tuple[float, CachedClip]] = []
        with self._lock:
            for clip in self._catalog.values():
                if not clip.exists:
                    continue
                if clip.url in exclude_urls:
                    continue
                if clip.performance_score < min_performance:
                    continue
                if niche and clip.niche and niche.lower() not in clip.niche:
                    continue
                # Score: interseção de palavras + performance
                clip_words = set(clip.query.split())
                overlap = len(q_words & clip_words) / max(len(q_words), 1)
                score = overlap * 0.6 + clip.performance_score * 0.4
                if overlap > 0 or _norm(query) in clip.query:
                    results.append((score, clip))

        results.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in results[:limit]]

    def mark_used(self, clip_id: str) -> None:
        with self._lock:
            if clip_id in self._catalog:
                self._catalog[clip_id].use_count += 1
                self._catalog[clip_id].last_used_at = time.time()
                self._save()

    def update_performance(self, clip_id: str, score: float) -> None:
        """Fase 7 chama isso para atualizar o score baseado em CTR/retenção."""
        with self._lock:
            if clip_id in self._catalog:
                old = self._catalog[clip_id].performance_score
                # EMA — suaviza variações
                self._catalog[clip_id].performance_score = round(old * 0.7 + score * 0.3, 3)
                self._save()

    def evict_old(self) -> int:
        """Remove clipes mais antigos que _CLIP_MAX_AGE_DAYS ou se biblioteca > _MAX_LIBRARY_GB."""
        cutoff = time.time() - _CLIP_MAX_AGE_DAYS * 86400
        removed = 0
        with self._lock:
            # Remove por idade
            for clip_id in list(self._catalog.keys()):
                clip = self._catalog[clip_id]
                if clip.added_at < cutoff:
                    clip.full_path.unlink(missing_ok=True)
                    del self._catalog[clip_id]
                    removed += 1

            # Remove por tamanho (evict menos usados)
            size_gb = sum(
                c.full_path.stat().st_size for c in self._catalog.values() if c.exists
            ) / 1e9
            if size_gb > _MAX_LIBRARY_GB:
                sorted_clips = sorted(
                    self._catalog.values(),
                    key=lambda c: (c.performance_score + c.use_count * 0.1),
                )
                while size_gb > _MAX_LIBRARY_GB * 0.85 and sorted_clips:
                    victim = sorted_clips.pop(0)
                    if victim.exists:
                        size_gb -= victim.full_path.stat().st_size / 1e9
                        victim.full_path.unlink(missing_ok=True)
                    del self._catalog[victim.clip_id]
                    removed += 1

            if removed:
                self._save()
        return removed

    def stats(self) -> dict:
        with self._lock:
            size = sum(c.full_path.stat().st_size for c in self._catalog.values() if c.exists)
            return {
                "clips": len(self._catalog),
                "size_mb": round(size / 1e6, 1),
                "library_dir": str(self._dir),
            }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _url_to_id(url: str) -> str:
    import hashlib
    return hashlib.md5(url.encode()).hexdigest()[:16]


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


# Singleton
_default_library: BRollLibrary | None = None


def get_broll_library() -> BRollLibrary:
    global _default_library
    if _default_library is None:
        _default_library = BRollLibrary()
    return _default_library
