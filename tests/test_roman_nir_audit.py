"""Offline unit tests for failed_sne.roman_nir_audit."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from failed_sne.roman_nir_audit import (
    audit_archival_vs_roman_nir,
    classify_roman_crowded_bar_survival,
    summarize_nir_audit,
)


def test_audit_classifies_survivor_fader_dropout_and_unmeasured() -> None:
    arch = pd.DataFrame(
        {
            "star_id": ["S_surv", "S_fade", "S_drop", "S_nan"],
            "ra": [80.5000, 80.5100, 80.5200, 80.5300],
            "dec": [-69.3000, -69.3000, -69.3000, -69.3000],
            "arch_nir_mag": [16.2, 16.5, 17.0, np.nan],
            "arch_nir_err": [0.04, 0.04, 0.05, 0.05],
        }
    )
    roman = pd.DataFrame(
        {
            "ra": [80.5000 + (0.05 / 3600.0), 80.5100 + (0.04 / 3600.0)],
            "dec": [-69.3000, -69.3000],
            "roman_nir_mag": [16.3, 19.2],  # S_surv unchanged; S_fade dimmed by +2.7 mag
            "roman_nir_err": [0.03, 0.05],
        }
    )

    res = audit_archival_vs_roman_nir(
        arch, roman, match_radius_arcsec=0.35, fade_threshold_mag=1.5, roman_mag_limit=25.5
    )
    status = dict(zip(res["star_id"], res["nir_status"], strict=True))
    assert status == {
        "S_surv": "SURVIVED_NIR",
        "S_fade": "CANDIDATE_NIR_FADER",
        "S_drop": "CANDIDATE_NIR_DROPOUT",
        "S_nan": "UNMEASURED",
    }
    assert math.isnan(res.loc[res["star_id"] == "S_drop", "roman_nir_mag"].iloc[0])

    summary = summarize_nir_audit(res, baseline_yr=12.0)
    assert summary["n_audited"] == 3
    assert summary["n_survived_nir"] == 1
    assert summary["n_candidate_fader"] == 1
    assert summary["n_candidate_dropout"] == 1
    assert math.isnan(summary["r99_zero_event_upper_bound"])


def test_summarize_zero_event_poisson_upper_bound() -> None:
    df = pd.DataFrame({"nir_status": ["SURVIVED_NIR"] * 100})
    summary = summarize_nir_audit(df, baseline_yr=10.0)
    assert math.isclose(
        summary["r99_zero_event_upper_bound"], -math.log(0.01) / 1000.0, rel_tol=1e-12
    )


def test_classify_roman_crowded_bar_survival_handles_saturation_and_2mass_deblending() -> None:
    df = pd.DataFrame(
        {
            "source_id": [1, 2, 3, 4],
            "cohort": ["SIF_CROWDED_BAR"] * 4,
            "phot_g_mean_mag": [14.60, 15.10, 15.40, 15.20],
            "tmass_ks_vega": [np.nan, 14.35, 13.80, 13.50],
            "arch_nir_mag": [16.60, 16.37, 15.83, 15.53],
            "arch_nir_err": [0.25, 0.08, 0.08, 0.08],
            "arch_nir_origin": [
                "Gaia_DR4_calibrated_AB",
                "2MASS_Ks_calibrated_AB",
                "2MASS_Ks_calibrated_AB",
                "2MASS_Ks_calibrated_AB",
            ],
            "roman_sep_arcsec": [0.96, 0.15, 0.04, 3.20],
            "roman_nir_mag": [14.27, 18.38, 15.85, np.nan],
            "roman_nir_err": [0.03, 0.04, 0.02, np.nan],
            "roman_image_flags": [4102, 4, 0, 0],
            "phot_variable_best_class": [None, None, None, None],
        }
    )
    out, summary = classify_roman_crowded_bar_survival(df, baseline_yr=9.4)
    assert list(out["nir_status"]) == [
        "SURVIVED_NIR",
        "SURVIVED_NIR",
        "SURVIVED_NIR",
        "CANDIDATE_NIR_DROPOUT",
    ]
    assert out.loc[0, "vetting_note"] == "saturated_roman_core_recovered"
    assert out.loc[1, "vetting_note"] == "2mass_2arcsec_blend_deblended_by_roman_0p11arcsec"
    assert out.loc[2, "vetting_note"] == "clean_0p11arcsec_match"
    assert summary["n_survived_nir"] == 3
    assert summary["n_candidate_dropout"] == 1
