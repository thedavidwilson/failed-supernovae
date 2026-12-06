"""Unit tests for synthetic Murakawa injection-recovery completeness and rate-bound corrections."""

from __future__ import annotations

import numpy as np

from failed_sne.completeness import (
    CadenceTemplate,
    compute_completeness_corrected_rates,
    run_injection_recovery_grid,
    unsaturated_core_probability,
)


def test_saturation_survival_monotonicity() -> None:
    # Bright G=14.0 star saturates in 30s Rubin r-band; G=17.5 star is unsaturated
    p_bright = float(unsaturated_core_probability(14.0, "r"))
    p_faint = float(unsaturated_core_probability(17.5, "r"))
    assert p_bright < 0.02
    assert p_faint > 0.99


def test_injection_recovery_and_corrected_rates() -> None:
    mjds = np.array([61010.0, 61020.0, 61032.0, 61045.0, 61060.0, 61078.0, 61095.0, 61115.0, 61135.0])
    bands = np.array(["r", "i", "z", "r", "i", "g", "r", "i", "z"])
    perr = np.full_like(mjds, 780.0)
    cad = CadenceTemplate(mjd=mjds, band=bands, psf_err_njy=perr)

    sim = run_injection_recovery_grid(
        [cad],
        g_mag_grid=(14.5, 17.0),
        f_drop_grid=(0.30, 1.00),
        dt_collapse_days_grid=(10.0, 120.0),
        n_trials_per_cell=120,
        seed=99,
    )
    rows = {(r["g_mag"], r["f_drop"]): r for r in sim["grid_g_vs_fdrop"]}
    # Saturated G=14.5 has near-zero recovery, whereas unsaturated G=17.0 solitary collapse recovers well
    assert rows[(14.5, 1.0)]["eff_recovered"] < 0.05
    assert rows[(17.0, 1.0)]["eff_recovered"] > 0.40
    assert rows[(17.0, 1.0)]["eff_recovered"] > rows[(17.0, 0.3)]["eff_recovered"]

    rates = compute_completeness_corrected_rates(sim["grid_g_vs_fdrop"])
    # Completeness-corrected upper limit must be strictly larger (more conservative) than raw Poisson upper limit
    assert (
        rates["year1_red_evolved_g165"]["completeness_corrected_rate_99_upper"]
        > rates["year1_red_evolved_g165"]["raw_rate_99_upper"]
    )
    assert len(rates["rubin_10yr_southern_forecast"]) == 5
