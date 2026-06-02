"""
Gerador de metadados de publicação para o YouTube.

Bons metadados (título SEO, descrição rica com capítulos + hashtags, tags) afetam
diretamente CTR, descoberta e elegibilidade de monetização. Centraliza a montagem
para Shorts e vídeos longos.
"""
from __future__ import annotations

import re


def build_short_metadata(topic: str, script: str, hook_data: dict | None = None,
                         affiliate: dict | None = None) -> dict:
    """
    Metadados para Short. Usa o HookEngine (seo_title, hashtags) quando disponível.
    affiliate: {"link": "...", "pitch": "..."} → CTA de afiliado no topo da descrição.
    Retorna {title, description, tags}.
    """
    hook_data = hook_data or {}
    title = (hook_data.get("seo_title") or topic).strip()[:100]
    hashtags = hook_data.get("hashtags") or _auto_tags(topic)

    hashtag_line = " ".join(f"#{_clean_tag(h)}" for h in hashtags[:5] if h)
    first_line = script.strip().split(".")[0][:150] if script else topic

    description = "\n\n".join(p for p in [
        _affiliate_block(affiliate),
        f"{first_line}.",
        f"#shorts {hashtag_line}",
    ] if p).strip()

    return {"title": title, "description": description, "tags": [_clean_tag(h) for h in hashtags[:12]]}


def build_longform_metadata(lf_script, affiliate: dict | None = None) -> dict:
    """
    Metadados para vídeo longo. Inclui os MARCADORES DE CAPÍTULO na descrição
    (00:00 Introdução / 00:51 ...) — habilita os capítulos clicáveis do YouTube.
    affiliate: {"link","pitch"} → CTA de afiliado no topo da descrição.
    Aceita um LongFormScript. Retorna {title, description, tags}.
    """
    title = (getattr(lf_script, "title", "") or getattr(lf_script, "topic", "Vídeo")).strip()[:100]
    desc_intro = (getattr(lf_script, "description", "") or "").strip()
    topic = getattr(lf_script, "topic", "")

    # Capítulos clicáveis
    markers = getattr(lf_script, "chapter_markers", []) or []
    chapters_block = ""
    if len(markers) >= 2:
        lines = [f"{m['time']} {m['title']}" for m in markers]
        chapters_block = "⏱ CAPÍTULOS:\n" + "\n".join(lines)

    tags = _auto_tags(topic)
    hashtag_line = " ".join(f"#{_clean_tag(t)}" for t in tags[:5])

    description = "\n\n".join(p for p in [
        _affiliate_block(affiliate),
        desc_intro,
        chapters_block,
        hashtag_line,
    ] if p).strip()

    return {"title": title, "description": description, "tags": tags[:12]}


def _affiliate_block(affiliate: dict | None) -> str:
    """Bloco de CTA de afiliado para o TOPO da descrição (primeiras linhas = mais cliques)."""
    if not affiliate:
        return ""
    link = (affiliate.get("link") or "").strip()
    if not link:
        return ""
    pitch = (affiliate.get("pitch") or "👉 Ferramenta que usei neste vídeo:").strip()
    return f"{pitch}\n{link}"


# ── Helpers ───────────────────────────────────────────────────────────────────

def _clean_tag(t: str) -> str:
    return re.sub(r'[^\wÀ-ÿ]', '', (t or "").replace(" ", "")).strip()[:60]


def _auto_tags(topic: str) -> list[str]:
    """Gera tags a partir do tópico + tags genéricas de alcance."""
    words = [w.lower().strip(".,!?;:") for w in (topic or "").split() if len(w) > 3]
    base = words[:6]
    generic = ["curiosidades", "misterio", "documentario", "historia", "fatos", "brasil"]
    seen, out = set(), []
    for t in base + generic:
        c = _clean_tag(t)
        if c and c not in seen:
            seen.add(c); out.append(c)
    return out[:12]
