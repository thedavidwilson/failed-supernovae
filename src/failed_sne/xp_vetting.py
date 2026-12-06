"""Gaia DR4 parallax, XP low-resolution spectrophotometry, and IR dust vetting.

Separates genuine luminous supergiant disappearances from:
1. R Coronae Borealis (RCB) & carbon-rich AGB dust-puff variables via Gaia DR4 XP
   C2 Swan (516.5 nm) and CN (787-800 nm, 914 nm) absorption bands + Gaia DR4 `prob_rcb`
   + WISE mid-IR hot-dust excess (G - W1, W1 - W2).
2. Foreground eclipsing binaries & nearby dwarfs via Gaia DR4 `parallax - tentative_parallax_bias`
   and `vari_eclipsing_binary` / `prob_ecl`.
3. Oxygen-rich pulsating red supergiants / Miras via XP TiO (705 nm) bands + `prob_lpv`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np


@dataclass
class XPVettingResult:
    """Spectrophotometric and astrometric contaminant evaluation for a fader candidate."""

    has_xp_spectrum: bool
    c2_swan_index: float       # > 0.08 indicates strong C2 516.5 nm Swan absorption (carbon/RCB star)
    cn_red_index: float        # > 0.08 indicates strong CN 787-800 nm band (carbon/RCB/C-AGB star)
    tio_705_index: float       # > 0.12 indicates strong TiO 705 nm band (cool M giant/supergiant)
    xp_spectral_class: str     # 'carbon_rich_rcb_or_agb', 'oxygen_rich_cool_star', 'warm_or_featureless', 'unavailable'
    parallax_corr_mas: float
    implied_distance_kpc: float
    absmag_g_est: float
    is_luminous_supergiant: bool
    is_foreground_dwarf_or_subgiant: bool
    is_rcb_or_carbon_contaminant: bool
    is_eclipsing_contaminant: bool
    is_lpv_mira_contaminant: bool
    has_mid_ir_dust_shell: bool
    astrophysical_vetting_flag: str  # 'PASS_SUPERGIANT', 'REJECT_RCB_CARBON', 'REJECT_ECLIPSING', 'REJECT_LPV_AGB', 'REJECT_FOREGROUND', 'AMBIGUOUS_GIANT'

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _band_mean(wl_nm: np.ndarray, flux: np.ndarray, lo: float, hi: float) -> float:
    m = (wl_nm >= lo) & (wl_nm <= hi) & np.isfinite(flux)
    if not np.any(m):
        return np.nan
    return float(np.median(flux[m]))


def measure_xp_molecular_indices(wl_nm: np.ndarray, flux_w_m2_nm: np.ndarray) -> dict[str, Any]:
    """Compute continuum-normalized C2 Swan (516.5 nm), CN (790 nm), and TiO (705 nm) indices.

    Positive index `1 - F_band / F_cont` measures fractional molecular absorption depth.
    """
    wl = np.asarray(wl_nm, dtype=np.float64)
    fl = np.asarray(flux_w_m2_nm, dtype=np.float64)
    valid = np.isfinite(wl) & np.isfinite(fl) & (fl > 0)
    if np.sum(valid) < 30:
        return {
            "has_xp_spectrum": False,
            "c2_swan_index": float("nan"),
            "cn_red_index": float("nan"),
            "tio_705_index": float("nan"),
            "xp_spectral_class": "unavailable",
        }
    wl, fl = wl[valid], fl[valid]

    # 1. C2 Swan (0,0) bandhead at 516.5 nm (absorption 495-516 nm vs continuum 522-540 nm & 478-490 nm)
    f_c2_band = _band_mean(wl, fl, 496.0, 516.0)
    f_c2_cont_r = _band_mean(wl, fl, 522.0, 540.0)
    f_c2_cont_b = _band_mean(wl, fl, 476.0, 488.0)
    f_c2_cont = 0.65 * f_c2_cont_r + 0.35 * f_c2_cont_b if np.isfinite(f_c2_cont_b) else f_c2_cont_r
    c2_idx = float(1.0 - f_c2_band / f_c2_cont) if (np.isfinite(f_c2_band) and np.isfinite(f_c2_cont) and f_c2_cont > 0) else float("nan")

    # 2. CN Red System (2,0) band at 787-806 nm vs pseudo-continuum at 774-784 nm & 816-828 nm
    f_cn_band = _band_mean(wl, fl, 788.0, 806.0)
    f_cn_cont = 0.5 * (_band_mean(wl, fl, 772.0, 784.0) + _band_mean(wl, fl, 816.0, 830.0))
    cn_idx = float(1.0 - f_cn_band / f_cn_cont) if (np.isfinite(f_cn_band) and np.isfinite(f_cn_cont) and f_cn_cont > 0) else float("nan")

    # 3. TiO gamma(0,0) bandhead at 705.4 nm (absorption 706-722 nm vs continuum 690-703 nm & 742-754 nm)
    f_tio_band = _band_mean(wl, fl, 706.0, 722.0)
    f_tio_cont = 0.55 * _band_mean(wl, fl, 690.0, 703.0) + 0.45 * _band_mean(wl, fl, 742.0, 754.0)
    tio_idx = float(1.0 - f_tio_band / f_tio_cont) if (np.isfinite(f_tio_band) and np.isfinite(f_tio_cont) and f_tio_cont > 0) else float("nan")

    # Note: Normal K stars exhibit MgH + Mg I b absorption near 517 nm WITHOUT CN 788-806 nm absorption
    # (cn_idx <= 0), whereas genuine Carbon / cool R CrB stars (C/O > 1) exhibit BOTH C2 Swan AND CN bands!
    tio_for_cmp = tio_idx if np.isfinite(tio_idx) else 0.0
    if np.isfinite(c2_idx) and np.isfinite(cn_idx) and c2_idx >= 0.10 and cn_idx >= 0.06 and (c2_idx + cn_idx > 1.35 * max(tio_for_cmp, 0.0)):
        sp_class = "carbon_rich_rcb_or_agb"
    elif np.isfinite(tio_idx) and tio_idx >= 0.12:
        sp_class = "oxygen_rich_cool_star"
    else:
        sp_class = "warm_or_featureless"

    return {
        "has_xp_spectrum": True,
        "c2_swan_index": round(c2_idx, 4) if np.isfinite(c2_idx) else float("nan"),
        "cn_red_index": round(cn_idx, 4) if np.isfinite(cn_idx) else float("nan"),
        "tio_705_index": round(tio_idx, 4) if np.isfinite(tio_idx) else float("nan"),
        "xp_spectral_class": sp_class,
    }


def evaluate_astrophysical_vetting(
    row: dict[str, Any],
    xp_wavelength_nm: np.ndarray | None = None,
    xp_flux: np.ndarray | None = None,
) -> XPVettingResult:
    """Combine Gaia DR4 parallax, GSP-Phot/FLAME, variability probabilities, XP spectrum, and WISE IR."""
    if xp_wavelength_nm is not None and xp_flux is not None and len(xp_wavelength_nm) > 0:
        xp_info = measure_xp_molecular_indices(xp_wavelength_nm, xp_flux)
    else:
        xp_info = {
            "has_xp_spectrum": False,
            "c2_swan_index": float("nan"),
            "cn_red_index": float("nan"),
            "tio_705_index": float("nan"),
            "xp_spectral_class": "unavailable",
        }

    g_mag = float(row.get("phot_g_mean_mag") or 18.0)
    plx = row.get("parallax")
    plx_err = float(row.get("parallax_error") or 0.2)
    plx_bias = float(row.get("tentative_parallax_bias") or 0.0)
    plx_corr = float(plx) - plx_bias if plx is not None and np.isfinite(plx) else np.nan

    # Distance & extinction-corrected M_G estimate
    ag = float(row.get("ag_gspphot") if row.get("ag_gspphot") is not None and np.isfinite(row.get("ag_gspphot")) else 0.0)
    bp_rp = row.get("bp_rp")
    if ag == 0.0 and bp_rp is not None and np.isfinite(bp_rp) and float(bp_rp) > 1.8:
        # Conservative Galactic plane reddening floor when GSP-Phot is absent in crowded/reddened disk
        ag = max(0.0, 0.8 * (float(bp_rp) - 1.4))

    prob_lmc = float(row.get("probability_lmc") or 0.0)
    prob_smc = float(row.get("probability_smc") or 0.0)
    dist_gsp = row.get("distance_gspphot")

    if prob_lmc >= 0.5:
        dist_kpc = 49.6
    elif prob_smc >= 0.5:
        dist_kpc = 62.8
    elif np.isfinite(plx_corr) and plx_corr > max(3.0 * plx_err, 0.15):
        dist_kpc = 1.0 / plx_corr
    elif dist_gsp is not None and np.isfinite(dist_gsp) and float(dist_gsp) > 100.0:
        dist_kpc = float(dist_gsp) / 1000.0
    elif np.isfinite(plx_corr) and plx_corr > 0.08:
        # Weakly detected parallax upper-bound distance floor
        dist_kpc = min(12.0, 1.0 / max(plx_corr, 0.08))
    else:
        dist_kpc = 8.0  # Inner disk / bulge fiducial distance when parallax ~ 0

    absmag_gsp = row.get("absmag_g_gspphot")
    dm = 5.0 * np.log10(max(dist_kpc * 1000.0, 10.0)) - 5.0
    absmag_geom = g_mag - dm - ag
    if absmag_gsp is not None and np.isfinite(absmag_gsp) and (prob_lmc >= 0.5 or prob_smc >= 0.5 or not (np.isfinite(plx_corr) and plx_corr < 0.2)):
        absmag_est = min(float(absmag_gsp), absmag_geom)
    else:
        absmag_est = absmag_geom

    lum_flame = float(row.get("lum_flame") or 0.0) if row.get("lum_flame") is not None and np.isfinite(row.get("lum_flame")) else 0.0
    logg = float(row.get("logg_gspphot")) if row.get("logg_gspphot") is not None and np.isfinite(row.get("logg_gspphot")) else np.nan

    is_foreground = bool(
        (np.isfinite(plx_corr) and (plx_corr - 2.0 * plx_err) > 0.5 and absmag_geom > -1.5)
        or (absmag_est > 1.5 and lum_flame < 500.0)
        or (np.isfinite(logg) and logg > 3.6 and absmag_est > -1.0)
    )
    is_supergiant = bool(
        not is_foreground
        and (absmag_est <= -3.5 or lum_flame >= 2500.0 or (np.isfinite(logg) and logg <= 1.8 and absmag_est <= -2.0))
    )

    prob_rcb = float(row.get("prob_rcb") or 0.0)
    prob_ecl = max(
        float(row.get("prob_ecl") or 0.0),
        float(row.get("prob_ea_eb") or 0.0),
        float(row.get("prob_ew") or 0.0),
    )
    prob_lpv = max(float(row.get("prob_lpv") or 0.0), float(row.get("prob_m") or 0.0))
    best_var_class = str(row.get("classifier_best_class_name") or row.get("phot_variable_best_class") or "").upper()
    uca_label = str(row.get("classlabel_uca") or "").upper()
    oa_label = str(row.get("classlabel_oa") or "").upper()
    lpv_chem = str(row.get("chemical_type") or "").upper()
    in_ecl = str(row.get("in_vari_eclipsing_binary") or "").lower() in {"true", "1", "t"}
    in_lpv = str(row.get("in_vari_long_period_variable") or "").lower() in {"true", "1", "t"}

    w1_mag = row.get("w1mpro")
    w2_mag = row.get("w2mpro")
    w1_w2 = float(w1_mag - w2_mag) if (w1_mag is not None and w2_mag is not None and np.isfinite(w1_mag) and np.isfinite(w2_mag)) else np.nan
    g_w1 = float(g_mag - w1_mag) if (w1_mag is not None and np.isfinite(w1_mag)) else np.nan
    has_ir_dust = bool((np.isfinite(w1_w2) and w1_w2 >= 0.45) or (np.isfinite(g_w1) and g_w1 >= 5.0))

    is_rcb_carbon = bool(
        prob_rcb >= 0.25
        or best_var_class == "RCB"
        or lpv_chem == "C"
        or "CARBON" in uca_label
        or "CSTAR" in uca_label
        or "CARBON" in oa_label
        or xp_info["xp_spectral_class"] == "carbon_rich_rcb_or_agb"
    )
    is_ecl = bool(in_ecl or prob_ecl >= 0.35 or best_var_class in {"ECL", "EA", "EB", "EW", "EA_EB", "ELL"})
    is_lpv = bool(
        (
            in_lpv
            or prob_lpv >= 0.45
            or best_var_class in {"LPV", "M", "SR", "RR", "RRAB", "RRC", "RRD", "CEP", "DCEP", "T2CEP"}
        )
        and not is_rcb_carbon
    )

    if is_rcb_carbon:
        flag = "REJECT_RCB_CARBON"
    elif is_ecl:
        flag = "REJECT_ECLIPSING"
    elif is_lpv:
        flag = "REJECT_LPV_AGB"
    elif is_foreground:
        flag = "REJECT_FOREGROUND"
    elif is_supergiant:
        flag = "PASS_SUPERGIANT"
    else:
        flag = "AMBIGUOUS_GIANT"

    return XPVettingResult(
        has_xp_spectrum=bool(xp_info["has_xp_spectrum"]),
        c2_swan_index=float(xp_info["c2_swan_index"]),
        cn_red_index=float(xp_info["cn_red_index"]),
        tio_705_index=float(xp_info["tio_705_index"]),
        xp_spectral_class=str(xp_info["xp_spectral_class"]),
        parallax_corr_mas=round(float(plx_corr), 4) if np.isfinite(plx_corr) else np.nan,
        implied_distance_kpc=round(float(dist_kpc), 2),
        absmag_g_est=round(float(absmag_est), 3),
        is_luminous_supergiant=is_supergiant,
        is_foreground_dwarf_or_subgiant=is_foreground,
        is_rcb_or_carbon_contaminant=is_rcb_carbon,
        is_eclipsing_contaminant=is_ecl,
        is_lpv_mira_contaminant=is_lpv,
        has_mid_ir_dust_shell=has_ir_dust,
        astrophysical_vetting_flag=flag,
    )
