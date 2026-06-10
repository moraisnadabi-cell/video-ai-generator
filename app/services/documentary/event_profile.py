"""
Event Understanding Lite (Fase 1) — descobre QUE EVENTO é este.

Junta os sinais baratos que já temos: o que a visão LEU nas imagens (faixas,
banners, camisetas — `visible_text`), o que ela VIU (`desc`), a data do EXIF
das fotos, o tema e os fatos do usuário → 1 chamada Groq monta a hipótese:
nome do evento, organização, lugar, tipo, data.

Princípios:
- Hipótese, não verdade: `confidence` baixa → o roteiro NÃO usa (e a futura
  tela "O que eu entendi" pede confirmação antes).
- Só preencher campo com EVIDÊNCIA (texto visível / fatos / EXIF). Inventar
  nome de festa erra o santo padroeiro e queima a confiança — melhor null.
- Falha graciosa: qualquer erro devolve None e o pipeline segue como antes.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}

# Tags EXIF: 36867 = DateTimeOriginal (IFD Exif), 306 = DateTime (IFD0)
_TAG_DT_ORIGINAL = 36867
_TAG_DT = 306
_IFD_EXIF = 34665


@dataclass
class EventProfile:
    event_name: str = ""       # "47ª Festa de Santo Antônio"
    organization: str = ""     # "Paróquia São José"
    location: str = ""         # cidade/lugar, só se houver evidência
    event_type: str = ""       # festa | culto | escola | comercio | conferencia | outro
    date_str: str = ""         # "2026-06-08" (EXIF)
    time_of_day: str = ""      # manhã | tarde | noite
    confidence: str = "baixa"  # alta | media | baixa

    def as_dict(self) -> dict:
        return asdict(self)

    @property
    def usable(self) -> bool:
        """Bom o suficiente p/ entrar no roteiro sem confirmação humana."""
        return self.confidence in ("alta", "media") and bool(
            self.event_name or self.organization or self.event_type)


def read_exif_dates(paths: list) -> tuple[str, str]:
    """
    (date_str, time_of_day) da foto mais antiga com EXIF. ("", "") se nada.
    Lê só headers (PIL) — custo ~zero, nenhuma dependência nova.
    """
    best = None
    for p in paths:
        p = Path(p)
        if p.suffix.lower() not in _IMAGE_EXTS:
            continue
        try:
            from PIL import Image
            exif = Image.open(p).getexif()
            raw = exif.get_ifd(_IFD_EXIF).get(_TAG_DT_ORIGINAL) or exif.get(_TAG_DT)
            if not raw:
                continue
            m = re.match(r"(\d{4}):(\d{2}):(\d{2})\s+(\d{2}):", str(raw))
            if not m:
                continue
            key = f"{m.group(1)}-{m.group(2)}-{m.group(3)} {m.group(4)}"
            if best is None or key < best:
                best = key
        except Exception:
            continue
    if not best:
        return "", ""
    date_str, hour = best.split(" ")
    h = int(hour)
    tod = "manhã" if 5 <= h < 12 else ("tarde" if 12 <= h < 18 else "noite")
    return date_str, tod


_PROMPT = """\
Você identifica QUE EVENTO aparece num conjunto de fotos/vídeos de um usuário brasileiro.

Tema dado pelo usuário: "{theme}"
{facts_line}{date_line}
O que a IA VIU em cada mídia:
{descs}

TEXTOS LEGÍVEIS nas imagens (faixas, banners, camisetas, letreiros) — a evidência mais forte:
{texts}

Responda SOMENTE com JSON:
{{"event_name":"", "organization":"", "location":"", "event_type":"festa|culto|escola|comercio|conferencia|outro", "confidence":"alta|media|baixa"}}

REGRAS CRÍTICAS:
- Preencha um campo SOMENTE com base em evidência acima (texto visível > fatos > descrições). Sem evidência → "".
- NUNCA invente nome de evento, santo, igreja ou cidade. Errar o nome é pior que deixar vazio.
- confidence="alta" só se o nome/organização veio de TEXTO VISÍVEL ou dos fatos do usuário.
- event_type pode ser inferido das descrições (ex.: púlpito/louvor → culto)."""


def build_event_profile(
    perceptions: list, clip_paths: list, theme: str, facts: str = "",
) -> EventProfile | None:
    """Agrega sinais → 1 chamada Groq → EventProfile. None em falha (graciosa)."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None

    descs = [p["desc"] for p in perceptions if p and p.get("desc")]
    texts = [p["visible_text"] for p in perceptions if p and p.get("visible_text")]
    date_str, tod = read_exif_dates(clip_paths)
    if not descs and not texts and not facts:
        return None

    prompt = _PROMPT.format(
        theme=theme,
        facts_line=(f'O que o usuário disse que aconteceu: "{facts}"\n' if facts.strip() else ""),
        date_line=(f"Data das fotos (EXIF): {date_str}, {tod}\n" if date_str else ""),
        descs="\n".join(f"- {d}" for d in descs) or "- (nada)",
        texts="\n".join(f'- "{t}"' for t in texts) or "- (nenhum)",
    )
    try:
        from groq import Groq
        resp = Groq(api_key=api_key).chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=300, temperature=0.2,
        )
        raw = resp.choices[0].message.content.strip()
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        data = json.loads(m.group()) if m else {}
    except Exception as exc:
        logger.warning(f"[event] perfil falhou ({type(exc).__name__}): {exc}")
        return None

    conf = str(data.get("confidence", "baixa")).lower()
    profile = EventProfile(
        event_name=str(data.get("event_name", "") or "").strip()[:120],
        organization=str(data.get("organization", "") or "").strip()[:120],
        location=str(data.get("location", "") or "").strip()[:80],
        event_type=str(data.get("event_type", "") or "").strip().lower()[:20],
        date_str=date_str, time_of_day=tod,
        confidence=conf if conf in ("alta", "media", "baixa") else "baixa",
    )
    logger.info(f"[event] perfil: {profile.event_name or '?'} | "
                f"{profile.organization or '?'} | {profile.event_type or '?'} "
                f"({profile.confidence})")
    return profile


def event_block(profile: EventProfile | None) -> str:
    """Bloco "O EVENTO" p/ o prompt do roteiro (vazio se perfil fraco)."""
    if not profile or not profile.usable:
        return ""
    parts = []
    if profile.event_name:
        parts.append(f"Nome do evento: {profile.event_name}")
    if profile.organization:
        parts.append(f"Organização: {profile.organization}")
    if profile.location:
        parts.append(f"Lugar: {profile.location}")
    if profile.date_str:
        when = profile.date_str + (f", pela {profile.time_of_day}" if profile.time_of_day else "")
        parts.append(f"Quando: {when}")
    if not parts:
        return ""
    lst = "\n".join(f"- {p}" for p in parts)
    return (
        "\nO EVENTO (identificado nas imagens/fatos — cite o NOME com naturalidade "
        "na narração, sem inventar nada além disto):\n" + lst + "\n"
    )
