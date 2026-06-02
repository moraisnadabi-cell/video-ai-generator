"""
Cloudflare R2 Storage — armazenamento persistente para vídeos gerados.

Compatível com a API S3 (boto3). Se as variáveis R2_* não estiverem configuradas,
todas as operações retornam None/False silenciosamente e o sistema continua
usando o disco local como fallback.

Variáveis necessárias no .env / Railway:
  R2_ACCOUNT_ID        — ID da conta Cloudflare
  R2_ACCESS_KEY_ID     — chave de acesso do token R2
  R2_SECRET_ACCESS_KEY — chave secreta do token R2
  R2_BUCKET_NAME       — nome do bucket (ex: video-ai-generator)
  R2_PUBLIC_DOMAIN     — domínio público (ex: pub-xxx.r2.dev ou domínio custom)
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_R2_ACCOUNT_ID   = os.getenv("R2_ACCOUNT_ID", "")
_R2_ACCESS_KEY   = os.getenv("R2_ACCESS_KEY_ID", "")
_R2_SECRET_KEY   = os.getenv("R2_SECRET_ACCESS_KEY", "")
_R2_BUCKET       = os.getenv("R2_BUCKET_NAME", "")
_R2_PUBLIC_DOMAIN = os.getenv("R2_PUBLIC_DOMAIN", "")

_r2_client = None


def _is_configured() -> bool:
    return all([_R2_ACCOUNT_ID, _R2_ACCESS_KEY, _R2_SECRET_KEY, _R2_BUCKET])


def _get_client():
    global _r2_client
    if _r2_client is None and _is_configured():
        try:
            import boto3
            _r2_client = boto3.client(
                "s3",
                endpoint_url=f"https://{_R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
                aws_access_key_id=_R2_ACCESS_KEY,
                aws_secret_access_key=_R2_SECRET_KEY,
                region_name="auto",
            )
        except ImportError:
            logger.warning("[R2] boto3 não instalado — storage local ativo")
        except Exception as e:
            logger.error(f"[R2] Erro ao criar client: {e}")
    return _r2_client


def _object_key(filename: str, user_id: str = "") -> str:
    """Gera a chave do objeto no bucket: videos/{user_id}/{filename}"""
    prefix = f"videos/{user_id}" if user_id else "videos/anonymous"
    return f"{prefix}/{filename}"


def upload_video(local_path: Path, user_id: str = "") -> Optional[str]:
    """
    Faz upload do vídeo para R2.
    Retorna a URL pública ou None se R2 não está configurado / falhou.
    """
    client = _get_client()
    if client is None:
        return None

    key = _object_key(local_path.name, user_id)
    try:
        client.upload_file(
            str(local_path),
            _R2_BUCKET,
            key,
            ExtraArgs={"ContentType": "video/mp4"},
        )
        url = _public_url(key)
        logger.info(f"[R2] Upload OK: {key} → {url}")
        return url
    except Exception as e:
        logger.error(f"[R2] Upload falhou para {local_path.name}: {e}")
        return None


def upload_thumbnail(local_path: Path, user_id: str = "") -> Optional[str]:
    """Faz upload de uma thumbnail (jpg) para o R2. Retorna URL pública ou None."""
    client = _get_client()
    if client is None:
        return None
    key = _object_key(local_path.name, user_id)
    try:
        client.upload_file(
            str(local_path), _R2_BUCKET, key,
            ExtraArgs={"ContentType": "image/jpeg"},
        )
        return _public_url(key)
    except Exception as e:
        logger.error(f"[R2] Upload thumb falhou para {local_path.name}: {e}")
        return None


def delete_video(filename: str, user_id: str = "") -> bool:
    """
    Remove o vídeo do R2.
    Retorna True em sucesso, False se não configurado ou falhou.
    """
    client = _get_client()
    if client is None:
        return False

    key = _object_key(filename, user_id)
    try:
        client.delete_object(Bucket=_R2_BUCKET, Key=key)
        logger.info(f"[R2] Deletado: {key}")
        return True
    except Exception as e:
        logger.error(f"[R2] Delete falhou para {filename}: {e}")
        return False


def get_download_url(filename: str, user_id: str = "") -> Optional[str]:
    """
    Retorna a URL pública para download direto.
    Usa domínio público se configurado, senão presigned URL de 1h.
    """
    if not _is_configured():
        return None

    key = _object_key(filename, user_id)

    if _R2_PUBLIC_DOMAIN:
        return _public_url(key)

    client = _get_client()
    if client is None:
        return None
    try:
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": _R2_BUCKET, "Key": key},
            ExpiresIn=3600,
        )
    except Exception as e:
        logger.error(f"[R2] Presigned URL falhou: {e}")
        return None


def _public_url(key: str) -> str:
    domain = _R2_PUBLIC_DOMAIN.rstrip("/")
    return f"https://{domain}/{key}"


def r2_enabled() -> bool:
    """Verifica se R2 está ativo (variáveis configuradas + boto3 disponível)."""
    return _get_client() is not None


def r2_status() -> dict:
    """Diagnóstico (sem expor valores): por que o R2 está ou não ativo."""
    missing = [name for name, val in (
        ("R2_ACCOUNT_ID", _R2_ACCOUNT_ID),
        ("R2_ACCESS_KEY_ID", _R2_ACCESS_KEY),
        ("R2_SECRET_ACCESS_KEY", _R2_SECRET_KEY),
        ("R2_BUCKET_NAME", _R2_BUCKET),
    ) if not val]
    boto3_ok = True
    try:
        import boto3  # noqa: F401
    except Exception:
        boto3_ok = False
    error = None
    client = None
    if not missing and boto3_ok:
        try:
            client = _get_client()
            if client is None:
                error = "client None"
        except Exception as e:
            error = f"{type(e).__name__}: {str(e)[:160]}"
    return {
        "enabled": client is not None,
        "boto3": boto3_ok,
        "missing_vars": missing,
        "public_domain_set": bool(_R2_PUBLIC_DOMAIN),
        "error": error,
    }
