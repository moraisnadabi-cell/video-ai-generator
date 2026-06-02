"""
Fase 4 — Sistema Anti-Repetição

Memória visual que evita reutilização excessiva de clipes.
Persiste em JSON entre sessões. Cada entrada guarda: query → lista de URLs usadas
com timestamp e video_id, permitindo expirar entradas antigas.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from threading import Lock

logger = logging.getLogger(__name__)

_MEMORY_FILE = Path(__file__).parent.parent / "static" / "outputs" / "visual_memory.json"
_MAX_AGE_DAYS = 30
_MAX_USES_PER_URL = 5   # URL pode ser usada até N vezes antes de entrar na blacklist


class VisualMemory:
    """
    Fase 4: rastrea URLs de clipes Pexels usados por query.
    Thread-safe com Lock para uso em threadpool do uvicorn.
    """

    def __init__(self, memory_file: Path | None = None):
        self._file = memory_file or _MEMORY_FILE
        self._lock = Lock()
        self._data: dict = self._load()

    # ── Persistência ──────────────────────────────────────────────────────────

    def _load(self) -> dict:
        if self._file.exists():
            try:
                return json.loads(self._file.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def _save(self) -> None:
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as exc:
            logger.warning(f"[VisualMemory] Falha ao salvar: {exc}")

    # ── API pública ───────────────────────────────────────────────────────────

    def mark_used(self, query: str, url: str, video_id: str = "") -> None:
        """Registra que a URL foi usada para a query neste vídeo."""
        key = _norm(query)
        with self._lock:
            entry = self._data.setdefault(key, {})
            uses = entry.setdefault(url, [])
            uses.append({"ts": time.time(), "vid": video_id})
            self._save()

    def get_used_urls(self, query: str, max_uses: int = _MAX_USES_PER_URL) -> set[str]:
        """
        Retorna conjunto de URLs que já foram usadas ≥ max_uses vezes para esta query.
        Remove entradas mais antigas que _MAX_AGE_DAYS.
        """
        key = _norm(query)
        cutoff = time.time() - _MAX_AGE_DAYS * 86400
        with self._lock:
            entry = self._data.get(key, {})
            blacklisted: set[str] = set()
            for url, uses in list(entry.items()):
                # Remove entradas expiradas
                fresh = [u for u in uses if u.get("ts", 0) >= cutoff]
                if not fresh:
                    del entry[url]
                    continue
                entry[url] = fresh
                if len(fresh) >= max_uses:
                    blacklisted.add(url)
            return blacklisted

    def filter_urls(self, query: str, candidate_urls: list[str]) -> list[str]:
        """Retorna candidate_urls sem as URLs super-usadas para esta query."""
        blacklisted = self.get_used_urls(query)
        filtered = [u for u in candidate_urls if u not in blacklisted]
        if not filtered and candidate_urls:
            logger.debug(f"[VisualMemory] Todas as URLs para '{query}' estão na blacklist — usando mesmo assim")
            return candidate_urls  # Fallback: melhor repetir do que ficar sem clipe
        return filtered

    def get_global_blacklist(self, max_uses: int = _MAX_USES_PER_URL * 2) -> set[str]:
        """URLs usadas demais em QUALQUER query."""
        cutoff = time.time() - _MAX_AGE_DAYS * 86400
        total: dict[str, int] = {}
        with self._lock:
            for entry in self._data.values():
                for url, uses in entry.items():
                    fresh = [u for u in uses if u.get("ts", 0) >= cutoff]
                    total[url] = total.get(url, 0) + len(fresh)
        return {url for url, count in total.items() if count >= max_uses}

    def purge_old(self) -> int:
        """Remove entradas mais antigas que _MAX_AGE_DAYS. Retorna número removido."""
        cutoff = time.time() - _MAX_AGE_DAYS * 86400
        removed = 0
        with self._lock:
            for key in list(self._data.keys()):
                entry = self._data[key]
                for url in list(entry.keys()):
                    fresh = [u for u in entry[url] if u.get("ts", 0) >= cutoff]
                    if not fresh:
                        del entry[url]
                        removed += 1
                if not entry:
                    del self._data[key]
            self._save()
        return removed

    def stats(self) -> dict:
        """Retorna estatísticas da memória visual."""
        total_entries = sum(len(v) for v in self._data.values())
        return {
            "queries_tracked": len(self._data),
            "total_url_entries": total_entries,
            "memory_file": str(self._file),
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _norm(query: str) -> str:
    """Normaliza query para chave consistente."""
    return " ".join(query.lower().split())


# Singleton para uso compartilhado no processo
_default_memory: VisualMemory | None = None


def get_visual_memory() -> VisualMemory:
    global _default_memory
    if _default_memory is None:
        _default_memory = VisualMemory()
    return _default_memory
