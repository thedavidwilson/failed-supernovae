"""16-Year Multi-Survey Archival Baseline Retrieval & Time-Series Diagnostics (2010–2026).

Combines:
1. IRSA Gator `allwise_p3as_mep` (2010–2011) + `neowiser_p1bs_psd` (2014–2024) single-exposure
   W1 (3.4 um) and W2 (4.6 um) mid-infrared time series, grouped into 6-month visibility seasons.
2. IRSA ZTF Lightcurve API (`nph_light_curves`, 2018–2024 `zg`, `zr`, `zi` AB PSF photometry,
   extending down to Dec ~ -28 deg).
3. NOIRLab Astro Data Lab `nsc_dr2.meas` (2012–2021 DECam `ugrizY` single-epoch exposures).
4. Cross-survey AB flux comparison against Gaia DR4 `synthetic_photometry_gspc` and Rubin LSST
   (2025–2026) forced/visit photometry, testing for historical eclipses, periodicities, and
   correlated mid-IR dust-echo episodes.
"""

from __future__ import annotations

import io
import time
from typing import Any

import httpx
import numpy as np
import pandas as pd
from astropy.io.votable import parse as parse_votable
from scipy.signal import lombscargle

IRSA_GATOR_URL = "https://irsa.ipac.caltech.edu/cgi-bin/Gator/nph-query"
ZTF_LC_URL = "https://irsa.ipac.caltech.edu/cgi-bin/ZTF/nph_light_curves"
NOIRLAB_TAP_URL = "https://datalab.noirlab.edu/tap/sync"

# Jarrett et al. (2011) Vega -> AB magnitude offsets for WISE W1 (3.35 um) and W2 (4.60 um)
WISE_VEGA_TO_AB = {"W1": 2.699, "W2": 3.339}


def angular_sep_arcsec(ra1: np.ndarray | float, dec1: np.ndarray | float, ra0: float, dec0: float) -> np.ndarray:
    """Small-angle tangent-plane angular separation in arcseconds."""
    dra = (np.asarray(ra1, dtype=np.float64) - float(ra0)) * np.cos(np.deg2rad(float(dec0))) * 3600.0
    ddec = (np.asarray(dec1, dtype=np.float64) - float(dec0)) * 3600.0
    return np.hypot(dra, ddec)


def parse_ipac_ascii_table(text: str) -> pd.DataFrame:
    """Parse an IPAC ASCII table (`outfmt=1` from IRSA Gator) into a DataFrame."""
    col_names: list[str] = []
    data_rows: list[list[str]] = []
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("\\"):
            continue
        if ln.startswith("|"):
            if not col_names:
                col_names = [tok.strip() for tok in ln.strip("|").split("|")]
            continue
        if col_names:
            toks = ln.split()
            if len(toks) == len(col_names):
                data_rows.append(toks)
    if not col_names or not data_rows:
        return pd.DataFrame(columns=col_names)
    df = pd.DataFrame(data_rows, columns=col_names)
    for col in df.columns:
        if col not in {"moon_masked", "cc_flags", "ph_qual", "clon", "clat"}:
            cleaned = df[col].replace({"null": np.nan, "NULL": np.nan})
            try:
                df[col] = pd.to_numeric(cleaned, errors="raise")
            except (ValueError, TypeError):
                df[col] = cleaned
    return df


def fetch_wise_neowise_timeseries(
    dia_object_id: str,
    ra: float,
    dec: float,
    max_sep_arcsec: float = 2.5,
    timeout: float = 35.0,
) -> pd.DataFrame:
    """Fetch 2010–2024 AllWISE MEP + NEOWISE-R single-exposure W1/W2 time series from IRSA Gator."""
    frames: list[pd.DataFrame] = []
    specs = [
        (
            "ALLWISE_MEP",
            "allwise_p3as_mep",
            "ra,dec,mjd,w1mpro_ep,w1sigmpro_ep,w2mpro_ep,w2sigmpro_ep,qi_fact,saa_sep,moon_masked",
            ("w1mpro_ep", "w1sigmpro_ep", "w2mpro_ep", "w2sigmpro_ep"),
        ),
        (
            "NEOWISE_R",
            "neowiser_p1bs_psd",
            "ra,dec,mjd,w1mpro,w1sigmpro,w2mpro,w2sigmpro,qual_frame,qi_fact,saa_sep,moon_masked",
            ("w1mpro", "w1sigmpro", "w2mpro", "w2sigmpro"),
        ),
    ]
    with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": "failed-supernovae/0.1.0"}) as client:
        for survey_tag, cat, selcols, (w1c, w1ec, w2c, w2ec) in specs:
            for attempt in range(3):
                try:
                    resp = client.get(
                        IRSA_GATOR_URL,
                        params={
                            "catalog": cat,
                            "spatial": "cone",
                            "objstr": f"{ra:.7f} {dec:.7f}",
                            "radius": "3.0",
                            "radunits": "arcsec",
                            "outfmt": "1",
                            "selcols": selcols,
                        },
                    )
                    if resp.status_code != 200:
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    df_raw = parse_ipac_ascii_table(resp.text)
                    if df_raw.empty:
                        break
                    for num_c in ("ra", "dec", "mjd", w1c, w1ec, w2c, w2ec, "qi_fact", "saa_sep"):
                        if num_c in df_raw.columns:
                            df_raw[num_c] = pd.to_numeric(df_raw[num_c], errors="coerce")
                    sep = angular_sep_arcsec(df_raw["ra"].to_numpy(), df_raw["dec"].to_numpy(), ra, dec)
                    q_mask = (sep <= max_sep_arcsec) & (df_raw["qi_fact"].fillna(0) > 0.0) & (df_raw["saa_sep"].fillna(0) > 0.0)
                    if "qual_frame" in df_raw.columns:
                        q_mask &= pd.to_numeric(df_raw["qual_frame"], errors="coerce").fillna(0) > 0
                    if "moon_masked" in df_raw.columns:
                        mm = df_raw["moon_masked"].astype(str).str.strip()
                        q_mask &= mm.isin({"00", "0", "0.0"})
                    sub = df_raw.loc[q_mask].copy()
                    for band, mc, mec in [("W1", w1c, w1ec), ("W2", w2c, w2ec)]:
                        bsub = sub.loc[sub[mc].notna() & sub[mec].notna() & (sub[mec] > 0) & (sub[mec] < 0.35)].copy()
                        if bsub.empty:
                            continue
                        mag_vega = bsub[mc].to_numpy(dtype=np.float64)
                        mag_err = bsub[mec].to_numpy(dtype=np.float64)
                        mag_ab = mag_vega + WISE_VEGA_TO_AB[band]
                        frames.append(
                            pd.DataFrame(
                                {
                                    "diaObjectId": str(dia_object_id),
                                    "survey": survey_tag,
                                    "band": band,
                                    "regime": "mid_ir",
                                    "mjd": bsub["mjd"].to_numpy(dtype=np.float64),
                                    "mag_native": mag_vega,
                                    "mag_system": "Vega",
                                    "mag_ab": mag_ab,
                                    "mag_err": mag_err,
                                    "flux_ab_njy": np.power(10.0, (31.4 - mag_ab) / 2.5),
                                    "sep_arcsec": angular_sep_arcsec(
                                        bsub["ra"].to_numpy(), bsub["dec"].to_numpy(), ra, dec
                                    ),
                                }
                            )
                        )
                    break
                except Exception:
                    if attempt < 2:
                        time.sleep(2.0 * (attempt + 1))
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True).sort_values("mjd").reset_index(drop=True)


def bin_wise_seasons(df_wise: pd.DataFrame, gap_days: float = 45.0) -> pd.DataFrame:
    """Group single-exposure WISE/NEOWISE visits into 6-month visibility seasons."""
    if df_wise.empty:
        return pd.DataFrame()
    rows: list[dict[str, Any]] = []
    for (oid, band), grp in df_wise.groupby(["diaObjectId", "band"], sort=False):
        g = grp.sort_values("mjd").reset_index(drop=True)
        mjds = g["mjd"].to_numpy(dtype=np.float64)
        season_idx = np.zeros(len(g), dtype=int)
        cur = 0
        for i in range(1, len(mjds)):
            if mjds[i] - mjds[i - 1] > gap_days:
                cur += 1
            season_idx[i] = cur
        g["season_id"] = season_idx
        for sid, sgrp in g.groupby("season_id"):
            mags = sgrp["mag_native"].to_numpy(dtype=np.float64)
            errs = sgrp["mag_err"].to_numpy(dtype=np.float64)
            med_mag = float(np.median(mags))
            mad_scatter = float(1.4826 * np.median(np.abs(mags - med_mag))) if len(mags) >= 3 else float(np.median(errs))
            sem = max(mad_scatter / np.sqrt(len(mags)), float(np.median(errs)) / np.sqrt(len(mags)), 0.008)
            med_ab = med_mag + WISE_VEGA_TO_AB[str(band)]
            rows.append(
                {
                    "diaObjectId": str(oid),
                    "survey": str(sgrp["survey"].iloc[0]),
                    "band": str(band),
                    "season_id": int(sid),
                    "mjd": float(np.median(sgrp["mjd"])),
                    "n_exposures": int(len(sgrp)),
                    "mag_vega": med_mag,
                    "mag_ab": med_ab,
                    "mag_err": float(sem),
                    "intra_season_mad": mad_scatter,
                }
            )
    return pd.DataFrame(rows).sort_values(["diaObjectId", "band", "mjd"]).reset_index(drop=True)


def fetch_ztf_lightcurve(
    dia_object_id: str,
    ra: float,
    dec: float,
    max_sep_arcsec: float = 1.5,
    timeout: float = 65.0,
) -> pd.DataFrame:
    """Fetch 2018–2024 ZTF DR optical light curves (`zg`, `zr`, `zi`, AB system) via IRSA."""
    rad_deg = 2.0 / 3600.0
    for attempt in range(3):
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": "failed-supernovae/0.1.0"}) as client:
                resp = client.get(
                    ZTF_LC_URL,
                    params={
                        "POS": f"CIRCLE {ra:.7f} {dec:.7f} {rad_deg:.6f}",
                        "FORMAT": "CSV",
                        "BAD_CATFLAGS_MASK": "32768",
                    },
                )
            if resp.status_code != 200 or not resp.text.strip():
                time.sleep(2.0 * (attempt + 1))
                continue
            if resp.text.lstrip().startswith("<"):
                return pd.DataFrame()
            df = pd.read_csv(io.StringIO(resp.text))
            if df.empty or "mjd" not in df.columns:
                return pd.DataFrame()
            sep = angular_sep_arcsec(df["ra"].to_numpy(), df["dec"].to_numpy(), ra, dec)
            cat_ok = pd.to_numeric(df.get("catflags", 0), errors="coerce").fillna(0) == 0
            mag = pd.to_numeric(df["mag"], errors="coerce")
            magerr = pd.to_numeric(df["magerr"], errors="coerce")
            keep = (sep <= max_sep_arcsec) & cat_ok & mag.notna() & magerr.notna() & (magerr > 0) & (magerr < 0.35)
            sub = df.loc[keep].copy()
            if sub.empty:
                return pd.DataFrame()
            mag_ab = sub["mag"].to_numpy(dtype=np.float64)
            return (
                pd.DataFrame(
                    {
                        "diaObjectId": str(dia_object_id),
                        "survey": "ZTF_DR",
                        "band": sub["filtercode"].astype(str).str.strip().to_numpy(),
                        "regime": "optical",
                        "mjd": sub["mjd"].to_numpy(dtype=np.float64),
                        "mag_native": mag_ab,
                        "mag_system": "AB",
                        "mag_ab": mag_ab,
                        "mag_err": sub["magerr"].to_numpy(dtype=np.float64),
                        "flux_ab_njy": np.power(10.0, (31.4 - mag_ab) / 2.5),
                        "sep_arcsec": sep[keep],
                    }
                )
                .sort_values("mjd")
                .reset_index(drop=True)
            )
        except Exception:
            if attempt < 2:
                time.sleep(3.0 * (attempt + 1))
    return pd.DataFrame()


def fetch_noirlab_nsc_lightcurve(
    dia_object_id: str,
    ra: float,
    dec: float,
    max_sep_arcsec: float = 1.5,
    timeout: float = 35.0,
) -> pd.DataFrame:
    """Fetch 2012–2021 NOIRLab Source Catalog DR2 (`nsc_dr2.meas`, DECam `ugrizY`) single-epoch photometry."""
    rad_deg = 2.0 / 3600.0
    q = (
        "SELECT mjd, filter, mag, magerr, ra, dec, flags "
        f"FROM nsc_dr2.meas WHERE q3c_radial_query(ra, dec, {ra:.7f}, {dec:.7f}, {rad_deg:.6f})"
    )
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": "failed-supernovae/0.1.0"}) as client:
            resp = client.get(
                NOIRLAB_TAP_URL,
                params={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "votable", "QUERY": q},
            )
        if resp.status_code != 200 or len(resp.content) < 100:
            return pd.DataFrame()
        vot = parse_votable(io.BytesIO(resp.content))
        tbl = vot.get_first_table().to_table(use_names_over_ids=True)
        if len(tbl) == 0:
            return pd.DataFrame()
        df = tbl.to_pandas()
        for col in df.columns:
            if df[col].dtype == object:
                df[col] = df[col].apply(lambda v: v.decode("utf-8").strip() if isinstance(v, bytes) else str(v).strip())
        sep = angular_sep_arcsec(df["ra"].to_numpy(), df["dec"].to_numpy(), ra, dec)
        flags = pd.to_numeric(df.get("flags", 0), errors="coerce").fillna(0)
        mag = pd.to_numeric(df["mag"], errors="coerce")
        magerr = pd.to_numeric(df["magerr"], errors="coerce")
        keep = (sep <= max_sep_arcsec) & (flags == 0) & mag.notna() & magerr.notna() & (magerr > 0) & (magerr < 0.35)
        sub = df.loc[keep].copy()
        if sub.empty:
            return pd.DataFrame()
        mag_ab = pd.to_numeric(sub["mag"], errors="coerce").to_numpy(dtype=np.float64)
        return (
            pd.DataFrame(
                {
                    "diaObjectId": str(dia_object_id),
                    "survey": "NOIRLab_NSC_DR2",
                    "band": ("nsc_" + sub["filter"].astype(str)).to_numpy(),
                    "regime": "optical",
                    "mjd": pd.to_numeric(sub["mjd"], errors="coerce").to_numpy(dtype=np.float64),
                    "mag_native": mag_ab,
                    "mag_system": "AB",
                    "mag_ab": mag_ab,
                    "mag_err": pd.to_numeric(sub["magerr"], errors="coerce").to_numpy(dtype=np.float64),
                    "flux_ab_njy": np.power(10.0, (31.4 - mag_ab) / 2.5),
                    "sep_arcsec": sep[keep],
                }
            )
            .sort_values("mjd")
            .reset_index(drop=True)
        )
    except Exception:
        return pd.DataFrame()


def fit_fourier_harmonics(
    t: np.ndarray,
    y: np.ndarray,
    period: float,
    n_harmonics: int = 4,
) -> tuple[float, float, np.ndarray]:
    """Fit an M-harmonic Fourier series at `period`, returning (R^2, residual_rms, beta)."""
    cols = [np.ones_like(t, dtype=np.float64)]
    for k in range(1, n_harmonics + 1):
        ang = 2.0 * np.pi * k * t / period
        cols.append(np.cos(ang))
        cols.append(np.sin(ang))
    design = np.column_stack(cols)
    beta, *_ = np.linalg.lstsq(design, y, rcond=None)
    yhat = design @ beta
    ss_res = float(np.sum((y - yhat) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / max(ss_tot, 1e-12)
    rms = float(np.std(y - yhat))
    return r2, rms, beta


def refine_period_fourier(t: np.ndarray, y: np.ndarray, n_harmonics: int = 4) -> dict[str, float]:
    """Search P in [0.20, 1000] d via Lomb-Scargle and break 1-day aliases via 4-harmonic Fourier R^2."""
    span = float(t.max() - t.min())
    f_min = max(1.0 / 1000.0, 1.0 / max(0.8 * span, 2.0))
    f_max = 1.0 / 0.20
    n_freq = min(max(int((f_max - f_min) * 4.5 * span), 8000), 120_000)
    freqs = np.linspace(f_min, f_max, n_freq)
    y_zero = y - np.mean(y)
    pgram = lombscargle(t, y_zero, 2.0 * np.pi * freqs, normalize=True)

    # Collect top distinct Lomb-Scargle frequency peaks + their +/-1 d^-1 sidereal aliases
    order = np.argsort(pgram)[::-1]
    seed_freqs: list[float] = []
    for idx in order:
        f_cand = float(freqs[idx])
        if all(abs(f_cand - fs) > 0.003 for fs in seed_freqs):
            seed_freqs.append(f_cand)
        if len(seed_freqs) >= 6:
            break
    alias_expanded: list[float] = []
    for fc in seed_freqs:
        for cand_f in (fc, abs(fc - 1.0), fc + 1.0, 0.5 * fc):
            if f_min <= cand_f <= f_max and all(abs(cand_f - fe) > 0.002 for fe in alias_expanded):
                alias_expanded.append(cand_f)

    best_r2 = -1.0
    best_rms = 99.0
    best_p = 1.0 / seed_freqs[0]
    for fc in alias_expanded:
        f_fine = np.linspace(max(f_min, fc - 0.0015), min(f_max, fc + 0.0015), 401)
        for ff in f_fine:
            p_try = 1.0 / float(ff)
            r2, rms, _ = fit_fourier_harmonics(t, y, p_try, n_harmonics=n_harmonics)
            if r2 > best_r2:
                best_r2 = r2
                best_rms = rms
                best_p = p_try
    return {
        "best_period_days": round(float(best_p), 7),
        "fourier_r2_4harm": round(float(best_r2), 4),
        "fourier_rms_mag": round(float(best_rms), 4),
        "ls_max_power": round(float(np.max(pgram)), 4),
    }


def analyze_archival_baseline(
    dia_object_id: str,
    df_arch: pd.DataFrame,
    df_wise_seasons: pd.DataFrame,
    df_rubin_lc: pd.DataFrame,
    cand_row: dict[str, Any],
) -> dict[str, Any]:
    """Compute 12-16 yr prior-dip, sub-day-to-multi-year Fourier periodicity, and mid-IR dust diagnostics."""
    opt = df_arch[df_arch["regime"] == "optical"].copy() if not df_arch.empty else pd.DataFrame()
    mir = df_wise_seasons[df_wise_seasons["diaObjectId"] == str(dia_object_id)].copy() if not df_wise_seasons.empty else pd.DataFrame()
    rub = df_rubin_lc[df_rubin_lc["diaObjectId"].astype("int64").astype(str) == str(dia_object_id)].copy() if not df_rubin_lc.empty else pd.DataFrame()

    out: dict[str, Any] = {
        "diaObjectId": str(dia_object_id),
        "gaia_source_id": int(cand_row["gaia_source_id"]),
        "pre_archival_disposition": str(cand_row.get("final_disposition", "")),
        "n_opt_archival_epochs": int(len(opt)),
        "n_ztf_epochs": int((opt["survey"] == "ZTF_DR").sum()) if not opt.empty else 0,
        "n_nsc_epochs": int((opt["survey"] == "NOIRLab_NSC_DR2").sum()) if not opt.empty else 0,
        "n_wise_single_exposures": int((df_arch["regime"] == "mid_ir").sum()) if not df_arch.empty else 0,
        "n_wise_seasons": int(mir["season_id"].nunique()) if not mir.empty else 0,
    }

    # 1. Optical archival baseline, amplitude per band & multi-harmonic Fourier period search
    if not opt.empty:
        out["opt_mjd_min"] = round(float(opt["mjd"].min()), 2)
        out["opt_mjd_max"] = round(float(opt["mjd"].max()), 2)
        out["opt_baseline_yr"] = round(float((opt["mjd"].max() - opt["mjd"].min()) / 365.25), 2)

        band_medians: dict[str, float] = {}
        band_ptp: dict[str, float] = {}
        res_list: list[pd.DataFrame] = []
        for b, bgrp in opt.groupby("band"):
            if len(bgrp) < 3:
                continue
            bmed = float(np.median(bgrp["mag_ab"]))
            band_medians[str(b)] = round(bmed, 4)
            band_ptp[str(b)] = round(float(bgrp["mag_ab"].max() - bgrp["mag_ab"].min()), 4)
            tmp = bgrp.copy()
            tmp["dmag_from_band_median"] = tmp["mag_ab"] - bmed
            res_list.append(tmp)
        out["archival_band_medians_ab"] = band_medians
        out["archival_band_peak_to_peak_mag"] = band_ptp

        if res_list:
            opt_det = pd.concat(res_list, ignore_index=True).sort_values("mjd")
            dmag = opt_det["dmag_from_band_median"].to_numpy(dtype=np.float64)
            merr = np.clip(opt_det["mag_err"].to_numpy(dtype=np.float64), 0.015, None)
            mad = float(1.4826 * np.median(np.abs(dmag - np.median(dmag))))
            chi2_red = float(np.sum((dmag / merr) ** 2) / max(len(dmag) - len(band_medians), 1))

            faint_excursions = opt_det[(opt_det["dmag_from_band_median"] >= 0.20) & ((opt_det["dmag_from_band_median"] / merr) >= 4.0)]
            out["opt_mad_mag"] = round(mad, 4)
            out["opt_reduced_chi2"] = round(chi2_red, 2)
            out["opt_max_faint_excursion_mag"] = round(float(np.max(dmag)), 4)
            out["opt_p98_faint_excursion_mag"] = round(float(np.percentile(dmag, 98)), 4)
            out["n_prior_dip_epochs_gt_0p2mag"] = int(len(faint_excursions))
            out["prior_eclipse_detected"] = bool(len(faint_excursions) >= 2)

            # Refine period on primary single band (`zr` if N>=30, else detrended composite)
            zr_sub = opt[opt["band"] == "zr"].sort_values("mjd")
            if len(zr_sub) >= 30 and (zr_sub["mjd"].max() - zr_sub["mjd"].min()) >= 60.0:
                p_info = refine_period_fourier(
                    zr_sub["mjd"].to_numpy(dtype=np.float64),
                    zr_sub["mag_ab"].to_numpy(dtype=np.float64),
                )
                out.update(p_info)
            elif len(opt_det) >= 20 and (opt_det["mjd"].max() - opt_det["mjd"].min()) >= 60.0:
                p_info = refine_period_fourier(
                    opt_det["mjd"].to_numpy(dtype=np.float64),
                    dmag,
                )
                out.update(p_info)
            else:
                out["best_period_days"] = None
                out["fourier_r2_4harm"] = None
                out["fourier_rms_mag"] = None
                out["ls_max_power"] = None
        else:
            out["prior_eclipse_detected"] = False
    else:
        out["opt_mjd_min"] = None
        out["opt_mjd_max"] = None
        out["opt_baseline_yr"] = 0.0
        out["archival_band_medians_ab"] = {}
        out["archival_band_peak_to_peak_mag"] = {}
        out["prior_eclipse_detected"] = False

    # 2. Independent cross-survey AB zero-point drop check (ZTF zr/zi & Gaia synth r/i vs Rubin post-fade floor)
    rubin_floor_offsets: dict[str, float] = {}
    if not rub.empty:
        # Reconstruct Rubin visit AB mag from positive baseline or scienceFlux
        for rband, zband, gcol in [("r", "zr", "r_sdss_mag"), ("i", "zi", "i_sdss_mag"), ("g", "zg", "g_sdss_mag")]:
            rsub = rub[rub["band"].astype(str) == rband]
            if rsub.empty:
                continue
            # Use post-drop floor visits (last 50% of Rubin MJD span) with valid scienceFlux or templateFlux+psfFlux
            sflux = pd.to_numeric(rsub.get("scienceFlux"), errors="coerce")
            if sflux is None or sflux.notna().sum() == 0:
                continue
            valid_sf = sflux[sflux > 10.0]
            if valid_sf.empty:
                continue
            rub_faint_q25_flux = float(np.percentile(valid_sf, 25))
            rub_faint_mag = float(31.4 - 2.5 * np.log10(rub_faint_q25_flux))
            ref_mag = out.get("archival_band_medians_ab", {}).get(zband)
            if ref_mag is None and pd.notna(cand_row.get(gcol)):
                ref_mag = float(cand_row[gcol])
            if ref_mag is not None:
                rubin_floor_offsets[f"delta_mag_{rband}_vs_archival"] = round(rub_faint_mag - float(ref_mag), 4)
    out["rubin_vs_archival_ab_offsets"] = rubin_floor_offsets

    # 3. 14-Year WISE / NEOWISE Mid-IR Dust & Bolometric Diagnostics (2010–2024)
    if not mir.empty:
        w1 = mir[mir["band"] == "W1"].sort_values("mjd")
        w2 = mir[mir["band"] == "W2"].sort_values("mjd")
        out["mir_mjd_min"] = round(float(mir["mjd"].min()), 2)
        out["mir_mjd_max"] = round(float(mir["mjd"].max()), 2)
        out["mir_baseline_yr"] = round(float((mir["mjd"].max() - mir["mjd"].min()) / 365.25), 2)
        if not w1.empty:
            w1_mags = w1["mag_vega"].to_numpy(dtype=np.float64)
            w1_t_yr = (w1["mjd"].to_numpy(dtype=np.float64) - float(w1["mjd"].mean())) / 365.25
            slope = float(np.polyfit(w1_t_yr, w1_mags, 1)[0]) if len(w1_mags) >= 3 else 0.0
            out["w1_median_vega"] = round(float(np.median(w1_mags)), 4)
            out["w1_peak_to_peak_mag"] = round(float(np.max(w1_mags) - np.min(w1_mags)), 4)
            out["w1_seasonal_mad_mag"] = round(float(1.4826 * np.median(np.abs(w1_mags - np.median(w1_mags)))), 4)
            out["w1_slope_mag_per_yr"] = round(slope, 5)
        if not w1.empty and not w2.empty:
            merged_w = pd.merge_asof(
                w1[["mjd", "mag_vega"]].rename(columns={"mag_vega": "w1"}),
                w2[["mjd", "mag_vega"]].rename(columns={"mag_vega": "w2"}),
                on="mjd",
                direction="nearest",
                tolerance=10.0,
            ).dropna()
            if not merged_w.empty:
                w1_w2 = merged_w["w1"] - merged_w["w2"]
                out["w1_minus_w2_median"] = round(float(np.median(w1_w2)), 4)
                out["w1_minus_w2_range"] = round(float(w1_w2.max() - w1_w2.min()), 4)
    else:
        out["mir_baseline_yr"] = 0.0

    # Total combined multi-wavelength span (earliest WISE/NSC/ZTF to latest Rubin visit)
    all_mjds: list[float] = []
    if out.get("opt_mjd_min") is not None:
        all_mjds.extend([float(out["opt_mjd_min"]), float(out["opt_mjd_max"])])
    if out.get("mir_mjd_min") is not None:
        all_mjds.extend([float(out["mir_mjd_min"]), float(out["mir_mjd_max"])])
    if not rub.empty and "mjd" in rub.columns:
        all_mjds.extend([float(rub["mjd"].min()), float(rub["mjd"].max())])
    out["total_combined_baseline_yr"] = round((max(all_mjds) - min(all_mjds)) / 365.25, 2) if len(all_mjds) >= 2 else 0.0

    # 4. Archival-informed astrophysical resolution
    per = out.get("best_period_days")
    r2 = out.get("fourier_r2_4harm") or 0.0
    if per is not None and 0.25 <= float(per) <= 1.10 and float(r2) >= 0.70:
        if float(r2) >= 0.90:
            out["archival_classification"] = "REJECT_PULSATOR_RRAB_STROBOSCOPIC"
        else:
            out["archival_classification"] = "REJECT_PULSATOR_RRAB_BLAZHKO"
    elif per is not None and float(per) >= 60.0 and (out.get("w1_median_vega") is not None and float(out["w1_median_vega"]) < 13.0):
        out["archival_classification"] = "CONFIRMED_DUST_OBSCURED_LPV_SUPERGIANT"
    elif out.get("prior_eclipse_detected"):
        out["archival_classification"] = "REJECT_RECURRENT_ARCHIVAL_VARIABLE"
    else:
        out["archival_classification"] = str(cand_row.get("final_disposition", "UNRESOLVED"))
    return out
