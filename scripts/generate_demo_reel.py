"""
Gera um demo reel de prova de qualidade — vídeos PT-BR nos nichos mais lucrativos.
Uso: py -3.12 scripts/generate_demo_reel.py

Salva os vídeos em app/static/outputs/demos/ para uso como portfólio de venda.
"""
import sys, shutil, subprocess, json, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
import logging; logging.disable(logging.WARNING)

from dotenv import load_dotenv
load_dotenv()

from app.models.video_request import VideoRequest
from app.routes.video import generate_video
from app.services.video_editor import _find_ffmpeg

DEMOS = [
    {"topic": "3 erros que mantêm você pobre", "niche": "finanças", "style": "viral", "grade_hint": "dark"},
    {"topic": "como a inteligência artificial vai mudar seu trabalho", "niche": "tecnologia", "style": "educativo"},
    {"topic": "o hábito de 5 minutos que muda sua vida", "niche": "motivação", "style": "motivacional"},
]

OUT = Path("app/static/outputs")
DEMO_DIR = OUT / "demos"
DEMO_DIR.mkdir(parents=True, exist_ok=True)

ff = _find_ffmpeg()
report = []

for i, d in enumerate(DEMOS, 1):
    print(f"\n[{i}/{len(DEMOS)}] Gerando: {d['topic']} ({d['niche']})")
    t0 = time.time()
    try:
        req = VideoRequest(
            topic=d["topic"],
            duration=18,
            style=d["style"],
            voice_mode="api",
            background="real",
            add_intro=True,
            add_outro=True,
            music=True,
        )
        resp = generate_video(req, current_user={"id": "demo-reel", "email": "demo@demo.com"})
        if not resp.success:
            print(f"   FALHOU: {resp.message}")
            continue

        # Acha o vídeo recém-gerado e move para demos/
        vids = sorted(OUT.glob("video_*.mp4"), key=lambda p: p.stat().st_mtime)
        src = vids[-1]
        dest = DEMO_DIR / f"demo_{i}_{d['niche']}.mp4"
        shutil.copy2(src, dest)

        # Probe de qualidade
        r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json",
                            "-show_streams", "-show_format", str(dest)],
                           capture_output=True, text=True)
        data = json.loads(r.stdout)
        v = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
        a = next((s for s in data["streams"] if s["codec_type"] == "audio"), {})
        elapsed = time.time() - t0

        info = {
            "demo": dest.name,
            "topic": d["topic"],
            "niche": d["niche"],
            "size_kb": dest.stat().st_size // 1024,
            "duration_s": round(float(data["format"].get("duration", 0)), 1),
            "video": f"{v.get('codec_name')} {v.get('width')}x{v.get('height')} {v.get('pix_fmt')}",
            "audio": f"{a.get('codec_name')} {a.get('sample_rate')}Hz {a.get('channels')}ch",
            "gen_time_s": round(elapsed, 1),
            "script": resp.script,
        }
        report.append(info)
        print(f"   OK: {dest.name} | {info['duration_s']}s | {info['video']} | {info['audio']} | gerado em {info['gen_time_s']}s")
    except Exception as e:
        import traceback; traceback.print_exc()

# Salva relatório de qualidade
(DEMO_DIR / "quality_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"\n=== {len(report)} demos gerados em {DEMO_DIR} ===")
print("Relatório de qualidade: demos/quality_report.json")
