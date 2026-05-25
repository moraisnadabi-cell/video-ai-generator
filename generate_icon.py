"""
Gera o ícone 1024x1024px para o TikTok Developer Console.
Salva em: app_icon_1024.png
"""
from PIL import Image, ImageDraw, ImageFont
import math

SIZE = 1024
img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# ── Fundo com gradiente diagonal (preto profundo → roxo escuro) ───────────────
bg = Image.new("RGB", (SIZE, SIZE))
bg_draw = ImageDraw.Draw(bg)
for y in range(SIZE):
    t = y / SIZE
    r = int(8   + t * 30)
    g = int(8   + t * 5)
    b = int(15  + t * 40)
    bg_draw.line([(0, y), (SIZE, y)], fill=(r, g, b))
img = bg.convert("RGBA")
draw = ImageDraw.Draw(img)

# ── Cantos arredondados (máscara) ─────────────────────────────────────────────
radius = 200
mask = Image.new("L", (SIZE, SIZE), 0)
mask_draw = ImageDraw.Draw(mask)
mask_draw.rounded_rectangle([0, 0, SIZE, SIZE], radius=radius, fill=255)
img.putalpha(mask)
draw = ImageDraw.Draw(img)

# ── Círculo de brilho central ─────────────────────────────────────────────────
cx, cy = SIZE // 2, SIZE // 2
for r in range(420, 0, -1):
    t = r / 420
    alpha = int((1 - t) * 35)
    col = (120, 60, 220, alpha)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)

# ── Hexágono de fundo (símbolo de AI) ─────────────────────────────────────────
def hexagon(cx, cy, size, angle_offset=0):
    pts = []
    for i in range(6):
        angle = math.radians(60 * i + angle_offset)
        pts.append((cx + size * math.cos(angle), cy + size * math.sin(angle)))
    return pts

hex_pts = hexagon(cx, cy, 340, 30)
draw.polygon(hex_pts, fill=(20, 12, 45, 200))

hex_border = hexagon(cx, cy, 340, 30)
# Borda gradiente (simulada com linhas)
for i in range(6):
    p1 = hex_border[i]
    p2 = hex_border[(i + 1) % 6]
    draw.line([p1, p2], fill=(180, 100, 255, 220), width=6)

# ── Ícone de play (triângulo) ─────────────────────────────────────────────────
play_cx, play_cy = cx - 20, cy
play_size = 160
play_pts = [
    (play_cx - play_size * 0.45, play_cy - play_size * 0.55),
    (play_cx - play_size * 0.45, play_cy + play_size * 0.55),
    (play_cx + play_size * 0.65, play_cy),
]
# Sombra do play
shadow_pts = [(x + 6, y + 6) for x, y in play_pts]
draw.polygon(shadow_pts, fill=(0, 0, 0, 80))
# Play com gradiente dourado
draw.polygon(play_pts, fill=(255, 215, 0, 255))

# ── Linha de ondas (símbolo de AI/áudio) ──────────────────────────────────────
wave_y = cy + 200
wave_w = 300
wave_pts = []
steps = 80
for i in range(steps + 1):
    x = cx - wave_w + (2 * wave_w * i / steps)
    amp = 28 * math.sin(math.pi * i / steps)
    y_wave = amp * math.sin(i * 0.6)
    wave_pts.append((x, wave_y + y_wave))

for i in range(len(wave_pts) - 1):
    t = i / len(wave_pts)
    r2 = int(255 * (1 - t) + 180 * t)
    g2 = int(100 * (1 - t) + 60 * t)
    b2 = int(0   * (1 - t) + 255 * t)
    draw.line([wave_pts[i], wave_pts[i + 1]], fill=(r2, g2, b2, 220), width=5)

# ── Texto "AI" pequeno no canto superior direito ─────────────────────────────
try:
    font_big = ImageFont.truetype("arial.ttf", 72)
    font_small = ImageFont.truetype("arial.ttf", 44)
except Exception:
    font_big = ImageFont.load_default()
    font_small = font_big

draw.text((cx + 155, cy - 310), "AI", font=font_big, fill=(255, 215, 0, 230))

# ── Pontos de brilho espalhados ───────────────────────────────────────────────
import random
random.seed(42)
for _ in range(18):
    sx = random.randint(80, SIZE - 80)
    sy = random.randint(80, SIZE - 80)
    sr = random.randint(2, 5)
    sa = random.randint(80, 180)
    draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(255, 255, 255, sa))

# ── Salvar ────────────────────────────────────────────────────────────────────
out = "app_icon_1024.png"
final = img.convert("RGB")
final.save(out, "PNG", quality=100)
print(f"Ícone salvo: {out}")
