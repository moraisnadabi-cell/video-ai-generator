from __future__ import annotations
from typing import Optional

from pydantic import BaseModel, Field


class CreateExperimentRequest(BaseModel):
    topic: str = Field(..., min_length=3, max_length=255)
    experiment_type: str = Field(
        "hook_style",
        description="hook_style | pacing | cta_timing | multi_dimension",
    )
    n_variants: int = Field(3, ge=2, le=5, description="Number of variants including control")
    requires_approval: bool = Field(
        True, description="If True, optimization won't auto-promote until manually approved"
    )


class GenerateVariantsRequest(BaseModel):
    experiment_id: str
    language: str = Field("pt-BR", description="Script language code")
    style: str    = Field("viral", description="Script style")
    duration: int = Field(30, ge=15, le=180, description="Target video duration in seconds")


class RunOptimizationRequest(BaseModel):
    experiment_id: Optional[str] = Field(
        None, description="Target a specific experiment; omit to process all eligible ones"
    )
    force: bool = Field(
        False,
        description="Bypass requires_approval gate (use with caution — admin only)",
    )


class ApproveExperimentRequest(BaseModel):
    approved: bool = True
