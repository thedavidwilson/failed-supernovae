"""Pre-Template Blind-Spot Disappearance Audit (2017–2025 Static & Bolometric Survival).

Closes the difference-imaging "template blind spot" (where a star collapsing between Gaia DR4
[2017–2020] and 2025 Rubin template construction yields `Science - Template = 0 - 0 = 0` and
emits zero negative `diaSource` alerts) via two complementary channels:

  1. Channel A (`BigQuery templateFlux vs. Gaia DR4 Synthetic AB`):
     Across all distant (`parallax < 0.35 mas`), unsaturated (`16.0 <= G <= 18.5`) Southern Gaia
     stars in `pitt-alert-broker.lsst`, compares calibrated 2025 Rubin `diaSource.templateFlux`
     in `g, r, i, z` against quadratic Gaia `(G, BP-RP)` AB predictions (`0.038-0.047 mag` RMS)
     and exact `gaiadr4.synthetic_photometry_gspc` magnitudes to detect any >=60% (`Delta m >= +1.0`)
     missing progenitor light on the 2025 reference template even when `psfFlux ~ 0`.

  2. Channel B (`Zero-Alert Bolometric Survival via Early vs. Final-Year NEOWISE-R`):
     Directly audits 200 luminous evolved supergiants (135 highest-luminosity LMC/SMC RSGs/YSGs
     with `M_G0 <= -6.3`, `13-35 M_sun`, plus 65 Southern Disk/Bulge low-`log g` supergiants)
     with zero requirement of any Rubin alert, comparing early NEOWISE (`2014–2017`) against
     final-year NEOWISE-R (`2023–2024`, `MJD >= 59945`) 3.4/4.6 um flux to test for bolometric
     disappearance (`Delta W1 >= +1.0 mag` or late-epoch non-detection).
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import numpy as np
import pandas as pd

from failed_sne.archival_baseline import IRSA_GATOR_URL, angular_sep_arcsec, parse_ipac_ascii_table
from failed_sne.config import PipelineConfig
from failed_sne.io_gaia import query_by_source_ids
from failed_sne.io_rubin import run_bq_query_df

# Quadratic polynomial coefficients [c2, c1, c0] for (m_AB - G) = c2*(bp_rp)^2 + c1*(bp_rp) + c0,
# calibrated directly on `gaiadr4.synthetic_photometry_gspc` (RMS = 0.0375 - 0.0471 mag).
GAIA_TO_AB_POLY: dict[str, tuple[float, float, float]] = {
    "g": (0.2105, 0.3085, 0.0437),
    "r": (0.1484, -0.3992, 0.2737),
    "i": (0.1074, -0.7313, 0.4132),
    "z": (0.0549, -0.9177, 0.5081),
}


def predict_gaia_ab_mag(g_mag: np.ndarray | float, bp_rp: np.ndarray | float, band: str) -> np.ndarray:
    """Predict SDSS/Rubin AB magnitude in `band` (`g, r, i, z`) from Gaia `(G, G_BP - G_RP)`."""
    if band not in GAIA_TO_AB_POLY:
        raise ValueError(f"Unsupported band {band!r}; expected one of {sorted(GAIA_TO_AB_POLY)}")
    c2, c1, c0 = GAIA_TO_AB_POLY[band]
    g_arr = np.asarray(g_mag, dtype=np.float64)
    col_arr = np.asarray(bp_rp, dtype=np.float64)
    return g_arr + c2 * (col_arr**2) + c1 * col_arr + c0


def _build_per_obj_cte(dataset: str, alert_tables: list[str]) -> str:
    """Shared CTE computing per-object `median_tmpl_minus_gaia_mag` across unsaturated distant stars."""
    unions = "\n  UNION ALL\n  ".join(
        f"""SELECT
              diaSource.diaObjectId AS diaObjectId,
              diaSource.ra AS ra,
              diaSource.dec AS dec,
              diaSource.band AS band,
              diaSource.midpointMjdTai AS mjd,
              diaSource.templateFlux AS templateFlux,
              diaSource.psfFlux AS psfFlux,
              IF(COALESCE(diaSource.pixelFlags_saturatedCenter, FALSE), 1.0, 0.0) AS sat_center
            FROM `{dataset}.{tbl}`
            WHERE diaSource.band IN ('g', 'r', 'i', 'z')
              AND diaSource.templateFlux > 50.0
              AND COALESCE(diaSource.ssObjectId, 0) = 0
              AND COALESCE(diaSource.diaObjectId, 0) > 0"""
        for tbl in alert_tables
    )
    return f"""
    WITH visits AS (
      {unions}
    ),
    xm_dedup AS (
      SELECT
        diaObjectId,
        ANY_VALUE(closest_gaia_source.source_id) AS gaia_source_id,
        ANY_VALUE(closest_gaia_source.phot_g_mean_mag) AS gaia_g_mag,
        ANY_VALUE(closest_gaia_source.bp_rp) AS gaia_bp_rp,
        ANY_VALUE(closest_gaia_source.parallax) AS gaia_parallax,
        ANY_VALUE(closest_gaia_source.pm) AS gaia_pm,
        ANY_VALUE(closest_gaia_source.separation) AS gaia_sep_arcsec,
        ANY_VALUE(COALESCE(closest_gaia_source.classprob_dsc_combmod_quasar, 0.0)) AS p_qso,
        ANY_VALUE(COALESCE(closest_gaia_source.classprob_dsc_combmod_galaxy, 0.0)) AS p_gal
      FROM `{dataset}.xmatch`
      WHERE closest_gaia_source.source_id IS NOT NULL
        AND closest_gaia_source.separation <= 0.45
        AND closest_gaia_source.phot_g_mean_mag BETWEEN 16.0 AND 18.5
        AND closest_gaia_source.bp_rp BETWEEN 0.25 AND 3.4
        AND (closest_gaia_source.parallax IS NULL OR closest_gaia_source.parallax < 0.35)
        AND (closest_gaia_source.pm IS NULL OR closest_gaia_source.pm < 15.0)
      GROUP BY diaObjectId
    ),
    joined AS (
      SELECT
        v.diaObjectId,
        v.ra,
        v.dec,
        v.band,
        v.mjd,
        v.templateFlux,
        v.psfFlux,
        v.sat_center,
        xm.gaia_source_id,
        xm.gaia_g_mag,
        xm.gaia_bp_rp,
        xm.gaia_parallax,
        xm.gaia_sep_arcsec,
        xm.p_qso,
        xm.p_gal,
        (31.4 - 2.5 * LOG10(v.templateFlux)) AS rubin_tmpl_mag,
        CASE v.band
          WHEN 'g' THEN xm.gaia_g_mag + 0.2105 * POW(xm.gaia_bp_rp, 2) + 0.3085 * xm.gaia_bp_rp + 0.0437
          WHEN 'r' THEN xm.gaia_g_mag + 0.1484 * POW(xm.gaia_bp_rp, 2) - 0.3992 * xm.gaia_bp_rp + 0.2737
          WHEN 'i' THEN xm.gaia_g_mag + 0.1074 * POW(xm.gaia_bp_rp, 2) - 0.7313 * xm.gaia_bp_rp + 0.4132
          WHEN 'z' THEN xm.gaia_g_mag + 0.0549 * POW(xm.gaia_bp_rp, 2) - 0.9177 * xm.gaia_bp_rp + 0.5081
        END AS gaia_pred_ab_mag
      FROM visits AS v
      INNER JOIN xm_dedup AS xm
        ON v.diaObjectId = xm.diaObjectId
      WHERE xm.p_qso < 0.15
        AND xm.p_gal < 0.15
    ),
    per_obj AS (
      SELECT
        diaObjectId,
        ANY_VALUE(gaia_source_id) AS gaia_source_id,
        AVG(ra) AS ra,
        AVG(dec) AS dec,
        ANY_VALUE(gaia_g_mag) AS gaia_g_mag,
        ANY_VALUE(gaia_bp_rp) AS gaia_bp_rp,
        ANY_VALUE(gaia_parallax) AS gaia_parallax,
        ANY_VALUE(gaia_sep_arcsec) AS gaia_sep_arcsec,
        COUNT(*) AS n_tmpl_visits,
        COUNT(DISTINCT band) AS n_tmpl_bands,
        AVG(sat_center) AS frac_sat_center,
        APPROX_QUANTILES(rubin_tmpl_mag - gaia_pred_ab_mag, 10)[OFFSET(5)] AS median_tmpl_minus_gaia_mag,
        MIN(rubin_tmpl_mag - gaia_pred_ab_mag) AS min_tmpl_minus_gaia_mag,
        APPROX_QUANTILES(psfFlux / GREATEST(templateFlux, 1.0), 10)[OFFSET(5)] AS median_psf_over_tmpl
      FROM joined
      GROUP BY diaObjectId
      HAVING n_tmpl_visits >= 3
        AND frac_sat_center = 0.0
    )
    """


def build_template_deficit_sql(dataset: str, alert_tables: list[str], min_deficit_mag: float = 1.0) -> str:
    """Build server-side BigQuery SQL comparing 2025 Rubin `templateFlux` against Gaia AB baseline."""
    cte = _build_per_obj_cte(dataset, alert_tables)
    return f"""
    {cte}
    SELECT *
    FROM per_obj AS p
    WHERE p.median_tmpl_minus_gaia_mag >= {float(min_deficit_mag):.3f}
      AND p.min_tmpl_minus_gaia_mag >= 0.70
    ORDER BY p.median_tmpl_minus_gaia_mag DESC
    LIMIT 40
    """


def query_rubin_template_deficits(cfg: PipelineConfig, min_deficit_mag: float = 1.0) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Execute Channel A BigQuery template-deficit scan and cross-check Gaia DR4 variability/crowding."""
    ds = cfg.rubin_bigquery.dataset
    sql = build_template_deficit_sql(ds, cfg.rubin_bigquery.alert_tables, min_deficit_mag=min_deficit_mag)
    df_def, bytes_def = run_bq_query_df(sql, max_gb=4.5)

    cte = _build_per_obj_cte(ds, cfg.rubin_bigquery.alert_tables)
    dist_sql = f"""
    {cte}
    SELECT
      COUNT(*) AS n_checked,
      COUNTIF(dec <= -51.14) AS n_mc_checked,
      APPROX_QUANTILES(median_tmpl_minus_gaia_mag, 100)[OFFSET(5)] AS p05_dmag,
      APPROX_QUANTILES(median_tmpl_minus_gaia_mag, 100)[OFFSET(50)] AS p50_dmag,
      APPROX_QUANTILES(median_tmpl_minus_gaia_mag, 100)[OFFSET(95)] AS p95_dmag,
      COUNTIF(median_tmpl_minus_gaia_mag >= 1.0) AS n_ge_1p0_mag,
      COUNTIF(dec <= -51.14 AND median_tmpl_minus_gaia_mag >= 1.0) AS n_mc_ge_1p0_mag,
      COUNTIF(median_tmpl_minus_gaia_mag >= 1.75) AS n_ge_1p75_mag
    FROM per_obj
    """
    df_dist, bytes_dist = run_bq_query_df(dist_sql, max_gb=4.0)
    dist_row = df_dist.iloc[0].to_dict() if not df_dist.empty else {}

    if not df_def.empty:
        sids = df_def["gaia_source_id"].dropna().astype("int64").tolist()
        tap_url = cfg.gaia_dr4.tap_sync_url
        df_g = query_by_source_ids(
            sids,
            """
            SELECT source_id, phot_variable_flag, phot_variable_best_class, ruwe, teff, logg, mh, ag
            FROM gaiadr4.gaia_source
            WHERE source_id IN ({id_list})
            """,
            tap_url=tap_url,
        )
        df_syn = query_by_source_ids(
            sids,
            """
            SELECT source_id, g_sdss_mag, r_sdss_mag, i_sdss_mag, z_sdss_mag
            FROM gaiadr4.synthetic_photometry_gspc
            WHERE source_id IN ({id_list})
            """,
            tap_url=tap_url,
        )
        df_v = query_by_source_ids(
            sids,
            """
            SELECT source_id, range_mag_g_fov, std_dev_mag_g_fov
            FROM gaiadr4.vari_summary
            WHERE source_id IN ({id_list})
            """,
            tap_url=tap_url,
        )
        df_vc = query_by_source_ids(
            sids,
            """
            SELECT source_id, classifier_best_class_name, prob_rcb, prob_ecl, prob_lpv
            FROM gaiadr4.vari_classifier_result
            WHERE source_id IN ({id_list})
            """,
            tap_url=tap_url,
        )
        for aux in (df_g, df_syn, df_v, df_vc):
            if not aux.empty:
                aux_clean = aux.drop_duplicates("source_id").rename(columns={"source_id": "gaia_source_id"})
                df_def = df_def.merge(aux_clean, on="gaia_source_id", how="left")

        def _classify_tmpl_deficit(r: pd.Series) -> str:
            c1 = r.get("classifier_best_class_name")
            c2 = r.get("phot_variable_best_class")
            vcls = str(c1) if pd.notna(c1) and str(c1).strip() else (str(c2) if pd.notna(c2) and str(c2).strip() else "")
            rng_g = float(r.get("range_mag_g_fov")) if pd.notna(r.get("range_mag_g_fov")) else 0.0
            ruwe = float(r.get("ruwe")) if pd.notna(r.get("ruwe")) else 1.0
            psf_rat = abs(float(r.get("median_psf_over_tmpl") or 0.0))
            if vcls or str(r.get("phot_variable_flag") or "") == "VARIABLE" or rng_g >= 0.35:
                tag = vcls if vcls else f"AMP_{rng_g:.1f}MAG"
                return f"KNOWN_GAIA_VARIABLE ({tag})"
            if psf_rat >= 0.25:
                return "ACTIVE_RUBIN_VARIABLE_TEMPLATE_MINIMUM"
            if ruwe >= 1.6:
                return "RESOLVED_PAIR_OR_HIGH_RUWE_DEBLEND"
            return "STATIC_PRETEMPLATE_DEFICIT_CANDIDATE"

        df_def["deficit_disposition"] = df_def.apply(_classify_tmpl_deficit, axis=1)

    stats = {
        "n_unsat_distant_stars_checked": int(dist_row.get("n_checked") or 0),
        "n_magellanic_unsat_stars_checked": int(dist_row.get("n_mc_checked") or 0),
        "p05_tmpl_minus_gaia_mag": round(float(dist_row.get("p05_dmag") or 0.0), 4),
        "p50_tmpl_minus_gaia_mag": round(float(dist_row.get("p50_dmag") or 0.0), 4),
        "p95_tmpl_minus_gaia_mag": round(float(dist_row.get("p95_dmag") or 0.0), 4),
        "n_raw_deficit_ge_1p0_mag": int(dist_row.get("n_ge_1p0_mag") or 0),
        "n_magellanic_raw_deficit_ge_1p0_mag": int(dist_row.get("n_mc_ge_1p0_mag") or 0),
        "n_raw_deficit_ge_1p75_mag": int(dist_row.get("n_ge_1p75_mag") or 0),
        "n_shortlisted_consistent_deficits": int(len(df_def)),
        "disposition_counts": df_def["deficit_disposition"].value_counts().to_dict() if not df_def.empty else {},
        "bytes_scanned": int(bytes_def + bytes_dist),
    }
    return df_def, stats


def select_bolometric_supergiant_cohort(
    df_mc: pd.DataFrame,
    df_disk: pd.DataFrame,
    active_rubin_hp9: set[int],
    n_mc_top: int = 135,
    n_disk_top: int = 65,
) -> pd.DataFrame:
    """Select 200 highest-luminosity evolved LMC/SMC + Southern Disk supergiants (zero alert bias)."""
    # 1. Top cool/intermediate evolved LMC + SMC supergiants (M_G0 <= -6.2, non-RCB, non-EB)
    mc_clean = df_mc[
        (df_mc["bp_rp"].fillna(0) >= 0.85)
        & (df_mc["prob_rcb"].fillna(0) < 0.20)
        & (df_mc["prob_ecl"].fillna(0) < 0.25)
    ].sort_values("absmag_g_gspphot", ascending=True)
    mc_pick = mc_clean.head(n_mc_top).copy()
    mc_pick["cohort"] = mc_pick["host_system"].astype(str) + "_SUPERGIANT"
    mc_pick["absmag_g0"] = mc_pick["absmag_g_gspphot"]

    # 2. All active-Rubin-footprint Southern Disk low-logg supergiants + most luminous remaining
    disk_c = df_disk.copy()
    disk_c["in_rubin_hp9"] = disk_c["healpix9"].astype(int).isin(active_rubin_hp9)
    disk_c["in_ztf_north"] = disk_c["dec"] >= -28.0
    disk_c = disk_c.sort_values(["in_rubin_hp9", "in_ztf_north", "absmag_g_gspphot"], ascending=[False, False, True])
    disk_pick = disk_c.head(n_disk_top).copy()
    disk_pick["cohort"] = np.where(disk_pick["in_rubin_hp9"], "DISK_SG_IN_RUBIN", "DISK_SG_SOUTHERN")
    disk_pick["absmag_g0"] = disk_pick["absmag_g_gspphot"]

    keep_cols = ["source_id", "ra", "dec", "phot_g_mean_mag", "bp_rp", "absmag_g0", "cohort"]
    return pd.concat([mc_pick[keep_cols], disk_pick[keep_cols]], ignore_index=True)


async def _fetch_one_neowise_survival(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    row: dict[str, Any],
    early_max_mjd: float = 58119.0,
    late_min_mjd: float = 59945.0,
) -> dict[str, Any]:
    """Query NEOWISE-R (`2014–2024`) for a single supergiant and compare early vs. 2023–2024 flux."""
    sid = int(row["source_id"])
    ra0, dec0 = float(row["ra"]), float(row["dec"])
    base = {
        "source_id": sid,
        "cohort": str(row["cohort"]),
        "ra": ra0,
        "dec": dec0,
        "phot_g_mean_mag": float(row["phot_g_mean_mag"]),
        "bp_rp": float(row["bp_rp"]),
        "absmag_g0": float(row["absmag_g0"]),
    }
    async with sem:
        for attempt in range(3):
            try:
                resp = await client.get(
                    IRSA_GATOR_URL,
                    params={
                        "catalog": "neowiser_p1bs_psd",
                        "spatial": "cone",
                        "objstr": f"{ra0:.6f} {dec0:.6f}",
                        "radius": "2.5",
                        "radunits": "arcsec",
                        "outfmt": "1",
                        "selcols": "ra,dec,mjd,w1mpro,w1sigmpro,w2mpro,w2sigmpro,qual_frame,qi_fact,saa_sep",
                    },
                )
                if resp.status_code != 200:
                    await asyncio.sleep(1.2 * (attempt + 1))
                    continue
                df = parse_ipac_ascii_table(resp.text)
                if df.empty:
                    return {**base, "n_early": 0, "n_late": 0, "survival_status": "UNMATCHED_OR_FAINT_IR"}
                for c in ("ra", "dec", "mjd", "w1mpro", "w1sigmpro", "w2mpro", "qual_frame", "qi_fact", "saa_sep"):
                    if c in df.columns:
                        df[c] = pd.to_numeric(df[c], errors="coerce")
                sep = angular_sep_arcsec(df["ra"].to_numpy(), df["dec"].to_numpy(), ra0, dec0)
                ok = (
                    (sep <= 2.2)
                    & (df["qual_frame"].fillna(0) > 0)
                    & (df["qi_fact"].fillna(0) > 0)
                    & (df["saa_sep"].fillna(0) > 0)
                    & df["w1mpro"].notna()
                    & (df["w1sigmpro"].fillna(99) < 0.30)
                )
                sub = df.loc[ok]
                if sub.empty:
                    return {**base, "n_early": 0, "n_late": 0, "survival_status": "UNMATCHED_OR_FAINT_IR"}

                early = sub[sub["mjd"] <= early_max_mjd]
                late = sub[sub["mjd"] >= late_min_mjd]
                n_e, n_l = int(len(early)), int(len(late))
                w1_e = float(early["w1mpro"].median()) if n_e > 0 else float(sub["w1mpro"].iloc[: max(1, len(sub) // 3)].median())
                w1_l = float(late["w1mpro"].median()) if n_l > 0 else np.nan
                w2_l = float(late["w2mpro"].dropna().median()) if (n_l > 0 and late["w2mpro"].notna().any()) else np.nan
                dw1 = float(w1_l - w1_e) if np.isfinite(w1_l) else np.nan

                if n_e >= 8 and n_l == 0:
                    status = "CANDIDATE_BOLOMETRIC_VANISHING"
                elif np.isfinite(dw1) and dw1 >= 1.0:
                    status = "CANDIDATE_DEEP_IR_FADE"
                elif np.isfinite(dw1) and dw1 <= -0.60:
                    status = "IR_BRIGHTENING_DUST_EPISODE"
                else:
                    status = "SURVIVED_BOLOMETRICALLY_STABLE"

                return {
                    **base,
                    "n_total_neowise": int(len(sub)),
                    "n_early": n_e,
                    "n_late": n_l,
                    "mjd_min": round(float(sub["mjd"].min()), 2),
                    "mjd_max": round(float(sub["mjd"].max()), 2),
                    "w1_early_vega": round(w1_e, 4),
                    "w1_late_vega": round(w1_l, 4) if np.isfinite(w1_l) else None,
                    "w2_late_vega": round(w2_l, 4) if np.isfinite(w2_l) else None,
                    "delta_w1_late_minus_early": round(dw1, 4) if np.isfinite(dw1) else None,
                    "survival_status": status,
                }
            except Exception:
                if attempt < 2:
                    await asyncio.sleep(1.5 * (attempt + 1))
    return {**base, "n_early": 0, "n_late": 0, "survival_status": "QUERY_TIMEOUT"}


def audit_neowise_bolometric_survival(targets_df: pd.DataFrame, concurrency: int = 8) -> pd.DataFrame:
    """Audit 2014–2024 NEOWISE-R bolometric survival across `targets_df` concurrently."""

    async def _runner() -> list[dict[str, Any]]:
        sem = asyncio.Semaphore(concurrency)
        limits = httpx.Limits(max_connections=concurrency + 2, max_keepalive_connections=concurrency)
        async with httpx.AsyncClient(
            timeout=28.0,
            follow_redirects=True,
            limits=limits,
            headers={"User-Agent": "failed-supernovae/0.1.0"},
        ) as client:
            tasks = [_fetch_one_neowise_survival(client, sem, rec) for rec in targets_df.to_dict(orient="records")]
            return await asyncio.gather(*tasks)

    rows = asyncio.run(_runner())
    return pd.DataFrame(rows)
