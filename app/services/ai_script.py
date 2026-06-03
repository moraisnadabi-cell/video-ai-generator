"""
Serviço de geração e análise de roteiro usando a API da Groq (Llama 3).
Gratuito, rápido e sem necessidade de saldo.
"""
import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path

from groq import Groq
from dotenv import load_dotenv

# Carrega .env usando caminho absoluto — funciona independente do CWD
_ENV_PATH = Path(__file__).parent.parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=False)

logger = logging.getLogger(__name__)

_LANG_MAP = {
    "pt-BR": "português brasileiro",
    "en": "English",
    "es": "español",
}

_WORDS_PER_SECOND = 2.5


def generate_script(
    topic: str,
    duration: int = 30,
    style: str = "viral",
    language: str = "pt-BR",
    adaptive_params: dict | None = None,
) -> str:
    """
    Gera um roteiro de vídeo curto usando Llama 3 via Groq API.

    Args:
        topic: Tema do vídeo.
        duration: Duração alvo em segundos.
        style: Estilo do conteúdo (viral, educativo, motivacional).
        language: Código do idioma (pt-BR, en, es).
        adaptive_params: Optional dict from AdaptiveParameters.to_dict().
                         When provided, adaptive directives are injected
                         into the prompt before calling the Groq API.

    Returns:
        Texto do roteiro pronto para narração/legenda.

    Raises:
        ValueError: Se a chave da API não estiver configurada.
        RuntimeError: Se a chamada à API falhar.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError(
            "GROQ_API_KEY não encontrado. "
            "Adicione ao arquivo .env: GROQ_API_KEY=gsk_..."
        )

    lang_name = _LANG_MAP.get(language, "português brasileiro")
    word_count = int(duration * _WORDS_PER_SECOND)
    current_year = datetime.now().year
    _apply_retention = False   # ativado só no estilo padrão (viral/educativo/etc.)

    # Substitui anos desatualizados no tópico pelo ano atual
    import re as _re
    topic = _re.sub(r'\b(202[0-3])\b', str(current_year), topic)

    logger.info(f"Gerando roteiro | tema='{topic}' | duração={duration}s | estilo={style}")

    if style == "comedia":
        prompt = f"""Você é um roteirista especialista em humor e stand-up comedy para vídeos curtos.

Crie um roteiro ENGRAÇADO sobre o tema: "{topic}"

REGRAS CRÍTICAS DE TIMING:
- Escreva em {lang_name}
- Aproximadamente {word_count} palavras
- Use o formato SETUP...PUNCHLINE com reticências literais (...) antes de cada punchline
  Exemplo: "Todo mundo acha que sabe dirigir... menos quem acabou de me fechar na estrada."
- Cada piada tem setup claro + pausa (...) + punchline inesperada
- 3-4 piadas encadeadas sobre o tema
- Linguagem popular, brasileira, sem palavrões
- O PUNCHLINE deve ser INESPERADO — nunca diga o óbvio
- Termine com a piada mais forte (lei da comédia: melhor piada no final)
- NÃO use formatação, apenas o texto narrado com ... para as pausas

ROTEIRO ENGRAÇADO:"""
        system_msg = "Você é um comediante brasileiro especialista em timing e humor. Use setup...punchline com reticências reais antes de cada punchline. Responda APENAS com o roteiro."

    elif style == "casual":
        prompt = f"""Você é um criador de conteúdo jovem e descontraído do TikTok.

Crie um roteiro CASUAL e DIVERTIDO sobre: "{topic}"

REGRAS:
- Escreva em {lang_name} com MUITAS gírias e expressões informais
- Aproximadamente {word_count} palavras
- Comece como se estivesse falando com um amigo: "Cara, você não vai acreditar...", "Mano, descobri uma parada..."
- Use gírias: cara, mano, tipo, né, sabe, basicamente, literalmente, delícia, brabo, saquei, que loucura
- Tom completamente informal — sem palavras difíceis
- CTA descontraída: "Comenta aí o que você acha", "Me segue pra mais parada assim"
- NÃO use formatação, apenas o texto narrado

ROTEIRO CASUAL:"""
        system_msg = "Você é um tiktoker brasileiro jovem e descontraído. Use muitas gírias e linguagem informal. Responda APENAS com o roteiro."

    elif style == "epico":
        prompt = f"""Você é um narrador épico de documentários grandiosos.

Crie um roteiro ÉPICO e GRANDIOSO sobre: "{topic}"

REGRAS:
- Escreva em {lang_name}
- Aproximadamente {word_count} palavras
- Abertura grandiosa: "Desde o início dos tempos...", "Em um momento que mudou a história...", "O que você está prestes a descobrir..."
- Use linguagem dramática, pausas enfáticas, frases curtas e impactantes
- Construa como um documentário da Netflix — cada frase é um golpe
- CTA épica: "A história continua. Segue o canal.", "O próximo capítulo vai te surpreender."
- NÃO use formatação, apenas o texto narrado

ROTEIRO ÉPICO:"""
        system_msg = "Você é um narrador épico de documentários grandiosos. Use linguagem dramática e impactante. Responda APENAS com o roteiro."

    elif style == "misterioso":
        prompt = f"""Você é um roteirista especialista em canais dark virais no TikTok e YouTube Shorts.
Canais dark são sobre mistério, conspirações, horror, fenômenos inexplicáveis, fatos perturbadores.

Crie um roteiro SOMBRIO e PERTURBADOR sobre: "{topic}"

REGRAS OBRIGATÓRIAS PARA CANAL DARK:
- Escreva em {lang_name}
- Aproximadamente {word_count} palavras
- Comece com uma revelação chocante ou pergunta perturbadora que prende em 2 segundos
  Exemplos de abertura: "Isso foi ESCONDIDO de você por décadas...", "Você não deveria estar vendo isso...",
  "O que vou te contar agora vai mudar como você vê o mundo...", "Eles não querem que você saiba..."
- Use linguagem de revelação e suspense: "a verdade é que...", "o que ninguém conta é...", "isso foi censurado porque..."
- Construa tensão progressiva — cada frase deve deixar o espectador querendo mais
- Inclua 1 fato ou dado perturbador e real para dar credibilidade
- Termine com CTA que gera engajamento por medo ou curiosidade:
  "Comenta ALERTA se você acredita nisso", "Salva antes que apaguem", "Segue para não perder a continuação"
- NÃO use marcadores, títulos, hashtags ou formatação especial
- Escreva APENAS o texto narrado — sem indicações de câmera

ROTEIRO SOMBRIO:"""
        system_msg = (
            "Você é um roteirista especialista em canais dark virais — mistério, conspiração, horror e revelações. "
            "Use linguagem perturbadora, reveladora e que cria suspense. "
            "Responda APENAS com o texto do roteiro, sem introduções ou formatação extra."
        )
    elif style in ("educativo", "motivacional"):
        prompt = f"""Você é um educador que explica IA, produtividade e negócios de forma CLARA e direta para iniciantes.

Crie um roteiro EDUCATIVO, CLARO e ÚTIL sobre o tema: "{topic}"

REGRAS DE CLAREZA (as mais importantes):
- Escreva em {lang_name}, aproximadamente {word_count} palavras
- NOS PRIMEIROS 3 SEGUNDOS, deixe explícito o PROPÓSITO: o que a pessoa vai aprender ou ganhar.
  Ex: "Em 30 segundos você vai entender como usar X para conseguir Y."
- Entregue VALOR CONCRETO: passos, exemplos reais, números — NUNCA frases vagas ou de suspense.
- Cada frase deve ser AUTOEXPLICATIVA: alguém que nunca ouviu falar do assunto entende sozinho.
- Estrutura clara: (1) problema/promessa → (2) a explicação/solução em passos → (3) o que fazer agora.
- Linguagem simples e direta; se usar um termo técnico, explique em poucas palavras.
- PROIBIDO: intriga vaga ("eles não querem que você saiba"), enrolação, encher sem informação.
- Termine com um próximo passo CLARO e acionável.
- NÃO use marcadores, títulos, hashtags ou formatação — apenas o texto narrado.

ROTEIRO EDUCATIVO:"""
        system_msg = (
            f"Você é um educador brasileiro que explica de forma clara e prática. O ano é {current_year}. "
            "Cada vídeo tem UM propósito claro e entrega valor concreto e autoexplicativo, sem enrolação. "
            "Responda APENAS com o texto do roteiro, sem introduções ou formatação."
        )
        try:
            from app.services.retention_optimizer import retention_directives
            prompt += retention_directives(topic, style)
        except Exception as _re:
            logger.warning(f"Retention directives skip: {_re}")

    else:
        prompt = f"""Você é um roteirista expert em vídeos virais para TikTok, Instagram Reels e YouTube Shorts.

Crie um roteiro VIRAL e ENVOLVENTE sobre o tema: "{topic}"

REGRAS OBRIGATÓRIAS:
- Escreva em {lang_name}
- Aproximadamente {word_count} palavras
- Tom: {style}
- Comece com uma frase IMPACTANTE que prenda a atenção nos primeiros 3 segundos
- Logo após o gancho, deixe CLARO o propósito: o que o espectador vai aprender/ganhar (nada de enrolação vaga)
- Cada frase deve ser AUTOEXPLICATIVA e entregar informação concreta (exemplos, números), não só hype
- Use linguagem simples, direta e conversacional
- Inclua no máximo 3-4 pontos principais
- Termine com uma call-to-action clara
- NÃO use marcadores, títulos, hashtags ou formatação especial
- Escreva APENAS o texto narrado, sem indicações de câmera ou cena
- Seja natural como se estivesse falando com um amigo

ROTEIRO:"""
        system_msg = (
            f"Você é um roteirista especialista em conteúdo viral "
            f"para redes sociais. O ano atual é {current_year} — use informações atualizadas. "
            "Responda APENAS com o texto do roteiro, "
            "sem introduções, explicações ou formatação extra."
        )
        # Injeta regras de retenção (hook 3s, open loop, ritmo, CTA contextual)
        try:
            from app.services.retention_optimizer import retention_directives
            prompt += retention_directives(topic, style)
            _apply_retention = True
        except Exception as _re:
            logger.warning(f"Retention directives skip: {_re}")

    # ── Adaptive injection (Phase 4) ──────────────────────────────────────────
    if adaptive_params:
        try:
            from app.services.adaptive.prompt_optimizer import optimize as _opt_prompt
            _optimized = _opt_prompt(
                base_prompt=prompt,
                hook_style=adaptive_params.get("hook_style", "unknown"),
                hook_confidence=float(adaptive_params.get("hook_confidence", 0)),
                pacing_style=adaptive_params.get("pacing_style", "medium"),
                cta_timing_label=adaptive_params.get("cta_timing_label", "late"),
                cta_wording_style=adaptive_params.get("cta_wording_style", "generic"),
                emotional_intensity=adaptive_params.get("emotional_intensity", "medium"),
            )
            prompt = _optimized.full_prompt
            logger.info(
                "Adaptive injection applied | hash=%s modifiers=%s",
                _optimized.version_hash, _optimized.modifiers_applied,
            )
        except Exception as _ae:
            logger.warning("Adaptive injection skipped: %s", _ae)

    try:
        client = Groq(api_key=api_key)

        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": system_msg,
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            max_tokens=max(300, word_count * 6),
            temperature=0.85,
            top_p=0.9,
        )

        script = response.choices[0].message.content.strip()

        if not script:
            raise RuntimeError("A API retornou um roteiro vazio.")

        # Rede de segurança: garante hook forte + CTA contextual se a IA ignorou
        if _apply_retention:
            try:
                from app.services.retention_optimizer import enforce_structure
                script = enforce_structure(script, topic)
            except Exception as _ee:
                logger.warning(f"Retention enforce skip: {_ee}")

        logger.info(f"Roteiro gerado com sucesso: {len(script.split())} palavras")
        return script

    except Exception as e:
        logger.exception(f"Erro ao gerar roteiro via Groq: {e}")
        raise RuntimeError(f"Falha na geração do roteiro via Groq: {e}") from e


def improve_script(
    script: str,
    improve_type: str,
    language: str = "pt-BR",
    score: float = 5.0,
) -> str:
    """
    Reescreve apenas o hook (início) ou o CTA (final) do roteiro via Groq.

    Args:
        script: Roteiro completo.
        improve_type: 'hook' para melhorar o início, 'cta' para melhorar o final.
        language: Código do idioma.
        score: Score atual da parte a melhorar (0-10).

    Returns:
        Roteiro completo com a parte solicitada reescrita.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY não encontrado.")

    lang_name = _LANG_MAP.get(language, "português brasileiro")

    if improve_type == "hook":
        instruction = f"""Você é especialista em conteúdo viral para redes sociais.

O hook deste roteiro tem score {score}/10 — precisa ser mais impactante.

ROTEIRO COMPLETO:
---
{script}
---

Reescreva APENAS as primeiras 2-3 frases para criar um hook irresistível em {lang_name}.
O novo hook deve:
- Capturar atenção nos primeiros 3 segundos
- Criar curiosidade, choque ou urgência imediata
- Usar linguagem direta e poderosa
- Terminar de forma que force o espectador a continuar assistindo

Retorne o roteiro COMPLETO substituindo apenas o início, sem alterar o restante."""

    else:  # cta
        instruction = f"""Você é especialista em conteúdo viral para redes sociais.

O CTA deste roteiro tem score {score}/10 — precisa ser mais persuasivo.

ROTEIRO COMPLETO:
---
{script}
---

Reescreva APENAS a última 1-2 frases para criar um call-to-action mais forte em {lang_name}.
O novo CTA deve:
- Pedir uma ação específica (curtir, salvar, seguir, comentar, compartilhar)
- Ser direto e criar senso de urgência
- Conectar-se naturalmente com o tema do vídeo

Retorne o roteiro COMPLETO substituindo apenas o final, sem alterar o restante."""

    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um roteirista especialista em conteúdo viral. "
                    "Retorne APENAS o roteiro completo melhorado, sem explicações ou comentários extras."
                ),
            },
            {"role": "user", "content": instruction},
        ],
        max_tokens=600,
        temperature=0.8,
    )

    improved = response.choices[0].message.content.strip()
    if not improved:
        raise RuntimeError("Resposta vazia da IA.")

    logger.info(f"Script melhorado: tipo={improve_type} | {len(improved.split())} palavras")
    return improved


def generate_captions(
    script: str,
    topic: str,
    language: str = "pt-BR",
    style: str = "viral",
) -> dict:
    """
    Gera captions e hashtags otimizadas para TikTok, Instagram e YouTube.

    Retorna dict com chaves tiktok, instagram, youtube, cada uma contendo
    { caption: str, hashtags: list[str] }.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY não encontrado.")

    lang_name = _LANG_MAP.get(language, "português brasileiro")

    prompt = f"""Você é um especialista em marketing digital para redes sociais virais.

Com base neste roteiro de vídeo sobre "{topic}", gere captions otimizadas para cada plataforma em {lang_name}.

ROTEIRO:
---
{script[:800]}
---

Retorne SOMENTE este JSON válido, sem markdown, sem texto adicional:
{{
  "tiktok": {{
    "caption": "<legenda curta e informal, máx 150 caracteres, com emojis, tom {style}>",
    "hashtags": ["fyp", "viral", "foryou", "<7 hashtags relevantes ao tema sem o #>"]
  }},
  "instagram": {{
    "caption": "<legenda média 200-300 caracteres, engajante, com emojis e call-to-action>",
    "hashtags": ["reels", "instagram", "explorepage", "<17 hashtags relevantes sem o #>"]
  }},
  "youtube": {{
    "caption": "<título/descrição para YouTube Shorts, começa com palavra-chave, máx 100 caracteres>",
    "hashtags": ["Shorts", "YouTubeShorts", "<5 hashtags relevantes sem o #>"]
  }}
}}"""

    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {
                "role": "system",
                "content": "Especialista em redes sociais. Responda APENAS com o JSON solicitado.",
            },
            {"role": "user", "content": prompt},
        ],
        max_tokens=600,
        temperature=0.6,
    )

    raw = response.choices[0].message.content.strip()
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if not match:
        raise RuntimeError("Modelo não retornou JSON válido.")

    json_str = match.group()
    try:
        data = json.loads(json_str)
    except json.JSONDecodeError:
        # Remove control characters and retry
        import unicodedata
        cleaned = "".join(c for c in json_str if unicodedata.category(c) != "Cc" or c in "\n\t")
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"JSON inválido: {e}")

    def _clean(platform):
        p = data.get(platform, {})
        return {
            "caption":  str(p.get("caption", ""))[:400],
            "hashtags": [str(h).lstrip("#").strip() for h in p.get("hashtags", [])[:25] if h],
        }

    result = {
        "tiktok":    _clean("tiktok"),
        "instagram": _clean("instagram"),
        "youtube":   _clean("youtube"),
    }
    logger.info(f"Captions geradas para '{topic}' em {language}")
    return result


def generate_scripts_batch(
    topic: str,
    duration: int = 30,
    style: str = "viral",
    language: str = "pt-BR",
    count: int = 3,
) -> list[dict]:
    """
    Gera `count` variações de roteiro sequencialmente e analisa cada uma.
    Sequencial evita conflitos de thread-safety no cliente Groq 1.x.
    Retorna lista ordenada por viral_score (melhor primeiro).
    """
    results = []
    for i in range(count):
        try:
            script = generate_script(topic, duration, style, language)
        except Exception as e:
            logger.warning(f"Variação {i+1} falhou ao gerar roteiro: {e}")
            continue
        try:
            analysis = analyze_script(script, duration)
        except Exception:
            analysis = {
                "viral_score": 5.0, "hook_score": 5.0,
                "pacing_score": 5.0, "cta_score": 5.0,
                "summary": "Análise indisponível.", "suggestions": [],
            }
        results.append({"script": script, "analysis": analysis})

    if not results:
        raise RuntimeError("Nenhuma variação pôde ser gerada.")

    results.sort(key=lambda x: x["analysis"]["viral_score"], reverse=True)
    logger.info(f"Batch gerado: {len(results)} variações | scores={[r['analysis']['viral_score'] for r in results]}")
    return results


def analyze_script(script: str, duration: int = 30) -> dict:
    """
    Analisa o potencial viral de um roteiro via Groq.

    Retorna dict com:
      viral_score  : float 0-10
      hook_score   : float 0-10
      pacing_score : float 0-10
      cta_score    : float 0-10
      summary      : str (frase de diagnóstico)
      suggestions  : list[str] (3 dicas de melhoria)
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY não encontrado.")

    word_count = len(script.split())
    words_per_sec = round(word_count / max(duration, 1), 1)

    prompt = f"""Você é um especialista em marketing viral para TikTok, Instagram Reels e YouTube Shorts.

Analise o roteiro abaixo e retorne SOMENTE um JSON válido, sem texto antes ou depois.

ROTEIRO ({word_count} palavras | {duration}s | ~{words_per_sec} palavras/s):
---
{script}
---

Retorne EXATAMENTE este JSON (sem markdown, sem código, apenas o objeto):
{{
  "viral_score": <float 0-10 com 1 casa decimal>,
  "hook_score": <float 0-10>,
  "pacing_score": <float 0-10>,
  "cta_score": <float 0-10>,
  "summary": "<diagnóstico em 1 frase direta>",
  "suggestions": ["<dica 1 objetiva>", "<dica 2 objetiva>", "<dica 3 objetiva>"]
}}

Critérios de avaliação:
- hook_score: As primeiras 15 palavras são impactantes e retêm atenção?
- pacing_score: O ritmo é adequado para {duration}s? Nem muito denso nem vazio?
- cta_score: Há uma call-to-action clara que gera ação (curtir, salvar, seguir)?
- viral_score: Média ponderada (hook 40%, pacing 30%, cta 30%)
- suggestions: Dicas concretas e acionáveis para melhorar o roteiro"""

    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um analista de conteúdo viral. "
                    "Responda APENAS com o JSON solicitado, sem explicações."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        max_tokens=400,
        temperature=0.3,
    )

    raw = response.choices[0].message.content.strip()

    # Extrai o JSON mesmo se o modelo adicionar texto ao redor
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if not match:
        raise RuntimeError("Modelo não retornou JSON válido.")

    data = json.loads(match.group())

    # Garante tipos e limites corretos
    def clamp(v, lo=0.0, hi=10.0):
        try:
            return round(max(lo, min(hi, float(v))), 1)
        except (TypeError, ValueError):
            return 5.0

    return {
        "viral_score":  clamp(data.get("viral_score", 5)),
        "hook_score":   clamp(data.get("hook_score", 5)),
        "pacing_score": clamp(data.get("pacing_score", 5)),
        "cta_score":    clamp(data.get("cta_score", 5)),
        "summary":      str(data.get("summary", ""))[:200],
        "suggestions":  [str(s)[:150] for s in data.get("suggestions", [])[:3]],
    }
