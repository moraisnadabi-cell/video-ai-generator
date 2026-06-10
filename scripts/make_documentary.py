"""
Runner de teste do documentário de vida cotidiana (v1, formato YouTube 16:9).

Pega uma PASTA com seus clipes/fotos + um tema, e gera um documentário narrado.
Sem UI ainda — é o jeito mais rápido de você ver o resultado e responder a única
pergunta que importa: "isso eu postaria?".

Uso:
    py -3.12 scripts/make_documentary.py "manhã na feira da cidade" "C:\\caminho\\dos\\clipes"
    py -3.12 scripts/make_documentary.py "meu cafezinho" ./clipes --seconds 45 --voice masculina
    py -3.12 scripts/make_documentary.py "produto X" ./fotos --mode produto

Os arquivos são usados na ORDEM ALFABÉTICA do nome (renomeie 01_, 02_… para controlar).
Precisa de GROQ_API_KEY no .env (roteiro) e ffmpeg no PATH.
"""
import argparse
import sys
from pathlib import Path

# permite rodar de qualquer lugar (adiciona a raiz do projeto ao path)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

_MEDIA_EXTS = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif",
    ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm",
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Gera um documentário a partir dos seus clipes/fotos.")
    ap.add_argument("theme", help="Tema do documentário (ex: 'manhã na feira').")
    ap.add_argument("folder", help="Pasta com os clipes/fotos.")
    ap.add_argument("--seconds", type=int, default=60, help="Duração-alvo da narração (10-300).")
    ap.add_argument("--mode", choices=["vida", "produto"], default="vida")
    ap.add_argument("--fatos", default="", help="O que ACONTECEU DE VERDADE (1-3 frases). "
                    "Com isso a IA narra seu dia real em vez de inventar.")
    ap.add_argument("--pace", type=float, default=0.90,
                    help="Ritmo da narração (atempo). 1.0=normal, 0.90=mais calmo (default), 0.85=bem lento.")
    ap.add_argument("--voice", default="masculina", help="feminina | masculina")
    ap.add_argument("--narrator", default="", help="Persona (vazio = usa --voice direto). Ex: dark, epico")
    ap.add_argument("--voice-mode", dest="voice_mode", choices=["api", "local"], default="api",
                    help="api = edge-tts; local = voz clonada XTTS (HF Space, mais lento).")
    ap.add_argument("--music", default="", help="Caminho de um MP3 de fundo (opcional).")
    ap.add_argument("--sem-ambiente", dest="sem_ambiente", action="store_true",
                    help="Desliga o som ambiente dos vídeos (deixa só a narração).")
    ap.add_argument("--out", default=str(ROOT / "app" / "static" / "outputs" / "documentaries"))
    args = ap.parse_args()

    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"[ERRO] Pasta nao encontrada: {folder}")
        return 1

    # Procura fotos/vídeos na pasta E em subpastas (ex.: uma subpasta "videos").
    clips = sorted(
        (p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in _MEDIA_EXTS),
        key=lambda p: str(p).lower(),
    )
    if not clips:
        print(f"[ERRO] Nenhuma foto/video em {folder} (nem subpastas)")
        return 1
    rel = [str(c.relative_to(folder)) for c in clips]
    print(f"[{len(clips)} arquivos] " + ", ".join(rel[:10]) + (" ..." if len(rel) > 10 else ""))

    from app.services.documentary.documentary_video import generate_documentary

    print(f"[GERANDO] '{args.theme}' ({args.mode}, ~{args.seconds}s)...")
    result = generate_documentary(
        theme=args.theme,
        clip_paths=clips,
        out_dir=Path(args.out),
        target_seconds=args.seconds,
        mode=args.mode,
        facts=args.fatos,
        pace=args.pace,
        voice=args.voice,
        narrator=args.narrator,
        voice_mode=args.voice_mode,
        music_path=Path(args.music) if args.music else None,
        ambient=not args.sem_ambiente,
    )
    if not result:
        print("[ERRO] Falhou. Veja os logs acima.")
        return 1

    print("\n[PRONTO]")
    print(f"   Video:  {result['video_path']}")
    print(f"   Titulo: {result['title']}")
    print(f"   Narracao ({result['word_count']} palavras):\n   {result['narration'][:300]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
