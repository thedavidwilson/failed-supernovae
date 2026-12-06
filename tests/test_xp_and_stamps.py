"""Unit tests for Gaia DR4 XP molecular band vetting and FITS WCS stamp diagnostics."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from astropy.io import fits

from failed_sne.stamps import (
    compute_stamp_diagnostics,
    load_fits_cutout_bytes,
    render_vetting_card_png,
)
from failed_sne.xp_vetting import evaluate_astrophysical_vetting, measure_xp_molecular_indices


def test_xp_carbon_vs_oxygen_separation() -> None:
    """Synthetic carbon-star (C2 516.5 nm + CN 790 nm dips) vs M-supergiant (TiO 705 nm dip) XP spectra."""
    wl = np.arange(340.0, 1010.0, 2.0)
    # Smooth continuum
    cont = 1.0e-15 * (wl / 600.0) ** 1.2

    # 1. Carbon / R CrB star: deep C2 Swan (495-516 nm) and CN (788-806 nm) absorption
    fl_carbon = cont.copy()
    fl_carbon[(wl >= 495.0) & (wl <= 516.5)] *= 0.72
    fl_carbon[(wl >= 787.0) & (wl <= 806.0)] *= 0.76
    res_c = measure_xp_molecular_indices(wl, fl_carbon)
    assert res_c["xp_spectral_class"] == "carbon_rich_rcb_or_agb"
    assert res_c["c2_swan_index"] > 0.20

    vet_c = evaluate_astrophysical_vetting(
        {"phot_g_mean_mag": 14.2, "parallax": 0.02, "parallax_error": 0.03, "probability_lmc": 0.95},
        wl,
        fl_carbon,
    )
    assert vet_c.is_rcb_or_carbon_contaminant is True
    assert vet_c.astrophysical_vetting_flag == "REJECT_RCB_CARBON"

    # 2. Clean warm/oxygen luminous supergiant without RCB/ECL flags
    fl_sg = cont.copy()
    fl_sg[(wl >= 706.0) & (wl <= 722.0)] *= 0.82
    vet_sg = evaluate_astrophysical_vetting(
        {
            "phot_g_mean_mag": 13.8,
            "parallax": 0.02,
            "parallax_error": 0.03,
            "probability_lmc": 0.98,
            "absmag_g_gspphot": -5.2,
        },
        wl,
        fl_sg,
    )
    assert vet_sg.is_luminous_supergiant is True
    assert vet_sg.astrophysical_vetting_flag == "PASS_SUPERGIANT"


def _make_synthetic_fits_bytes(img: np.ndarray, ra0: float = 270.35, dec0: float = -30.09) -> bytes:
    ny, nx = img.shape
    hdr = fits.Header()
    hdr["CTYPE1"] = "RA---TAN"
    hdr["CTYPE2"] = "DEC--TAN"
    hdr["CRPIX1"] = (nx + 1) / 2.0
    hdr["CRPIX2"] = (ny + 1) / 2.0
    hdr["CRVAL1"] = ra0
    hdr["CRVAL2"] = dec0
    hdr["CD1_1"] = -0.2 / 3600.0
    hdr["CD1_2"] = 0.0
    hdr["CD2_1"] = 0.0
    hdr["CD2_2"] = 0.2 / 3600.0
    hdu = fits.PrimaryHDU(data=img.astype(np.float32), header=hdr)
    buf = io.BytesIO()
    hdu.writeto(buf)
    return buf.getvalue()


def test_stamp_monopolar_vs_dipole_and_render(tmp_path: Path) -> None:
    """Verify clean monopolar negative stamp passes while PSF dipole triggers dipole flag."""
    rng = np.random.default_rng(123)
    yy, xx = np.mgrid[0:45, 0:45]
    psf = np.exp(-0.5 * ((xx - 22.0) ** 2 + (yy - 22.0) ** 2) / (2.2**2))

    tmpl = 1000.0 * psf + rng.normal(0.0, 4.0, size=(45, 45))
    sci_fade = 150.0 * psf + rng.normal(0.0, 4.0, size=(45, 45))
    diff_fade = sci_fade - tmpl

    raw_d = _make_synthetic_fits_bytes(diff_fade)
    arr_d, hdr_d = load_fits_cutout_bytes(raw_d)
    diag_clean = compute_stamp_diagnostics(sci_fade, tmpl, arr_d, hdr_d, 270.35, -30.09)
    assert diag_clean.is_dipole_or_ringing_suspect is False
    assert diag_clean.is_saturated_or_masked_core is False
    assert diag_clean.diff_center_snr < -25.0

    # Shifted science image -> strong positive/negative dipole
    psf_shift = np.exp(-0.5 * ((xx - 23.8) ** 2 + (yy - 22.0) ** 2) / (2.2**2))
    sci_dip = 1000.0 * psf_shift + rng.normal(0.0, 4.0, size=(45, 45))
    diff_dip = sci_dip - tmpl
    diag_dip = compute_stamp_diagnostics(sci_dip, tmpl, diff_dip, hdr_d, 270.35, -30.09)
    assert diag_dip.is_dipole_or_ringing_suspect is True
    assert diag_dip.pos_to_neg_lobe_ratio > 0.6

    # Render vetting card PNG
    card = render_vetting_card_png(
        tmp_path / "test_card.png",
        "SYNTH-1",
        "Synthetic Monopolar Fader",
        sci_fade,
        tmpl,
        arr_d,
        (hdr_d, hdr_d, hdr_d),
        270.35,
        -30.09,
        neighbors=[{"ra": 270.3504, "dec": -30.0903, "origin": "SIF"}],
        lc_data={
            "mjd": np.array([61000.0, 61100.0, 61200.0, 61300.0]),
            "flux_njy": np.array([1000.0, 980.0, 200.0, 180.0]),
            "flux_err_njy": np.array([30.0, 30.0, 30.0, 30.0]),
            "band": np.array(["r", "r", "r", "r"]),
            "band_f0_njy": {"r": 1000.0},
            "t0_mjd": 61090.0,
            "dt_days": 80.0,
            "f_drop_achrom": 0.81,
        },
    )
    assert card.exists() and card.stat().st_size > 10_000


def test_xp_missing_returns_nan_not_zero() -> None:
    """Missing or short XP spectra must return NaN indices rather than silent 0.0 sentinels."""
    res_short = measure_xp_molecular_indices(np.array([500.0, 600.0]), np.array([1.0, 1.0]))
    assert res_short["has_xp_spectrum"] is False
    assert np.isnan(res_short["c2_swan_index"])
    assert np.isnan(res_short["cn_red_index"])
    assert np.isnan(res_short["tio_705_index"])

    vet_missing = evaluate_astrophysical_vetting(
        {"phot_g_mean_mag": 16.5, "parallax": 0.05, "parallax_error": 0.04}
    )
    assert vet_missing.has_xp_spectrum is False
    assert np.isnan(vet_missing.c2_swan_index)
    assert np.isnan(vet_missing.cn_red_index)
    assert np.isnan(vet_missing.tio_705_index)


def test_wise_mid_ir_dust_threshold_alignment() -> None:
    """Mid-IR dust shell flag triggers at G - W1 >= 5.0 or W1 - W2 >= 0.45 (matching manuscript)."""
    bare = evaluate_astrophysical_vetting(
        {"phot_g_mean_mag": 16.0, "w1mpro": 12.4, "w2mpro": 12.25}  # G-W1=3.6, W1-W2=0.15
    )
    assert bare.has_mid_ir_dust_shell is False

    dusty_gw1 = evaluate_astrophysical_vetting(
        {"phot_g_mean_mag": 16.6, "w1mpro": 11.4, "w2mpro": 11.3}  # G-W1=5.2
    )
    assert dusty_gw1.has_mid_ir_dust_shell is True

    dusty_w12 = evaluate_astrophysical_vetting(
        {"phot_g_mean_mag": 16.0, "w1mpro": 13.0, "w2mpro": 12.5}  # W1-W2=0.50
    )
    assert dusty_w12.has_mid_ir_dust_shell is True
