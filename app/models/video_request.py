"""
Modelos Pydantic para validação de entrada e saída da API.
"""
from typing import Optional
from pydantic import BaseModel, Field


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
        description="Privacidade do upload automático: unlisted | private | public",
    )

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
