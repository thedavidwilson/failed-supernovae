"""Task-based Gemini model router preventing high-tier quota burn on routine pipeline stages.

Maps each pipeline stage to an explicit cost/capability tier (`batch_triage`, `vet_decision`,
`embed_multimodal`, `research_synth`, `deep_audit`) configured in `configs/pipeline.yaml`.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from dotenv import load_dotenv

TaskTier = Literal[
    "batch_triage",      # Fast, low-cost text/tabular filtering (routine steps)
    "vet_decision",      # Calibrated yes/no, choice, or rubric scoring (0 output tokens)
    "embed_multimodal",  # Image cutouts, light curves, spectra embeddings
    "research_synth",    # Archival cross-checking & shortlisted candidate dossiers
    "deep_audit",        # Complex math, systematics, & final verification only
]

PipelineStage = Literal[
    "sql_prefilter_triage",
    "tabular_contaminant_screen",
    "stamp_vetting",
    "stamp_similarity",
    "candidate_dossier",
    "systematics_audit",
]


@dataclass(frozen=True)
class RouteSpec:
    """Model endpoint, API version, retry/timeout budget, and ordered fallbacks for a task tier."""

    model: str
    api_version: str = "v1"
    fallback_models: tuple[str, ...] = ()
    thinking_level: str | None = "low"
    timeout_ms: int = 45_000
    max_attempts: int = 1


DEFAULT_ROUTES: dict[TaskTier, RouteSpec] = {
    "batch_triage": RouteSpec(
        model="gemini-3.5-flash-lite",
        api_version="v1",
        thinking_level=None,
        timeout_ms=20_000,
        max_attempts=2,
    ),
    "vet_decision": RouteSpec(
        model="gemini-decision-1",
        api_version="v1beta",
        thinking_level=None,
        timeout_ms=30_000,
        max_attempts=2,
    ),
    "embed_multimodal": RouteSpec(
        model="gemini-embedding-2",
        api_version="v1",
        thinking_level=None,
        timeout_ms=25_000,
        max_attempts=2,
    ),
    "research_synth": RouteSpec(
        model="gemini-4-hydrogen",
        api_version="v1",
        fallback_models=("gemini-4-neon", "gemini-3.5-flash-lite"),
        thinking_level="low",
        timeout_ms=45_000,
        max_attempts=1,
    ),
    "deep_audit": RouteSpec(
        model="gemini-4-carbon",
        api_version="v1",
        fallback_models=("gemini-4-neon", "gemini-4-hydrogen", "gemini-3.5-flash-lite"),
        thinking_level="medium",
        timeout_ms=60_000,
        max_attempts=1,
    ),
}

DEFAULT_STAGE_TIERS: dict[str, TaskTier] = {
    "sql_prefilter_triage": "batch_triage",
    "tabular_contaminant_screen": "batch_triage",
    "stamp_vetting": "vet_decision",
    "stamp_similarity": "embed_multimodal",
    "candidate_dossier": "research_synth",
    "systematics_audit": "deep_audit",
}


class ModelRouter:
    """Routes pipeline stages and tasks to the configured Gemini model tier."""

    def __init__(
        self,
        routes: Mapping[TaskTier, RouteSpec] | None = None,
        stage_tiers: Mapping[str, TaskTier] | None = None,
        *,
        dry_run: bool | None = None,
    ) -> None:
        load_dotenv(override=False)
        self.routes: dict[TaskTier, RouteSpec] = dict(DEFAULT_ROUTES)
        if routes:
            self.routes.update(routes)
        self.stage_tiers: dict[str, TaskTier] = dict(DEFAULT_STAGE_TIERS)
        if stage_tiers:
            self.stage_tiers.update(stage_tiers)

        has_key = bool(os.environ.get("GEMINI_API_KEY", "").strip())
        self.dry_run = (not has_key) if dry_run is None else dry_run
        self._clients: dict[tuple[str, int, int], Any] = {}

    @classmethod
    def from_config(cls, router_cfg: Any, *, dry_run: bool | None = None) -> ModelRouter:
        """Build a `ModelRouter` from `PipelineConfig.model_router`."""
        if router_cfg is None:
            return cls(dry_run=dry_run)
        routes: dict[TaskTier, RouteSpec] = {}
        raw_tiers = getattr(router_cfg, "tiers", {}) or {}
        for tier_name, spec_cfg in raw_tiers.items():
            routes[tier_name] = RouteSpec(
                model=str(spec_cfg.model),
                api_version=str(spec_cfg.api_version),
                fallback_models=tuple(spec_cfg.fallback_models or ()),
                thinking_level=spec_cfg.thinking_level,
                timeout_ms=int(spec_cfg.timeout_ms),
                max_attempts=int(spec_cfg.max_attempts),
            )
        stage_map = dict(getattr(router_cfg, "stage_tiers", {}) or {})
        return cls(routes=routes, stage_tiers=stage_map, dry_run=dry_run)

    def tier_for_stage(self, stage: str) -> TaskTier:
        """Resolve the configured `TaskTier` for a named pipeline stage."""
        if stage not in self.stage_tiers:
            raise KeyError(f"Unknown pipeline stage {stage!r}; known stages: {sorted(self.stage_tiers)}")
        return self.stage_tiers[stage]

    def spec_for_stage(self, stage: str) -> RouteSpec:
        """Return the `RouteSpec` assigned to `stage`."""
        return self.routes[self.tier_for_stage(stage)]

    def routing_summary(self) -> list[dict[str, Any]]:
        """Return a serializable table of stage -> tier -> model assignments."""
        rows: list[dict[str, Any]] = []
        for stage, tier in self.stage_tiers.items():
            spec = self.routes[tier]
            rows.append(
                {
                    "stage": stage,
                    "tier": tier,
                    "model": spec.model,
                    "api_version": spec.api_version,
                    "fallback_models": list(spec.fallback_models),
                    "timeout_ms": spec.timeout_ms,
                }
            )
        return rows

    def client_for(self, spec: RouteSpec) -> Any:
        """Return a cached `genai.Client` configured for `spec`'s API version & retry budget."""
        key = (spec.api_version, spec.timeout_ms, spec.max_attempts)
        if key not in self._clients:
            from google import genai

            self._clients[key] = genai.Client(
                http_options={
                    "api_version": spec.api_version,
                    "timeout": spec.timeout_ms,
                    "retry_options": {"attempts": spec.max_attempts},
                }
            )
        return self._clients[key]

    def run_text(
        self,
        tier: Literal["batch_triage", "research_synth", "deep_audit"],
        prompt: Any,
        system_instruction: str | None = None,
    ) -> tuple[str, str]:
        """Run a text or multimodal interaction on `tier`, returning `(output_text, model_used)`."""
        spec = self.routes[tier]
        if self.dry_run:
            return "Dry-run heuristic assessment.", f"{spec.model}:dry_run"

        client = self.client_for(spec)
        candidates = list(dict.fromkeys([spec.model, *spec.fallback_models]))
        last_err = "Unknown"
        for model_name in candidates:
            kwargs: dict[str, Any] = {
                "model": model_name,
                "input": prompt,
                "store": False,
            }
            if system_instruction:
                kwargs["system_instruction"] = system_instruction
            if spec.thinking_level and "flash-lite" not in model_name:
                kwargs["generation_config"] = {"thinking_level": spec.thinking_level}
            try:
                interaction = client.interactions.create(**kwargs)
                txt = str(getattr(interaction, "output_text", "") or "").strip()
                if txt:
                    return txt, model_name
            except Exception as exc:
                msg = str(exc).lower()
                if "not allowed by policy" in msg or "permissiondenied" in type(exc).__name__.lower():
                    raise
                last_err = f"{model_name}:{type(exc).__name__}"
                continue
        return f"[Note unavailable: {last_err}]", spec.model

    def run_stage_text(
        self,
        stage: str,
        prompt: Any,
        system_instruction: str | None = None,
    ) -> tuple[str, str]:
        """Resolve `stage` to its configured tier and execute `run_text`."""
        tier = self.tier_for_stage(stage)
        if tier not in ("batch_triage", "research_synth", "deep_audit"):
            raise ValueError(f"Stage {stage!r} maps to non-text tier {tier!r}")
        return self.run_text(tier, prompt, system_instruction=system_instruction)

    def decide(
        self,
        shared_input: Any,
        questions: Mapping[str, Any],
        *,
        stage: str = "stamp_vetting",
    ) -> Any:
        """Run zero-output-token calibrated scoring via `gemini-decision-1` (`v1beta`)."""
        tier = self.tier_for_stage(stage) if stage in self.stage_tiers else "vet_decision"
        spec = self.routes[tier]
        client = self.client_for(spec)
        return client.decisions.create(
            model=spec.model,
            input=shared_input,
            questions=questions,
        )

    def embed(self, contents: Any, *, stage: str = "stamp_similarity") -> Any:
        """Generate multimodal embeddings via `gemini-embedding-2`."""
        tier = self.tier_for_stage(stage) if stage in self.stage_tiers else "embed_multimodal"
        spec = self.routes[tier]
        client = self.client_for(spec)
        return client.models.embed_content(
            model=spec.model,
            contents=contents,
        )
