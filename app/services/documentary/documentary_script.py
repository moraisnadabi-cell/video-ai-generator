"""
Gerador de roteiro de DOCUMENTÁRIO de vida cotidiana (ou produto).

Diferença vs o roteiro de canal dark (longform_script): tom OBSERVACIONAL, calmo e
reflexivo — não suspense/mistério. A narração amarra os clipes do usuário numa pequena
história: abertura com um gancho honesto → 3-5 micro-momentos → fecho que deixa uma
reflexão. Uma única chamada ao Groq (texto curto, barato).

A "criatividade" que o usuário não tem mora AQUI (na receita/prompt) + na montagem —
não num julgamento estético de IA olhando o footage.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

_WORDS_PER_SECOND = 2.4   # narração documental é calma/atmosférica

# Tons válidos (precisam bater com os presets em hf_space/app.py)
VALID_TONES = {"neutro", "intimo", "animado", "serio"}


@dataclass
class DocumentaryScript:
    theme: str
    title: str
    narration: str                       # texto narrado corrido (legenda/fallback)
    description: str = ""                 # descrição p/ YouTube
    segments: list = field(default_factory=list)  # [{"text","tone"}] p/ controle de tom

    @property
    def word_count(self) -> int:
        return len(self.narration.split())

    @property
    def est_duration_s(self) -> float:
        return round(self.word_count / _WORDS_PER_SECOND, 1)


_PROMPT_VIDA = """\
Você é um narrador de documentário/vlog em PT-BR que fala de forma NATURAL, como uma pessoa
de verdade contando o próprio dia — não como um poema. Tom honesto, simples e direto, em
primeira pessoa. NADA de linguagem floreada, metáfora, verso ou frase de efeito.

Tema do vídeo: "{theme}"
{facts_block}{special_block}{event_block}{media_block}
O autor gravou alguns clipes/fotos sobre esse tema. Escreva a NARRAÇÃO em JSON:
- title: título curto e direto para o YouTube (máx 70 chars), sem clickbait e sem poesia
- description: 1-2 frases simples para a descrição do YouTube
- segments: lista de 4 a 7 trechos narrados, cada um com:
    * text: 1-2 frases curtas e naturais (no total ~{words} palavras somando tudo)
    * tone: o tom de voz do trecho, UM de:
        - "neutro": fala normal (use na MAIORIA dos trechos)
        - "intimo": confidencial, mais baixo, como quem conta um segredo
        - "animado": empolgado, mais rápido, num momento marcante/divertido
        - "serio": mais grave e pausado, num momento de peso

Conteúdo dos segments: abre de forma natural (onde, com quem, o quê); conta 3 a 5 momentos
concretos como quem narra o próprio dia (cada um poderia ilustrar 1 clipe); fecha com um
comentário pessoal simples. Fatos e detalhes reais, não imagens poéticas.

Regras CRÍTICAS: soe como FALA espontânea, não texto literário. Frases curtas e comuns.
Proibido: metáforas, "o sol se põe", "olhares que se encontram", versos, rimas, tom de poema.
Use "intimo"/"animado"/"serio" só onde fizer sentido de verdade — sem exagero; a maioria é "neutro".
Nada de "neste vídeo", "se inscreva", emojis ou marcadores.

Responda SOMENTE com JSON válido."""


_PROMPT_PRODUTO = """\
Você é um narrador de vídeo de produto em PT-BR — tom honesto e direto, mostrando o produto
no uso real, sem hype de propaganda barata. Estilo "review documental".

Produto / tema: "{theme}"
{facts_block}{special_block}{event_block}{media_block}
O autor gravou clipes/fotos do produto. Escreva a NARRAÇÃO em JSON:
- title: título curto para o YouTube (máx 70 chars)
- description: 1-2 frases para a descrição
- segments: lista de 4 a 7 trechos narrados, cada um com:
    * text: 1-2 frases curtas e concretas (no total ~{words} palavras)
    * tone: UM de "neutro" (maioria), "intimo" (confidencial/baixo),
      "animado" (empolgado num ponto forte), "serio" (grave/firme)

Conteúdo: abre mostrando o produto e pra quem é; 3 a 5 pontos (o que é, como se usa, um
benefício real, um detalhe honesto); fecha com uma recomendação natural (sem "compre agora").

Regras: frases curtas e concretas. Use os tons só onde fizer sentido (maioria "neutro").
Nada de emojis, marcadores ou "se inscreva".

Responda SOMENTE com JSON válido."""


def generate_documentary_script(
    theme: str,
    target_seconds: int = 60,
    mode: str = "vida",
    language: str = "pt-BR",
    facts: str = "",
    media_descriptions: list | None = None,
    event_block: str = "",
    special: str = "",
) -> DocumentaryScript:
    """
    Gera o roteiro narrado de um documentário curto.

    theme: tema/assunto ("manhã na feira", "meu cafezinho", um produto…)
    target_seconds: duração-alvo da narração (10-300s)
    mode: "vida" (cotidiano) ou "produto"
    facts: (opcional) o que ACONTECEU DE VERDADE, em 1-3 frases. Quando passado, a IA
           narra fielmente esses fatos em vez de inventar um dia plausível.
    media_descriptions: (opcional) o que a IA VIU em cada clipe, NA ORDEM. Aterra a
           narração no que realmente aparece (menos genérico, menos invenção).
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY necessário para o roteiro do documentário")

    target_seconds = max(10, min(target_seconds, 300))
    words = int(target_seconds * _WORDS_PER_SECOND)

    facts = (facts or "").strip()
    if facts:
        # Inserido como VALOR no .format (não é re-parseado), então chaves no texto do
        # usuário são seguras. Âncora forte de fidelidade.
        facts_block = (
            "\nO QUE ACONTECEU DE VERDADE (a base da narração — seja FIEL a isto):\n"
            f'"{facts}"\n'
            "Narre SÓ o que está aqui. NÃO invente eventos, lugares ou pessoas que não "
            "estejam nesta descrição; pode organizar e dar fluidez, mas todo fato vem daqui.\n"
        )
    else:
        facts_block = ""

    special = (special or "").strip()
    if special:
        # A narração é em 1ª pessoa (o autor) — então as palavras dele entram
        # como o CENTRO emocional, não como citação de terceiro.
        special_block = (
            "\nO QUE FOI ESPECIAL, nas palavras do PRÓPRIO autor (é o CORAÇÃO do vídeo):\n"
            f'"{special}"\n'
            "Construa a narração em torno disto — esse momento/sentimento é o centro "
            "emocional e deve aparecer no fecho. Reaproveite 1-2 expressões "
            "características do jeito que o autor falou (sem copiar tudo literalmente).\n"
        )
    else:
        special_block = ""

    descs = [str(d).strip() for d in (media_descriptions or []) if str(d).strip()]
    if descs:
        lst = "\n".join(f"{i + 1}. {d}" for i, d in enumerate(descs))
        media_block = (
            "\nO QUE A IA VIU nas imagens/vídeos (NA ORDEM em que vão aparecer):\n"
            f"{lst}\n"
            "Narre de forma coerente com ISTO — fale do que realmente aparece, e na ordem. "
            "NÃO descreva o que não está na lista. A narração deve combinar com a imagem de "
            "cada momento.\n"
        )
    else:
        media_block = ""

    prompt = (_PROMPT_PRODUTO if mode == "produto" else _PROMPT_VIDA).format(
        theme=theme, words=words, facts_block=facts_block, media_block=media_block,
        event_block=event_block or "", special_block=special_block,
    )

    from groq import Groq
    client = Groq(api_key=api_key)

    try:
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max(500, words * 7),
            temperature=0.5 if facts else 0.85,   # com fatos: mais fiel, menos invenção
            top_p=0.9,
        )
        raw = resp.choices[0].message.content.strip()
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        data = json.loads(m.group()) if m else {}
    except Exception as exc:
        logger.warning(f"[Doc] Roteiro falhou ({type(exc).__name__}): {exc} — usando fallback")
        data = {}

    # Normaliza os segmentos com tom
    raw_segs = data.get("segments")
    segments: list = []
    if isinstance(raw_segs, list):
        for s in raw_segs:
            if isinstance(s, dict) and str(s.get("text", "")).strip():
                tone = s.get("tone", "neutro")
                if tone not in VALID_TONES:
                    tone = "neutro"
                segments.append({"text": str(s["text"]).strip(), "tone": tone})

    # Compat: modelo antigo devolvia 'narration' em vez de segments
    if not segments:
        narr = (data.get("narration") or "").strip()
        if narr:
            segments = [{"text": narr, "tone": "neutro"}]

    # Fallback duro (sem LLM): pipeline não quebra, e em tom natural (não poema)
    if not segments:
        segments = [{
            "text": (f"Estou registrando um pouco de {theme}. "
                     "São momentos simples do dia, do jeito que aconteceram."),
            "tone": "neutro",
        }]

    narration = " ".join(s["text"] for s in segments)

    script = DocumentaryScript(
        theme=theme,
        title=(data.get("title") or theme)[:100].strip(),
        narration=narration,
        description=(data.get("description") or "").strip(),
        segments=segments,
    )
    logger.info(f"[Doc] Roteiro pronto: {len(segments)} segmentos, "
                f"{script.word_count} palavras (~{script.est_duration_s}s)")
    return script
