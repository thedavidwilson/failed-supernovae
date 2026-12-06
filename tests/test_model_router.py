"""Unit tests for `model_router` stage-to-tier routing and quota-protection invariants."""

from __future__ import annotations

from pathlib import Path

from failed_sne.config import load_config
from failed_sne.gemini_vetting import GeminiFaderVetter
from failed_sne.model_router import ModelRouter
from model_router import load_default_router


def test_pipeline_yaml_model_router_tiers() -> None:
    """Verify routine stages never route to high-tier `deep_audit` or frontier synthesis models."""
    router = load_default_router(dry_run=True)
    summary = {row["stage"]: row for row in router.routing_summary()}

    assert summary["sql_prefilter_triage"]["tier"] == "batch_triage"
    assert summary["sql_prefilter_triage"]["model"] == "gemini-3.5-flash-lite"

    assert summary["tabular_contaminant_screen"]["tier"] == "batch_triage"
    assert summary["tabular_contaminant_screen"]["model"] == "gemini-3.5-flash-lite"

    assert summary["stamp_vetting"]["tier"] == "vet_decision"
    assert summary["stamp_vetting"]["model"] == "gemini-decision-1"
    assert summary["stamp_vetting"]["api_version"] == "v1beta"

    assert summary["stamp_similarity"]["tier"] == "embed_multimodal"
    assert summary["stamp_similarity"]["model"] == "gemini-embedding-2"

    assert summary["candidate_dossier"]["tier"] == "research_synth"
    assert summary["candidate_dossier"]["model"] == "gemini-4-hydrogen"

    assert summary["systematics_audit"]["tier"] == "deep_audit"
    assert summary["systematics_audit"]["model"] == "gemini-4-carbon"

    # Quota guard: only `systematics_audit` may map to `deep_audit`
    deep_stages = [s for s, r in summary.items() if r["tier"] == "deep_audit"]
    assert deep_stages == ["systematics_audit"]


def test_vetter_uses_configured_router_in_dry_run(tmp_path: Path) -> None:
    """Verify `GeminiFaderVetter` delegates both tabular screening and stamp triage through `ModelRouter`."""
    cfg = load_config()
    router = ModelRouter.from_config(cfg.model_router, dry_run=True)
    vetter = GeminiFaderVetter(cfg, router=router, dry_run=True)

    note = vetter.screen_tabular_note({"diaObjectId": "123", "prob_ecl": 0.99})
    assert "Dry-run" in note

    dummy_png = tmp_path / "dummy.png"
    dummy_png.write_bytes(b"\x89PNG\r\n\x1a\n")
    out = vetter.vet_candidate(
        "123",
        dummy_png,
        {"astrophysical_vetting_flag": "PASS_SUPERGIANT", "is_saturated_or_masked_core": False},
        run_hydrogen_note=True,
    )
    assert out.mode == "dry_run"
    assert out.final_disposition == "CANDIDATE_FAILED_SN_FOLLOWUP"
