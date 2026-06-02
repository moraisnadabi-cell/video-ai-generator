"""
Gera o ebook em PDF profissional (formato A5, estilo livro) a partir do markdown.

Uso:
  py -3.12 scripts/generate_ebook_pdf.py [--size a5|a4|6x9]

Saída: docs/ebook/Vendas_com_IA.pdf
- Capa com título/subtítulo
- Tipografia serifada legível (Georgia) + títulos em Oswald
- Caixas destacadas para PROMPTS e DICAS
- Numeração de página, margens de livro
"""
import re
import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4, A5
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_LEFT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.styles import ParagraphStyle

ROOT = Path(__file__).parent.parent
SRC = ROOT / "docs" / "ebook" / "vendas_com_ia.md"
OUT = ROOT / "docs" / "ebook" / "Vendas_com_IA.pdf"

# ── Cores da marca ────────────────────────────────────────────────────────────
GOLD = colors.HexColor("#C8A100")
DARK = colors.HexColor("#1a1a2e")
INK = colors.HexColor("#222222")
BOX_BG = colors.HexColor("#F4F1E8")     # creme para caixa de prompt
BOX_BORDER = colors.HexColor("#C8A100")
TIP_BG = colors.HexColor("#EEF4FF")     # azul claro para dica
MUTED = colors.HexColor("#666666")


def _try_font(name: str, path: Path) -> bool:
    try:
        if path.exists():
            pdfmetrics.registerFont(TTFont(name, str(path)))
            return True
    except Exception:
        pass
    return False


def _register_fonts():
    """Registra fontes; cada uma isolada para uma falha não derrubar as outras."""
    fonts = {"body": "Helvetica", "body_b": "Helvetica-Bold",
             "body_i": "Helvetica-Oblique", "head": "Helvetica-Bold",
             "title": "Helvetica-Bold"}
    win = Path("C:/Windows/Fonts")

    # Corpo serifado (Georgia) — ideal para leitura de ebook
    if _try_font("Georgia", win / "georgia.ttf"):
        fonts["body"] = "Georgia"
        if _try_font("Georgia-B", win / "georgiab.ttf"): fonts["body_b"] = "Georgia-B"
        if _try_font("Georgia-I", win / "georgiai.ttf"): fonts["body_i"] = "Georgia-I"

    # Títulos — sans bold forte. Tenta candidatos TTF reais do Windows.
    for fname, fpath in [("HeadFont", win / "arialbd.ttf"),
                         ("HeadFont", win / "calibrib.ttf"),
                         ("HeadFont", win / "seguisb.ttf")]:
        if _try_font(fname, fpath):
            fonts["head"] = "HeadFont"
            break

    # Título da capa — impacto (Impact ou Arial Black)
    for fname, fpath in [("TitleFont", win / "impact.ttf"),
                         ("TitleFont", win / "ariblk.ttf")]:
        if _try_font(fname, fpath):
            fonts["title"] = "TitleFont"
            break

    return fonts


_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF←-⇿⬀-⯿️]"
)


def _clean(text: str) -> str:
    text = _EMOJI.sub("", text)
    return text.strip()


def _inline(text: str) -> str:
    """Converte **bold**/*italic* para tags reportlab e escapa XML."""
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", text)
    text = re.sub(r"\[(.+?)\]", r"<font color='#C8A100'><b>[\1]</b></font>", text)  # campos [PREENCHER]
    return text


def build():
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle,
        HRFlowable,
    )

    size = A5
    if "--size" in sys.argv:
        val = sys.argv[sys.argv.index("--size") + 1].lower()
        size = {"a4": A4, "a5": A5, "6x9": (6 * 72, 9 * 72)}.get(val, A5)

    F = _register_fonts()
    PW, PH = size

    styles = {
        "body": ParagraphStyle("body", fontName=F["body"], fontSize=10.5, leading=16,
                               alignment=TA_JUSTIFY, textColor=INK, spaceAfter=8),
        "h_chap": ParagraphStyle("h_chap", fontName=F["head"], fontSize=24, leading=28,
                                  textColor=DARK, spaceBefore=6, spaceAfter=2),
        "h_chap_sub": ParagraphStyle("h_chap_sub", fontName=F["head"], fontSize=15, leading=19,
                                     textColor=GOLD, spaceAfter=14),
        "h_sec": ParagraphStyle("h_sec", fontName=F["head"], fontSize=13, leading=17,
                                textColor=DARK, spaceBefore=12, spaceAfter=5),
        "prompt_t": ParagraphStyle("prompt_t", fontName=F["head"], fontSize=10, leading=13,
                                   textColor=colors.HexColor("#8A6D00"), spaceAfter=4),
        "prompt_b": ParagraphStyle("prompt_b", fontName=F["body"], fontSize=9.5, leading=14,
                                   textColor=INK, alignment=TA_LEFT),
        "tip": ParagraphStyle("tip", fontName=F["body"], fontSize=9.5, leading=14, textColor=INK),
        "list": ParagraphStyle("list", fontName=F["body"], fontSize=10.5, leading=15,
                               leftIndent=12, spaceAfter=4, textColor=INK),
        "quote": ParagraphStyle("quote", fontName=F["body_i"], fontSize=10, leading=15,
                                textColor=MUTED, leftIndent=10, rightIndent=10, spaceAfter=8),
        "cont": ParagraphStyle("cont", fontName=F["body_i"], fontSize=9, leading=13,
                               textColor=MUTED, alignment=TA_CENTER),
    }

    story = _parse(SRC.read_text(encoding="utf-8"), styles, F, PW)

    def _footer(canvas, docu):
        canvas.saveState()
        canvas.setFont(F["body"], 8)
        canvas.setFillColor(MUTED)
        if docu.page > 1:  # capa sem número
            canvas.drawCentredString(PW / 2, 12 * mm, str(docu.page - 1))
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(OUT), pagesize=size,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=20 * mm,
        title="Vendas com IA", author="Video AI Generator",
    )
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    kb = OUT.stat().st_size // 1024
    print(f"PDF gerado: {OUT}  ({kb} KB, formato {int(PW/mm)}x{int(PH/mm)}mm)")


def _prompt_box(lines, styles, F, PW, kind="prompt"):
    from reportlab.platypus import Table, TableStyle, Paragraph
    bg = BOX_BG if kind == "prompt" else TIP_BG
    border = BOX_BORDER if kind == "prompt" else colors.HexColor("#5B8DEF")
    label = "PROMPT" if kind == "prompt" else "DICA"
    inner = []
    inner.append(Paragraph(label, styles["prompt_t"]))
    for ln in lines:
        inner.append(Paragraph(_inline(_clean(ln)), styles["prompt_b"]))
    t = Table([[inner]], colWidths=[PW - 36 * mm - 10 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.5, border),
        ("LINEBEFORE", (0, 0), (0, -1), 3, border),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    return t


def _parse(md: str, styles, F, PW):
    from reportlab.platypus import Paragraph, Spacer, PageBreak, HRFlowable

    story = []
    lines = md.split("\n")
    i = 0
    first_h1_done = False

    # ── Capa ──────────────────────────────────────────────────────────────────
    story.append(Spacer(1, 40 * mm))
    story.append(Paragraph("VENDAS COM IA", ParagraphStyle(
        "cover_t", fontName=F["title"], fontSize=40, leading=44,
        textColor=DARK, alignment=TA_CENTER)))
    story.append(Spacer(1, 8 * mm))
    story.append(HRFlowable(width="40%", thickness=2, color=GOLD, hAlign="CENTER"))
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph("Como Fechar Mais Negócios em Metade do Tempo", ParagraphStyle(
        "cover_s", fontName=F["head"], fontSize=15, leading=20,
        textColor=GOLD, alignment=TA_CENTER)))
    story.append(Spacer(1, 14 * mm))
    story.append(Paragraph(
        "O guia direto ao ponto para usar inteligência artificial em cada etapa da venda — "
        "da prospecção ao fechamento — com prompts prontos para copiar e colar hoje.",
        ParagraphStyle("cover_d", fontName=F["body_i"], fontSize=11, leading=17,
                       textColor=MUTED, alignment=TA_CENTER)))
    story.append(PageBreak())

    while i < len(lines):
        raw = lines[i]
        line = raw.strip()

        if not line:
            i += 1; continue

        # Título principal do conteúdo (# VENDAS...) — já está na capa, pula o bloco
        if line.startswith("# "):
            i += 1
            # pula a linha de subtítulo ### logo abaixo e o itálico
            while i < len(lines) and (lines[i].strip().startswith("###") or
                                      lines[i].strip().startswith("*") or not lines[i].strip()):
                i += 1
            continue

        # Separadores --- → quebra de página entre capítulos grandes
        if line == "---":
            i += 1; continue

        # Capítulo (## )
        if line.startswith("## "):
            story.append(PageBreak())
            story.append(Paragraph(_clean(line[3:]), styles["h_chap"]))
            i += 1
            # subtítulo do capítulo (### logo abaixo)
            if i < len(lines) and lines[i].strip().startswith("### "):
                story.append(Paragraph(_clean(lines[i].strip()[4:]), styles["h_chap_sub"]))
                i += 1
            continue

        # Seção (### ) ou (#### )
        if line.startswith("### ") or line.startswith("#### "):
            txt = line.lstrip("#").strip()
            story.append(Paragraph(_clean(txt), styles["h_sec"]))
            i += 1; continue

        # Blockquote (caixa) — coleta linhas consecutivas com >
        if line.startswith(">"):
            block = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                content = lines[i].strip()[1:].strip()
                if content:
                    block.append(content)
                i += 1
            joined = " ".join(block)
            kind = "tip" if ("DICA" in _clean(joined).upper()[:30] or "💡" in joined) else \
                   ("prompt" if "PROMPT" in joined.upper()[:40] else "quote")
            if kind == "quote":
                story.append(Paragraph(_inline(_clean(joined)), styles["quote"]))
            else:
                # remove o rótulo PROMPT/DICA da primeira linha (já vira título da caixa)
                clean_block = []
                for b in block:
                    b2 = re.sub(r"^\*\*PROMPT[^*]*\*\*\s*", "", b)
                    b2 = re.sub(r"^\*\*.*?DICA.*?\*\*\s*", "", b2)
                    clean_block.append(b2)
                story.append(_prompt_box(clean_block, styles, F, PW, kind))
                story.append(Spacer(1, 6))
            continue

        # Lista
        if re.match(r"^(\d+\.|[-*])\s", line):
            while i < len(lines) and re.match(r"^(\d+\.|[-*])\s", lines[i].strip()):
                item = re.sub(r"^(\d+\.|[-*])\s", "", lines[i].strip())
                bullet = "•"
                story.append(Paragraph(f"{bullet}&nbsp;&nbsp;{_inline(_clean(item))}", styles["list"]))
                i += 1
            story.append(Spacer(1, 4))
            continue

        # Continuação em itálico (rodapé do conteúdo)
        if line.startswith("*") and line.endswith("*") and len(line) > 2:
            story.append(Spacer(1, 10))
            story.append(Paragraph(_clean(line.strip("*")), styles["cont"]))
            i += 1; continue

        # Parágrafo normal
        story.append(Paragraph(_inline(_clean(line)), styles["body"]))
        i += 1

    return story


if __name__ == "__main__":
    build()
