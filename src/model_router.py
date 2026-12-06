# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "google-genai>=3.5.0",
#   "python-dotenv>=1.0.1",
#   "pyyaml>=6.0.2",
# ]
# ///
"""Top-level task-based Gemini model router entrypoint (`src/model_router.py`).

Re-exports `ModelRouter`, `RouteSpec`, `TaskTier`, `DEFAULT_ROUTES`, and `DEFAULT_STAGE_TIERS`
from `failed_sne.model_router` and provides `load_default_router()` reading `configs/pipeline.yaml`.
"""

from __future__ import annotations

from failed_sne.config import load_config
from failed_sne.model_router import (
    DEFAULT_ROUTES,
    DEFAULT_STAGE_TIERS,
    ModelRouter,
    PipelineStage,
    RouteSpec,
    TaskTier,
)

__all__ = [
    "DEFAULT_ROUTES",
    "DEFAULT_STAGE_TIERS",
    "ModelRouter",
    "PipelineStage",
    "RouteSpec",
    "TaskTier",
    "load_default_router",
]


def load_default_router(*, dry_run: bool | None = None) -> ModelRouter:
    """Load `ModelRouter` directly from `configs/pipeline.yaml`."""
    cfg = load_config()
    return ModelRouter.from_config(cfg.model_router, dry_run=dry_run)
