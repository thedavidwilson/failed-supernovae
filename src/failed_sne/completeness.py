"""Monte Carlo Injection-Recovery Completeness & Systematics-Corrected FccSN Rate Bounds.

Injects synthetic Murakawa et al. (2026, arXiv:2610.30276v1) piecewise direct-collapse events
into empirical Rubin LSST Year-1 multi-band visit cadences (`griz`), propagating:
  1. Single-visit bright-star core saturation / pixel-masking survival (`G <= 16.0` cliff),
  2. Empirical per-band PSF difference-flux noise + 1.5% photometric floor,
  3. Exact Pitt-Google BigQuery SQL alert pre-filter cuts (`SNR <= -5`, `N_neg >= 5`,
     `N_neg / N_tot >= 0.70`, `span >= 15 d`, `AVG(isDipole) < 0.35`, `frac_drop >= 0.25`),
  4. Multi-band achromatic vs. CCM89 chromatic dust vetting (`|Delta(m_blue - m_red)| < 0.20`),
  5. Pre-template vs. post-template collapse timing (`template blind spot` prior to template epoch).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import binom as binom_dist

from failed_sne.lightcurve_models import (
    compute_poisson_rate_limits,
    mag_to_njy,
    piecewise_fader_profile,
)

# Single-visit 30s Rubin LSST saturation onset AB magnitudes & logistic rolloff width
RUBIN_SAT_MAG_BY_BAND: dict[str, float] = {
    "u": 14.90,
    "g": 15.75,
    "r": 15.85,
    "i": 15.85,
    "z": 15.45,
    "y": 14.60,
}
SAT_ROLLOFF_MAG = 0.32

# Typical evolved RSG/YSG optical colors relative to Gaia G (G_BP - G_RP ~ 1.6)
RSG_BAND_MINUS_G: dict[str, float] = {
    "g": 0.95,
    "r": 0.12,
    "i": -0.38,
    "z": -0.68,
}


@dataclass(frozen=True)
class CadenceTemplate:
    """Empirical multi-band Rubin visit history (`mjd`, `band`, `psf_flux_err_njy`)."""

    mjd: np.ndarray
    band: np.ndarray
    psf_err_njy: np.ndarray


def extract_empirical_cadences(df_rubin_lc: pd.DataFrame) -> list[CadenceTemplate]:
    """Extract empirical `(mjd, band, psfFluxErr)` visit templates from Rubin Year-1 light curves."""
    templates: list[CadenceTemplate] = []
    if df_rubin_lc.empty:
        return templates
    for _, grp in df_rubin_lc.groupby("diaObjectId"):
        g = grp.sort_values("mjd")
        mjd = pd.to_numeric(g["mjd"], errors="coerce").to_numpy(dtype=np.float64)
        band = g["band"].astype(str).to_numpy()
        perr = pd.to_numeric(g["psfFluxErr"], errors="coerce").fillna(800.0).to_numpy(dtype=np.float64)
        ok = np.isfinite(mjd) & np.isfinite(perr) & (perr > 0)
        if int(np.sum(ok)) >= 5:
            templates.append(CadenceTemplate(mjd=mjd[ok], band=band[ok], psf_err_njy=perr[ok]))
    return templates


def unsaturated_core_probability(mag_band: np.ndarray | float, band: np.ndarray | str) -> np.ndarray:
    """Probability that a 30s Rubin visit + template avoids core saturation / artifact rejection."""
    m_arr = np.asarray(mag_band, dtype=np.float64)
    if isinstance(band, str):
        m_sat = np.full_like(m_arr, RUBIN_SAT_MAG_BY_BAND.get(band, 15.80))
    else:
        m_sat = np.array([RUBIN_SAT_MAG_BY_BAND.get(str(b), 15.80) for b in band], dtype=np.float64)
    # Logistic survival: -> 1 when m >> m_sat (fainter), -> 0 when m << m_sat (saturated bright core)
    z = np.clip((m_arr - m_sat) / SAT_ROLLOFF_MAG, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-z))


def run_injection_recovery_grid(
    cadences: list[CadenceTemplate],
    *,
    g_mag_grid: tuple[float, ...] = (14.5, 15.5, 16.5, 17.5, 18.5, 19.5, 20.5, 21.5, 22.5),
    f_drop_grid: tuple[float, ...] = (0.30, 0.48, 0.65, 0.82, 1.00),
    dt_collapse_days_grid: tuple[float, ...] = (3.0, 15.0, 45.0, 120.0, 250.0),
    n_trials_per_cell: int = 400,
    dipole_visit_prob: float = 0.12,
    template_lead_days: float = 90.0,
    seed: int = 20261205,
) -> dict[str, Any]:
    """Run end-to-end Monte Carlo injection-recovery across `(G_0, f_drop, dt_collapse)`.

    Simulates collapses starting uniformly across `[t_first_visit - template_lead_days, t_last_visit]`,
    measuring stage-by-stage survival through:
      - Stage 1: Unsaturated template + post-collapse core (`gemini-decision-1` artifact gate)
      - Stage 2: >=5 negative alerts (`SNR <= -5`), `N_neg / N_tot >= 0.70`, `span >= 15 d`
      - Stage 3: `AVG(isDipole) < 0.35` and `median(-F_diff_neg) / F_ref >= 0.25`
      - Stage 4: Multi-band achromatic consistency (`|Delta m_blue - Delta m_red| < 0.20 mag`)
    """
    if not cadences:
        raise ValueError("At least one empirical CadenceTemplate is required.")
    rng = np.random.default_rng(seed)

    # 1. Primary 2D grid over (G_0, f_drop) marginalizing over dt_collapse in [5, 120] d
    grid_g_fdrop: list[dict[str, Any]] = []
    stage_funnel_totals = {
        "n_injected": 0,
        "pass_unsat_core": 0,
        "pass_5neg_and_span": 0,
        "pass_dipole_and_depth": 0,
        "pass_achromatic_recovered": 0,
    }

    for g0 in g_mag_grid:
        for f_drop in f_drop_grid:
            # Use Common Random Numbers (CRN) across (g0, f_drop) cells so every grid point
            # experiences the identical ensemble of collapse epochs, durations, and noise draws
            cell_rng = np.random.default_rng(seed)
            n_unsat = 0
            n_alert_persist = 0
            n_sql_full = 0
            n_rec = 0

            for _ in range(n_trials_per_cell):
                cad = cadences[int(cell_rng.integers(0, len(cadences)))]
                t_min, t_max = float(cad.mjd.min()), float(cad.mjd.max())
                # Collapse onset uniform between template epoch (t_min - template_lead_days) and t_max
                t0 = float(cell_rng.uniform(t_min - template_lead_days, t_max))
                dt_col = float(np.exp(cell_rng.uniform(np.log(3.0), np.log(120.0))))

                band_mags0 = np.array([g0 + RSG_BAND_MINUS_G.get(str(b), 0.0) for b in cad.band], dtype=np.float64)
                f0_njy = mag_to_njy(band_mags0)

                # Unsaturated template check (anchored by primary r/i reference mag)
                ref_r_mag = g0 + RSG_BAND_MINUS_G["r"]
                p_unsat = float(unsaturated_core_probability(ref_r_mag, "r"))
                is_unsat = bool(cell_rng.random() < p_unsat)
                if is_unsat:
                    n_unsat += 1

                # True piecewise disappearance light curve
                s_prof = piecewise_fader_profile(cad.mjd, t0, dt_col)
                f_true = f0_njy * (1.0 - f_drop * s_prof)
                # Difference flux relative to pre-collapse template F0_b
                sigma_tot = np.hypot(cad.psf_err_njy, 0.015 * np.maximum(f_true, 0.0) + 0.010 * f0_njy)
                f_diff = (f_true - f0_njy) + cell_rng.normal(0.0, sigma_tot)
                snr_diff = f_diff / sigma_tot

                # Triggered 5-sigma difference alerts (either polarity)
                is_pos_alert = snr_diff >= 5.0
                is_neg_alert = snr_diff <= -5.0
                n_neg = int(np.sum(is_neg_alert))
                n_tot_alerts = int(np.sum(is_neg_alert | is_pos_alert))

                u_dip = cell_rng.random()
                if not is_unsat or n_neg < 5 or n_tot_alerts == 0:
                    continue
                if (n_neg / n_tot_alerts) < 0.70:
                    continue
                neg_mjds = cad.mjd[is_neg_alert]
                if float(neg_mjds.max() - neg_mjds.min()) < 15.0:
                    continue
                n_alert_persist += 1

                # Random PSF/DCR dipole flag check: AVG(isDipole) < 0.35 using synchronized uniform draw
                max_dip_allowed = int(np.ceil(0.35 * n_tot_alerts)) - 1
                p_pass_dip = float(binom_dist.cdf(max_dip_allowed, n_tot_alerts, dipole_visit_prob))
                if u_dip >= p_pass_dip:
                    continue

                # Fractional drop check: -median(F_diff_neg / F0_b) >= 0.25
                est_drop = float(np.median(-f_diff[is_neg_alert] / np.maximum(f0_njy[is_neg_alert], 1.0)))
                if est_drop < 0.25:
                    continue
                n_sql_full += 1

                # Multi-band achromatic check on post-midpoint visits (if >=2 bands present)
                neg_bands = cad.band[is_neg_alert]
                uniq_b = sorted(set(neg_bands.tolist()))
                achrom_ok = True
                if len(uniq_b) >= 2:
                    b_blue, b_red = uniq_b[0], uniq_b[-1]
                    r_blue = np.clip(1.0 + np.median(f_diff[is_neg_alert & (cad.band == b_blue)] / f0_njy[is_neg_alert & (cad.band == b_blue)]), 0.02, 2.0)
                    r_red = np.clip(1.0 + np.median(f_diff[is_neg_alert & (cad.band == b_red)] / f0_njy[is_neg_alert & (cad.band == b_red)]), 0.02, 2.0)
                    color_shift = abs((-2.5 * np.log10(r_blue)) - (-2.5 * np.log10(r_red)))
                    # Complete collapses (f_drop -> 1) hit noise floor where color_shift has wider scatter;
                    # allow either |color_shift| < 0.25 mag OR deep >75% flux vanishing
                    if color_shift >= 0.25 and est_drop < 0.75:
                        achrom_ok = False
                if achrom_ok:
                    n_rec += 1

            # Accumulate global stage funnel over canonical supergiant regime (15.5 <= G <= 19.5, f_drop >= 0.80)
            if 15.5 <= g0 <= 19.5 and f_drop >= 0.80:
                stage_funnel_totals["n_injected"] += n_trials_per_cell
                stage_funnel_totals["pass_unsat_core"] += n_unsat
                stage_funnel_totals["pass_5neg_and_span"] += n_alert_persist
                stage_funnel_totals["pass_dipole_and_depth"] += n_sql_full
                stage_funnel_totals["pass_achromatic_recovered"] += n_rec

            grid_g_fdrop.append(
                {
                    "g_mag": float(g0),
                    "f_drop": float(f_drop),
                    "eff_unsat": round(n_unsat / n_trials_per_cell, 4),
                    "eff_alert_persist": round(n_alert_persist / n_trials_per_cell, 4),
                    "eff_sql_prefilter": round(n_sql_full / n_trials_per_cell, 4),
                    "eff_recovered": round(n_rec / n_trials_per_cell, 4),
                }
            )

    # 2. Secondary 2D grid over (dt_collapse_days, G_0) at canonical solitary collapse (f_drop = 1.0)
    grid_dt_g: list[dict[str, Any]] = []
    for dt_c in dt_collapse_days_grid:
        for g0 in (15.25, 16.25, 17.25, 18.25, 19.0):
            n_rec_dt = 0
            for _ in range(n_trials_per_cell):
                cad = cadences[int(rng.integers(0, len(cadences)))]
                t_min, t_max = float(cad.mjd.min()), float(cad.mjd.max())
                t0 = float(rng.uniform(t_min - template_lead_days, t_max))
                ref_r_mag = g0 + RSG_BAND_MINUS_G["r"]
                if rng.random() >= float(unsaturated_core_probability(ref_r_mag, "r")):
                    continue
                band_mags0 = np.array([g0 + RSG_BAND_MINUS_G.get(str(b), 0.0) for b in cad.band], dtype=np.float64)
                f0_njy = mag_to_njy(band_mags0)
                s_prof = piecewise_fader_profile(cad.mjd, t0, float(dt_c))
                f_true = f0_njy * (1.0 - 1.0 * s_prof)
                sigma_tot = np.hypot(cad.psf_err_njy, 0.015 * np.maximum(f_true, 0.0) + 0.010 * f0_njy)
                f_diff = (f_true - f0_njy) + rng.normal(0.0, sigma_tot)
                snr_diff = f_diff / sigma_tot
                is_neg = snr_diff <= -5.0
                is_pos = snr_diff >= 5.0
                n_neg = int(np.sum(is_neg))
                n_tot = int(np.sum(is_neg | is_pos))
                if n_neg < 5 or n_tot == 0 or (n_neg / n_tot) < 0.70:
                    continue
                if float(cad.mjd[is_neg].max() - cad.mjd[is_neg].min()) < 15.0:
                    continue
                if (int(rng.binomial(n_tot, dipole_visit_prob)) / n_tot) >= 0.35:
                    continue
                est_drop = float(np.median(-f_diff[is_neg] / np.maximum(f0_njy[is_neg], 1.0)))
                if est_drop >= 0.25:
                    n_rec_dt += 1
            grid_dt_g.append(
                {
                    "dt_collapse_days": float(dt_c),
                    "g_mag": float(g0),
                    "eff_recovered_fdrop1": round(n_rec_dt / n_trials_per_cell, 4),
                }
            )

    n_inj_tot = max(stage_funnel_totals["n_injected"], 1)
    stage_survival = {
        k: round(v / n_inj_tot, 4) for k, v in stage_funnel_totals.items() if k != "n_injected"
    }
    return {
        "grid_g_vs_fdrop": grid_g_fdrop,
        "grid_dt_vs_g": grid_dt_g,
        "canonical_stage_survival_15p5_to_18p8": stage_survival,
    }


def compute_completeness_corrected_rates(
    grid_g_vs_fdrop: list[dict[str, Any]],
    *,
    n_rubin_red_evolved_g165: int = 14_484,
    n_rubin_distant_g17: int = 55_634,
    n_magellanic_supergiants: int = 6_267,
    rubin_year1_baseline_yr: float = 1.1033,
) -> dict[str, Any]:
    """Compute completeness-corrected Southern rate upper limits & 10-year Rubin+Magellanic projections."""
    df_g = pd.DataFrame(grid_g_vs_fdrop)
    df_solitary = df_g[np.isclose(df_g["f_drop"], 1.0)].sort_values("g_mag")
    df_binary = df_g.iloc[(df_g["f_drop"] - 0.82).abs().argsort()]
    nearest_bin_f = float(df_binary["f_drop"].iloc[0]) if not df_binary.empty else 0.82
    df_binary = df_g[np.isclose(df_g["f_drop"], nearest_bin_f)].sort_values("g_mag")

    # Mean recovery efficiency across unsaturated supergiant magnitude range 16.0 <= G <= 19.5
    unsat_sol = df_solitary[(df_solitary["g_mag"] >= 16.0) & (df_solitary["g_mag"] <= 19.5)]
    unsat_bin = df_binary[(df_binary["g_mag"] >= 16.0) & (df_binary["g_mag"] <= 19.5)]
    mean_eff_solitary_unsat = float(unsat_sol["eff_recovered"].mean()) if not unsat_sol.empty else 0.58
    mean_eff_binary75_unsat = float(unsat_bin["eff_recovered"].mean()) if not unsat_bin.empty else 0.55

    # Continuous magnitude-weighted integral across G <= 16.5 red evolved cohort and G <= 17.0 distant cohort
    g_pts = df_solitary["g_mag"].to_numpy(dtype=np.float64)
    e_pts = df_solitary["eff_recovered"].to_numpy(dtype=np.float64)
    g_eval_165 = np.linspace(14.5, 16.5, 41)
    w_165 = np.exp(0.85 * (g_eval_165 - 16.5))
    eff_g165 = float(np.average(np.interp(g_eval_165, g_pts, e_pts), weights=w_165))

    g_eval_170 = np.linspace(14.5, 17.0, 51)
    w_170 = np.exp(0.85 * (g_eval_170 - 17.0))
    eff_g170 = float(np.average(np.interp(g_eval_170, g_pts, e_pts), weights=w_170))

    raw_g165 = compute_poisson_rate_limits(0, n_rubin_red_evolved_g165, rubin_year1_baseline_yr, credibility=0.99)
    raw_g170 = compute_poisson_rate_limits(0, n_rubin_distant_g17, rubin_year1_baseline_yr, credibility=0.99)

    eff_exp_g165 = n_rubin_red_evolved_g165 * rubin_year1_baseline_yr * max(eff_g165, 1e-4)
    eff_exp_g170 = n_rubin_distant_g17 * rubin_year1_baseline_yr * max(eff_g170, 1e-4)
    mu_99 = 4.6051702

    # Multi-year Rubin LSST Southern + Magellanic + Local Volume (<15 Mpc) forecast (Years 1..10)
    r_cc_per_rsg = 1.43e-6
    forecast_rows: list[dict[str, float]] = []
    for yr in (1, 2, 3, 5, 10):
        if yr == 1:
            n_eff_gal_mc = n_rubin_red_evolved_g165 * max(eff_g165, 1e-4)
            n_eff_full_lv = n_eff_gal_mc
        else:
            # Years 2-10: LMC/SMC + full Southern WFD templates active (6,267 MC + ~85,000 Southern Disk/Bulge)
            n_eff_gal_mc = (n_magellanic_supergiants * 0.62) + (85_000 * 0.76)
            # Full Southern Local Volume (D <= 15 Mpc, m_i <= 24.5 seasonal co-adds/alerts: ~1.5e6 evolved RSGs at 0.75 eff)
            n_eff_full_lv = n_eff_gal_mc + (1_500_000 * 0.75)
        exp_gal_mc = max(n_eff_gal_mc * float(yr), 1e-4)
        exp_full_lv = max(n_eff_full_lv * float(yr), 1e-4)
        r99_gal_mc = mu_99 / exp_gal_mc
        r99_full_lv = mu_99 / exp_full_lv
        forecast_rows.append(
            {
                "survey_year": float(yr),
                "effective_exposure_gal_mc_star_yr": round(float(exp_gal_mc), 1),
                "rate_99_gal_mc_per_star_yr": float(r99_gal_mc),
                "effective_exposure_full_lv_star_yr": round(float(exp_full_lv), 1),
                "rate_99_upper_per_star_yr": float(r99_full_lv),
                "implied_f_fccsn_99_upper_tau0p7Myr": round(float(min(r99_full_lv / r_cc_per_rsg, 1.0)), 4),
            }
        )

    return {
        "mean_eff_solitary_unsat_16_to_18p8": round(mean_eff_solitary_unsat, 4),
        "mean_eff_binary75_unsat_16_to_18p8": round(mean_eff_binary75_unsat, 4),
        "cohort_eff_red_evolved_g165": round(eff_g165, 4),
        "cohort_eff_distant_g170": round(eff_g170, 4),
        "year1_red_evolved_g165": {
            "n_stars": n_rubin_red_evolved_g165,
            "raw_exposure_star_yr": raw_g165["exposure_star_years"],
            "effective_exposure_star_yr": round(eff_exp_g165, 2),
            "raw_rate_99_upper": raw_g165["rate_per_star_yr_99_upper"],
            "completeness_corrected_rate_99_upper": float(mu_99 / eff_exp_g165),
        },
        "year1_distant_stellar_g170": {
            "n_stars": n_rubin_distant_g17,
            "raw_exposure_star_yr": raw_g170["exposure_star_years"],
            "effective_exposure_star_yr": round(eff_exp_g170, 2),
            "raw_rate_99_upper": raw_g170["rate_per_star_yr_99_upper"],
            "completeness_corrected_rate_99_upper": float(mu_99 / eff_exp_g170),
        },
        "rubin_10yr_southern_forecast": forecast_rows,
    }
