"""
Serviço de Text-to-Speech.
Ordem de prioridade: XTTS v2 local (voice_mode=local) → ElevenLabs → edge-tts → gTTS
"""
import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

# ── XTTS v2 local ─────────────────────────────────────────────────────────────
_XTTS_SPEAKER_WAV = Path(__file__).parent.parent / "static" / "tts_local" / "locutor_brasil.wav"
_XTTS_CACHE_DIR   = Path.home() / "AppData" / "Local" / "tts"
_XTTS_MODEL_DIR   = _XTTS_CACHE_DIR / "tts_models--multilingual--multi-dataset--xtts_v2"
_XTTS_MODEL_FILE  = _XTTS_MODEL_DIR / "model.pth"  # arquivo principal ~1.8 GB

_xtts_model      = None   # singleton
_xtts_loading    = False  # evita carregamento paralelo


def _xtts_model_ready() -> bool:
    """Retorna True somente se o modelo já está completamente baixado."""
    return _XTTS_MODEL_FILE.exists() and _XTTS_MODEL_FILE.stat().st_size > 100_000_000


def _load_xtts():
    """
    Carrega o modelo XTTS v2 em CPU com timeout de 600s.
    Falha imediatamente se o modelo não estiver baixado para não travar o pipeline.
    """
    global _xtts_model, _xtts_loading
    if _xtts_model is not None:
        return _xtts_model

    if not _xtts_model_ready():
        raise RuntimeError(
            "Modelo XTTS v2 não está baixado ainda.\n"
            "Execute no terminal para baixar (~2.5 GB):\n"
            "  py -3.12 -c \"from TTS.api import TTS; TTS('tts_models/multilingual/multi-dataset/xtts_v2')\"\n"
            "Aguarde o download completo e tente novamente."
        )

    if _xtts_loading:
        raise RuntimeError("XTTS v2: carregamento já em andamento, aguarde.")

    import concurrent.futures
    _xtts_loading = True
    try:
        from TTS.api import TTS as _TTS
        logger.info("XTTS v2: carregando modelo em CPU...")

        def _do_load():
            os.environ["COQUI_TTS_AGREED"] = "1"  # bypass prompt de licença
            return _TTS(
                model_name="tts_models/multilingual/multi-dataset/xtts_v2",
                gpu=False,
                progress_bar=False,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_do_load)
            try:
                _xtts_model = future.result(timeout=600)
            except concurrent.futures.TimeoutError:
                raise RuntimeError("XTTS v2: timeout ao carregar modelo (>600s)")
        logger.info("XTTS v2: modelo pronto.")
    finally:
        _xtts_loading = False
    return _xtts_model


def gerar_narracao_local(texto_roteiro: str, output_path: Path, language: str = "pt") -> Path:
    """
    Clona a voz de locutor_brasil.wav e narra texto_roteiro localmente via XTTS v2.

    - Requer: app/static/tts_local/locutor_brasil.wav (10-30s de voz limpa)
    - Sem GPU: usa CPU (geração ~3-5x tempo real em CPU)
    - Retorna: Path do arquivo .wav gerado

    Em caso de falha retorna None e loga o erro sem travar o pipeline.
    """
    output_path = Path(output_path).with_suffix(".wav")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not _XTTS_SPEAKER_WAV.exists():
        raise RuntimeError(
            f"Arquivo de referência não encontrado: {_XTTS_SPEAKER_WAV}\n"
            "Cole seu áudio de 10-30s em app/static/tts_local/locutor_brasil.wav"
        )

    try:
        tts = _load_xtts()
        logger.info(f"XTTS v2: gerando narração ({len(texto_roteiro.split())} palavras)...")
        tts.tts_to_file(
            text=texto_roteiro,
            speaker_wav=str(_XTTS_SPEAKER_WAV),
            language=language,
            file_path=str(output_path),
        )
        if not output_path.exists() or output_path.stat().st_size < 1000:
            raise RuntimeError("XTTS v2 gerou arquivo vazio.")
        logger.info(f"XTTS v2: {output_path.name} ({output_path.stat().st_size // 1024} KB)")
        return output_path
    except Exception as e:
        raise RuntimeError(f"XTTS v2 falhou: {e}")


def warmup_hf_space(timeout: int = 15) -> bool:
    """
    Acorda o HF Space com uma requisição HTTP leve (sem rodar TTS), para que o
    cold start (que pode levar minutos) não caia no PRIMEIRO usuário a gerar.
    HF Spaces despertam com qualquer requisição. Best-effort e silencioso:
    retorna True se o Space respondeu, False se ainda está acordando/indisponível.
    """
    import requests as _req

    space_url = os.getenv("HF_SPACE_URL", "").rstrip("/")
    if not space_url:
        return False

    headers = {}
    token = os.getenv("HF_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        r = _req.get(f"{space_url}/", headers=headers, timeout=timeout)
        logger.info("[tts] HF Space warm-up: HTTP %s", r.status_code)
        return True
    except Exception as e:
        # 503/timeout aqui é esperado: o Space está despertando. Não é erro fatal.
        logger.info("[tts] HF Space warm-up: ainda acordando (%s)", type(e).__name__)
        return False


def warmup_hf_space_inference(deadline_s: int = 600) -> bool:
    """
    Aquece o HF Space rodando uma inferência XTTS MÍNIMA ("Olá.").

    O modelo XTTS é carregado preguiçosamente (só na primeira inferência), então
    um GET em "/" NÃO carrega o modelo — a primeira inferência real ainda pagaria
    o cold start (~7min em CPU). Esta função dispara um predict curtíssimo: ao
    completar, o modelo fica carregado em cache e a geração do 1º usuário sai rápida.

    Best-effort e silencioso: True se completou, False caso contrário. NUNCA
    levanta exceção (não pode derrubar o startup nem o loop de keep-alive).
    """
    import json as _json
    import time as _time
    import requests as _req

    space_url = os.getenv("HF_SPACE_URL", "").rstrip("/")
    if not space_url:
        return False

    token = os.getenv("HF_TOKEN", "")
    submit_headers = {"Content-Type": "application/json"}
    poll_headers: dict[str, str] = {}
    if token:
        submit_headers["Authorization"] = f"Bearer {token}"
        poll_headers["Authorization"] = f"Bearer {token}"

    try:
        # Submete um predict mínimo (dispara o carregamento do modelo na 1ª vez).
        event_id = None
        for attempt in range(3):
            resp = _req.post(
                f"{space_url}/gradio_api/call/predict",
                json={"data": ["Olá.", "pt"]},
                headers=submit_headers,
                timeout=30,
            )
            if resp.status_code == 503 and attempt < 2:
                logger.info("[tts] HF warm-up: Space dormindo, aguardando 30s (%d/3)...", attempt + 1)
                _time.sleep(30)
                continue
            resp.raise_for_status()
            event_id = resp.json().get("event_id")
            break

        if not event_id:
            logger.info("[tts] HF warm-up: não obteve event_id")
            return False

        deadline = _time.time() + deadline_s
        with _req.get(
            f"{space_url}/gradio_api/call/predict/{event_id}",
            headers=poll_headers,
            stream=True,
            timeout=deadline_s + 20,
        ) as sse_resp:
            sse_resp.raise_for_status()
            current_event = None
            for line in sse_resp.iter_lines(decode_unicode=True):
                if _time.time() > deadline:
                    logger.info("[tts] HF warm-up: timeout (>%ds) — ainda aquecendo", deadline_s)
                    return False
                if not line:
                    continue
                if line.startswith("event:"):
                    current_event = line[6:].strip()
                elif line.startswith("data:") and current_event == "complete":
                    logger.info("[tts] HF Space warm-up: modelo XTTS carregado e em cache ✅")
                    return True
                elif line.startswith("data:") and current_event == "error":
                    logger.info("[tts] HF warm-up: Space retornou erro (continuando)")
                    return False
        return False
    except Exception as e:
        logger.info("[tts] HF Space warm-up (inferência): ainda acordando (%s)", type(e).__name__)
        return False


# Sentinela do protocolo de segmentos com tom (precisa bater com hf_space/app.py)
_HF_SEG_SENTINEL = "@@DOCSEGMENTS@@"


def gerar_narracao_hf_space(
    texto_roteiro: str,
    output_path: Path,
    language: str = "pt",
    segments: list | None = None,
) -> Path:
    """
    Gera narração via HuggingFace Space (XTTS v2, Gradio 5).

    Requer no .env:
        HF_SPACE_URL=https://morais-01-voice-clone.hf.space
        HF_TOKEN=hf_...  (necessário para Space privado)

    Se `segments` for passado (lista de {"text","tone"}), envia no protocolo de
    tom; senão envia texto puro (comportamento idêntico ao anterior).
    """
    import json
    import time
    import requests as _req

    space_url = os.getenv("HF_SPACE_URL", "").rstrip("/")
    hf_token  = os.getenv("HF_TOKEN", "")

    if not space_url:
        raise RuntimeError("HF_SPACE_URL não configurado no .env")

    output_path = Path(output_path).with_suffix(".wav")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Monta o payload: segmentos com tom (sentinela + JSON) ou texto puro
    if segments:
        payload_text = _HF_SEG_SENTINEL + json.dumps(segments, ensure_ascii=False)
    else:
        payload_text = texto_roteiro.strip()

    submit_headers = {"Content-Type": "application/json"}
    if hf_token:
        submit_headers["Authorization"] = f"Bearer {hf_token}"

    logger.info(
        f"HF Space: enviando {len(texto_roteiro.split())} palavras "
        f"({'com tom' if segments else 'texto puro'}) para {space_url}..."
    )

    # Gradio 5: POST /gradio_api/call/predict → {"event_id": "..."}
    event_id = None
    for attempt in range(3):
        try:
            resp = _req.post(
                f"{space_url}/gradio_api/call/predict",
                json={"data": [payload_text, language]},
                headers=submit_headers,
                timeout=30,
            )
            if resp.status_code == 503 and attempt < 2:
                logger.warning(f"HF Space dormindo, aguardando 30s... (tentativa {attempt+1}/3)")
                time.sleep(30)
                continue
            resp.raise_for_status()
            event_id = resp.json()["event_id"]
            break
        except _req.exceptions.Timeout:
            if attempt < 2:
                time.sleep(10)
                continue
            raise RuntimeError("HF Space: timeout ao submeter job")

    if not event_id:
        raise RuntimeError("HF Space: falhou ao submeter job após 3 tentativas")

    # Gradio 5: GET /gradio_api/call/predict/{event_id} → SSE stream
    # Primeira chamada pode demorar até 8 min (download do modelo + geração em CPU)
    poll_headers = {}
    if hf_token:
        poll_headers["Authorization"] = f"Bearer {hf_token}"

    result_data = None
    deadline = time.time() + 600

    with _req.get(
        f"{space_url}/gradio_api/call/predict/{event_id}",
        headers=poll_headers,
        stream=True,
        timeout=620,
    ) as sse_resp:
        sse_resp.raise_for_status()
        current_event = None
        for line in sse_resp.iter_lines(decode_unicode=True):
            if time.time() > deadline:
                raise RuntimeError("HF Space: timeout aguardando resultado (>600s)")
            if not line:
                continue
            if line.startswith("event:"):
                current_event = line[6:].strip()
            elif line.startswith("data:"):
                data_str = line[5:].strip()
                if current_event == "complete":
                    result_data = json.loads(data_str)
                    break
                elif current_event == "error":
                    raise RuntimeError(f"HF Space erro: {data_str}")

    if result_data is None:
        raise RuntimeError("HF Space: SSE encerrou sem resultado 'complete'")

    # Extrai URL do áudio do resultado Gradio 5
    # Usa sempre o campo "path" para construir a URL — o campo "url" pode conter
    # um prefixo /g/ inválido introduzido pelo proxy do HF Space
    audio_info = result_data[0] if result_data else None
    if isinstance(audio_info, dict):
        file_path = audio_info.get("path", "")
        audio_url = f"{space_url}/gradio_api/file={file_path}" if file_path else ""
    elif isinstance(audio_info, str):
        audio_url = audio_info if audio_info.startswith("http") else f"{space_url}/gradio_api/file={audio_info}"
    else:
        raise RuntimeError(f"HF Space: formato inesperado: {result_data}")

    if not audio_url:
        raise RuntimeError(f"HF Space: URL de áudio não encontrada em {result_data}")

    logger.info(f"HF Space: baixando áudio de {audio_url}...")
    dl_headers = {"Authorization": f"Bearer {hf_token}"} if hf_token else {}
    audio_resp = _req.get(audio_url, headers=dl_headers, timeout=60)
    audio_resp.raise_for_status()

    output_path.write_bytes(audio_resp.content)
    if output_path.stat().st_size < 1000:
        raise RuntimeError("HF Space: áudio retornado está vazio")

    logger.info(f"HF Space: {output_path.name} ({output_path.stat().st_size // 1024} KB)")
    return output_path


# ── Personas de narrador ──────────────────────────────────────────────────────
# Cada persona define: voice (feminina/masculina), rate, pitch, script_style
NARRATOR_PROFILES = {
    "comediante": {
        "label": "😂 Comediante",
        "desc":  "Humor, timing e punchlines com pausas",
        "voice": "feminina",
        "rate":  "+8%",
        "pitch": "+4Hz",
        "script_hint": "comedia",
        "use_ssml":   True,
    },
    "apresentador": {
        "label": "🎤 Apresentador",
        "desc":  "Voz neutra e profissional",
        "voice": "feminina",
        "rate":  "+0%",
        "pitch": "+0Hz",
        "script_hint": "",          # usa o estilo padrão
    },
    "dark": {
        "label": "🌑 Narrador Dark",
        "desc":  "Grave, lento e sombrio",
        "voice": "masculina",
        "rate":  "-20%",
        "pitch": "-10Hz",
        "script_hint": "misterioso",
    },
    "coach": {
        "label": "⚡ Coach Energético",
        "desc":  "Animado, rápido e motivador",
        "voice": "feminina",
        "rate":  "+20%",
        "pitch": "+8Hz",
        "script_hint": "motivacional",
    },
    "casual": {
        "label": "😎 Amigo Casual",
        "desc":  "Descontraído, com gírias",
        "voice": "feminina",
        "rate":  "+5%",
        "pitch": "+0Hz",
        "script_hint": "casual",
    },
    "epico": {
        "label": "🎭 Narrador Épico",
        "desc":  "Grandioso, dramático, profundo",
        "voice": "masculina",
        "rate":  "-30%",
        "pitch": "-18Hz",
        "script_hint": "epico",
    },
}

_VOICES = {
    "pt-BR": {
        "feminina":  "pt-BR-FranciscaNeural",
        "masculina": "pt-BR-AntonioNeural",
    },
    "en": {
        "feminina":  "en-US-JennyNeural",
        "masculina": "en-US-GuyNeural",
    },
    "es": {
        "feminina":  "es-ES-ElviraNeural",
        "masculina": "es-ES-AlvaroNeural",
    },
}

# Mantém compatibilidade com código legado (speed string)
_SPEED_MAP = {
    "lento":        "-25%",
    "normal":       "+0%",
    "rapido":       "+25%",
    "muito_rapido": "+50%",
}


def _text_to_comedy_ssml(text: str, voice_name: str, rate: str, pitch: str) -> str:
    """
    Converte roteiro de comédia para SSML, transformando '...' em pausas
    e aplicando prosody para a punchline após cada pausa.
    """
    import html as _html
    parts = text.split("...")
    ssml_parts = []
    for i, part in enumerate(parts):
        safe = _html.escape(part.strip())
        if not safe:
            continue
        if i > 0:
            # Pausa antes da punchline + destaque na entrega
            ssml_parts.append('<break time="750ms"/>')
            ssml_parts.append(f'<prosody pitch="+1st" rate="-5%">{safe}</prosody>')
        else:
            ssml_parts.append(safe)

    inner = " ".join(ssml_parts)
    return (
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        f'xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="pt-BR">'
        f'<voice name="{voice_name}">'
        f'<prosody rate="{rate}" pitch="{pitch}">'
        f'{inner}'
        f'</prosody></voice></speak>'
    )


def _find_ffprobe() -> str:
    import shutil, os
    probe = shutil.which("ffprobe")
    if probe:
        return probe
    winget_base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if winget_base.exists():
        for p in winget_base.glob("Gyan.FFmpeg*/**/ffprobe.exe"):
            return str(p)
    raise FileNotFoundError("ffprobe não encontrado.")


# ── ElevenLabs voice IDs ─────────────────────────────────────────────────────
# eleven_multilingual_v2 suporta pt-BR nativamente

# Mapeamento direto: narrator_key → voice ID (cobre todos os 9 narradores)
_EL_NARRATOR_VOICES: dict[str, str] = {
    "apresentador":  "21m00Tcm4TlvDq8ikWAM",  # Rachel — neutra, profissional
    "cinematico":    "pNInz6obpgDQGcFmaJgB",   # Adam — grave, cinemático
    "vendedor":      "MF3mGyEYCl7XYWbV9V6O",   # Elli — energética, comercial
    "comediante":    "EXAVITQu4vr4xnSDxMaL",   # Bella — animada, versátil
    "dramatico":     "VR6AewLTigWG4xSOukaG",   # Arnold — dramático, intenso
    "suspense":      "pNInz6obpgDQGcFmaJgB",   # Adam — grave, sombrio
    "documentario":  "ErXwobaYiN019PkySvjV",   # Antoni — neutro, autoritativo
    "motivacional":  "MF3mGyEYCl7XYWbV9V6O",   # Elli — alta energia
    "casual":        "EXAVITQu4vr4xnSDxMaL",   # Bella — natural, descontraída
}

# Nomes de exibição para o frontend
_EL_VOICE_DISPLAY_NAMES: dict[str, str] = {
    "21m00Tcm4TlvDq8ikWAM": "Rachel",
    "EXAVITQu4vr4xnSDxMaL": "Bella",
    "MF3mGyEYCl7XYWbV9V6O": "Elli",
    "ErXwobaYiN019PkySvjV":  "Antoni",
    "VR6AewLTigWG4xSOukaG":  "Arnold",
    "pNInz6obpgDQGcFmaJgB":  "Adam",
    "TxGEqnHWrfWFTfGW9XjX":  "Josh",
}

# Fallback por gênero quando narrator não está no mapa
_EL_VOICES = {
    "feminina":  {"default": "EXAVITQu4vr4xnSDxMaL"},   # Bella
    "masculina": {"default": "ErXwobaYiN019PkySvjV"},    # Antoni
}

_EL_SETTINGS = {
    "apresentador":  {"stability": 0.60, "similarity_boost": 0.80, "style": 0.0},
    "cinematico":    {"stability": 0.72, "similarity_boost": 0.82, "style": 0.2},
    "vendedor":      {"stability": 0.35, "similarity_boost": 0.75, "style": 0.5},
    "comediante":    {"stability": 0.30, "similarity_boost": 0.70, "style": 0.4},
    "dramatico":     {"stability": 0.68, "similarity_boost": 0.78, "style": 0.35},
    "suspense":      {"stability": 0.78, "similarity_boost": 0.85, "style": 0.15},
    "documentario":  {"stability": 0.65, "similarity_boost": 0.80, "style": 0.05},
    "motivacional":  {"stability": 0.30, "similarity_boost": 0.72, "style": 0.55},
    "casual":        {"stability": 0.45, "similarity_boost": 0.70, "style": 0.3},
}


_EL_LANG_MAP = {
    "pt-BR": "pt", "pt": "pt",
    "en-US": "en", "en": "en",
    "es-ES": "es", "es": "es",
    "fr":    "fr", "de": "de",
    "it":    "it", "ja": "ja",
}


def _elevenlabs_tts(
    text: str,
    output_path: Path,
    narrator: str = "",
    voice_gender: str = "feminina",
    language: str = "pt-BR",
) -> Path:
    """Gera narração via ElevenLabs API com 1 retry."""
    import requests as _req

    # Strip aspas caso a variável no Railway/env tenha sido salva com aspas
    api_key = os.getenv("ELEVENLABS_API_KEY", "").strip().strip("'\"")
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY não configurada")

    voice_id = (
        os.getenv("ELEVENLABS_VOICE_ID")
        or _EL_NARRATOR_VOICES.get(narrator)
        or _EL_VOICES.get(voice_gender, _EL_VOICES["feminina"]).get("default")
    )

    # eleven_turbo_v2_5 é o modelo gratuito mais capaz (suporta pt-BR via language_code)
    # eleven_multilingual_v2 exige plano Starter (pago) — não usar como padrão
    model_id = os.getenv("ELEVENLABS_MODEL_ID", "eleven_turbo_v2_5")
    lang_code = _EL_LANG_MAP.get(language, "pt")

    settings = _EL_SETTINGS.get(narrator, {"stability": 0.55, "similarity_boost": 0.75, "style": 0.0})
    # language_code só é válido em modelos turbo/flash; multilingual_v2 auto-detecta
    _models_with_lang_code = {"eleven_turbo_v2_5", "eleven_turbo_v2", "eleven_flash_v2_5", "eleven_flash_v2"}
    payload = {
        "text": text,
        "model_id": model_id,
        "voice_settings": {
            "stability":        settings["stability"],
            "similarity_boost": settings["similarity_boost"],
            "style":            settings.get("style", 0.0),
            "use_speaker_boost": True,
        },
    }
    if model_id in _models_with_lang_code:
        payload["language_code"] = lang_code
    headers = {"Accept": "audio/mpeg", "Content-Type": "application/json", "xi-api-key": api_key}
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

    last_err: Exception | None = None
    for attempt in range(2):
        try:
            resp = _req.post(url, headers=headers, json=payload, timeout=90)
            if resp.status_code == 401:
                raise RuntimeError(f"ElevenLabs: API key inválida ou expirada (401). Verifique ELEVENLABS_API_KEY.")
            if resp.status_code == 402:
                raise RuntimeError(f"ElevenLabs: cota de caracteres esgotada ou plano insuficiente (402). Verifique sua conta em elevenlabs.io.")
            if resp.status_code == 429:
                raise RuntimeError(f"ElevenLabs: cota esgotada (429). Usando fallback.")
            resp.raise_for_status()
            mp3_path = output_path.with_suffix(".mp3")
            mp3_path.write_bytes(resp.content)
            if mp3_path.stat().st_size < 1000:
                raise RuntimeError("ElevenLabs retornou áudio vazio")
            logger.info(f"ElevenLabs TTS: {mp3_path.name} ({mp3_path.stat().st_size // 1024} KB)")
            return mp3_path
        except RuntimeError:
            raise
        except Exception as e:
            last_err = e
            if attempt == 0:
                logger.warning(f"ElevenLabs tentativa 1 falhou ({e}), retrying...")
                import time as _t; _t.sleep(2)

    raise RuntimeError(f"ElevenLabs falhou após 2 tentativas: {last_err}")


def _edge_tts_ssml_async(ssml: str, output_path: Path, timeout: int = 120) -> None:
    """Chama edge-tts Python API com SSML e timeout para evitar trava."""
    import asyncio
    import edge_tts as _etts

    async def _run():
        comm = _etts.Communicate(text=ssml)
        await asyncio.wait_for(comm.save(str(output_path)), timeout=timeout)

    try:
        asyncio.run(_run())
    except asyncio.TimeoutError:
        raise RuntimeError(f"edge-tts SSML timeout após {timeout}s")
    except RuntimeError as e:
        if "cannot run nested" in str(e).lower() or "running event loop" in str(e).lower():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                try:
                    pool.submit(asyncio.run, _run()).result(timeout=timeout + 30)
                except concurrent.futures.TimeoutError:
                    raise RuntimeError("edge-tts SSML timeout no executor")
        else:
            raise


def _gtts_fallback(text: str, output_path: Path, language: str = "pt-BR") -> Path:
    """gTTS fallback quando edge-tts é bloqueado pelo servidor (ex: Railway)."""
    import socket
    from gtts import gTTS
    _lang_map = {
        "pt-BR": ("pt", "com.br"),
        "pt":    ("pt", "com.br"),
        "en":    ("en", "com"),
        "en-US": ("en", "com"),
        "es":    ("es", "es"),
        "es-ES": ("es", "es"),
    }
    lang_code, tld = _lang_map.get(language, ("pt", "com.br"))
    # gTTS não expõe timeout nativo — seta timeout de socket globalmente por 60s
    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(60)
    try:
        tts = gTTS(text=text, lang=lang_code, tld=tld, slow=False)
        mp3_path = output_path.with_suffix(".mp3")
        tts.save(str(mp3_path))
    finally:
        socket.setdefaulttimeout(old_timeout)
    if not mp3_path.exists() or mp3_path.stat().st_size < 1000:
        raise RuntimeError("gTTS gerou arquivo vazio")
    logger.info(f"gTTS: {mp3_path.name} ({mp3_path.stat().st_size // 1024} KB)")
    return mp3_path


_LOCAL_AUDIO_PATH = Path(__file__).parent.parent / "static" / "audio" / "default_narration.mp3"


def _use_local_audio(output_path: Path, target_duration: int = 0) -> Path:
    """
    Retorna o áudio local padrão adaptado à duração solicitada.
    Se target_duration > duração do arquivo, loopa com ffmpeg.
    Se target_duration <= duração, corta com ffmpeg.
    Se target_duration == 0, copia direto.
    """
    import shutil
    if not _LOCAL_AUDIO_PATH.exists():
        raise RuntimeError(f"USE_LOCAL_AUDIO=true mas arquivo não encontrado: {_LOCAL_AUDIO_PATH}")
    dest = Path(output_path).with_suffix(".mp3")
    dest.parent.mkdir(parents=True, exist_ok=True)

    if target_duration <= 0:
        shutil.copy2(_LOCAL_AUDIO_PATH, dest)
        logger.info(f"Áudio local copiado: {dest.name} ({dest.stat().st_size // 1024} KB)")
        return dest

    # Adapta duração via ffmpeg: loop infinito → trim em target_duration
    try:
        import shutil as _sh
        ffmpeg = _sh.which("ffmpeg") or "ffmpeg"
        result = subprocess.run([
            ffmpeg, "-y",
            "-stream_loop", "-1",
            "-i", str(_LOCAL_AUDIO_PATH),
            "-t", str(target_duration),
            "-ar", "44100", "-ac", "2",
            "-b:a", "192k",
            str(dest),
        ], capture_output=True, text=True, timeout=60)
        if result.returncode != 0 or not dest.exists() or dest.stat().st_size < 1000:
            raise RuntimeError(result.stderr[:200])
        logger.info(f"Áudio local {target_duration}s: {dest.name} ({dest.stat().st_size // 1024} KB)")
    except Exception as e:
        logger.warning(f"ffmpeg loop falhou ({e}), copiando sem adaptação...")
        shutil.copy2(_LOCAL_AUDIO_PATH, dest)
    return dest


def generate_audio(
    text: str,
    output_path: Path,
    language: str = "pt-BR",
    voice: str = "feminina",
    speed: str = "normal",
    narrator: str = "",
    pitch: str = "+0Hz",
    target_duration: int = 0,
) -> Path:
    """
    Gera narração MP3 usando edge-tts.

    Se `narrator` for passado, usa o perfil de persona correspondente
    (sobrescreve voice, speed e pitch do perfil).
    """
    output_path = Path(output_path).with_suffix(".mp3")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # ── Áudio local (bypass de todas as APIs) ────────────────────────────────
    if os.getenv("USE_LOCAL_AUDIO", "").strip().lower() == "true":
        return _use_local_audio(output_path, target_duration)

    # Resolve perfil de narrador
    profile = NARRATOR_PROFILES.get(narrator)
    if profile:
        voice_gender = profile["voice"]
        rate_str     = profile["rate"]
        pitch_str    = profile["pitch"]
        logger.info(f"Narrador persona: {narrator} ({profile['label']})")
    else:
        voice_gender = voice
        rate_str     = _SPEED_MAP.get(speed, "+0%")
        pitch_str    = pitch

    voices_for_lang = _VOICES.get(language, _VOICES["pt-BR"])
    voice_name = voices_for_lang.get(voice_gender, voices_for_lang["feminina"])

    logger.info(f"TTS | voz={voice_name} | rate={rate_str} | pitch={pitch_str} | {len(text.split())} palavras")

    # ── ElevenLabs (prioridade máxima quando configurado) ─────────────────
    if os.getenv("ELEVENLABS_API_KEY", "").strip().strip("'\""):
        try:
            return _elevenlabs_tts(text, output_path, narrator=narrator, voice_gender=voice_gender, language=language)
        except Exception as el_err:
            logger.warning(f"ElevenLabs falhou: {el_err} — tentando edge-tts...")

    use_ssml = profile.get("use_ssml", False) if profile else False

    if use_ssml:
        # edge-tts 7.x CLI não tem --ssml; usa a API Python com timeout
        ssml = _text_to_comedy_ssml(text, voice_name, rate_str, pitch_str)
        try:
            _edge_tts_ssml_async(ssml, output_path)
        except Exception as ssml_err:
            logger.warning(f"edge-tts SSML falhou ({ssml_err}), tentando gTTS...")
            try:
                return _gtts_fallback(text, output_path, language)
            except Exception as gtts_err:
                raise RuntimeError(f"SSML falhou: {ssml_err} | gTTS também falhou: {gtts_err}")
        if not output_path.exists() or output_path.stat().st_size < 500:
            logger.warning("edge-tts SSML gerou arquivo vazio, usando gTTS...")
            return _gtts_fallback(text, output_path, language)
        return output_path
    else:
        cmd = [
            sys.executable, "-m", "edge_tts",
            "--text",  text,
            "--voice", voice_name,
            f"--rate={rate_str}",
            f"--pitch={pitch_str}",
            "--write-media", str(output_path),
        ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

    if result.returncode != 0:
        logger.warning(f"edge-tts falhou (code {result.returncode}), tentando gTTS...")
        try:
            return _gtts_fallback(text, output_path, language)
        except Exception as gtts_err:
            raise RuntimeError(f"edge-tts falhou: {result.stderr} | gTTS também falhou: {gtts_err}")

    if not output_path.exists() or output_path.stat().st_size < 1000:
        raise RuntimeError("Arquivo de áudio gerado está vazio ou corrompido.")

    logger.info(f"Áudio gerado: {output_path.name} ({output_path.stat().st_size // 1024} KB)")
    return output_path


def get_audio_duration(audio_path: Path) -> float:
    try:
        ffprobe = _find_ffprobe()
    except FileNotFoundError:
        return 30.0

    result = subprocess.run(
        [ffprobe, "-v", "quiet",
         "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1",
         str(audio_path)],
        capture_output=True, text=True,
    )
    try:
        d = float(result.stdout.strip())
        return d if d > 0 else 30.0
    except ValueError:
        return 30.0
