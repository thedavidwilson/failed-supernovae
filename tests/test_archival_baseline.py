"""Unit tests for 16-year archival multi-survey baseline parsing, seasonal binning, and prior-dip detection."""

from __future__ import annotations

import numpy as np
import pandas as pd

from failed_sne.archival_baseline import (
    analyze_archival_baseline,
    bin_wise_seasons,
    parse_ipac_ascii_table,
    refine_period_fourier,
)


def test_parse_ipac_and_wise_seasonal_binning() -> None:
    sample_ipac = """\\catalog = neowiser_p1bs_psd
|          ra|         dec|            mjd|  w1mpro| w1sigmpro|  w2mpro| w2sigmpro| qual_frame| qi_fact| saa_sep| moon_masked|
|      double|      double|         double|    real|      real|    real|      real|        int|    real|    real|        char|
  252.3785177  -21.9369435  59074.88483035   11.555      0.024   11.573      0.042          10      1.0    25.0           00
  252.3785100  -21.9369400  59075.21000000   11.545      0.025   11.560      0.040          10      1.0    28.0           00
  252.3785200  -21.9369500  59260.41000000   11.210      0.023   11.190      0.038          10      1.0    30.0           00
"""
    df = parse_ipac_ascii_table(sample_ipac)
    assert len(df) == 3
    assert np.isclose(float(df["w1mpro"].iloc[0]), 11.555)

    df_wise = pd.DataFrame(
        {
            "diaObjectId": ["101"] * 3,
            "survey": ["NEOWISE_R"] * 3,
            "band": ["W1"] * 3,
            "regime": ["mid_ir"] * 3,
            "mjd": [59074.88, 59075.21, 59260.41],
            "mag_native": [11.555, 11.545, 11.210],
            "mag_err": [0.024, 0.025, 0.023],
        }
    )
    seasons = bin_wise_seasons(df_wise)
    assert len(seasons) == 2
    assert list(seasons["n_exposures"]) == [2, 1]
    assert np.isclose(float(seasons["mag_vega"].iloc[0]), 11.550)


def test_analyze_archival_baseline_prior_eclipse_detection() -> None:
    rng = np.random.default_rng(7)
    mjds = np.linspace(58250.0, 60400.0, 120)
    mags = 17.10 + rng.normal(0.0, 0.02, size=mjds.size)
    # Inject a 3-epoch historical 0.35 mag eclipse dip around MJD 59100
    mags[45:48] += 0.35
    df_arch = pd.DataFrame(
        {
            "diaObjectId": ["999"] * mjds.size,
            "survey": ["ZTF_DR"] * mjds.size,
            "band": ["zr"] * mjds.size,
            "regime": ["optical"] * mjds.size,
            "mjd": mjds,
            "mag_native": mags,
            "mag_system": ["AB"] * mjds.size,
            "mag_ab": mags,
            "mag_err": np.full(mjds.size, 0.025),
            "flux_ab_njy": np.power(10.0, (31.4 - mags) / 2.5),
            "sep_arcsec": np.full(mjds.size, 0.12),
        }
    )
    df_rub = pd.DataFrame(
        {
            "diaObjectId": [999, 999],
            "band": ["r", "r"],
            "mjd": [61100.0, 61120.0],
            "scienceFlux": [np.power(10.0, (31.4 - 17.46) / 2.5)] * 2,
        }
    )
    summary = analyze_archival_baseline(
        "999",
        df_arch,
        pd.DataFrame(),
        df_rub,
        {"gaia_source_id": 123456, "final_disposition": "CANDIDATE_FAILED_SN_FOLLOWUP", "r_sdss_mag": 17.10},
    )
    assert summary["prior_eclipse_detected"] is True
    assert summary["n_prior_dip_epochs_gt_0p2mag"] == 3
    assert np.isclose(summary["rubin_vs_archival_ab_offsets"]["delta_mag_r_vs_archival"], 0.36, atol=0.03)


def test_refine_period_fourier_breaks_sidereal_alias() -> None:
    rng = np.random.default_rng(42)
    # Nightly-cadenced observations over 2 years (strong 1-day sampling window)
    t = np.arange(0, 220, 3.0) + rng.normal(0.0, 0.04, size=74)
    p_true = 0.64242
    ph = 2.0 * np.pi * t / p_true
    # Sawtooth RRab-like multi-harmonic waveform
    y = 17.10 - 0.32 * np.cos(ph) - 0.14 * np.cos(2 * ph + 0.4) - 0.07 * np.cos(3 * ph + 0.8) + rng.normal(0.0, 0.015, size=t.size)
    res = refine_period_fourier(t, y, n_harmonics=4)
    assert np.isclose(res["best_period_days"], p_true, atol=1e-3)
    assert res["fourier_r2_4harm"] > 0.95

