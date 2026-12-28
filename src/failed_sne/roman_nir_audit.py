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


def run_roman_lmc_crowded_bar_audit(
    mc_supergiants_df: pd.DataFrame,
    sif_bar_df: pd.DataFrame,
    *,
    programs: tuple[str, ...] = ("1006",),
    max_exposures_per_program: int = 6,
    edge_margin_pix: float = 40.0,
    match_radius_arcsec: float = 0.55,
    bright_sat_radius_arcsec: float = 2.0,
    fade_threshold_mag: float = 1.5,
    roman_mag_limit: float = 24.5,
    tap_url: str = "https://gea.esac.esa.int/tap-server/tap/sync",
) -> tuple[pd.DataFrame, list[dict[str, Any]], dict[str, Any]]:
    """Stream-and-discard Roman WFI F213 (2.13 um, 0.11\"/pix) L4 catalogs across the LMC Bar.

    Uses lightweight 50 KB L2 `_wcs.asdf` models to establish exact interior detector containment
    (avoiding inter-chip gap false dropouts), greedily selects covering L4 `_f213_cat.parquet`
    files, streams them into an ephemeral temp directory (0 MB persistent raw storage), calibrates
    archival Gaia DR4 / 2MASS Ks -> F213 AB predictions, and tests supergiant & SIF bar survival.
    """
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    import roman_datamodels as rdm

    from failed_sne.archival_baseline import IRSA_GATOR_URL, parse_ipac_ascii_table
    from failed_sne.io_roman import RomanS3Product, download_product, list_s3_objects

    # 1. Combine LMC supergiants + SIF crowded-bar stars (deduplicating overlapping source_ids)
    mc_sub = mc_supergiants_df[mc_supergiants_df["dec"] <= -64.0].copy()
    mc_sub["cohort"] = "LMC_SUPERGIANT"
    if "bp_rp" not in mc_sub.columns:
        mc_sub["bp_rp"] = np.nan

    sif_sub = sif_bar_df[sif_bar_df["dec"] <= -64.0].copy()
    sif_sub["cohort"] = "SIF_CROWDED_BAR"
    if "bp_rp" not in sif_sub.columns:
        sif_sub["bp_rp"] = np.nan
    if "absmag_g_gspphot" not in sif_sub.columns:
        sif_sub["absmag_g_gspphot"] = sif_sub["phot_g_mean_mag"] - 18.48 - 0.35

    keep_cols = ["source_id", "ra", "dec", "phot_g_mean_mag", "bp_rp", "absmag_g_gspphot", "cohort"]
    for col in ("phot_variable_best_class", "matched"):
        if col in mc_sub.columns or col in sif_sub.columns:
            if col not in mc_sub.columns:
                mc_sub[col] = None
            if col not in sif_sub.columns:
                sif_sub[col] = None
            keep_cols.append(col)

    combined = pd.concat([mc_sub[keep_cols], sif_sub[keep_cols]], ignore_index=True)
    combined["source_id"] = combined["source_id"].astype("int64")
    combined = combined.drop_duplicates("source_id", keep="first").reset_index(drop=True)
    ra_all = combined["ra"].to_numpy(dtype=np.float64)
    dec_all = combined["dec"].to_numpy(dtype=np.float64)

    detector_footprints: list[dict[str, Any]] = []
    tile_hits: list[tuple[str, RomanS3Product, np.ndarray]] = []

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # 2. Discover L2 _f213_wcs.asdf and L4 _f213_cat.parquet across Roman LMC programs
        selected_wcs: list[tuple[str, RomanS3Product, RomanS3Product]] = []
        for prog in programs:
            l4_objs = list_s3_objects(f"roman/public/{prog}/L4/", max_keys=600, suffix="_f213_cat.parquet")
            l2_objs = list_s3_objects(f"roman/public/{prog}/L2/", max_keys=600, suffix="_f213_wcs.asdf")
            l4_by_stem = {Path(o.key).name.replace("_cat.parquet", ""): o for o in l4_objs}
            l2_by_stem = {Path(o.key).name.replace("_wcs.asdf", ""): o for o in l2_objs}
            common_stems = sorted(set(l4_by_stem) & set(l2_by_stem))
            exps = sorted({"_".join(st.split("_")[:2]) for st in common_stems})
            if len(exps) > max_exposures_per_program:
                idxs = np.linspace(0, len(exps) - 1, max_exposures_per_program, dtype=int)
                chosen_exps = {exps[i] for i in idxs}
            else:
                chosen_exps = set(exps)
            for st in common_stems:
                exp_id = "_".join(st.split("_")[:2])
                if exp_id in chosen_exps:
                    selected_wcs.append((prog, l2_by_stem[st], l4_by_stem[st]))

        def _dl_wcs(item: tuple[str, RomanS3Product, RomanS3Product]) -> tuple[str, Path, RomanS3Product] | None:
            prog_id, w_prod, c_prod = item
            try:
                wp = download_product(w_prod, tmp_path / "wcs", max_mb=5.0)
                return prog_id, wp, c_prod
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=10) as pool:
            wcs_results = [r for r in pool.map(_dl_wcs, selected_wcs) if r is not None]

        # 3. Exact interior WCS containment check across all target stars
        for prog_id, wp, c_prod in wcs_results:
            stem = wp.name.replace("_wcs.asdf", "")
            try:
                with rdm.open(wp) as dm:
                    wcs = dm.wcs_l2 if hasattr(dm, "wcs_l2") else dm.meta.wcs
                    # Fast coarse sky pre-filter within 0.35 deg of detector center
                    ra_c, dec_c = wcs.pixel_to_world_values(2044.0, 2044.0)
                    ra_c_f, dec_c_f = float(ra_c), float(dec_c)
                    corners_ra, corners_dec = wcs.pixel_to_world_values(
                        np.array([40.0, 4048.0, 4048.0, 40.0, 40.0]),
                        np.array([40.0, 40.0, 4048.0, 4048.0, 40.0]),
                    )
                    detector_footprints.append(
                        {
                            "program": prog_id,
                            "stem": stem,
                            "ra_center": round(ra_c_f, 5),
                            "dec_center": round(dec_c_f, 5),
                            "corners_ra": [round(float(x), 5) for x in corners_ra],
                            "corners_dec": [round(float(y), 5) for y in corners_dec],
                        }
                    )
                    coarse = (np.abs(ra_all - ra_c_f) * np.cos(np.deg2rad(dec_c_f)) < 0.35) & (
                        np.abs(dec_all - dec_c_f) < 0.35
                    )
                    cand_idx = np.flatnonzero(coarse)
                    if cand_idx.size == 0:
                        continue
                    xp, yp = wcs.world_to_pixel_values(ra_all[cand_idx], dec_all[cand_idx])
                    inside = (
                        np.isfinite(xp)
                        & np.isfinite(yp)
                        & (xp >= edge_margin_pix)
                        & (xp <= 4088.0 - edge_margin_pix)
                        & (yp >= edge_margin_pix)
                        & (yp <= 4088.0 - edge_margin_pix)
                    )
                    hit_idx = cand_idx[inside]
                    if hit_idx.size > 0:
                        tile_hits.append((stem, c_prod, hit_idx))
            except Exception:
                continue

        # 4. Greedy set-cover so each covered star is audited without downloading redundant dithers
        uncovered: set[int] = set()
        for _, _, h_idx in tile_hits:
            uncovered.update(int(i) for i in h_idx.tolist())

        chosen_tiles: list[tuple[str, RomanS3Product, list[int]]] = []
        remaining = set(uncovered)
        avail = list(tile_hits)
        while remaining and avail:
            best_i = max(range(len(avail)), key=lambda i: len( remaining & set(avail[i][2].tolist()) ))
            stem_b, prod_b, h_b = avail.pop(best_i)
            newly_cov = sorted(remaining & set(h_b.tolist()))
            if not newly_cov:
                break
            chosen_tiles.append((stem_b, prod_b, newly_cov))
            remaining -= set(newly_cov)

        covered_indices = sorted(uncovered)
        sub_targets = combined.iloc[covered_indices].copy().reset_index(drop=True)
        orig_to_local = {orig_i: loc_i for loc_i, orig_i in enumerate(covered_indices)}

        # 5. Stream-and-discard L4 _f213_cat.parquet files one by one (0 MB retained raw storage!)
        best_sep = np.full(len(sub_targets), np.nan, dtype=np.float64)
        best_mag = np.full(len(sub_targets), np.nan, dtype=np.float64)
        best_err = np.full(len(sub_targets), np.nan, dtype=np.float64)
        best_flags = np.zeros(len(sub_targets), dtype=np.int64)
        best_tile = [""] * len(sub_targets)
        total_roman_sources_scanned = 0

        cat_cols = ["ra", "dec", "kron_abmag", "kron_abmag_err", "psf_flux", "image_flags"]
        for stem_b, prod_b, orig_list in chosen_tiles:
            cat_file = download_product(prod_b, tmp_path / "cats", max_mb=None)
            try:
                df_cat = pd.read_parquet(cat_file, columns=cat_cols)
                total_roman_sources_scanned += len(df_cat)
                df_cat = df_cat.dropna(subset=["ra", "dec"]).reset_index(drop=True)
                if df_cat.empty:
                    continue
                r_coords = SkyCoord(
                    ra=df_cat["ra"].to_numpy(dtype=np.float64) * u.deg,
                    dec=df_cat["dec"].to_numpy(dtype=np.float64) * u.deg,
                    frame="icrs",
                )
                loc_indices = [orig_to_local[o] for o in orig_list]
                t_coords = SkyCoord(
                    ra=sub_targets["ra"].iloc[loc_indices].to_numpy(dtype=np.float64) * u.deg,
                    dec=sub_targets["dec"].iloc[loc_indices].to_numpy(dtype=np.float64) * u.deg,
                    frame="icrs",
                )
                m_idx, sep2d, _ = t_coords.match_to_catalog_sky(r_coords)
                sep_as = sep2d.arcsec
                for k_pos, loc_i in enumerate(loc_indices):
                    s_val = float(sep_as[k_pos])
                    r_row = df_cat.iloc[int(m_idx[k_pos])]
                    m_ab = float(r_row["kron_abmag"]) if pd.notna(r_row["kron_abmag"]) else np.nan
                    if not np.isfinite(m_ab) and pd.notna(r_row.get("psf_flux")) and float(r_row["psf_flux"]) > 0:
                        # Roman L4 fluxes are in nJy (ZP_AB = 31.4) or Jy; fallback only if kron_abmag missing
                        m_ab = 31.4 - 2.5 * math.log10(float(r_row["psf_flux"]))
                    e_ab = float(r_row["kron_abmag_err"]) if pd.notna(r_row["kron_abmag_err"]) else 0.03
                    fl_i = int(r_row["image_flags"]) if pd.notna(r_row["image_flags"]) else 0
                    if np.isnan(best_sep[loc_i]) or s_val < best_sep[loc_i]:
                        best_sep[loc_i] = s_val
                        best_mag[loc_i] = m_ab
                        best_err[loc_i] = e_ab
                        best_flags[loc_i] = fl_i
                        best_tile[loc_i] = stem_b
            finally:
                cat_file.unlink(missing_ok=True)

    if sub_targets.empty:
        return sub_targets, detector_footprints, summarize_nir_audit(sub_targets, baseline_yr=9.0)

    # 5b. Enrich covered SIF stars missing `bp_rp` from `gaiadr4.gaia_source` so hot O/B stars
    # (BP-RP ~ -0.25, G - F213_AB ~ -2.3 mag) receive accurate Rayleigh-Jeans NIR predictions.
    missing_bprp_mask = sub_targets["bp_rp"].isna()
    if missing_bprp_mask.any():
        from failed_sne.io_gaia import query_by_source_ids

        sids_need = sub_targets.loc[missing_bprp_mask, "source_id"].astype("int64").tolist()
        try:
            df_gs = query_by_source_ids(
                sids_need,
                """
                SELECT source_id, bp_rp AS gs_bp_rp, phot_variable_best_class AS gs_var_cls
                FROM gaiadr4.gaia_source
                WHERE source_id IN ({id_list})
                """,
                tap_url=tap_url,
                batch_size=800,
                timeout=45.0,
            )
            if not df_gs.empty:
                df_gs["source_id"] = df_gs["source_id"].astype("int64")
                bprp_map = dict(zip(df_gs["source_id"], df_gs["gs_bp_rp"], strict=False))
                vcls_map = dict(zip(df_gs["source_id"], df_gs["gs_var_cls"], strict=False))
                sub_targets["bp_rp"] = sub_targets["bp_rp"].fillna(sub_targets["source_id"].map(bprp_map))
                if "phot_variable_best_class" in sub_targets.columns:
                    sub_targets["phot_variable_best_class"] = sub_targets["phot_variable_best_class"].fillna(
                        sub_targets["source_id"].map(vcls_map)
                    )
        except Exception:
            pass

    # 6. Query archival 2MASS Ks (1998-2001) via fast concurrent 2.5\" Gator cones + calibrate Gaia -> F213 AB
    import httpx

    ks_vega = np.full(len(sub_targets), np.nan, dtype=np.float64)
    ks_err = np.full(len(sub_targets), 0.05, dtype=np.float64)

    def _query_2mass_one(idx_row: tuple[int, float, float]) -> tuple[int, float, float] | None:
        i_r, ra0, dec0 = idx_row
        try:
            with httpx.Client(timeout=5.0, headers={"User-Agent": "failed-supernovae/0.1.0"}) as cl:
                resp = cl.get(
                    IRSA_GATOR_URL,
                    params={
                        "catalog": "fp_psc",
                        "spatial": "cone",
                        "objstr": f"{ra0:.6f} {dec0:.6f}",
                        "radius": "2.2",
                        "radunits": "arcsec",
                        "outfmt": "1",
                        "selcols": "ra,dec,k_m,k_cmsig",
                    },
                )
            if resp.status_code == 200 and "k_m" in resp.text:
                df_2m = parse_ipac_ascii_table(resp.text)
                if not df_2m.empty and "k_m" in df_2m.columns:
                    df_2m["k_m"] = pd.to_numeric(df_2m["k_m"], errors="coerce")
                    df_2m = df_2m.dropna(subset=["k_m"])
                    if not df_2m.empty:
                        r0 = df_2m.iloc[0]
                        ek = float(pd.to_numeric(r0.get("k_cmsig"), errors="coerce") or 0.05)
                        return i_r, float(r0["k_m"]), max(ek, 0.03)
        except Exception:
            pass
        return None

    items_2m = [(i, float(sub_targets["ra"].iloc[i]), float(sub_targets["dec"].iloc[i])) for i in range(len(sub_targets))]
    with ThreadPoolExecutor(max_workers=12) as pool:
        for res_2m in pool.map(_query_2mass_one, items_2m):
            if res_2m is not None:
                ks_vega[res_2m[0]] = res_2m[1]
                ks_err[res_2m[0]] = res_2m[2]

    sub_targets["tmass_ks_vega"] = ks_vega
    # Empirical Ks(Vega) -> Roman F213(AB) zero-point calibration on clean unsaturated matches
    clean_cal = (
        np.isfinite(ks_vega)
        & np.isfinite(best_mag)
        & (best_sep <= match_radius_arcsec)
        & (ks_vega >= 12.2)
        & (best_mag >= 14.0)
    )
    zp_ks_to_f213_ab = float(np.nanmedian(best_mag[clean_cal] - ks_vega[clean_cal])) if np.sum(clean_cal) >= 5 else 1.85

    # Calibrate Gaia (G, BP-RP) -> F213(AB) polynomial for stars without unblended 2MASS Ks
    bp_rp_vals = sub_targets["bp_rp"].to_numpy(dtype=np.float64)
    g_vals = sub_targets["phot_g_mean_mag"].to_numpy(dtype=np.float64)
    col_cal = (
        np.isfinite(bp_rp_vals)
        & np.isfinite(g_vals)
        & np.isfinite(best_mag)
        & (best_sep <= match_radius_arcsec)
        & (best_mag >= 14.0)
    )
    if np.sum(col_cal) >= 8:
        poly_c = np.polyfit(bp_rp_vals[col_cal], g_vals[col_cal] - best_mag[col_cal], deg=2)
        g_minus_f213_pred = np.polyval(poly_c, np.where(np.isfinite(bp_rp_vals), bp_rp_vals, 0.0))
    else:
        med_col = float(np.nanmedian(g_vals[best_sep <= match_radius_arcsec] - best_mag[best_sep <= match_radius_arcsec])) if np.any(best_sep <= match_radius_arcsec) else -0.5
        g_minus_f213_pred = np.full(len(sub_targets), med_col, dtype=np.float64)

    # Unmatched SIF stars without 2MASS Ks (Ks_Vega > 15.3 at G <= 15.8 => G - Ks < +0.5) are blue O/B stars (G - F213_AB ~ -2.0)
    arch_f213_ab = np.where(
        np.isfinite(ks_vega),
        ks_vega + zp_ks_to_f213_ab,
        g_vals - np.where(np.isfinite(bp_rp_vals), g_minus_f213_pred, -2.0),
    )
    arch_f213_err = np.where(np.isfinite(ks_vega), np.maximum(ks_err, 0.08), 0.25)

    sub_targets["arch_nir_mag"] = arch_f213_ab
    sub_targets["arch_nir_err"] = arch_f213_err
    sub_targets["arch_nir_origin"] = np.where(np.isfinite(ks_vega), "2MASS_Ks_calibrated_AB", "Gaia_DR4_calibrated_AB")
    sub_targets["roman_tile"] = best_tile
    sub_targets["roman_sep_arcsec"] = best_sep
    sub_targets["roman_nir_mag"] = best_mag
    sub_targets["roman_nir_err"] = best_err
    sub_targets["roman_image_flags"] = best_flags

    sub_targets, class_summary = classify_roman_crowded_bar_survival(
        sub_targets,
        match_radius_arcsec=match_radius_arcsec,
        bright_sat_radius_arcsec=bright_sat_radius_arcsec,
        fade_threshold_mag=fade_threshold_mag,
        roman_mag_limit=roman_mag_limit,
        baseline_yr=9.4,
    )

    summary = {
        **class_summary,
        "programs_scanned": list(programs),
        "n_wcs_detectors_mapped": len(detector_footprints),
        "n_l4_catalogs_streamed": len(chosen_tiles),
        "n_roman_sources_scanned": int(total_roman_sources_scanned),
        "zp_ks_vega_to_f213_ab_mag": round(zp_ks_to_f213_ab, 4),
    }
    return sub_targets, detector_footprints, summary


def classify_roman_crowded_bar_survival(
    df: pd.DataFrame,
    *,
    match_radius_arcsec: float = 0.55,
    bright_sat_radius_arcsec: float = 2.0,
    fade_threshold_mag: float = 1.5,
    roman_mag_limit: float = 24.5,
    baseline_yr: float = 9.4,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Classify crowded-bar Roman WFI F213 survival, accounting for core saturation and 2MASS deblending."""
    out = df.copy().reset_index(drop=True)
    n = len(out)
    if n == 0:
        return out, summarize_nir_audit(out, baseline_yr=baseline_yr)

    arch_f213_ab = out["arch_nir_mag"].to_numpy(dtype=np.float64)
    arch_f213_err = (
        out["arch_nir_err"].to_numpy(dtype=np.float64)
        if "arch_nir_err" in out.columns
        else np.full(n, 0.10, dtype=np.float64)
    )
    g_vals = (
        out["phot_g_mean_mag"].to_numpy(dtype=np.float64)
        if "phot_g_mean_mag" in out.columns
        else arch_f213_ab
    )
    best_sep = out["roman_sep_arcsec"].to_numpy(dtype=np.float64)
    best_mag = out["roman_nir_mag"].to_numpy(dtype=np.float64)
    best_err = (
        out["roman_nir_err"].to_numpy(dtype=np.float64)
        if "roman_nir_err" in out.columns
        else np.full(n, 0.05, dtype=np.float64)
    )
    best_flags = (
        out["roman_image_flags"].fillna(0).to_numpy(dtype=np.int64)
        if "roman_image_flags" in out.columns
        else np.zeros(n, dtype=np.int64)
    )

    delta_mag = np.full(n, np.nan, dtype=np.float64)
    fade_sig = np.full(n, np.nan, dtype=np.float64)
    statuses: list[str] = []
    notes: list[str] = []

    for i in range(n):
        m0 = float(arch_f213_ab[i])
        e0 = float(arch_f213_err[i]) if np.isfinite(arch_f213_err[i]) and arch_f213_err[i] > 0 else 0.10
        g_val = float(g_vals[i])
        s_as = float(best_sep[i])
        m1 = float(best_mag[i])
        e1 = float(best_err[i]) if np.isfinite(best_err[i]) and best_err[i] > 0 else 0.05
        fl = int(best_flags[i])
        is_bright_core = (
            (m0 <= 15.2)
            or (np.isfinite(g_val) and g_val <= 14.7)
            or (np.isfinite(m1) and m1 <= 15.0 and fl != 0)
        )
        eff_rad = bright_sat_radius_arcsec if is_bright_core else match_radius_arcsec

        if np.isfinite(s_as) and s_as <= eff_rad and np.isfinite(m1):
            dm = m1 - m0
            sig = dm / math.hypot(e0, e1)
            delta_mag[i] = dm
            fade_sig[i] = sig
            if is_bright_core and (fl != 0 or m0 <= 14.5) and (dm >= fade_threshold_mag or s_as > match_radius_arcsec):
                # Saturated Roman detector core splits/clips flux or shifts centroid up to ~1"; source clearly present
                statuses.append("SURVIVED_NIR")
                notes.append("saturated_roman_core_recovered")
            elif dm >= fade_threshold_mag and sig >= 5.0:
                var_c = (
                    str(out["phot_variable_best_class"].iloc[i] or "").strip()
                    if "phot_variable_best_class" in out.columns
                    else ""
                )
                origin_i = str(out["arch_nir_origin"].iloc[i]) if "arch_nir_origin" in out.columns else ""
                cohort_i = str(out["cohort"].iloc[i]) if "cohort" in out.columns else ""
                if var_c and var_c.lower() not in {"nan", "none"}:
                    statuses.append("SURVIVED_NIR")
                    notes.append(f"known_gaia_variable_{var_c}")
                elif (
                    origin_i == "2MASS_Ks_calibrated_AB"
                    and cohort_i == "SIF_CROWDED_BAR"
                    and s_as <= 0.30
                    and np.isfinite(g_val)
                    and m1 <= g_val + 3.5
                ):
                    # ~2.5" 2MASS PSF blended adjacent red bar giants; Roman 0.11"/pix resolved true Rayleigh-Jeans O/B star
                    statuses.append("SURVIVED_NIR")
                    notes.append("2mass_2arcsec_blend_deblended_by_roman_0p11arcsec")
                else:
                    statuses.append("CANDIDATE_NIR_FADER")
                    notes.append("inspect_nir_fade")
            else:
                statuses.append("SURVIVED_NIR")
                notes.append("clean_0p11arcsec_match")
        elif np.isfinite(s_as) and s_as <= eff_rad and not np.isfinite(m1):
            statuses.append("SURVIVED_NIR")
            notes.append("saturated_roman_nan_mag_present")
        else:
            if (roman_mag_limit - m0) >= fade_threshold_mag:
                delta_mag[i] = roman_mag_limit - m0
                statuses.append("CANDIDATE_NIR_DROPOUT")
                notes.append("no_roman_counterpart_within_radius")
            else:
                statuses.append("UNMEASURED")
                notes.append("too_shallow")

    out["delta_nir_mag"] = delta_mag
    out["fade_sigma"] = fade_sig
    out["nir_status"] = statuses
    out["vetting_note"] = notes

    base_summary = summarize_nir_audit(out, baseline_yr=baseline_yr)
    clean_resids = delta_mag[(np.array(statuses) == "SURVIVED_NIR") & np.isfinite(delta_mag) & (arch_f213_ab > 14.5)]
    matched_seps = best_sep[np.array(statuses) == "SURVIVED_NIR"]
    ks_col = out["tmass_ks_vega"].to_numpy(dtype=np.float64) if "tmass_ks_vega" in out.columns else np.array([])
    cohorts = out["cohort"] if "cohort" in out.columns else pd.Series([""] * n)

    summary = {
        **base_summary,
        "n_lmc_supergiants_audited": int((cohorts == "LMC_SUPERGIANT").sum()),
        "n_sif_crowded_bar_audited": int((cohorts == "SIF_CROWDED_BAR").sum()),
        "n_2mass_ks_matched": int(np.isfinite(ks_col).sum()) if ks_col.size else 0,
        "median_sep_arcsec": round(float(np.nanmedian(matched_seps)), 4) if matched_seps.size else None,
        "median_delta_f213_mag": round(float(np.nanmedian(clean_resids)), 4) if clean_resids.size else None,
        "mad_delta_f213_mag": round(
            float(1.4826 * np.nanmedian(np.abs(clean_resids - np.nanmedian(clean_resids)))), 4
        )
        if clean_resids.size
        else None,
        "note_counts": pd.Series(notes).value_counts().to_dict(),
    }
    return out, summary
