"""Northern Local Group Extension: M31 (Andromeda) & M33 (Triangulum) Supergiant Survival Audit.

Combines:
1. ESA Gaia DR4 (`gaiadr4.m31_m33_members`, with automatic failover to ARI Heidelberg's live
   `gaiadr4.gaia_source` kinematic cone selection when ESA TAP returns HTTP 503) at the adopted
   Gaia Collaboration et al. (2026) distances D_M31 = 785 kpc (mu0 = 24.47) and D_M33 = 840 kpc
   (mu0 = 24.62).
2. Independent benchmark recovery of the confirmed failed supernova M31-2014-DS1
   (De et al. 2026a,b; RA = 11.306125 deg, Dec = +41.542539 deg) across 10-year NEOWISE-R
   (2014-2024) W1/W2 single exposures and 7.5-year ZTF DR (2018-2025) optical photometry.
3. Zero-bias 10-year NEOWISE-R bolometric survival audit across luminous M31 and M33 evolved
   supergiants, with automatic ZTF DR optical light-curve vetting for any fading outlier.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import numpy as np
import pandas as pd

from failed_sne.archival_baseline import (
    IRSA_GATOR_URL,
    ZTF_LC_URL,
    angular_sep_arcsec,
    fetch_wise_neowise_timeseries,
    fetch_ztf_lightcurve,
    parse_ipac_ascii_table,
)
from failed_sne.config import PipelineConfig
from failed_sne.io_gaia import query_by_source_ids, tap_query_df
from failed_sne.lightcurve_models import compute_poisson_rate_limits
from failed_sne.unwise_coadd import (
    M31_UNWISE_TILES,
    M33_UNWISE_TILES,
    audit_cohort_unwise_difference,
    extract_target_unwise_coadd_lightcurve,
)

ARI_GAIA_TAP_URL = "https://gaia.ari.uni-heidelberg.de/tap/sync"

# Adopted M31 and M33 centers and distances from Gaia Collaboration et al. (2026, Table 1)
M31_CENTER = (10.6847, 41.2687, 785.0, 24.474)   # ra, dec, dist_kpc, mu0
M33_CENTER = (23.4621, 30.6602, 840.0, 24.621)   # ra, dec, dist_kpc, mu0

# Confirmed failed supernova M31-2014-DS1 (De et al. 2026a, Science 391, 689: 00h45m13.47s +41d32m33.14s)
M31_2014_DS1 = {
    "name": "M31-2014-DS1",
    "ra_deg": 11.306125,
    "dec_deg": 41.542539,
    "galaxy": "M31",
}


def extract_m31_m33_supergiants(
    cfg: PipelineConfig,
    max_per_galaxy: int = 12000,
    g_max: float = 20.3,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Extract Gaia DR4 M31 & M33 supergiant candidates (10,000+ deep disk sweep) with ESA -> ARI failover."""
    esa_url = cfg.gaia_dr4.tap_sync_url
    parts: list[pd.DataFrame] = []
    sources_used: dict[str, str] = {}

    # Split M31 into 4 clean sub-cones covering the 4 unWISE disk tiles so ARI never times out
    ari_subcones: dict[str, list[tuple[float, float, float, int]]] = {
        "M31": [
            (9.95, 40.65, 0.78, 3500),
            (11.35, 40.85, 0.78, 3500),
            (10.15, 41.95, 0.78, 3500),
            (11.55, 42.05, 0.78, 3500),
        ],
        "M33": [
            (23.4621, 30.6602, 0.75, 4500),
        ],
    }

    for gal_name, prob_col, (_ra0, _dec0, _dist_kpc, mu0), ag_fg in [
        ("M31", "probability_m31", M31_CENTER, 0.17),
        ("M33", "probability_m33", M33_CENTER, 0.12),
    ]:
        df_g = pd.DataFrame()
        # 1. Try ESA `gaiadr4.m31_m33_members` per galaxy
        try:
            adql_esa = f"""
            SELECT TOP {max_per_galaxy}
                source_id, probability_m31, probability_m33,
                teff_gspphot, logg_gspphot, av_gspphot, ag_gspphot, absmag_g_gspphot
            FROM gaiadr4.m31_m33_members
            WHERE {prob_col} >= 0.5
              AND absmag_g_gspphot <= -4.3
            """
            df_m = tap_query_df(adql_esa, tap_url=esa_url, timeout=15.0, min_delay=0.3, max_attempts=1)
            if not df_m.empty:
                ids = df_m["source_id"].astype("int64").tolist()
                df_gs = query_by_source_ids(
                    ids,
                    f"""
                    SELECT source_id, ra, dec, parallax, parallax_error, pm, pmra, pmdec,
                           ruwe, phot_g_mean_mag, bp_rp, phot_variable_flag, phot_variable_best_class
                    FROM gaiadr4.gaia_source
                    WHERE source_id IN ({{id_list}})
                      AND phot_g_mean_mag BETWEEN 15.0 AND {g_max:.2f}
                    """,
                    tap_url=esa_url,
                    batch_size=1200,
                    timeout=30.0,
                )
                df_g = df_m.merge(df_gs, on="source_id", how="inner")
                if not df_g.empty:
                    df_g["galaxy"] = gal_name
                    sources_used[gal_name] = "esa_m31_m33_members"
        except Exception:
            df_g = pd.DataFrame()

        # 2. Automatic failover to ARI Heidelberg live `gaiadr4.gaia_source` tiled kinematic cones
        if df_g.empty:
            sub_dfs: list[pd.DataFrame] = []
            for idx_c, (ra_c, dec_c, rad_c, top_n) in enumerate(ari_subcones[gal_name], 1):
                adql_ari = f"""
                SELECT TOP {top_n}
                    source_id, ra, dec, parallax, parallax_error,
                    pm, pmra, pmdec, ruwe,
                    phot_g_mean_mag, bp_rp,
                    phot_variable_flag, phot_variable_best_class
                FROM gaiadr4.gaia_source
                WHERE 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra_c:.5f}, {dec_c:.5f}, {rad_c:.3f}))
                  AND phot_g_mean_mag BETWEEN 15.5 AND {g_max:.2f}
                  AND bp_rp >= 0.60
                  AND (parallax IS NULL OR parallax < 0.25)
                  AND (pm IS NULL OR pm < 1.2)
                  AND (ruwe IS NULL OR ruwe < 1.4)
                """
                try:
                    sub = tap_query_df(adql_ari, tap_url=ARI_GAIA_TAP_URL, timeout=60.0, min_delay=0.5)
                    print(f"  [ARI {gal_name} cone {idx_c}/{len(ari_subcones[gal_name])}] rows={len(sub)}", flush=True)
                    if not sub.empty:
                        sub_dfs.append(sub)
                except Exception as exc:
                    print(f"  [ARI {gal_name} cone {idx_c}] skipped ({exc})", flush=True)
            if sub_dfs:
                df_g = pd.concat(sub_dfs, ignore_index=True).drop_duplicates(subset=["source_id"]).reset_index(drop=True)
                df_g["galaxy"] = gal_name
                sources_used[gal_name] = "ari_gaiadr4_kinematic_cones"

        if not df_g.empty:
            df_g["absmag_g_est"] = pd.to_numeric(df_g["phot_g_mean_mag"], errors="coerce") - mu0 - ag_fg
            parts.append(df_g)

    df_all = pd.concat(parts, ignore_index=True).drop_duplicates(subset=["source_id"]).reset_index(drop=True) if parts else pd.DataFrame()
    source_used = (
        next(iter(set(sources_used.values())))
        if len(set(sources_used.values())) == 1
        else "hybrid_esa_ari"
    )

    meta = {
        "catalog_source": source_used,
        "n_total": int(len(df_all)),
        "n_m31": int((df_all["galaxy"] == "M31").sum()) if not df_all.empty else 0,
        "n_m33": int((df_all["galaxy"] == "M33").sum()) if not df_all.empty else 0,
    }
    return df_all, meta


def summarize_m31_2014_ds1_recovery(
    df_wise: pd.DataFrame,
    df_ztf: pd.DataFrame,
) -> dict[str, Any]:
    """Evaluate independent bolometric + optical disappearance recovery of M31-2014-DS1."""
    w1 = df_wise[df_wise["band"] == "W1"].copy() if not df_wise.empty else pd.DataFrame()
    w2 = df_wise[df_wise["band"] == "W2"].copy() if not df_wise.empty else pd.DataFrame()

    seasons: list[dict[str, float]] = []
    if not w1.empty:
        w1["season_id"] = np.floor((w1["mjd"].to_numpy(dtype=np.float64) - 56650.0) / 182.625).astype(int)
        for sid, grp in w1.groupby("season_id"):
            seasons.append(
                {
                    "season_id": int(sid),
                    "mjd_median": round(float(grp["mjd"].median()), 2),
                    "year": round(2014.0 + (float(grp["mjd"].median()) - 56658.0) / 365.25, 2),
                    "w1_median_vega": round(float(grp["mag_native"].median()), 3),
                    "n_exp": int(len(grp)),
                }
            )
    seasons.sort(key=lambda r: r["mjd_median"])

    early_w1 = w1[w1["mjd"] <= 57900.0]["mag_native"] if not w1.empty else pd.Series(dtype=float)
    late_w1 = w1[w1["mjd"] >= 59400.0]["mag_native"] if not w1.empty else pd.Series(dtype=float)
    peak_w1 = float(w1["mag_native"].quantile(0.10)) if not w1.empty else float("nan")
    final_w1 = float(late_w1.median()) if not late_w1.empty else float("nan")
    early_med_w1 = float(early_w1.median()) if not early_w1.empty else float("nan")

    delta_w1_from_peak = float(final_w1 - peak_w1) if (np.isfinite(final_w1) and np.isfinite(peak_w1)) else float("nan")
    delta_w1_early_to_late = float(final_w1 - early_med_w1) if (np.isfinite(final_w1) and np.isfinite(early_med_w1)) else float("nan")

    w1_last_mjd = float(w1["mjd"].max()) if not w1.empty else float("nan")
    w2_peak = float(w2["mag_native"].quantile(0.10)) if not w2.empty else float("nan")
    w2_late = float(w2[w2["mjd"] >= 59400.0]["mag_native"].median()) if not w2.empty and not w2[w2["mjd"] >= 59400.0].empty else float("nan")
    delta_w2_from_peak = float(w2_late - w2_peak) if (np.isfinite(w2_late) and np.isfinite(w2_peak)) else float("nan")

    # Vanishing recovery criterion: either >= +1.0 mag mid-IR fade OR complete late-epoch NEOWISE fade-out
    # (detected in 2014-2017 but zero detections in final NEOWISE-R seasons MJD >= 59945)
    faded_out_late = bool(len(early_w1) >= 5 and (w1[w1["mjd"] >= 59945.0].empty if not w1.empty else True))
    strong_mir_fade = bool(
        (np.isfinite(delta_w1_from_peak) and delta_w1_from_peak >= 1.0)
        or (np.isfinite(delta_w2_from_peak) and delta_w2_from_peak >= 1.0)
    )
    recovered = bool(faded_out_late or strong_mir_fade)

    n_ztf_post_2018 = int(len(df_ztf)) if not df_ztf.empty else 0
    return {
        "target": M31_2014_DS1["name"],
        "ra_deg": M31_2014_DS1["ra_deg"],
        "dec_deg": M31_2014_DS1["dec_deg"],
        "n_w1_exposures": int(len(w1)),
        "n_w2_exposures": int(len(w2)),
        "n_w1_seasons": len(seasons),
        "early_w1_median_vega": round(early_med_w1, 3) if np.isfinite(early_med_w1) else None,
        "peak_w1_p10_vega": round(peak_w1, 3) if np.isfinite(peak_w1) else None,
        "late_w1_median_vega": round(final_w1, 3) if np.isfinite(final_w1) else None,
        "delta_w1_from_peak_mag": round(delta_w1_from_peak, 3) if np.isfinite(delta_w1_from_peak) else None,
        "delta_w1_early_to_late_mag": round(delta_w1_early_to_late, 3) if np.isfinite(delta_w1_early_to_late) else None,
        "delta_w2_from_peak_mag": round(delta_w2_from_peak, 3) if np.isfinite(delta_w2_from_peak) else None,
        "w1_last_detection_mjd": round(w1_last_mjd, 2) if np.isfinite(w1_last_mjd) else None,
        "faded_out_by_2023_2024": faded_out_late,
        "n_ztf_post_2018_detections": n_ztf_post_2018,
        "recovered_as_bolometric_disappearance": recovered,
        "w1_seasonal_curve": seasons,
    }


def audit_m31_2014_ds1_benchmark() -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """Fetch live NEOWISE-R + ZTF DR light curves for M31-2014-DS1 and verify independent recovery."""
    ra = M31_2014_DS1["ra_deg"]
    dec = M31_2014_DS1["dec_deg"]
    df_wise = fetch_wise_neowise_timeseries("M31-2014-DS1", ra, dec, max_sep_arcsec=2.5)
    df_ztf = fetch_ztf_lightcurve("M31-2014-DS1", ra, dec, max_sep_arcsec=1.5)
    summary = summarize_m31_2014_ds1_recovery(df_wise, df_ztf)
    return summary, df_wise, df_ztf


async def _fetch_single_neowise_m31_m33(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    row: dict[str, Any],
) -> dict[str, Any]:
    """Query 2014-2017 vs. 2023-2024 NEOWISE-R W1/W2 survival for one M31/M33 supergiant."""
    ra = float(row["ra"])
    dec = float(row["dec"])
    sid = int(row["source_id"])
    gal = str(row["galaxy"])
    gmag = float(row["phot_g_mean_mag"])
    bprp = float(row.get("bp_rp", np.nan))
    mg0 = float(row.get("absmag_g_est", np.nan))

    out: dict[str, Any] = {
        "source_id": sid,
        "galaxy": gal,
        "ra": ra,
        "dec": dec,
        "g_mag": round(gmag, 3),
        "bp_rp": round(bprp, 3) if np.isfinite(bprp) else np.nan,
        "absmag_g_est": round(mg0, 3) if np.isfinite(mg0) else np.nan,
        "n_early_exp": 0,
        "n_late_exp": 0,
        "w1_early_mag": np.nan,
        "w1_late_mag": np.nan,
        "delta_w1_mag": np.nan,
        "bolometric_status": "UNMATCHED_OR_FAINT_IR",
    }

    async with sem:
        for attempt in range(3):
            try:
                resp = await client.get(
                    IRSA_GATOR_URL,
                    params={
                        "catalog": "neowiser_p1bs_psd",
                        "spatial": "cone",
                        "objstr": f"{ra:.7f} {dec:.7f}",
                        "radius": "2.5",
                        "radunits": "arcsec",
                        "outfmt": "1",
                        "selcols": "ra,dec,mjd,w1mpro,w1sigmpro,qual_frame,qi_fact,saa_sep,moon_masked",
                    },
                )
                if resp.status_code != 200:
                    await asyncio.sleep(1.0 * (attempt + 1))
                    continue
                df = parse_ipac_ascii_table(resp.text)
                if df.empty:
                    break
                for col in ("ra", "dec", "mjd", "w1mpro", "w1sigmpro", "qual_frame", "qi_fact", "saa_sep"):
                    if col in df.columns:
                        df[col] = pd.to_numeric(df[col], errors="coerce")
                sep = angular_sep_arcsec(df["ra"].to_numpy(), df["dec"].to_numpy(), ra, dec)
                q = (
                    (sep <= 2.2)
                    & (df["w1mpro"].notna())
                    & (df["w1sigmpro"].notna())
                    & (df["w1sigmpro"] > 0)
                    & (df["w1sigmpro"] < 0.35)
                    & (df["qual_frame"].fillna(0) > 0)
                    & (df["qi_fact"].fillna(0) > 0)
                    & (df["saa_sep"].fillna(0) > 0)
                )
                sub = df.loc[q]
                if sub.empty:
                    break
                early = sub[sub["mjd"] <= 58118.0]
                late = sub[sub["mjd"] >= 59945.0]
                out["n_early_exp"] = int(len(early))
                out["n_late_exp"] = int(len(late))
                if not early.empty:
                    out["w1_early_mag"] = round(float(early["w1mpro"].median()), 3)
                if not late.empty:
                    out["w1_late_mag"] = round(float(late["w1mpro"].median()), 3)

                if len(early) >= 3 and len(late) >= 3:
                    dw1 = float(out["w1_late_mag"] - out["w1_early_mag"])
                    out["delta_w1_mag"] = round(dw1, 3)
                    if dw1 >= 0.80:
                        out["bolometric_status"] = "CANDIDATE_IR_FADER"
                    elif dw1 <= -0.50:
                        out["bolometric_status"] = "IR_BRIGHTENING_DUST_EPISODE"
                    else:
                        out["bolometric_status"] = "SURVIVED_BOLOMETRICALLY_STABLE"
                elif len(early) >= 5 and len(late) == 0:
                    out["bolometric_status"] = "CANDIDATE_LATE_IR_DROPOUT"
                elif len(late) >= 3:
                    out["bolometric_status"] = "SURVIVED_BOLOMETRICALLY_STABLE"
                break
            except Exception:
                if attempt < 2:
                    await asyncio.sleep(1.5 * (attempt + 1))
    return out


async def _run_neowise_batch(rows: list[dict[str, Any]], max_concurrent: int = 8) -> pd.DataFrame:
    sem = asyncio.Semaphore(max_concurrent)
    async with httpx.AsyncClient(
        timeout=35.0,
        follow_redirects=True,
        headers={"User-Agent": "failed-supernovae/1.0.1"},
    ) as client:
        tasks = [_fetch_single_neowise_m31_m33(client, sem, r) for r in rows]
        results = await asyncio.gather(*tasks)
    return pd.DataFrame(results)


def audit_m31_m33_survival(
    df_members: pd.DataFrame,
    *,
    n_m31: int = 70,
    n_m33: int = 50,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run zero-bias 10-year NEOWISE-R bolometric survival audit + ZTF DR follow-up on M31/M33 supergiants."""
    selected_parts: list[pd.DataFrame] = []
    for gal, n_take in [("M31", n_m31), ("M33", n_m33)]:
        sub = df_members[df_members["galaxy"] == gal].copy()
        if sub.empty:
            continue
        # Prioritize brightest cool evolved supergiants (highest luminosity, reddest BP-RP >= 1.2 first)
        sub["is_cool"] = pd.to_numeric(sub["bp_rp"], errors="coerce").fillna(0.0) >= 1.2
        sub = sub.sort_values(["is_cool", "phot_g_mean_mag"], ascending=[False, True]).head(n_take)
        selected_parts.append(sub)

    if not selected_parts:
        return pd.DataFrame(), {"n_targeted": 0}

    df_target = pd.concat(selected_parts, ignore_index=True)
    df_surv = asyncio.run(_run_neowise_batch(df_target.to_dict(orient="records"), max_concurrent=8))

    # Automatic ZTF DR optical follow-up on any IR fader or late dropout candidate
    cand_mask = df_surv["bolometric_status"].isin({"CANDIDATE_IR_FADER", "CANDIDATE_LATE_IR_DROPOUT"})
    ztf_vetted: list[dict[str, Any]] = []
    for idx, crow in df_surv[cand_mask].iterrows():
        df_z = fetch_ztf_lightcurve(str(int(crow["source_id"])), float(crow["ra"]), float(crow["dec"]), max_sep_arcsec=1.5)
        n_z = int(len(df_z))
        if n_z >= 10:
            late_z = df_z[df_z["mjd"] >= 60100.0]
            early_z = df_z[df_z["mjd"] <= 59000.0]
            dm_z = (
                round(float(late_z["mag_ab"].median() - early_z["mag_ab"].median()), 3)
                if (not late_z.empty and not early_z.empty)
                else None
            )
            ztf_status = "OPTICALLY_SURVIVED_IN_ZTF" if (not late_z.empty and (dm_z is None or dm_z < 1.0)) else "OPTICAL_FADER_CANDIDATE"
        else:
            dm_z = None
            ztf_status = "SPARSE_OR_UNRESOLVED_ZTF"
        df_surv.loc[idx, "ztf_followup_status"] = ztf_status
        ztf_vetted.append(
            {
                "source_id": int(crow["source_id"]),
                "galaxy": str(crow["galaxy"]),
                "ra": float(crow["ra"]),
                "dec": float(crow["dec"]),
                "g_mag": float(crow["g_mag"]),
                "delta_w1_mag": None if pd.isna(crow["delta_w1_mag"]) else float(crow["delta_w1_mag"]),
                "n_ztf_epochs": n_z,
                "ztf_delta_mag": dm_z,
                "ztf_followup_status": ztf_status,
            }
        )

    n_survived = int(df_surv["bolometric_status"].isin({"SURVIVED_BOLOMETRICALLY_STABLE", "IR_BRIGHTENING_DUST_EPISODE"}).sum())
    if not df_surv.empty:
        ztf_col = df_surv["ztf_followup_status"] if "ztf_followup_status" in df_surv.columns else pd.Series("", index=df_surv.index)
        n_unresolved_vanish = int(
            (
                df_surv["bolometric_status"].isin({"CANDIDATE_IR_FADER", "CANDIDATE_LATE_IR_DROPOUT"})
                & (ztf_col != "OPTICALLY_SURVIVED_IN_ZTF")
            ).sum()
        )
    else:
        n_unresolved_vanish = 0

    dw1_valid = df_surv["delta_w1_mag"].dropna()
    rate_bounds = compute_poisson_rate_limits(n_unresolved_vanish, max(n_survived, 1), baseline_years=9.8, credibility=0.99)
    summary = {
        "n_targeted": int(len(df_surv)),
        "n_m31_targeted": int((df_surv["galaxy"] == "M31").sum()),
        "n_m33_targeted": int((df_surv["galaxy"] == "M33").sum()),
        "n_bolometrically_survived_through_2024": n_survived,
        "n_unresolved_bolometric_vanishing_candidates": n_unresolved_vanish,
        "median_delta_w1_mag": round(float(dw1_valid.median()), 4) if not dw1_valid.empty else None,
        "mad_delta_w1_mag": round(float(np.median(np.abs(dw1_valid - dw1_valid.median()))), 4) if not dw1_valid.empty else None,
        "status_counts": {str(k): int(v) for k, v in df_surv["bolometric_status"].value_counts().items()},
        "ztf_followup_outliers": ztf_vetted,
        "m31_m33_9p8yr_rate_bound": rate_bounds,
    }
    return df_surv, summary


def summarize_unwise_coadd_ds1_recovery(df_coadd: pd.DataFrame) -> dict[str, Any]:
    """Summarize M31-2014-DS1 independent recovery from 14-year unWISE co-add difference photometry."""
    w1 = df_coadd[df_coadd["band"] == "W1"].sort_values("year") if not df_coadd.empty else pd.DataFrame()
    w2 = df_coadd[df_coadd["band"] == "W2"].sort_values("year") if not df_coadd.empty else pd.DataFrame()
    if w1.empty:
        return {"recovered_in_unwise_coadd": False}

    pk_w1 = w1.loc[w1["flux_diff_vs_2024_nmgy"].idxmax()]
    pk_w2 = w2.loc[w2["flux_diff_vs_2024_nmgy"].idxmax()] if not w2.empty else None
    late_w1 = w1[w1["year"] >= 2022.0]
    vanished_by_2022 = bool((late_w1["snr_diff_vs_2024"].fillna(0.0) < 3.0).all()) if not late_w1.empty else False

    det_2021 = w1[w1["year"].between(2020.9, 2022.0)]
    dw1_peak_to_2021 = (
        round(float(det_2021["mag_diff_vega"].iloc[0] - pk_w1["mag_diff_vega"]), 3)
        if (not det_2021.empty and pd.notna(det_2021["mag_diff_vega"].iloc[0]) and pd.notna(pk_w1["mag_diff_vega"]))
        else None
    )

    recovered = bool(
        float(pk_w1["snr_diff_vs_2024"]) >= 10.0
        and vanished_by_2022
        and (dw1_peak_to_2021 is None or dw1_peak_to_2021 >= 1.5)
    )
    return {
        "target": M31_2014_DS1["name"],
        "coadd_id": str(pk_w1["coadd_id"]),
        "peak_w1_year": float(pk_w1["year"]),
        "peak_w1_flux_diff_nmgy": float(pk_w1["flux_diff_vs_2024_nmgy"]),
        "peak_w1_snr": float(pk_w1["snr_diff_vs_2024"]),
        "peak_w1_mag_vega": float(pk_w1["mag_diff_vega"]),
        "peak_w2_year": float(pk_w2["year"]) if pk_w2 is not None else None,
        "peak_w2_flux_diff_nmgy": float(pk_w2["flux_diff_vs_2024_nmgy"]) if pk_w2 is not None else None,
        "peak_w2_snr": float(pk_w2["snr_diff_vs_2024"]) if pk_w2 is not None else None,
        "peak_w2_mag_vega": float(pk_w2["mag_diff_vega"]) if pk_w2 is not None else None,
        "delta_w1_peak_to_2021_mag": dw1_peak_to_2021,
        "vanished_below_3sigma_by_2022_2024": vanished_by_2022,
        "recovered_in_unwise_coadd": recovered,
        "w1_curve": w1[["year", "release", "flux_diff_vs_2024_nmgy", "flux_diff_err_nmgy", "snr_diff_vs_2024", "mag_diff_vega"]].to_dict(orient="records"),
        "w2_curve": w2[["year", "release", "flux_diff_vs_2024_nmgy", "flux_diff_err_nmgy", "snr_diff_vs_2024", "mag_diff_vega"]].to_dict(orient="records") if not w2.empty else [],
    }


def audit_m31_2014_ds1_unwise_coadd() -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run 14-year unWISE (AllWISE-NEO11) co-add forced difference photometry on M31-2014-DS1."""
    df_coadd = extract_target_unwise_coadd_lightcurve(
        M31_2014_DS1["ra_deg"],
        M31_2014_DS1["dec_deg"],
        coadd_id="0118p408",
        bands=("w1", "w2"),
    )
    return df_coadd, summarize_unwise_coadd_ds1_recovery(df_coadd)


def audit_m31_m33_unwise_coadd_survival(df_members: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run dual-baseline 10-yr (2014-16->2023-24) and 14-yr (2010 AllWISE->2023-24) unWISE co-add sweep."""
    tiles = M31_UNWISE_TILES + M33_UNWISE_TILES
    df_diff = audit_cohort_unwise_difference(df_members, tiles=tiles, band="w1")
    if df_diff.empty:
        return df_diff, {"n_audited_in_unwise_coadds": 0}

    n_stable = int(df_diff["coadd_status"].isin({"COADD_BOLOMETRICALLY_STABLE", "COADD_IR_BRIGHTENING"}).sum())
    n_faders = int((df_diff["coadd_status"] == "COADD_FADE_CANDIDATE").sum())
    n_monitored = max(n_stable + n_faders, 1)

    n_stable_14 = int(df_diff["coadd_status_14yr"].isin({"COADD_BOLOMETRICALLY_STABLE", "COADD_IR_BRIGHTENING"}).sum())
    n_faders_14 = int((df_diff["coadd_status_14yr"] == "COADD_FADE_CANDIDATE").sum())
    n_monitored_14 = max(n_stable_14 + n_faders_14, 1)

    dw1 = df_diff["delta_w1_coadd_mag"].dropna()
    dsnr = df_diff["delta_snr"].dropna()
    dw1_14 = df_diff["delta_w1_14yr_mag"].dropna()
    dsnr_14 = df_diff["delta_snr_14yr"].dropna()

    rate_bounds_10 = compute_poisson_rate_limits(n_faders, n_monitored, baseline_years=9.8, credibility=0.99)
    rate_bounds_14 = compute_poisson_rate_limits(n_faders_14, n_monitored_14, baseline_years=13.3, credibility=0.99)

    fader_rows = df_diff[
        (df_diff["coadd_status"] == "COADD_FADE_CANDIDATE")
        | (df_diff["coadd_status_14yr"] == "COADD_FADE_CANDIDATE")
    ]
    summary = {
        "n_audited_in_unwise_coadds": int(len(df_diff)),
        "n_m31_audited": int((df_diff["galaxy"] == "M31").sum()),
        "n_m33_audited": int((df_diff["galaxy"] == "M33").sum()),
        "tiles_audited": sorted(df_diff["coadd_id"].unique().tolist()),
        "n_bolometrically_stable_or_brightening": n_stable,
        "n_coadd_fade_candidates": n_faders,
        "n_coadd_fade_candidates_14yr": n_faders_14,
        "n_unique_fade_candidates_either_baseline": int(len(fader_rows)),
        "median_delta_w1_coadd_mag": round(float(dw1.median()), 4) if not dw1.empty else None,
        "mad_delta_w1_coadd_mag": round(float(np.median(np.abs(dw1 - dw1.median()))), 4) if not dw1.empty else None,
        "median_delta_snr": round(float(dsnr.median()), 3) if not dsnr.empty else None,
        "median_delta_w1_14yr_mag": round(float(dw1_14.median()), 4) if not dw1_14.empty else None,
        "mad_delta_w1_14yr_mag": round(float(np.median(np.abs(dw1_14 - dw1_14.median()))), 4) if not dw1_14.empty else None,
        "median_delta_snr_14yr": round(float(dsnr_14.median()), 3) if not dsnr_14.empty else None,
        "status_counts": {str(k): int(v) for k, v in df_diff["coadd_status"].value_counts().items()},
        "status_counts_14yr": {str(k): int(v) for k, v in df_diff["coadd_status_14yr"].value_counts().items()},
        "coadd_9p8yr_rate_bound": rate_bounds_10,
        "coadd_13p3yr_rate_bound": rate_bounds_14,
    }
    return df_diff, summary


__all__ = [
    "ARI_GAIA_TAP_URL",
    "M31_2014_DS1",
    "M31_CENTER",
    "M33_CENTER",
    "ZTF_LC_URL",
    "audit_m31_2014_ds1_benchmark",
    "audit_m31_2014_ds1_unwise_coadd",
    "audit_m31_m33_survival",
    "audit_m31_m33_unwise_coadd_survival",
    "extract_m31_m33_supergiants",
    "summarize_m31_2014_ds1_recovery",
    "summarize_unwise_coadd_ds1_recovery",
]
