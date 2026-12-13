"""Roman WFI (F184/F213, 0.11"/pix) vs. archival NIR progenitor-disappearance audit.

Cross-matches archival massive-star catalogs (VISTA VMC K_s, HST WFC3-IR F160W,
Spitzer SAGE, or Gaia DR4 SIF watchlists) against Roman L4 ``_cat.parquet`` catalogs
to separate genuine bolometric vanishings from dust-enshrouded optical-only faders
at ~50x sharper angular resolution than WISE/NEOWISE.
"""

from __future__ import annotations

import math
from typing import Any

import astropy.units as u
import numpy as np
import pandas as pd
from astropy.coordinates import SkyCoord


def audit_archival_vs_roman_nir(
    archival_df: pd.DataFrame,
    roman_df: pd.DataFrame,
    *,
    match_radius_arcsec: float = 0.35,
    fade_threshold_mag: float = 1.5,
    min_fade_sigma: float = 5.0,
    roman_mag_limit: float = 25.5,
    arch_ra_col: str = "ra",
    arch_dec_col: str = "dec",
    arch_mag_col: str = "arch_nir_mag",
    arch_err_col: str = "arch_nir_err",
    roman_ra_col: str = "ra",
    roman_dec_col: str = "dec",
    roman_mag_col: str = "roman_nir_mag",
    roman_err_col: str = "roman_nir_err",
) -> pd.DataFrame:
    """Cross-match archival NIR supergiant baselines against Roman F184/F213 L4 catalogs.

    Status classes:
    - ``SURVIVED_NIR``: Roman source matched within ``match_radius_arcsec`` and
      ``delta_mag < fade_threshold_mag`` (rules out bolometric collapse; flags
      optically faded sources as dust-enshrouded survivors).
    - ``CANDIDATE_NIR_FADER``: Matched Roman source faded by ``>= fade_threshold_mag``
      at ``>= min_fade_sigma``.
    - ``CANDIDATE_NIR_DROPOUT``: No Roman match within ``match_radius_arcsec`` even
      though archival mag is at least ``fade_threshold_mag`` brighter than ``roman_mag_limit``.
    - ``UNMEASURED``: Non-finite archival magnitude or too shallow to reach ``fade_threshold_mag``.
    """
    out = archival_df.copy().reset_index(drop=True)
    n = len(out)
    if n == 0:
        out["roman_sep_arcsec"] = pd.Series(dtype=float)
        out["roman_nir_mag"] = pd.Series(dtype=float)
        out["delta_nir_mag"] = pd.Series(dtype=float)
        out["fade_sigma"] = pd.Series(dtype=float)
        out["nir_status"] = pd.Series(dtype=str)
        return out

    arch_coords = SkyCoord(
        ra=out[arch_ra_col].to_numpy(dtype=float) * u.deg,
        dec=out[arch_dec_col].to_numpy(dtype=float) * u.deg,
        frame="icrs",
    )

    if len(roman_df) > 0:
        roman_coords = SkyCoord(
            ra=roman_df[roman_ra_col].to_numpy(dtype=float) * u.deg,
            dec=roman_df[roman_dec_col].to_numpy(dtype=float) * u.deg,
            frame="icrs",
        )
        idx, sep2d, _ = arch_coords.match_to_catalog_sky(roman_coords)
        sep_as = sep2d.arcsec
    else:
        idx = np.full(n, -1, dtype=int)
        sep_as = np.full(n, np.nan, dtype=float)

    arch_mags = out[arch_mag_col].to_numpy(dtype=float)
    arch_errs = (
        out[arch_err_col].to_numpy(dtype=float)
        if arch_err_col in out.columns
        else np.full(n, 0.05, dtype=float)
    )
    roman_mags_all = (
        roman_df[roman_mag_col].to_numpy(dtype=float) if len(roman_df) > 0 else np.array([])
    )
    roman_errs_all = (
        roman_df[roman_err_col].to_numpy(dtype=float)
        if (len(roman_df) > 0 and roman_err_col in roman_df.columns)
        else np.full(len(roman_df), 0.05, dtype=float)
    )

    matched_sep = np.full(n, np.nan, dtype=float)
    matched_mag = np.full(n, np.nan, dtype=float)
    delta_mag = np.full(n, np.nan, dtype=float)
    fade_sig = np.full(n, np.nan, dtype=float)
    statuses: list[str] = []

    for i in range(n):
        m0 = float(arch_mags[i])
        e0 = float(arch_errs[i]) if np.isfinite(arch_errs[i]) and arch_errs[i] > 0 else 0.05
        if not np.isfinite(m0):
            statuses.append("UNMEASURED")
            continue

        is_matched = len(roman_df) > 0 and np.isfinite(sep_as[i]) and sep_as[i] <= match_radius_arcsec
        if is_matched:
            r_idx = int(idx[i])
            m1 = float(roman_mags_all[r_idx])
            e1 = (
                float(roman_errs_all[r_idx])
                if np.isfinite(roman_errs_all[r_idx]) and roman_errs_all[r_idx] > 0
                else 0.05
            )
            matched_sep[i] = float(sep_as[i])
            matched_mag[i] = m1
            if not np.isfinite(m1):
                statuses.append("UNMEASURED")
                continue
            dm = m1 - m0
            sig = dm / math.hypot(e0, e1)
            delta_mag[i] = dm
            fade_sig[i] = sig
            if dm >= fade_threshold_mag and sig >= min_fade_sigma:
                statuses.append("CANDIDATE_NIR_FADER")
            else:
                statuses.append("SURVIVED_NIR")
        else:
            if (roman_mag_limit - m0) >= fade_threshold_mag:
                delta_mag[i] = roman_mag_limit - m0
                statuses.append("CANDIDATE_NIR_DROPOUT")
            else:
                statuses.append("UNMEASURED")

    out["roman_sep_arcsec"] = matched_sep
    out["roman_nir_mag"] = matched_mag
    out["delta_nir_mag"] = delta_mag
    out["fade_sigma"] = fade_sig
    out["nir_status"] = statuses
    return out


def summarize_nir_audit(audit_df: pd.DataFrame, baseline_yr: float) -> dict[str, Any]:
    """Summarize NIR audit counts and compute 99% Poisson rate upper bound for 0 vanishings."""
    counts = audit_df["nir_status"].value_counts().to_dict() if len(audit_df) > 0 else {}
    n_audited = int(
        counts.get("SURVIVED_NIR", 0)
        + counts.get("CANDIDATE_NIR_FADER", 0)
        + counts.get("CANDIDATE_NIR_DROPOUT", 0)
    )
    star_yr = n_audited * baseline_yr if (n_audited > 0 and baseline_yr > 0.0) else float("nan")
    n_candidates = int(counts.get("CANDIDATE_NIR_FADER", 0) + counts.get("CANDIDATE_NIR_DROPOUT", 0))
    r99 = (
        (-math.log(0.01) / star_yr)
        if (n_candidates == 0 and math.isfinite(star_yr) and star_yr > 0.0)
        else float("nan")
    )
    return {
        "n_total": int(len(audit_df)),
        "n_audited": n_audited,
        "n_survived_nir": int(counts.get("SURVIVED_NIR", 0)),
        "n_candidate_fader": int(counts.get("CANDIDATE_NIR_FADER", 0)),
        "n_candidate_dropout": int(counts.get("CANDIDATE_NIR_DROPOUT", 0)),
        "n_unmeasured": int(counts.get("UNMEASURED", 0)),
        "baseline_yr": float(baseline_yr),
        "star_yr": float(star_yr),
        "r99_zero_event_upper_bound": float(r99),
    }
