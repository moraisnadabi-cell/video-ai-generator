"""Gera capa do ebook Vendas com IA em PIL."""
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1200, 1600
GOLD    = (200, 161,   0)
GOLD_LT = (255, 215,   0)
DARK    = ( 15,  20,  55)
DARK2   = ( 10,  14,  38)
WHITE   = (255, 255, 255)
MUTED   = (180, 175, 160)

WIN = Path("C:/Windows/Fonts")

def font(names, size):
    for n in names:
        try:
            return ImageFont.truetype(str(WIN / n), size)
        except Exception:
            pass
    return ImageFont.load_default()

def cx(draw, text, y, fnt, color, shadow=True):
    bb = fnt.getbbox(text)
    tw = bb[2] - bb[0]
    x = (W - tw) // 2
    if shadow:
        draw.text((x + 4, y + 4), text, font=fnt, fill=(0, 0, 0, 140))
    draw.text((x, y), text, font=fnt, fill=color)

# ── Fundo gradiente ────────────────────────────────────────────────────────────
img = Image.new("RGB", (W, H), DARK2)
draw = ImageDraw.Draw(img)
for y in range(H):
    t = y / H
    r = int(DARK2[0] + (DARK[0] - DARK2[0]) * t)
    g = int(DARK2[1] + (DARK[1] - DARK2[1]) * t)
    b = int(DARK2[2] + (DARK[2] - DARK2[2]) * t)
    draw.line([(0, y), (W, y)], fill=(r, g, b))

# ── Padrão de circuito ─────────────────────────────────────────────────────────
rng = random.Random(42)
for _ in range(60):
    x = rng.randint(0, W)
    y = rng.randint(0, H)
    ln = rng.randint(40, 200)
    a  = rng.randint(25, 65)
    c  = (int(GOLD[0]*a//100), int(GOLD[1]*a//100), 0)
    if rng.choice([True, False]):
        draw.line([(x, y), (x+ln, y)], fill=c, width=1)
        draw.ellipse([(x+ln-3, y-3), (x+ln+3, y+3)], fill=c)
        # galho vertical
        if rng.random() > 0.5:
            bl = rng.randint(20, 80)
            bx = rng.randint(x, x+ln)
            draw.line([(bx, y), (bx, y+bl)], fill=c, width=1)
    else:
        draw.line([(x, y), (x, y+ln)], fill=c, width=1)
        draw.ellipse([(x-3, y+ln-3), (x+3, y+ln+3)], fill=c)

# ── Glow dourado no topo ───────────────────────────────────────────────────────
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
gd   = ImageDraw.Draw(glow)
for radius in range(350, 0, -15):
    a = int(22 * (1 - radius / 350))
    gd.ellipse([(W//2 - radius*2, -radius*2//3), (W//2 + radius*2, radius*2//3)],
               fill=(*GOLD, a))
img  = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
draw = ImageDraw.Draw(img)

# ── Borda dupla ────────────────────────────────────────────────────────────────
draw.rectangle([(28, 28), (W-28, H-28)], outline=(100, 80, 0), width=1)
draw.rectangle([(38, 38), (W-38, H-38)], outline=(60, 48, 0), width=1)

# ── Linhas separadoras ─────────────────────────────────────────────────────────
draw.rectangle([(80, 420), (W-80, 423)],  fill=GOLD)
draw.rectangle([(80, 1080), (W-80, 1083)], fill=GOLD)

# ── Fontes ─────────────────────────────────────────────────────────────────────
f_tag   = font(["arialbd.ttf", "calibrib.ttf"], 19)
f_title = font(["impact.ttf",  "arialbd.ttf"],  120)
f_ia    = font(["impact.ttf",  "arialbd.ttf"],  200)
f_sub   = font(["georgia.ttf", "arial.ttf"],    34)
f_item  = font(["arialbd.ttf", "arial.ttf"],    22)
f_price = font(["impact.ttf",  "arialbd.ttf"],  80)
f_psmall= font(["arialbd.ttf", "arial.ttf"],    20)

# ── Tag EBOOK 2026 ────────────────────────────────────────────────────────────
tag_w, tag_h = 230, 40
tx = (W - tag_w) // 2
draw.rounded_rectangle([(tx, 64), (tx+tag_w, 64+tag_h)], radius=4, fill=GOLD)
t = "E B O O K   2 0 2 6"
bb = f_tag.getbbox(t); tw = bb[2]-bb[0]
draw.text(((W-tw)//2, 74), t, font=f_tag, fill=(10, 10, 35))

# ── VENDAS COM ────────────────────────────────────────────────────────────────
cx(draw, "VENDAS COM", 130, f_title, WHITE)

# ── IA (grande, dourado) ───────────────────────────────────────────────────────
cx(draw, "IA", 250, f_ia, GOLD_LT)

# ── Linha separadora pequena ──────────────────────────────────────────────────
draw.rectangle([(W//2-60, 395), (W//2+60, 398)], fill=GOLD)

# ── Subtítulo ─────────────────────────────────────────────────────────────────
cx(draw, "Como Fechar Mais Negócios", 432, f_sub, MUTED, shadow=False)
cx(draw, "em Metade do Tempo", 476, f_sub, MUTED, shadow=False)

# ── Bullets ───────────────────────────────────────────────────────────────────
items = [
    "50 prompts prontos — copie, cole e use hoje",
    "Da prospecção ao fechamento",
    "Respostas para as 7 objeções mais comuns",
    "Bônus: Pack completo de prompts por etapa",
]
yi = 530
for item in items:
    draw.ellipse([(92, yi+7), (104, yi+19)], fill=GOLD)
    draw.text((120, yi+2), item, font=f_item, fill=(195, 190, 175))
    yi += 44

# ── Preço ─────────────────────────────────────────────────────────────────────
px1, py1 = W//2-160, 1108
px2, py2 = W//2+160, 1238
draw.rounded_rectangle([(px1, py1), (px2, py2)], radius=10, fill=GOLD)
cx(draw, "R$ 37", 1112, f_price, (12, 10, 35))
cx(draw, "Acesso imediato ao PDF", 1207, f_psmall, (40, 32, 5), shadow=False)

# ── Garantia ─────────────────────────────────────────────────────────────────
cx(draw, "Garantia incondicional de 7 dias", 1275, f_psmall, MUTED, shadow=False)

# ── Rodapé ────────────────────────────────────────────────────────────────────
cx(draw, "vendascomia.com.br", 1540, f_psmall, (70, 65, 50), shadow=False)

# ── Salva ─────────────────────────────────────────────────────────────────────
out = Path(__file__).parent.parent / "docs" / "ebook" / "capa_ebook.jpg"
img.save(str(out), "JPEG", quality=95)
print(f"Capa: {out}  ({out.stat().st_size // 1024} KB)")
