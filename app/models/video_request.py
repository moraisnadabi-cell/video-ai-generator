"""
Modelos Pydantic para validação de entrada e saída da API.
"""
from typing import Annotated, Optional
from pydantic import BaseModel, Field, field_validator

# Tipos reutilizáveis com restrições de tamanho
_Script  = Annotated[str, Field(min_length=10, max_length=5000)]
_Topic   = Annotated[str, Field(min_length=3,  max_length=500)]
_LangStr = Annotated[str, Field(default="pt-BR", max_length=10)]

_VALID_LANGUAGES  = {"pt-BR", "en", "es", "pt", "en-US", "en-GB", "es-ES", "es-MX"}
_VALID_STYLES     = {"viral", "educativo", "motivacional", "entretenimento", "dark", "coach", "casual"}
_VALID_PRIVACIES  = {"unlisted", "private", "public"}
_VALID_VOICE_MODES = {"api", "local"}


class VideoRequest(BaseModel):
    """Dados recebidos pelo endpoint POST /video/generate."""

    topic: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Tema do vídeo (ex: 'Como ganhar dinheiro no TikTok')",
    )
    duration: int = Field(
        default=30,
        ge=10,
        le=120,
        description="Duração do vídeo em segundos (mínimo 10, máximo 120)",
    )
    style: str = Field(
        default="viral",
        description="Estilo do roteiro: viral | educativo | motivacional",
    )
    language: str = Field(
        default="pt-BR",
        description="Idioma do roteiro: pt-BR | en | es",
    )
    voice: str = Field(
        default="feminina",
        max_length=80,
        description="Voz da narração: feminina | masculina",
    )
    music: bool = Field(
        default=True,
        description="Adicionar música de fundo ambient",
    )
    background: str = Field(
        default="real",
        description="Tipo de fundo: gradient | real (requer PEXELS_API_KEY no .env)",
    )
    speed: str = Field(
        default="normal",
        description="Velocidade da narração: lento | normal | rapido | muito_rapido",
    )
    channel_name: str = Field(
        default="Video AI",
        max_length=40,
        description="Nome do canal para o intro",
    )
    cta_text: str = Field(
        default="Curtiu? Segue o canal!",
        max_length=40,
        description="Texto do call-to-action no outro",
    )
    cta_sub: str = Field(
        default="Ativa o sino para nao perder!",
        max_length=50,
        description="Subtexto do outro",
    )
    add_intro: bool = Field(default=True, description="Adicionar intro animado")
    add_outro: bool = Field(default=True, description="Adicionar outro com CTA")
    narrator: str = Field(
        default="",
        description="Persona do narrador: apresentador | dark | coach | casual | epico",
    )
    visual_effects: list = Field(
        default=[],
        description="Efeitos visuais ativos: countdown | like | follow",
    )
    music_id: str = Field(
        default="",
        description="ID da música enviada via upload. Se vazio, usa música ambient gerada.",
    )
    music_volume: float = Field(
        default=0.18,
        ge=0.0,
        le=1.0,
        description="Volume da música de fundo (0.0 a 1.0).",
    )
    caption_style: str = Field(
        default="capcut",
        description="Estilo visual das legendas: capcut | minimal | neon | cinema",
    )
    logo_id: str = Field(default="", description="ID da logo enviada via upload")
    logo_position: str = Field(default="bottomright", description="topright | topleft | bottomright | bottomleft")
    logo_size: str = Field(default="medium", description="small | medium | large")
    script: Optional[str] = Field(
        default=None,
        description="Roteiro pré-escrito/editado pelo usuário. Se fornecido, ignora geração via IA.",
    )
    job_id: str = Field(
        default="",
        description="ID do job para streaming SSE de progresso via GET /video/progress/{job_id}.",
    )
    youtube_channel_id: str = Field(
        default="",
        description="UUID do canal YouTube conectado. Se preenchido, o vídeo é publicado automaticamente após a geração.",
    )
    youtube_privacy: str = Field(
        default="unlisted",
        max_length=10,
        description="Privacidade do upload automático: unlisted | private | public",
    )
    voice_mode: str = Field(
        default="api",
        description="Motor de voz: api (ElevenLabs/edge-tts) | local (XTTS v2 clonagem local)",
    )
    affiliate_link: str = Field(default="", max_length=500,
        description="Link de afiliado — injetado no topo da descrição do YouTube.")
    affiliate_pitch: str = Field(default="", max_length=200,
        description="Frase de chamada do afiliado.")

    @field_validator("voice_mode")
    @classmethod
    def validate_voice_mode(cls, v: str) -> str:
        if v not in _VALID_VOICE_MODES:
            raise ValueError(f"voice_mode deve ser 'api' ou 'local'.")
        return v

    @field_validator("youtube_privacy")
    @classmethod
    def validate_privacy(cls, v: str) -> str:
        if v not in _VALID_PRIVACIES:
            raise ValueError(f"youtube_privacy deve ser um de: {', '.join(sorted(_VALID_PRIVACIES))}")
        return v

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: str) -> str:
        if v and v not in _VALID_LANGUAGES:
            raise ValueError(f"language não reconhecido: '{v}'. Use pt-BR, en ou es.")
        return v

    @field_validator("script")
    @classmethod
    def validate_script(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and len(v) > 8000:
            raise ValueError("script não pode exceder 8000 caracteres.")
        return v

    model_config = {
        "json_schema_extra": {
            "example": {
                "topic": "Como fazer R$1000 por dia no TikTok",
                "duration": 30,
                "style": "viral",
                "language": "pt-BR",
                "voice": "feminina",
                "music": True,
            }
        }
    }


class LongFormRequest(BaseModel):
    """POST /video/generate-longform — vídeo longo narrado 16:9."""
    topic: str = Field(..., min_length=3, max_length=500)
    minutes: int = Field(default=6, ge=3, le=12)
    language: str = Field(default="pt-BR", max_length=10)
    voice: str = Field(default="masculina", max_length=80)
    voice_mode: str = Field(default="api")
    music: bool = Field(default=True)
    music_volume: float = Field(default=0.12, ge=0.0, le=1.0)
    color_grade: str = Field(default="cinematic")
    job_id: str = Field(default="")
    youtube_channel_id: str = Field(default="")
    youtube_privacy: str = Field(default="unlisted", max_length=10)
    affiliate_link: str = Field(default="", max_length=500)
    affiliate_pitch: str = Field(default="", max_length=200)

    @field_validator("voice_mode")
    @classmethod
    def _vm(cls, v: str) -> str:
        if v not in _VALID_VOICE_MODES:
            raise ValueError("voice_mode deve ser 'api' ou 'local'.")
        return v

    @field_validator("language")
    @classmethod
    def _lang(cls, v: str) -> str:
        if v and v not in _VALID_LANGUAGES:
            raise ValueError(f"language não reconhecido: '{v}'.")
        return v


class LongFormResponse(BaseModel):
    """Resposta da geração de vídeo longo."""
    success: bool
    message: str
    topic: str
    title: Optional[str] = None
    filename: Optional[str] = None
    download_url: Optional[str] = None
    duration_s: Optional[float] = None
    chapters: Optional[list] = None
    description: Optional[str] = None
    monetization: Optional[dict] = None
    youtube_video_id: Optional[str] = None
    youtube_url: Optional[str] = None


class VideoResponse(BaseModel):
    """Resposta retornada após a geração do vídeo."""

    success: bool
    message: str
    topic: str
    filename: Optional[str] = None
    download_url: Optional[str] = None
    script: Optional[str] = None
    youtube_video_id: Optional[str] = None
    youtube_url: Optional[str] = None


# ── Modelos para endpoints que antes recebiam body: dict ────────────────────

class ImproveScriptRequest(BaseModel):
    """POST /video/improve-script"""
    script:       _Script
    improve_type: str  = Field(default="hook", pattern="^(hook|cta)$")
    language:     str  = Field(default="pt-BR", max_length=10)
    score:        float = Field(default=5.0, ge=0.0, le=10.0)

    @field_validator("language")
    @classmethod
    def validate_lang(cls, v: str) -> str:
        if v and v not in _VALID_LANGUAGES:
            raise ValueError(f"language não reconhecido: '{v}'.")
        return v


class CaptionRequest(BaseModel):
    """POST /video/caption"""
    script:   _Script
    topic:    _Topic
    language: str = Field(default="pt-BR", max_length=10)
    style:    str = Field(default="viral", max_length=50)

    @field_validator("language")
    @classmethod
    def validate_lang(cls, v: str) -> str:
        if v and v not in _VALID_LANGUAGES:
            raise ValueError(f"language não reconhecido: '{v}'.")
        return v


class AnalyzeScriptRequest(BaseModel):
    """POST /video/analyze-script"""
    script:   _Script
    duration: int = Field(default=30, ge=10, le=120)


class BatchStartRequest(BaseModel):
    """POST /video/batch-start"""
    topics:        list[str]  = Field(..., min_length=1, max_length=20)
    duration:      int        = Field(default=30, ge=10, le=120)
    style:         str        = Field(default="viral", max_length=50)
    language:      str        = Field(default="pt-BR", max_length=10)
    voice:         str        = Field(default="feminina", max_length=80)
    speed:         str        = Field(default="normal", max_length=20)
    music:         bool       = Field(default=True)
    caption_style: str        = Field(default="capcut", max_length=30)
    music_volume:  float      = Field(default=0.18, ge=0.0, le=1.0)

    @field_validator("topics")
    @classmethod
    def validate_topics(cls, v: list[str]) -> list[str]:
        cleaned = [t.strip() for t in v if t.strip()]
        if not cleaned:
            raise ValueError("A lista de topics não pode estar vazia.")
        if any(len(t) > 500 for t in cleaned):
            raise ValueError("Cada topic pode ter no máximo 500 caracteres.")
        return cleaned

    @field_validator("language")
    @classmethod
    def validate_lang(cls, v: str) -> str:
        if v and v not in _VALID_LANGUAGES:
            raise ValueError(f"language não reconhecido: '{v}'.")
        return v
