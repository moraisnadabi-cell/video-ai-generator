"""
Runner do Retention Cut — transforma SEUS clipes crus num corte de retenção
vertical, legendado e formatado pra postar (TikTok/Reels/Shorts).

Diferente do documentário (que NARRA por cima das suas imagens), aqui o sistema
EDITA o que você gravou: corta as pausas/tempo morto, formata 9:16, aplica grade
cinematográfica e queima legenda karaokê sincronizada com a SUA fala.

Uso:
    # uma pasta inteira (usa todos os vídeos em ordem alfabética)
    py -3.12 scripts/make_reel.py "C:\\caminho\\dos\\clipes"

    # arquivos específicos, na ordem dada
    py -3.12 scripts/make_reel.py 01.mp4 02.mp4 03.mp4

    # opções
    py -3.12 scripts/make_reel.py ./clipes --grade cinematic --fit cover
    py -3.12 scripts/make_reel.py ./clipes --no-captions --no-cut
    py -3.12 scripts/make_reel.py ./clipes --music documentario

Precisa de ffmpeg no PATH. Legenda usa GROQ_API_KEY (.env) — sem ela, sai sem legenda.
Renomeie 01_, 02_… para controlar a ordem dos clipes.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

_VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}


def _collect_inputs(args_inputs: list[str]) -> list[Path]:
    """Aceita pastas (expande p/ vídeos em ordem alfabética) e/ou arquivos soltos."""
    out: list[Path] = []
    for raw in args_inputs:
        p = Path(raw)
        if p.is_dir():
            out.extend(sorted(
                f for f in p.iterdir() if f.suffix.lower() in _VIDEO_EXTS
            ))
        elif p.is_file() and p.suffix.lower() in _VIDEO_EXTS:
            out.append(p)
        else:
            print(f"  ! ignorado (não é vídeo válido): {raw}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Edita seus clipes num corte de retenção vertical.")
    ap.add_argument("inputs", nargs="+", help="Pasta com clipes OU arquivos de vídeo (na ordem).")
    ap.add_argument("--fit", choices=["blur", "cover"], default="blur",
                    help="blur = fundo desfocado (nada cortado); cover = preenche cortando as bordas.")
    ap.add_argument("--grade", choices=["warm", "cinematic", "clean", "none"], default="warm",
                    help="Color grade cinematográfica.")
    ap.add_argument("--no-captions", dest="captions", action="store_false",
                    help="Não queimar legenda karaokê.")
    ap.add_argument("--no-cut", dest="cut", action="store_false",
                    help="Não cortar os silêncios (mantém o tempo bruto).")
    ap.add_argument("--noise-db", type=int, default=-30,
                    help="Limiar de silêncio em dB (mais negativo = corta menos). Padrão -30.")
    ap.add_argument("--min-silence", type=float, default=0.45,
                    help="Pausa mínima (s) para cortar. Padrão 0.45.")
    ap.add_argument("--music", default="", help="Trilha: celebracao|gratidao|institucional|documentario.")
    ap.add_argument("--out", default="", help="Arquivo .mp4 de saída (padrão: app/static/outputs/reels/).")
    args = ap.parse_args()

    inputs = _collect_inputs(args.inputs)
    if not inputs:
        print("Nenhum vídeo encontrado. Passe uma pasta com clipes ou arquivos .mp4/.mov.")
        return 1

    if args.out:
        out_path = Path(args.out)
    else:
        out_dir = ROOT / "app" / "static" / "outputs" / "reels"
        out_path = out_dir / f"reel_{int(time.time())}.mp4"

    print(f"\n🎬 Retention Cut — {len(inputs)} clipe(s)")
    for p in inputs:
        print(f"   • {p.name}")
    print(f"   fit={args.fit} grade={args.grade} cortar_silêncio={args.cut} "
          f"legenda={args.captions} música={args.music or '—'}")
    print("   processando (pode levar 1-3 min)...\n")

    from app.services.retention_cut import make_retention_cut

    t0 = time.time()
    try:
        result = make_retention_cut(
            inputs, out_path,
            fit=args.fit,
            grade=args.grade,
            captions=args.captions,
            cut_silence=args.cut,
            noise_db=args.noise_db,
            min_silence=args.min_silence,
            music_mood=(args.music or None),
        )
    except Exception as exc:
        print(f"❌ Falhou: {exc}")
        return 1

    elapsed = time.time() - t0
    print("✅ Pronto!")
    print(f"   Arquivo:      {result['output']}")
    print(f"   Duração:      {result['duration']}s")
    print(f"   Cenas:        {result['segments_kept']}")
    print(f"   Tempo morto:  −{result['time_removed']}s removidos")
    print(f"   Legenda:      {'sim' if result['captioned'] else 'não'}")
    print(f"   Música:       {'sim' if result['music'] else 'não'}")
    print(f"   Levou:        {elapsed:.0f}s\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
