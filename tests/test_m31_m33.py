"""Offline unit tests for M31 & M33 supergiant survival audit and M31-2014-DS1 recovery."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from failed_sne.m31_m33 import M31_2014_DS1, summarize_m31_2014_ds1_recovery
from failed_sne.plotting import plot_m31_m33_supergiant_audit


def test_m31_2014_ds1_recovery_flags_bolometric_fade() -> None:
    """Synthetic M31-2014-DS1-like 1.5 mag mid-IR fade + zero post-2018 ZTF triggers recovery."""
    # Early 2014-2016 brightening around W1=14.6 fading to W1=16.2 by 2022
    mjds = np.concatenate([
        np.linspace(56700.0, 57800.0, 20),
        np.linspace(59500.0, 59900.0, 10),
    ])
    w1_mags = np.concatenate([np.full(20, 14.6), np.full(10, 16.2)])
    df_wise = pd.DataFrame({
        "band": ["W1"] * len(mjds),
        "mjd": mjds,
        "mag_native": w1_mags,
    })
    df_ztf = pd.DataFrame()  # Optically vanished after 2018

    res = summarize_m31_2014_ds1_recovery(df_wise, df_ztf)
    assert res["target"] == M31_2014_DS1["name"]
    assert res["recovered_as_bolometric_disappearance"] is True
    assert res["faded_out_by_2023_2024"] is True
    assert res["delta_w1_from_peak_mag"] >= 1.0
    assert res["n_ztf_post_2018_detections"] == 0


def test_m31_2014_ds1_recovery_ignores_stable_star() -> None:
    """A constant-flux W1 star through 2024 must NOT trigger bolometric disappearance."""
    mjds = np.linspace(56700.0, 60350.0, 40)
    df_wise = pd.DataFrame({
        "band": ["W1"] * len(mjds),
        "mjd": mjds,
        "mag_native": np.full(len(mjds), 13.5),
    })
    df_ztf = pd.DataFrame({"mjd": [58500.0, 60200.0], "mag_ab": [17.1, 17.2]})
    res = summarize_m31_2014_ds1_recovery(df_wise, df_ztf)
    assert res["recovered_as_bolometric_disappearance"] is False
    assert res["faded_out_by_2023_2024"] is False
    assert abs(res["delta_w1_from_peak_mag"]) < 0.05


def test_plot_m31_m33_supergiant_audit_300dpi(tmp_path: Path) -> None:
    """Verify M31/M33 diagnostic plot renders cleanly at 300 DPI."""
    from PIL import Image

    df_mem = pd.DataFrame({
        "galaxy": ["M31", "M31", "M33", "M33"],
        "bp_rp": [1.5, 2.1, 1.4, 2.3],
        "absmag_g_est": [-6.5, -7.2, -6.1, -7.0],
    })
    ds1 = {
        "recovered_as_bolometric_disappearance": True,
        "n_w1_exposures": 25,
        "n_ztf_post_2018_detections": 0,
        "delta_w1_from_peak_mag": 1.45,
        "w1_seasonal_curve": [
            {"year": 2014.5, "w1_median_vega": 14.9},
            {"year": 2016.5, "w1_median_vega": 14.5},
            {"year": 2021.5, "w1_median_vega": 15.95},
        ],
    }
    df_surv = pd.DataFrame({
        "galaxy": ["M31", "M31", "M33", "M33"],
        "delta_w1_mag": [0.02, -0.04, 0.05, -0.01],
    })
    out = plot_m31_m33_supergiant_audit(df_mem, ds1, df_surv, tmp_path / "fig8.png")
    assert out.exists()
    with Image.open(out) as im:
        assert im.info["dpi"][0] >= 299.0
