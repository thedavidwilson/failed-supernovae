"""Synthetic injection & calibration benchmark tests for light-curve models and HEALPix."""

from __future__ import annotations

import numpy as np

from failed_sne.config import radec_to_healpix_nested
from failed_sne.lightcurve_models import (
    RUBIN_EFF_WAVELENGTH_UM,
    ccm89_odonnell_k_lambda,
    compute_poisson_rate_limits,
    dust_puff_profile,
    fit_candidate_lightcurve,
    piecewise_fader_profile,
)


def test_achromatic_failed_sn_fader_recovery() -> None:
    """Synthetic achromatic direct-collapse disappearance should pass Murakawa cuts and beat CCM89 dust."""
    rng = np.random.default_rng(42)
    mjd_base = np.linspace(60980.0, 61360.0, 48)
    bands_cycle = ["g", "r", "i", "z"]
    mjd_all, flux_all, err_all, band_all = [], [], [], []
    f0_true = {"g": 18000.0, "r": 32000.0, "i": 44000.0, "z": 50000.0}
    t0_true, dt_true, f_drop_true = 61090.0, 65.0, 0.85

    for b in bands_cycle:
        s = piecewise_fader_profile(mjd_base, t0_true, dt_true)
        y_clean = f0_true[b] * (1.0 - f_drop_true * s)
        sigma = 0.02 * f0_true[b]
        y_obs = y_clean + rng.normal(0.0, sigma, size=mjd_base.size)
        mjd_all.append(mjd_base)
        flux_all.append(np.maximum(y_obs, 10.0))
        err_all.append(np.full_like(mjd_base, sigma))
        band_all.append(np.full(mjd_base.size, b, dtype=object))

    fit = fit_candidate_lightcurve(
        np.concatenate(mjd_all),
        np.concatenate(flux_all),
        np.concatenate(err_all),
        np.concatenate(band_all).astype(str),
    )
    assert fit.passes_murakawa_fader is True
    assert abs(fit.f_drop_achrom - f_drop_true) < 0.05
    assert abs(fit.chromatic_color_excess_mag) < 0.15
    assert fit.delta_bic_achrom_minus_dust < 6.0
    assert fit.lc_preferred_mechanism == "achromatic_fader_candidate"


def test_chromatic_rcb_dust_obscuration_detection() -> None:
    """Synthetic R_V=3.1 dust-puff dimming must trigger strong positive Delta BIC and chromatic excess."""
    rng = np.random.default_rng(7)
    mjd_base = np.linspace(60980.0, 61360.0, 45)
    f0_true = {"g": 25000.0, "r": 35000.0, "i": 42000.0, "z": 46000.0}
    phi = dust_puff_profile(mjd_base, t0=61070.0, tau_rise=18.0, tau_clear=420.0)
    av_peak = 2.2

    mjd_all, flux_all, err_all, band_all = [], [], [], []
    for b, f0 in f0_true.items():
        k_b = ccm89_odonnell_k_lambda(RUBIN_EFF_WAVELENGTH_UM[b], r_v=3.1)
        att = np.exp(-0.921034 * k_b * av_peak * phi)
        sigma = 0.015 * f0
        y_obs = f0 * att + rng.normal(0.0, sigma, size=mjd_base.size)
        mjd_all.append(mjd_base)
        flux_all.append(np.maximum(y_obs, 10.0))
        err_all.append(np.full_like(mjd_base, sigma))
        band_all.append(np.full(mjd_base.size, b, dtype=object))

    fit = fit_candidate_lightcurve(
        np.concatenate(mjd_all),
        np.concatenate(flux_all),
        np.concatenate(err_all),
        np.concatenate(band_all).astype(str),
    )
    assert fit.delta_bic_achrom_minus_dust > 20.0
    assert fit.chromatic_color_excess_mag > 0.45
    assert fit.lc_preferred_mechanism == "chromatic_dust_obscuration"


def test_symmetric_eclipse_rejection() -> None:
    """Symmetric eclipsing binary ingress+egress must be rejected as an eclipse rather than a fader."""
    rng = np.random.default_rng(19)
    mjd_base = np.linspace(60980.0, 61360.0, 50)
    att = 1.0 - 0.65 * np.exp(-0.5 * ((mjd_base - 61170.0) / 22.0) ** 2)
    f0 = 30000.0
    sigma = 450.0
    y_obs = f0 * att + rng.normal(0.0, sigma, size=mjd_base.size)
    fit = fit_candidate_lightcurve(
        mjd_base,
        y_obs,
        np.full_like(mjd_base, sigma),
        np.full(mjd_base.size, "r", dtype=str),
    )
    assert fit.bic_eclipse + 10.0 < fit.bic_achrom
    assert fit.lc_preferred_mechanism == "symmetric_eclipse_or_rebrightening"


def test_poisson_rate_and_healpix_bounds() -> None:
    """Verify Bayesian 99% Poisson null upper bound (-ln(0.01) = 4.6052) and HEALPix-9 range."""
    rates = compute_poisson_rate_limits(0, n_monitored_supergiants=5000, baseline_years=2.0, credibility=0.99)
    assert abs(rates["poisson_mu_99_upper"] - 4.6052) < 1e-3
    hp = radec_to_healpix_nested([0.0, 81.28, 270.35], [0.0, -69.78, -30.09], order=9)
    assert hp.shape == (3,)
    assert np.all((hp >= 0) & (hp < 12 * 512 * 512))
