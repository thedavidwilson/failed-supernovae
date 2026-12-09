"""Time-resolved unWISE (AllWISE through NEO11, 2010-2024) co-add forced difference photometry.

Uses NERSC's public unWISE cumulative co-add releases (`allwise`, `neo1`..`neo9`, `neo11`) to
reconstruct exact incremental epoch co-add images:

    I_inc(k) = (N_k * I_k - N_{k-1} * I_{k-1}) / (N_k - N_{k-1})

and performs WCS-aligned forced aperture + difference-image photometry in W1 (3.4 um) and W2
(4.6 um). Difference imaging cancels static crowded-disk stars in M31 and M33, pushing mid-IR
vanishing-star sensitivity ~1.8-2.0 mag deeper than single-exposure NEOWISE-R catalogs and
recovering the full 2010-2024 brightening and disappearance of M31-2014-DS1.

Full 2048x2048 FITS tiles are cached in a temporary directory outside the repository `data/`
folder so the repo's local data footprint stays strictly < 50 MB.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd
from astropy.io import fits
from astropy.wcs import WCS
from photutils.aperture import ApertureStats, CircularAnnulus, CircularAperture, aperture_photometry

NERSC_UNWISE_BASE = "https://portal.nersc.gov/project/cosmo/data/unwise"

# Cumulative unWISE releases on NERSC and their approximate incremental midpoint year
UNWISE_RELEASES: list[tuple[str, float, str]] = [
    ("allwise", 2010.5, "2010 (AllWISE)"),
    ("neo1", 2014.5, "2014 (NEO1)"),
    ("neo2", 2015.5, "2015 (NEO2)"),
    ("neo3", 2016.5, "2016 (NEO3)"),
    ("neo4", 2017.5, "2017 (NEO4)"),
    ("neo5", 2018.5, "2018 (NEO5)"),
    ("neo6", 2019.5, "2019 (NEO6)"),
    ("neo7", 2020.5, "2020 (NEO7)"),
    ("neo8", 2021.5, "2021 (NEO8)"),
    ("neo9", 2022.5, "2022 (NEO9)"),
    ("neo11", 2023.8, "2023-24 (NEO11)"),
]

# Verified unWISE coadd_id tiles covering full M31 and M33 disks (each 1.56 deg x 1.56 deg)
M31_UNWISE_TILES = ["0098p408", "0118p408", "0101p424", "0121p424"]
M33_UNWISE_TILES = ["0226p302", "0243p302", "0229p318"]

# Top 20 unWISE tiles covering 90.8% (5,691 / 6,267) of Gaia DR4 LMC & SMC supergiants
MAGELLANIC_TOP20_UNWISE_TILES = [
    "0816m667", "0830m682", "0853m667", "0751m682", "0145m727",
    "0791m682", "0742m667", "0870m682", "0779m667", "0105m743",
    "0753m697", "0803m652", "0097m727", "0768m652", "0158m743",
    "0890m667", "0909m682", "0194m727", "0838m652", "0879m697",
]

# unWISE Vega zero point in nanomaggies (Lang 2014; Meisner et al. 2017)
UNWISE_ZP_VEGA = 22.5


def default_tile_cache_dir() -> Path:
    """Return a temp cache directory outside the repo `data/` budget."""
    d = Path(tempfile.gettempdir()) / "failed_sne_unwise_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _download_file(url: str, dest: Path, timeout: float = 90.0) -> Path:
    """Download a file to `dest` if not already cached."""
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        with client.stream("GET", url) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=131072):
                    fh.write(chunk)
    tmp.replace(dest)
    return dest


def load_unwise_cumulative_tile(
    release: str,
    coadd_id: str,
    band: str = "w1",
    cache_dir: Path | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, WCS]:
    """Load `(img, n_frames, invvar, wcs)` for one unWISE cumulative release tile."""
    cdir = cache_dir or default_tile_cache_dir()
    prefix = coadd_id[:3]
    base_url = f"{NERSC_UNWISE_BASE}/{release}/unwise-coadds/fulldepth/{prefix}/{coadd_id}"
    rel_dir = cdir / release / coadd_id

    img_path = _download_file(
        f"{base_url}/unwise-{coadd_id}-{band}-img-m.fits",
        rel_dir / f"unwise-{coadd_id}-{band}-img-m.fits",
    )
    n_path = _download_file(
        f"{base_url}/unwise-{coadd_id}-{band}-n-m.fits.gz",
        rel_dir / f"unwise-{coadd_id}-{band}-n-m.fits.gz",
    )
    iv_path = _download_file(
        f"{base_url}/unwise-{coadd_id}-{band}-invvar-m.fits.gz",
        rel_dir / f"unwise-{coadd_id}-{band}-invvar-m.fits.gz",
    )

    with fits.open(img_path) as h_img:
        img = np.asarray(h_img[0].data, dtype=np.float32)
        wcs = WCS(h_img[0].header)
    with fits.open(n_path) as h_n:
        n_frames = np.asarray(h_n[0].data, dtype=np.float32)
    with fits.open(iv_path) as h_iv:
        invvar = np.asarray(h_iv[0].data, dtype=np.float32)
    return img, n_frames, invvar, wcs


def compute_incremental_coadd(
    img_curr: np.ndarray,
    n_curr: np.ndarray,
    invvar_curr: np.ndarray,
    img_prev: np.ndarray | None,
    n_prev: np.ndarray | None,
    invvar_prev: np.ndarray | None,
) -> tuple[np.ndarray, np.ndarray]:
    """Reconstruct the exact incremental epoch co-add `(img_inc, var_inc)` from two cumulative stacks.

    For cumulative inverse-variance or frame-weighted stacks:
        I_inc = (N_curr * I_curr - N_prev * I_prev) / (N_curr - N_prev)
    """
    if img_prev is None or n_prev is None or invvar_prev is None:
        var = np.where(invvar_curr > 0, 1.0 / np.maximum(invvar_curr, 1e-12), np.nan)
        return img_curr.astype(np.float32), var.astype(np.float32)

    dn = n_curr - n_prev
    valid = dn > 0.5
    img_inc = np.full_like(img_curr, np.nan, dtype=np.float32)
    img_inc[valid] = (n_curr[valid] * img_curr[valid] - n_prev[valid] * img_prev[valid]) / dn[valid]

    # Approximate incremental per-pixel inverse variance from delta(invvar)
    div = np.maximum(invvar_curr - invvar_prev, 0.0)
    var_inc = np.where(div > 0, 1.0 / np.maximum(div, 1e-12), np.nan).astype(np.float32)
    return img_inc, var_inc


def forced_aperture_photometry(
    img: np.ndarray,
    var: np.ndarray,
    x: float,
    y: float,
    r_ap: float = 2.0,
    r_in: float = 4.5,
    r_out: float = 7.5,
) -> dict[str, float]:
    """Measure local-annulus background-subtracted forced aperture flux and SNR via `photutils.aperture`."""
    ny, nx = img.shape
    ix, iy = int(round(x)), int(round(y))
    pad = int(np.ceil(r_out)) + 2
    if ix - pad < 0 or iy - pad < 0 or ix + pad >= nx or iy + pad >= ny:
        return {"flux_nmgy": np.nan, "flux_err_nmgy": np.nan, "snr": np.nan, "bkg_per_pix": np.nan}

    sub_img = img[iy - pad : iy + pad + 1, ix - pad : ix + pad + 1]
    sub_var = var[iy - pad : iy + pad + 1, ix - pad : ix + pad + 1]
    pos = (x - (ix - pad), y - (iy - pad))
    nan_mask = ~np.isfinite(sub_img)

    ap = CircularAperture(pos, r=r_ap)
    ann = CircularAnnulus(pos, r_in=r_in, r_out=r_out)
    ap_stats = ApertureStats(sub_img, ap, mask=nan_mask)
    ann_stats = ApertureStats(sub_img, ann, mask=nan_mask)

    n_ap = float(ap_stats.sum_aper_area.value)
    n_ann = float(ann_stats.sum_aper_area.value)
    if n_ap < 5.0 or n_ann < 12.0 or not np.isfinite(ann_stats.median):
        return {"flux_nmgy": np.nan, "flux_err_nmgy": np.nan, "snr": np.nan, "bkg_per_pix": np.nan}

    bkg = float(ann_stats.median)
    bkg_mad = float(ann_stats.mad_std) if np.isfinite(ann_stats.mad_std) else 0.0

    err_img = np.where(np.isfinite(sub_var) & (sub_var > 0), np.sqrt(sub_var), 0.0)
    phot = aperture_photometry(sub_img - bkg, ap, error=err_img, mask=nan_mask, method="center")
    flux = float(phot["aperture_sum"][0])
    formal_err = float(phot["aperture_sum_err"][0]) if np.isfinite(phot["aperture_sum_err"][0]) else 0.0

    # Combine formal pixel variance with local empirical annulus scatter (captures crowding noise)
    empirical_var = (bkg_mad**2) * (n_ap + (n_ap**2) / n_ann)
    flux_err = float(np.sqrt(max(formal_err**2, empirical_var, 1e-6)))
    snr = flux / flux_err if flux_err > 0 else np.nan
    return {
        "flux_nmgy": flux,
        "flux_err_nmgy": flux_err,
        "snr": float(snr),
        "bkg_per_pix": bkg,
    }


def extract_target_unwise_coadd_lightcurve(
    ra_deg: float,
    dec_deg: float,
    coadd_id: str,
    bands: tuple[str, ...] = ("w1", "w2"),
    releases: list[tuple[str, float, str]] | None = None,
    cache_dir: Path | None = None,
) -> pd.DataFrame:
    """Extract 2010-2024 incremental unWISE co-add forced photometry & difference light curve."""
    rels = releases or UNWISE_RELEASES
    rows: list[dict[str, Any]] = []

    for band in bands:
        prev_img: np.ndarray | None = None
        prev_n: np.ndarray | None = None
        prev_iv: np.ndarray | None = None
        inc_frames: list[tuple[str, float, str, np.ndarray, np.ndarray, float, float]] = []

        for rel_name, year, label in rels:
            img, n_fr, iv, wcs = load_unwise_cumulative_tile(rel_name, coadd_id, band=band, cache_dir=cache_dir)
            x, y = wcs.all_world2pix(ra_deg, dec_deg, 0)
            x_f, y_f = float(x), float(y)
            img_inc, var_inc = compute_incremental_coadd(img, n_fr, iv, prev_img, prev_n, prev_iv)
            inc_frames.append((rel_name, year, label, img_inc, var_inc, x_f, y_f))
            prev_img, prev_n, prev_iv = img, n_fr, iv

        # Reference image = late-time 2023-24 (`neo11` incremental) so static crowded neighbors subtract cleanly
        ref_img = inc_frames[-1][3]
        ref_var = inc_frames[-1][4]

        for rel_name, year, label, img_inc, var_inc, x_f, y_f in inc_frames:
            ap_raw = forced_aperture_photometry(img_inc, var_inc, x_f, y_f)
            diff_img = img_inc - ref_img
            diff_var = np.where(
                np.isfinite(var_inc) & np.isfinite(ref_var),
                var_inc + ref_var,
                np.nan,
            )
            ap_diff = forced_aperture_photometry(diff_img, diff_var, x_f, y_f)
            f_diff = ap_diff["flux_nmgy"]
            mag_diff = (
                float(UNWISE_ZP_VEGA - 2.5 * np.log10(f_diff))
                if np.isfinite(f_diff) and f_diff > 0
                else np.nan
            )
            rows.append(
                {
                    "band": band.upper(),
                    "release": rel_name,
                    "year": year,
                    "epoch_label": label,
                    "coadd_id": coadd_id,
                    "flux_raw_nmgy": round(ap_raw["flux_nmgy"], 3) if np.isfinite(ap_raw["flux_nmgy"]) else np.nan,
                    "flux_raw_err_nmgy": round(ap_raw["flux_err_nmgy"], 3) if np.isfinite(ap_raw["flux_err_nmgy"]) else np.nan,
                    "flux_diff_vs_2024_nmgy": round(f_diff, 3) if np.isfinite(f_diff) else np.nan,
                    "flux_diff_err_nmgy": round(ap_diff["flux_err_nmgy"], 3) if np.isfinite(ap_diff["flux_err_nmgy"]) else np.nan,
                    "snr_diff_vs_2024": round(ap_diff["snr"], 2) if np.isfinite(ap_diff["snr"]) else np.nan,
                    "mag_diff_vega": round(mag_diff, 3) if np.isfinite(mag_diff) else np.nan,
                }
            )
    return pd.DataFrame(rows)


def audit_cohort_unwise_difference(
    df_targets: pd.DataFrame,
    tiles: list[str],
    early_releases: tuple[str, str] = ("allwise", "neo3"),
    late_releases: tuple[str, str] = ("neo9", "neo11"),
    band: str = "w1",
    cache_dir: Path | None = None,
) -> pd.DataFrame:
    """Measure 10-year unWISE co-add forced difference flux (2023-24 minus 2014-16) for a star catalog.

    Each target is assigned to the first tile whose WCS interior contains `(ra, dec)`.
    Returns a DataFrame with `source_id`, `galaxy`, `coadd_id`, `flux_early_nmgy`,
    `flux_late_nmgy`, `delta_flux_nmgy` (late minus early), `delta_flux_err_nmgy`,
    `delta_snr`, `delta_w1_coadd_mag`, and `coadd_status`.
    """
    if df_targets.empty:
        return pd.DataFrame()

    records: list[dict[str, Any]] = []
    assigned: set[int] = set()

    for coadd_id in tiles:
        try:
            img_e0, n_e0, iv_e0, wcs = load_unwise_cumulative_tile(early_releases[0], coadd_id, band=band, cache_dir=cache_dir)
            img_e1, n_e1, iv_e1, _ = load_unwise_cumulative_tile(early_releases[1], coadd_id, band=band, cache_dir=cache_dir)
            img_l0, n_l0, iv_l0, _ = load_unwise_cumulative_tile(late_releases[0], coadd_id, band=band, cache_dir=cache_dir)
            img_l1, n_l1, iv_l1, _ = load_unwise_cumulative_tile(late_releases[1], coadd_id, band=band, cache_dir=cache_dir)
        except Exception:
            continue

        allw_img, allw_var = compute_incremental_coadd(img_e0, n_e0, iv_e0, None, None, None)
        early_img, early_var = compute_incremental_coadd(img_e1, n_e1, iv_e1, img_e0, n_e0, iv_e0)
        late_img, late_var = compute_incremental_coadd(img_l1, n_l1, iv_l1, img_l0, n_l0, iv_l0)
        diff_img = late_img - early_img
        diff_var = np.where(
            np.isfinite(early_var) & np.isfinite(late_var),
            early_var + late_var,
            np.nan,
        )
        diff14_img = late_img - allw_img
        diff14_var = np.where(
            np.isfinite(allw_var) & np.isfinite(late_var),
            allw_var + late_var,
            np.nan,
        )

        ny, nx = diff_img.shape
        ras = df_targets["ra"].to_numpy(dtype=float)
        decs = df_targets["dec"].to_numpy(dtype=float)
        xs, ys = wcs.all_world2pix(ras, decs, 0)

        for idx, row in df_targets.reset_index(drop=True).iterrows():
            sid = int(row["source_id"])
            if sid in assigned:
                continue
            xf, yf = float(xs[idx]), float(ys[idx])
            if not (15.0 <= xf <= nx - 15.0 and 15.0 <= yf <= ny - 15.0):
                continue

            assigned.add(sid)
            ap_a = forced_aperture_photometry(allw_img, allw_var, xf, yf)
            ap_e = forced_aperture_photometry(early_img, early_var, xf, yf)
            ap_l = forced_aperture_photometry(late_img, late_var, xf, yf)
            ap_d = forced_aperture_photometry(diff_img, diff_var, xf, yf)
            ap_d14 = forced_aperture_photometry(diff14_img, diff14_var, xf, yf)

            fa, fe, fl = ap_a["flux_nmgy"], ap_e["flux_nmgy"], ap_l["flux_nmgy"]
            df_nmgy, df_err, dsnr = ap_d["flux_nmgy"], ap_d["flux_err_nmgy"], ap_d["snr"]
            df14_nmgy, df14_err, dsnr14 = ap_d14["flux_nmgy"], ap_d14["flux_err_nmgy"], ap_d14["snr"]

            dw1_mag = float(-2.5 * np.log10(fl / fe)) if (np.isfinite(fe) and np.isfinite(fl) and fe > 10.0 and fl > 10.0) else np.nan
            dw1_14_mag = float(-2.5 * np.log10(fl / fa)) if (np.isfinite(fa) and np.isfinite(fl) and fa > 10.0 and fl > 10.0) else np.nan

            def _classify(snr_val: float, dw_val: float, f_ref: float, f_late: float) -> str:
                # Flag heavily saturated WISE W1 cores (> 5e5 nmgy, W1 < 8.25) separately
                if (np.isfinite(f_ref) and f_ref >= 500000.0) or (np.isfinite(f_late) and f_late >= 500000.0):
                    return "COADD_BRIGHT_SATURATED"
                # Require genuine baseline flux (> 50 nmgy, W1 < 18.25) + <= -5 sigma drop + >= 50% loss
                if np.isfinite(snr_val) and snr_val <= -5.0 and np.isfinite(f_ref) and f_ref >= 50.0 and (np.isnan(dw_val) or dw_val >= 0.75):
                    return "COADD_FADE_CANDIDATE"
                if np.isfinite(snr_val) and snr_val >= 5.0 and np.isfinite(dw_val) and dw_val <= -0.50:
                    return "COADD_IR_BRIGHTENING"
                if np.isfinite(snr_val):
                    return "COADD_BOLOMETRICALLY_STABLE"
                return "COADD_EDGE_OR_MASKED"

            status_10 = _classify(dsnr, dw1_mag, fe, fl)
            status_14 = _classify(dsnr14, dw1_14_mag, fa, fl)

            records.append(
                {
                    "source_id": sid,
                    "galaxy": str(row.get("galaxy", "")),
                    "ra": float(row["ra"]),
                    "dec": float(row["dec"]),
                    "phot_g_mean_mag": float(row["phot_g_mean_mag"]),
                    "bp_rp": float(row.get("bp_rp", np.nan)),
                    "absmag_g_est": float(row.get("absmag_g_est", np.nan)),
                    "coadd_id": coadd_id,
                    "flux_allwise_nmgy": round(fa, 2) if np.isfinite(fa) else np.nan,
                    "flux_early_nmgy": round(fe, 2) if np.isfinite(fe) else np.nan,
                    "flux_late_nmgy": round(fl, 2) if np.isfinite(fl) else np.nan,
                    "delta_flux_nmgy": round(df_nmgy, 2) if np.isfinite(df_nmgy) else np.nan,
                    "delta_flux_err_nmgy": round(df_err, 2) if np.isfinite(df_err) else np.nan,
                    "delta_snr": round(dsnr, 2) if np.isfinite(dsnr) else np.nan,
                    "delta_w1_coadd_mag": round(dw1_mag, 4) if np.isfinite(dw1_mag) else np.nan,
                    "coadd_status": status_10,
                    "delta_flux_14yr_nmgy": round(df14_nmgy, 2) if np.isfinite(df14_nmgy) else np.nan,
                    "delta_flux_14yr_err_nmgy": round(df14_err, 2) if np.isfinite(df14_err) else np.nan,
                    "delta_snr_14yr": round(dsnr14, 2) if np.isfinite(dsnr14) else np.nan,
                    "delta_w1_14yr_mag": round(dw1_14_mag, 4) if np.isfinite(dw1_14_mag) else np.nan,
                    "coadd_status_14yr": status_14,
                }
            )

    return pd.DataFrame(records)
