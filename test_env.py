"""
Script de diagnóstico: verifica se o ambiente está configurado corretamente.
Execute com: python test_env.py
"""
import os
import shutil
import sys

from dotenv import load_dotenv

load_dotenv()


def check(label: str, ok: bool, detail: str = "") -> bool:
    status = "OK" if ok else "ERRO"
    line = f"  [{status}] {label}"
    if detail:
        line += f"  —  {detail}"
    print(line)
    return ok


print("\n" + "=" * 55)
print("  Video AI Generator — Diagnóstico de Ambiente")
print("=" * 55 + "\n")

all_ok = True

# Python
py_ok = sys.version_info >= (3, 12)
all_ok &= check(
    "Python 3.12+",
    py_ok,
    f"versão atual: {sys.version.split()[0]}",
)

# .env / token Replicate
token = os.getenv("REPLICATE_API_TOKEN", "")
token_ok = bool(token and token.startswith("r8_"))
all_ok &= check(
    "REPLICATE_API_TOKEN no .env",
    token_ok,
    f"{token[:14]}..." if token_ok else "não encontrado ou inválido",
)

# FastAPI
try:
    import fastapi
    all_ok &= check("FastAPI instalado", True, fastapi.__version__)
except ImportError:
    all_ok &= check("FastAPI instalado", False, "pip install fastapi")

# Uvicorn
try:
    import uvicorn
    all_ok &= check("Uvicorn instalado", True, uvicorn.__version__)
except ImportError:
    all_ok &= check("Uvicorn instalado", False, "pip install uvicorn[standard]")

# Replicate
try:
    import replicate
    try:
        import importlib.metadata
        rep_ver = importlib.metadata.version("replicate")
    except Exception:
        rep_ver = "instalado"
    all_ok &= check("Replicate instalado", True, rep_ver)
except ImportError:
    all_ok &= check("Replicate instalado", False, "pip install replicate")

# Pillow
try:
    from PIL import Image
    import PIL
    all_ok &= check("Pillow instalado", True, PIL.__version__)
except ImportError:
    all_ok &= check("Pillow instalado", False, "pip install Pillow")

# Jinja2
try:
    import jinja2
    all_ok &= check("Jinja2 instalado", True, jinja2.__version__)
except ImportError:
    all_ok &= check("Jinja2 instalado", False, "pip install Jinja2")

# FFmpeg
ffmpeg_path = shutil.which("ffmpeg")
ffmpeg_ok = ffmpeg_path is not None
all_ok &= check(
    "FFmpeg no PATH",
    ffmpeg_ok,
    ffmpeg_path if ffmpeg_ok else "Baixe em: https://github.com/BtbN/FFmpeg-Builds/releases",
)

# Diretório de saída
from pathlib import Path
output_dir = Path("app/static/outputs")
output_dir.mkdir(parents=True, exist_ok=True)
all_ok &= check("Diretório app/static/outputs", output_dir.is_dir())

# Resultado final
print()
if all_ok:
    print("  Tudo certo! Para iniciar o servidor:")
    print()
    print("    python -m uvicorn app.main:app --reload")
    print()
    print("  Depois acesse: http://127.0.0.1:8000")
else:
    print("  Corrija os erros acima antes de iniciar o servidor.")
    print("  Para instalar todas as dependências:")
    print()
    print("    pip install -r requirements.txt")

print("\n" + "=" * 55 + "\n")
