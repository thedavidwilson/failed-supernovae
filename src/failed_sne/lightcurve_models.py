"""Piecewise linear fading vs. multi-band chromatic dust-obscuration & eclipse modeling.

Implements:
1. Murakawa et al. (2026, arXiv:2610.30276v1, Eq. 2) piecewise linear plateau-drop-floor
   fader model fitted jointly across multi-band Rubin ugrizy total fluxes.
2. Cardelli, Clayton & Mathis (1989) / O'Donnell (1994) multi-band chromatic dust-puff
   obscuration model F_b(t) = F_{0,b} * exp(-0.921034 * k_b(R_V) * A_V(t)) testing
   whether dimming is accompanied by selective optical reddening vs. achromatic disappearance.
3. Symmetric Gaussian eclipse and sinusoidal pulsation alternative models for BIC comparison.
4. Bayesian Poisson rate upper-limit and expected yield calculations for Southern supergiants.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import chi2 as chi2_dist

# Rubin LSST effective filter central wavelengths in micrometers (ugrizy)
RUBIN_EFF_WAVELENGTH_UM: dict[str, float] = {
    "u": 0.3671,
    "g": 0.4827,
    "r": 0.6223,
    "i": 0.7546,
    "z": 0.8691,
    "y": 0.9712,
}

AB_ZERO_POINT_NJY = 10.0 ** (31.4 / 2.5)  # 3.63078e12 nJy for m_AB = 0


def mag_to_njy(mag: float | np.ndarray) -> float | np.ndarray:
    """Convert AB (or approximate Gaia G) magnitude to nanoJanskys."""
    return 10.0 ** ((31.4 - np.asarray(mag, dtype=np.float64)) / 2.5)


def njy_to_mag(flux_njy: float | np.ndarray, floor_njy: float = 1.0) -> float | np.ndarray:
    """Convert nanoJanskys to AB magnitude safely above floor_njy."""
    f = np.maximum(np.asarray(flux_njy, dtype=np.float64), floor_njy)
    return 31.4 - 2.5 * np.log10(f)


def ccm89_odonnell_k_lambda(wavelength_um: float, r_v: float = 3.1) -> float:
    """Return A(lambda)/A(V) using Cardelli+89 with O'Donnell (1994) optical coefficients."""
    x = 1.0 / wavelength_um  # inverse microns
    if 0.3 <= x < 1.1:
        a = 0.574 * (x**1.61)
        b = -0.527 * (x**1.61)
    elif 1.1 <= x <= 3.3:
        y = x - 1.82
        a = (
            1.0
            + 0.104 * y
            - 0.609 * (y**2)
            + 0.701 * (y**3)
            + 1.137 * (y**4)
            - 1.718 * (y**5)
            - 0.827 * (y**6)
            + 1.647 * (y**7)
            - 0.505 * (y**8)
        )
        b = (
            1.952 * y
            + 2.908 * (y**2)
            - 3.989 * (y**3)
            - 7.985 * (y**4)
            + 11.102 * (y**5)
            + 5.491 * (y**6)
            - 10.805 * (y**7)
            + 3.347 * (y**8)
        )
    else:
        # Near-UV fallback (3.3 < x <= 8)
        y = x
        a = 1.752 - 0.316 * y - 0.104 / ((y - 4.67) ** 2 + 0.341)
        b = -3.090 + 1.825 * y + 1.206 / ((y - 4.62) ** 2 + 0.263)
    return max(0.05, float(a + b / r_v))


def piecewise_fader_profile(t: np.ndarray, t0: float, dt: float) -> np.ndarray:
    """Normalized drop profile s(t) in [0, 1] for Murakawa et al. (2026) Eq. 2.

    s(t) = 0 for t < t0, linear ramp (t - t0)/dt for t0 <= t < t0 + dt, 1 for t >= t0 + dt.
    Total flux is F_b(t) = F_{0,b} * (1 - f_drop_b * s(t)).
    """
    dt_safe = max(float(dt), 0.25)
    return np.clip((t - t0) / dt_safe, 0.0, 1.0)


def dust_puff_profile(t: np.ndarray, t0: float, tau_rise: float, tau_clear: float) -> np.ndarray:
    """Normalized optical-depth profile phi(t) in [0, 1] for circumstellar dust ejection.

    Models rapid dust condensation after t0 followed by slow expansion/clearing (tau_clear >> tau_rise,
    including quasi-persistent shells when tau_clear is large relative to baseline).
    """
    tr = max(float(tau_rise), 0.5)
    tc = max(float(tau_clear), 5.0)
    dt = np.maximum(0.0, t - t0)
    raw = (1.0 - np.exp(-dt / tr)) * np.exp(-dt / tc)
    peak = float(np.max(raw)) if raw.size > 0 else 1.0
    if peak < 1e-8:
        # Monotonic condensation limit if t0 is near end of window
        raw = 1.0 - np.exp(-dt / tr)
        peak = max(float(np.max(raw)), 1e-8)
    return raw / peak


@dataclass
class LightCurveFitSummary:
    """Unified multi-model diagnostic output for a candidate fader light curve."""

    n_epochs: int
    n_bands: int
    bands_present: list[str]
    mjd_span_days: float

    # Achromatic piecewise fader (shared fractional drop f_drop across bands: F_b(t) = F0_b*(1 - f_drop*s(t)))
    t0_mjd: float
    dt_days: float
    f_drop_achrom: float
    r2_achrom: float
    chi2_achrom: float
    bic_achrom: float
    drop_snr: float
    n_pre_epochs: int
    n_post_epochs: int
    n_plateau_within_1sigma: int
    post_drop_slope_mag_per_100d: float

    # Per-band independent fractional drops (Murakawa Table 1 style)
    band_f_drops: dict[str, float]
    band_f0_njy: dict[str, float]

    # Chromatic CCM89 dust obscuration model
    best_rv_dust: float
    av_max_dust: float
    tau_clear_days_dust: float
    chi2_dust: float
    bic_dust: float
    delta_bic_achrom_minus_dust: float  # Positive => dust strongly preferred; Negative => achromatic preferred
    chromatic_color_excess_mag: float   # Measured reddening (bluest - reddest mag change) during fade

    # Alternative symmetric eclipse & periodic models
    bic_eclipse: float
    bic_periodic: float
    bic_constant: float
    delta_bic_vs_constant: float        # bic_constant - bic_achrom (higher => stronger fade)
    delta_bic_eclipse_minus_achrom: float

    # Overall light-curve verdict
    passes_murakawa_fader: bool
    lc_preferred_mechanism: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _solve_band_scales(y: np.ndarray, yerr: np.ndarray, band_idx: np.ndarray, n_bands: int, attenuation: np.ndarray) -> np.ndarray:
    """Analytic weighted least-squares solution for positive pre-fade flux F_{0,b} per band."""
    f0 = np.zeros(n_bands, dtype=np.float64)
    w = 1.0 / np.maximum(yerr, 1e-3) ** 2
    for b in range(n_bands):
        m = band_idx == b
        if not np.any(m):
            continue
        att = attenuation[m]
        denom = float(np.sum(w[m] * att * att))
        numer = float(np.sum(w[m] * y[m] * att))
        if denom > 0 and numer > 0:
            f0[b] = numer / denom
        else:
            f0[b] = max(float(np.median(y[m])), 10.0)
    return np.maximum(f0, 1.0)


def fit_candidate_lightcurve(
    mjd: np.ndarray,
    flux_tot_njy: np.ndarray,
    flux_err_njy: np.ndarray,
    bands: np.ndarray,
    prior_f0_by_band_njy: dict[str, float] | None = None,
    rv_grid: list[float] | None = None,
) -> LightCurveFitSummary:
    """Fit piecewise achromatic fader, chromatic CCM89 dust, symmetric eclipse, and periodic models.

    Parameters
    ----------
    mjd : array of observation epochs (MJD).
    flux_tot_njy : positive-baseline total source flux in nJy (either visit `scienceFlux`
        or reconstructed `F_ref + psfFlux` anchored to Rubin `templateFlux` / Gaia DR4 `G` flux).
    flux_err_njy : 1-sigma flux uncertainties in nJy.
    bands : array of Rubin filter strings ('u','g','r','i','z','y').
    prior_f0_by_band_njy : optional pre-fade baseline anchor (e.g., Gaia DR4 / Rubin template flux)
        added as a weak-to-moderate baseline anchor when Rubin observations start mid-fade or post-fade!
    """
    mjd = np.asarray(mjd, dtype=np.float64)
    y_raw = np.asarray(flux_tot_njy, dtype=np.float64)
    yerr_raw = np.maximum(np.asarray(flux_err_njy, dtype=np.float64), 5.0)
    b_raw = np.asarray(bands, dtype=str)

    valid = np.isfinite(mjd) & np.isfinite(y_raw) & np.isfinite(yerr_raw)
    mjd, y_raw, yerr_raw, b_raw = mjd[valid], y_raw[valid], yerr_raw[valid], b_raw[valid]

    # If baseline prior anchors are provided (critical when a star faded between Gaia DR4 [2017]
    # and Rubin Year-1 [2025-2026], so all Rubin epochs sit on the post-fade floor or late tail!),
    # prepend synthetic baseline anchor epochs at Gaia DR4 / template epoch (MJD 58849 = 2020.0)
    # ONLY if observed Rubin fluxes do not already span the pre-fade baseline!
    obs_mjd = mjd.copy()
    obs_y = y_raw.copy()
    obs_yerr = yerr_raw.copy()
    obs_b = b_raw.copy()

    unique_obs_bands = sorted(set(obs_b.tolist()), key=lambda b: RUBIN_EFF_WAVELENGTH_UM.get(b, 0.6))
    if prior_f0_by_band_njy:
        anchor_mjd, anchor_y, anchor_err, anchor_b = [], [], [], []
        for b in unique_obs_bands:
            if b in prior_f0_by_band_njy and prior_f0_by_band_njy[b] > 0:
                f_ref = float(prior_f0_by_band_njy[b])
                b_mask = obs_b == b
                p90_obs = float(np.percentile(obs_y[b_mask], 90)) if np.any(b_mask) else 0.0
                # If 90th percentile of Rubin visits is >20% below template/Gaia baseline,
                # the fade started prior to or early in the Rubin window: include baseline anchors
                if p90_obs < 0.82 * f_ref:
                    for dt_anchor in (-120.0, -60.0):
                        anchor_mjd.append(float(np.min(obs_mjd)) + dt_anchor)
                        anchor_y.append(f_ref)
                        anchor_err.append(max(0.03 * f_ref, float(np.median(obs_yerr[b_mask]))))
                        anchor_b.append(b)
        if anchor_mjd:
            mjd = np.concatenate([np.array(anchor_mjd), obs_mjd])
            y_raw = np.concatenate([np.array(anchor_y), obs_y])
            yerr_raw = np.concatenate([np.array(anchor_err), obs_yerr])
            b_raw = np.concatenate([np.array(anchor_b, dtype=str), obs_b])

    order = np.argsort(mjd)
    mjd, y, yerr, b_arr = mjd[order], y_raw[order], yerr_raw[order], b_raw[order]
    n = int(mjd.size)
    unique_bands = sorted(set(b_arr.tolist()), key=lambda x: RUBIN_EFF_WAVELENGTH_UM.get(x, 0.6))
    band_to_idx = {b: i for i, b in enumerate(unique_bands)}
    band_idx = np.array([band_to_idx[b] for b in b_arr], dtype=np.int64)
    nb = len(unique_bands)

    t_min, t_max = float(np.min(mjd)), float(np.max(mjd))
    span = max(t_max - t_min, 1.0)
    ln_n = np.log(max(n, 2))

    # 0. Constant null model
    f0_const = _solve_band_scales(y, yerr, band_idx, nb, np.ones(n))
    chi2_const = float(np.sum(((y - f0_const[band_idx]) / yerr) ** 2))
    bic_const = chi2_const + nb * ln_n

    # 1. Achromatic Piecewise Linear Fader: F_b(t) = F0_b * (1 - f_drop * s(t; t0, dt))
    best_achrom_chi2 = np.inf
    best_achrom_p = (t_min + 0.25 * span, 0.3 * span, 0.5)
    for q_t0 in (0.10, 0.25, 0.45, 0.65):
        for q_dt in (0.08, 0.25, 0.55):
            p0 = np.array([t_min + q_t0 * span, max(1.0, q_dt * span), 0.55])

            def _res_achrom(p: np.ndarray) -> np.ndarray:
                s = piecewise_fader_profile(mjd, p[0], p[1])
                att = np.maximum(1.0 - p[2] * s, 1e-4)
                f0 = _solve_band_scales(y, yerr, band_idx, nb, att)
                return (y - f0[band_idx] * att) / yerr

            res = least_squares(
                _res_achrom,
                p0,
                bounds=(
                    [t_min - 0.05 * span, 0.25, 0.001],
                    [t_max - 0.02 * span, 2.0 * span, 0.999],
                ),
                max_nfev=250,
            )
            c2 = float(np.sum(res.fun**2))
            if c2 < best_achrom_chi2:
                best_achrom_chi2 = c2
                best_achrom_p = (float(res.x[0]), float(res.x[1]), float(res.x[2]))

    t0_fit, dt_fit, f_drop_achrom = best_achrom_p
    s_best = piecewise_fader_profile(mjd, t0_fit, dt_fit)
    att_best = np.maximum(1.0 - f_drop_achrom * s_best, 1e-4)
    f0_achrom = _solve_band_scales(y, yerr, band_idx, nb, att_best)
    yhat_achrom = f0_achrom[band_idx] * att_best
    bic_achrom = best_achrom_chi2 + (nb + 3) * ln_n

    # Normalized R^2 after removing per-band scale F0_b
    y_norm = y / np.maximum(f0_achrom[band_idx], 1.0)
    yhat_norm = att_best
    ss_res = float(np.sum((y_norm - yhat_norm) ** 2))
    ss_tot = float(np.sum((y_norm - np.mean(y_norm)) ** 2))
    r2_achrom = float(1.0 - ss_res / max(ss_tot, 1e-9))

    # Per-band independent fractional drops at (t0_fit, dt_fit)
    band_f_drops: dict[str, float] = {}
    band_f0_dict: dict[str, float] = {}
    for i_b, b_name in enumerate(unique_bands):
        m = band_idx == i_b
        sb = s_best[m]
        yb = y[m]
        wb = 1.0 / (yerr[m] ** 2)
        # Linear fit yb = a - d * sb
        X = np.column_stack([np.ones_like(sb), -sb])
        Xw = X * wb[:, None]
        try:
            beta = np.linalg.lstsq(Xw.T @ X, Xw.T @ yb, rcond=None)[0]
            f0_b = max(float(beta[0]), float(f0_achrom[i_b]))
            df_b = np.clip(float(beta[1]) / max(f0_b, 1.0), 0.0, 1.25)
        except np.linalg.LinAlgError:
            f0_b = float(f0_achrom[i_b])
            df_b = float(f_drop_achrom)
        band_f_drops[b_name] = round(float(df_b), 4)
        band_f0_dict[b_name] = round(float(f0_b), 2)

    # Murakawa epoch & SNR metrics
    t_mid = t0_fit + 0.5 * dt_fit
    n_pre = int(np.sum(mjd < t_mid))
    n_post = int(np.sum(mjd >= t_mid))
    resid_sigma = np.abs(y - yhat_achrom) / yerr
    on_plateaus = (s_best <= 0.05) | (s_best >= 0.95)
    n_plat_1sig = int(np.sum(on_plateaus & (resid_sigma <= 1.0)))

    # Drop SNR across bands
    pre_mask = mjd < max(t0_fit, t_min + 1e-3)
    if np.sum(pre_mask) >= 2:
        med_sigma_norm = float(np.median(yerr[pre_mask] / np.maximum(f0_achrom[band_idx[pre_mask]], 1.0)))
    else:
        med_sigma_norm = float(np.median(yerr / np.maximum(f0_achrom[band_idx], 1.0)))
    drop_snr = float(f_drop_achrom / max(med_sigma_norm, 1e-5))

    # Post-drop rebrightening check (slope in mag / 100d on floor s >= 0.85, requiring >= 35d floor baseline)
    floor_mask = obs_mjd >= (t0_fit + 0.85 * dt_fit)
    post_slope = 0.0
    if np.sum(floor_mask) >= 4 and (np.max(obs_mjd[floor_mask]) - np.min(obs_mjd[floor_mask])) >= 35.0:
        # Convert normalized residual flux to magnitudes relative to pre-fade
        b_idx_obs = np.array([band_to_idx[b] for b in obs_b[floor_mask]], dtype=np.int64)
        f_ratio = np.maximum(obs_y[floor_mask] / np.maximum(f0_achrom[b_idx_obs], 1.0), 1e-4)
        dm_floor = -2.5 * np.log10(f_ratio)  # positive mag drop; negative slope => rebrightening!
        t_fl = obs_mjd[floor_mask] - float(np.mean(obs_mjd[floor_mask]))
        denom_t = float(np.sum(t_fl**2))
        if denom_t > 0:
            post_slope = float(np.sum(t_fl * (dm_floor - np.mean(dm_floor))) / denom_t) * 100.0

    # 2. Chromatic CCM89 Dust-Obscuration Model: F_b(t) = F0_b * exp(-0.921034 * k_b(R_V) * A_V_max * phi(t))
    rv_candidates = rv_grid or [2.1, 2.6, 3.1, 3.8, 4.5, 5.3]
    best_dust_chi2 = np.inf
    best_dust_meta = (3.1, 1.0, 200.0)
    k_by_rv = {
        rv: np.array([ccm89_odonnell_k_lambda(RUBIN_EFF_WAVELENGTH_UM.get(b, 0.6223), rv) for b in unique_bands])
        for rv in rv_candidates
    }
    for rv in rv_candidates:
        k_vec = k_by_rv[rv][band_idx]
        for tau_c_init in (45.0, 250.0, 2500.0):
            p0_d = np.array([t0_fit, max(2.0, 0.35 * dt_fit), tau_c_init, max(0.3, -1.0857 * np.log(max(1.0 - f_drop_achrom, 0.02)))])

            def _res_dust(p: np.ndarray, kv: np.ndarray = k_vec) -> np.ndarray:
                phi = dust_puff_profile(mjd, p[0], p[1], p[2])
                att = np.exp(-0.921034 * kv * p[3] * phi)
                f0 = _solve_band_scales(y, yerr, band_idx, nb, att)
                return (y - f0[band_idx] * att) / yerr

            lb_d = np.array([t_min - 0.05 * span, 0.5, 8.0, 0.01])
            ub_d = np.array([t_max - 0.02 * span, 1.5 * span, 15000.0, 12.0])
            p0_d = np.clip(p0_d, lb_d + 1e-4, ub_d - 1e-4)
            res_d = least_squares(
                _res_dust,
                p0_d,
                bounds=(lb_d, ub_d),
                max_nfev=220,
            )
            c2_d = float(np.sum(res_d.fun**2))
            if c2_d < best_dust_chi2:
                best_dust_chi2 = c2_d
                best_dust_meta = (float(rv), float(res_d.x[3]), float(res_d.x[2]))

    best_rv, av_max, tau_clear = best_dust_meta
    # Dust model has (nb + 5) parameters: F0_b, t0, tau_rise, tau_clear, A_V_max, R_V
    bic_dust = best_dust_chi2 + (nb + 5) * ln_n
    delta_bic_achrom_minus_dust = float(bic_achrom - bic_dust)

    # Empirical chromatic color excess between bluest and reddest well-sampled bands
    chromatic_excess = 0.0
    if len(unique_bands) >= 2:
        b_blue, b_red = unique_bands[0], unique_bands[-1]
        df_blue = min(band_f_drops.get(b_blue, f_drop_achrom), 0.995)
        df_red = min(band_f_drops.get(b_red, f_drop_achrom), 0.995)
        dm_blue = -2.5 * np.log10(max(1.0 - df_blue, 0.005))
        dm_red = -2.5 * np.log10(max(1.0 - df_red, 0.005))
        chromatic_excess = float(dm_blue - dm_red)

    # 3. Symmetric Gaussian Eclipse Model: F_b(t) = F0_b * (1 - d_ecl * exp(-0.5*((t - t_ecl)/sig_ecl)^2))
    best_ecl_chi2 = np.inf
    for q_te in (0.3, 0.55, 0.8):
        p0_e = np.array([t_min + q_te * span, max(2.0, 0.18 * span), f_drop_achrom])

        def _res_ecl(p: np.ndarray) -> np.ndarray:
            att = np.maximum(1.0 - p[2] * np.exp(-0.5 * ((mjd - p[0]) / max(p[1], 0.5)) ** 2), 1e-4)
            f0 = _solve_band_scales(y, yerr, band_idx, nb, att)
            return (y - f0[band_idx] * att) / yerr

        lb_e = np.array([t_min, 0.5, 0.001])
        ub_e = np.array([t_max + 0.15 * span, 1.2 * span, 0.999])
        p0_e = np.clip(p0_e, lb_e + 1e-4, ub_e - 1e-4)
        res_e = least_squares(
            _res_ecl,
            p0_e,
            bounds=(lb_e, ub_e),
            max_nfev=180,
        )
        best_ecl_chi2 = min(best_ecl_chi2, float(np.sum(res_e.fun**2)))
    bic_eclipse = best_ecl_chi2 + (nb + 3) * ln_n

    # 4. Sinusoidal Pulsation (LPV / Mira / Cepheid) Model: F_b(t) = F0_b * (1 + A * sin(2*pi*t/P + phi))
    best_per_chi2 = np.inf
    for period_try in (40.0, 95.0, 180.0, 330.0, 550.0):
        omega = 2.0 * np.pi / period_try
        p0_s = np.array([omega, 0.0, np.clip(0.5 * f_drop_achrom, 0.02, 0.85)])

        def _res_sin(p: np.ndarray) -> np.ndarray:
            att = np.maximum(1.0 + p[2] * np.sin(p[0] * (mjd - t_min) + p[1]), 0.02)
            f0 = _solve_band_scales(y, yerr, band_idx, nb, att)
            return (y - f0[band_idx] * att) / yerr

        lb_s = np.array([2.0 * np.pi / 1200.0, -np.pi, 0.001])
        ub_s = np.array([2.0 * np.pi / 12.0, np.pi, 0.98])
        p0_s = np.clip(p0_s, lb_s + 1e-4, ub_s - 1e-4)
        res_s = least_squares(
            _res_sin,
            p0_s,
            bounds=(lb_s, ub_s),
            max_nfev=150,
        )
        best_per_chi2 = min(best_per_chi2, float(np.sum(res_s.fun**2)))
    bic_periodic = best_per_chi2 + (nb + 3) * ln_n

    delta_bic_vs_const = float(bic_const - bic_achrom)
    delta_bic_ecl_minus_achrom = float(bic_eclipse - bic_achrom)

    passes_murakawa = bool(
        f_drop_achrom >= 0.25
        and drop_snr >= 5.0
        and r2_achrom >= 0.65
        and n_pre >= 2
        and n_post >= 5
        and delta_bic_vs_const >= 25.0
        and post_slope >= -0.35  # Not rapidly rebrightening after floor
    )

    # Mechanism decision logic
    max_delta_bic_any = max(
        delta_bic_vs_const,
        float(bic_const - bic_eclipse),
        float(bic_const - bic_periodic),
        float(bic_const - bic_dust),
    )
    if max_delta_bic_any < 15.0:
        mechanism = "low_amplitude_or_noise"
    elif (bic_eclipse + 6.0 < bic_achrom and (bic_const - bic_eclipse) >= 15.0) or post_slope < -0.50:
        mechanism = "symmetric_eclipse_or_rebrightening"
    elif bic_periodic + 6.0 < bic_achrom and (bic_const - bic_periodic) >= 15.0:
        mechanism = "periodic_pulsator_lpv"
    elif delta_bic_vs_const < 15.0 or f_drop_achrom < 0.15:
        mechanism = "low_amplitude_or_noise"
    elif delta_bic_achrom_minus_dust >= 6.0 and chromatic_excess >= 0.20:
        mechanism = "chromatic_dust_obscuration"
    elif passes_murakawa and abs(chromatic_excess) < 0.25:
        mechanism = "achromatic_fader_candidate"
    elif delta_bic_achrom_minus_dust >= 3.0 or chromatic_excess >= 0.25:
        mechanism = "chromatic_dust_obscuration"
    else:
        mechanism = "ambiguous_monotonic_fader"

    return LightCurveFitSummary(
        n_epochs=int(obs_mjd.size),
        n_bands=len(unique_obs_bands),
        bands_present=unique_obs_bands,
        mjd_span_days=round(float(np.max(obs_mjd) - np.min(obs_mjd)) if obs_mjd.size > 1 else 0.0, 2),
        t0_mjd=round(t0_fit, 3),
        dt_days=round(dt_fit, 2),
        f_drop_achrom=round(f_drop_achrom, 4),
        r2_achrom=round(r2_achrom, 4),
        chi2_achrom=round(best_achrom_chi2, 2),
        bic_achrom=round(bic_achrom, 2),
        drop_snr=round(drop_snr, 2),
        n_pre_epochs=n_pre,
        n_post_epochs=n_post,
        n_plateau_within_1sigma=n_plat_1sig,
        post_drop_slope_mag_per_100d=round(post_slope, 4),
        band_f_drops=band_f_drops,
        band_f0_njy=band_f0_dict,
        best_rv_dust=round(best_rv, 2),
        av_max_dust=round(av_max, 3),
        tau_clear_days_dust=round(tau_clear, 1),
        chi2_dust=round(best_dust_chi2, 2),
        bic_dust=round(bic_dust, 2),
        delta_bic_achrom_minus_dust=round(delta_bic_achrom_minus_dust, 2),
        chromatic_color_excess_mag=round(chromatic_excess, 4),
        bic_eclipse=round(bic_eclipse, 2),
        bic_periodic=round(bic_periodic, 2),
        bic_constant=round(bic_const, 2),
        delta_bic_vs_constant=round(delta_bic_vs_const, 2),
        delta_bic_eclipse_minus_achrom=round(delta_bic_ecl_minus_achrom, 2),
        passes_murakawa_fader=passes_murakawa,
        lc_preferred_mechanism=mechanism,
    )


def compute_poisson_rate_limits(
    n_observed_events: int,
    n_monitored_supergiants: int,
    baseline_years: float,
    credibility: float = 0.99,
) -> dict[str, float]:
    """Compute Bayesian Poisson rate bounds (flat prior on rate >= 0), following Murakawa et al. (2026).

    Returns per-star annual rate limits and extrapolated Milky Way / LMC rates.
    """
    exposure_star_yr = max(float(n_monitored_supergiants) * float(baseline_years), 1e-6)
    alpha = 1.0 - credibility

    if n_observed_events == 0:
        # Posterior for lambda * T with flat prior is Exp(1): upper bound -ln(1 - cred) = 4.60517 for 99%
        mu_upper = float(-np.log(alpha))
        mu_lower = 0.0
        mu_med = float(np.log(2.0))
    else:
        k = int(n_observed_events)
        mu_lower = float(0.5 * chi2_dist.ppf(alpha / 2.0, 2 * k))
        mu_upper = float(0.5 * chi2_dist.ppf(1.0 - alpha / 2.0, 2 * (k + 1)))
        mu_med = float(0.5 * chi2_dist.ppf(0.5, 2 * (k + 1)))

    rate_per_star_yr_upper = mu_upper / exposure_star_yr
    rate_per_star_yr_lower = mu_lower / exposure_star_yr
    # Murakawa et al. (2026) adopt ~2.69e4 evolved massive stars (>20 Msun, ~5 Myr post-MS/late-MS window)
    # or directly scale by monitored fraction of ~1.0e5 evolved Southern/MW supergiants (M_G <= -3.5)
    return {
        "n_events": float(n_observed_events),
        "n_monitored_supergiants": float(n_monitored_supergiants),
        "baseline_years": round(float(baseline_years), 4),
        "exposure_star_years": round(exposure_star_yr, 2),
        "poisson_mu_99_upper": round(mu_upper, 4),
        "poisson_mu_99_lower": round(mu_lower, 4),
        "poisson_mu_median": round(mu_med, 4),
        "rate_per_star_yr_99_upper": float(rate_per_star_yr_upper),
        "rate_per_star_yr_99_lower": float(rate_per_star_yr_lower),
    }
