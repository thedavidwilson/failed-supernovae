"""Regression tests for arXiv / AAS Journals submission bundle and CDS MRT catalog."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from astropy.table import Table

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_bundle_module():
    spec = importlib.util.spec_from_file_location(
        "build_arxiv_bundle", REPO_ROOT / "paper" / "build_arxiv_bundle.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_arxiv_bundle_preflight_and_masked_mrt() -> None:
    """Verify preflight gates, 300 DPI figures, 25/25 .bbl bijection, and masked CDS MRT blanks."""
    mod = _load_bundle_module()
    report = mod.run_preflight_and_package()

    assert report["status"] == "READY_FOR_ARXIV_AND_AAS_SUBMISSION"
    assert report["abstract_words"] <= 250
    assert report["abstract_chars"] <= 1920
    assert report["short_title_chars"] <= 44
    assert report["cited_references"] == 25
    assert report["bbl_entries"] == 25
    assert report["figures_bundled"] == 7
    assert report["min_figure_dpi"] >= 299.0
    assert report["mrt_rows"] == 39

    mrt_path = REPO_ROOT / "paper" / "tab3_vetted_fader_candidates.mrt"
    mrt_text = mrt_path.read_text(encoding="utf-8")
    assert "99.999" not in mrt_text
    assert "-1.00" not in mrt_text

    tbl = Table.read(mrt_path, format="ascii.mrt")
    assert len(tbl) == 39
