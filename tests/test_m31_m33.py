"""Offline unit tests for M31 & M33 supergiant survival audit and M31-2014-DS1 recovery."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from failed_sne.m31_m33 import (
    M31_2014_DS1,
    summarize_m31_2014_ds1_recovery,
    summarize_unwise_coadd_ds1_recovery,
)
from failed_sne.plotting import plot_m31_m33_supergiant_audit
from failed_sne.unwise_coadd import compute_incremental_coadd, forced_aperture_photometry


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
        "recovered_in_unwise_coadd": True,
        "peak_w1_snr": 96.6,
        "delta_w1_peak_to_2021_mag": 3.48,
        "w1_curve": [
            {"year": 2014.5, "flux_diff_vs_2024_nmgy": 2000.0, "flux_diff_err_nmgy": 40.0},
            {"year": 2017.5, "flux_diff_vs_2024_nmgy": 3200.0, "flux_diff_err_nmgy": 33.0},
            {"year": 2023.8, "flux_diff_vs_2024_nmgy": 0.0, "flux_diff_err_nmgy": 21.0},
        ],
        "w2_curve": [
            {"year": 2014.5, "flux_diff_vs_2024_nmgy": 2900.0, "flux_diff_err_nmgy": 75.0},
            {"year": 2017.5, "flux_diff_vs_2024_nmgy": 4475.0, "flux_diff_err_nmgy": 84.0},
            {"year": 2023.8, "flux_diff_vs_2024_nmgy": 0.0, "flux_diff_err_nmgy": 71.0},
        ],
    }
    df_surv = pd.DataFrame({
        "galaxy": ["M31", "M31", "M33", "M33"],
        "delta_snr": [0.2, -0.4, 0.5, -0.1],
    })
    out = plot_m31_m33_supergiant_audit(df_mem, ds1, df_surv, tmp_path / "fig8.png")
    assert out.exists()
    with Image.open(out) as im:
        assert im.info["dpi"][0] >= 299.0


def test_unwise_incremental_coadd_and_forced_photometry() -> None:
    """Exact incremental co-add reconstruction recovers injected point-source difference flux."""
    ny, nx = 41, 41
    yy, xx = np.mgrid[0:ny, 0:nx]
    # Static background star + transient source present only in epoch 1 (N=10), absent in epoch 2 (N=20)
    static_star = 500.0 * np.exp(-0.5 * ((xx - 10.0) ** 2 + (yy - 10.0) ** 2) / 1.2**2)
    transient = 200.0 * np.exp(-0.5 * ((xx - 20.0) ** 2 + (yy - 20.0) ** 2) / 1.0**2)

    img_prev = (static_star + transient).astype(np.float32)
    n_prev = np.full((ny, nx), 10.0, dtype=np.float32)
    iv_prev = np.full((ny, nx), 1.0, dtype=np.float32)

    # Cumulative stack after 10 more frames where transient has vanished
    img_curr = ((10.0 * (static_star + transient) + 10.0 * static_star) / 20.0).astype(np.float32)
    n_curr = np.full((ny, nx), 20.0, dtype=np.float32)
    iv_curr = np.full((ny, nx), 2.0, dtype=np.float32)

    img_late, var_late = compute_incremental_coadd(img_curr, n_curr, iv_curr, img_prev, n_prev, iv_prev)
    diff_img = img_prev - img_late
    ap = forced_aperture_photometry(diff_img, var_late + 1.0, 20.0, 20.0)
    assert ap["flux_nmgy"] > 900.0
    assert ap["snr"] > 50.0


def test_summarize_unwise_coadd_ds1_recovery() -> None:
    """Verify unWISE co-add summary flags a 90-sigma peak fading to < 3 sigma as recovered."""
    df_coadd = pd.DataFrame({
        "band": ["W1", "W1", "W1", "W1", "W2", "W2"],
        "coadd_id": ["0118p408"] * 6,
        "year": [2014.5, 2017.5, 2021.5, 2023.8, 2017.5, 2023.8],
        "release": ["neo1", "neo4", "neo8", "neo11", "neo4", "neo11"],
        "flux_diff_vs_2024_nmgy": [2000.0, 3200.0, 130.0, 0.0, 4400.0, 0.0],
        "flux_diff_err_nmgy": [40.0, 33.0, 31.0, 21.0, 84.0, 71.0],
        "snr_diff_vs_2024": [50.0, 96.6, 4.2, 0.0, 52.4, 0.0],
        "mag_diff_vega": [14.25, 13.73, 17.21, np.nan, 13.39, np.nan],
    })
    res = summarize_unwise_coadd_ds1_recovery(df_coadd)
    assert res["recovered_in_unwise_coadd"] is True
    assert res["vanished_below_3sigma_by_2022_2024"] is True
    assert res["delta_w1_peak_to_2021_mag"] > 3.0
