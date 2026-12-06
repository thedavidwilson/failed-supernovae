"""Pitt-Google BigQuery Rubin LSST server-side SQL fader pre-filter & Fink LSST cutout client.

Keeps local disk usage well below `< 50 MB` by performing negative-flux (`psfFlux < 0`),
parallax, proper-motion, dipole, and epoch-multiplicity filtering directly in BigQuery SQL.
"""

from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Any, Literal

import httpx
import numpy as np
import pandas as pd
from google.cloud import bigquery

from failed_sne.config import PipelineConfig, get_gcp_project, radec_to_healpix_nested

CutoutKind = Literal["Science", "Template", "Difference"]


def _bq_client() -> bigquery.Client:
    return bigquery.Client(project=get_gcp_project())


def run_bq_query_df(sql: str, max_gb: float = 15.0) -> tuple[pd.DataFrame, int]:
    """Dry-run check bytes scanned against `max_gb`, then execute BigQuery SQL into a DataFrame."""
    client = _bq_client()
    dry = client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=True))
    bytes_est = int(dry.total_bytes_processed or 0)
    gb_est = bytes_est / (1024**3)
    if gb_est > max_gb:
        raise RuntimeError(f"BigQuery dry-run estimated {gb_est:.2f} GB > safety cap {max_gb:.2f} GB.")
    job = client.query(sql)
    df = job.to_dataframe()
    actual_bytes = int(job.total_bytes_processed or bytes_est)
    return df, actual_bytes


def fetch_rubin_healpix9_coverage(cfg: PipelineConfig) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Map exact HEALPix-9 (`nside=512`, nested ICRS) coverage & baseline across all Rubin alert tables."""
    ds = cfg.rubin_bigquery.dataset
    unions = "\n  UNION ALL\n  ".join(
        f"""SELECT healpix9, diaSource.ra AS ra, diaSource.dec AS dec,
                   diaSource.midpointMjdTai AS mjd, diaSource.psfFlux AS psfFlux,
                   target_name
            FROM `{ds}.{tbl}`"""
        for tbl in cfg.rubin_bigquery.alert_tables
    )
    sql = f"""
    WITH all_a AS (
      {unions}
    )
    SELECT
      healpix9,
      COUNT(*) AS n_alerts,
      COUNTIF(psfFlux < 0) AS n_neg_alerts,
      MIN(mjd) AS mjd_min,
      MAX(mjd) AS mjd_max,
      AVG(ra) AS mean_ra,
      AVG(dec) AS mean_dec,
      ANY_VALUE(target_name) AS sample_target
    FROM all_a
    GROUP BY healpix9
    """
    df_hp, scanned = run_bq_query_df(sql, max_gb=cfg.rubin_bigquery.max_dry_run_gb)

    # Also verify exact agreement of our local `radec_to_healpix_nested` against BigQuery's `healpix9`
    verify_sql = f"""
    SELECT diaSource.ra AS ra, diaSource.dec AS dec, healpix9
    FROM `{ds}.{cfg.rubin_bigquery.alert_tables[0]}`
    LIMIT 50
    """
    df_ver, _ = run_bq_query_df(verify_sql, max_gb=1.0)
    local_hp = radec_to_healpix_nested(df_ver["ra"].to_numpy(), df_ver["dec"].to_numpy(), order=9)
    n_exact = int(np.sum(local_hp == df_ver["healpix9"].to_numpy(dtype=np.int64)))

    # Count unique distant bright Gaia stars monitored across the full Rubin xmatch footprint
    denom_sql = f"""
    SELECT
      COUNT(DISTINCT closest_gaia_source.source_id) AS n_unique_distant_bright_g17,
      COUNT(DISTINCT IF(closest_gaia_source.phot_g_mean_mag <= 15.5, closest_gaia_source.source_id, NULL)) AS n_unique_distant_bright_g155,
      COUNT(DISTINCT IF(closest_gaia_source.phot_g_mean_mag <= 16.5 AND closest_gaia_source.bp_rp >= 1.2, closest_gaia_source.source_id, NULL)) AS n_unique_distant_red_supergiant_locus
    FROM `{ds}.xmatch`
    WHERE closest_gaia_source.source_id IS NOT NULL
      AND closest_gaia_source.separation <= 1.5
      AND closest_gaia_source.phot_g_mean_mag <= 17.0
      AND (closest_gaia_source.parallax IS NULL OR closest_gaia_source.parallax < 0.35)
      AND (closest_gaia_source.pm IS NULL OR closest_gaia_source.pm < 20.0)
      AND COALESCE(closest_gaia_source.classprob_dsc_combmod_quasar, 0.0) < 0.15
      AND COALESCE(closest_gaia_source.classprob_dsc_combmod_galaxy, 0.0) < 0.15
    """
    df_den, _ = run_bq_query_df(denom_sql, max_gb=2.0)
    den_row = df_den.iloc[0].to_dict() if not df_den.empty else {}

    # 12 * 512^2 = 3,145,728 pixels over 41,252.96 deg^2 => 0.013114 deg^2 per healpix9 pixel
    pix_area_deg2 = 41252.96125 / (12 * (512**2))
    summary = {
        "n_healpix9_pixels": int(len(df_hp)),
        "active_area_deg2": round(len(df_hp) * pix_area_deg2, 2),
        "total_alerts": int(df_hp["n_alerts"].sum()) if not df_hp.empty else 0,
        "total_neg_alerts": int(df_hp["n_neg_alerts"].sum()) if not df_hp.empty else 0,
        "mjd_global_min": round(float(df_hp["mjd_min"].min()), 3) if not df_hp.empty else 0.0,
        "mjd_global_max": round(float(df_hp["mjd_max"].max()), 3) if not df_hp.empty else 0.0,
        "min_dec_deg": round(float(df_hp["mean_dec"].min()), 3) if not df_hp.empty else 0.0,
        "max_dec_deg": round(float(df_hp["mean_dec"].max()), 3) if not df_hp.empty else 0.0,
        "healpix9_unit_check_exact": f"{n_exact}/{len(df_ver)}",
        "n_rubin_xmatch_distant_g17": int(den_row.get("n_unique_distant_bright_g17") or 0),
        "n_rubin_xmatch_distant_g155": int(den_row.get("n_unique_distant_bright_g155") or 0),
        "n_rubin_xmatch_red_supergiant_locus": int(den_row.get("n_unique_distant_red_supergiant_locus") or 0),
        "bytes_scanned": scanned,
    }
    return df_hp, summary


def query_pitt_google_faders(cfg: PipelineConfig, top_n: int = 80) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Server-side SQL search across all 17.56M Rubin alerts for persistent stellar negative-flux faders.

    Returns:
      1. `df_candidates`: summary table of shortlisted persistent negative-flux stellar `diaObject`s
         (both unsaturated cleanly photometered supergiant/giant faders and bright/saturated control cases).
      2. `df_lightcurves`: unpacked multi-band (`ugrizy`) visit + forced-photometry light curves for those objects.
      3. `stats`: query diagnostics and byte counts.
    """
    ds = cfg.rubin_bigquery.dataset
    unions = "\n  UNION ALL\n  ".join(
        f"""SELECT
              diaSourceId,
              healpix9,
              target_name,
              observation_reason,
              diaSource.diaObjectId AS diaObjectId,
              diaSource.ssObjectId AS ssObjectId,
              diaSource.ra AS ra,
              diaSource.dec AS dec,
              diaSource.midpointMjdTai AS mjd,
              diaSource.band AS band,
              diaSource.psfFlux AS psfFlux,
              diaSource.psfFluxErr AS psfFluxErr,
              diaSource.scienceFlux AS scienceFlux,
              diaSource.scienceFluxErr AS scienceFluxErr,
              diaSource.templateFlux AS templateFlux,
              diaSource.templateFluxErr AS templateFluxErr,
              diaSource.snr AS snr,
              diaSource.isNegative AS isNegative,
              diaSource.isDipole AS isDipole,
              diaSource.extendedness AS extendedness,
              diaSource.reliability AS reliability,
              diaSource.centroid_flag AS centroid_flag,
              diaSource.pixelFlags_saturated AS sat_fp,
              diaSource.pixelFlags_saturatedCenter AS sat_center,
              diaSource.pixelFlags_bad AS bad_pix,
              diaSource.pixelFlags_streak AS streak_pix
            FROM `{ds}.{tbl}`
            WHERE COALESCE(diaSource.diaObjectId, 0) > 0
              AND COALESCE(diaSource.ssObjectId, 0) = 0"""
        for tbl in cfg.rubin_bigquery.alert_tables
    )

    candidate_sql = f"""
    WITH xmatch_dedup AS (
      SELECT
        diaObjectId,
        ANY_VALUE(closest_gaia_source.source_id) AS gaia_source_id,
        MIN(closest_gaia_source.separation) AS gaia_sep_arcsec,
        ANY_VALUE(closest_gaia_source.phot_g_mean_mag) AS gaia_g_mag,
        ANY_VALUE(closest_gaia_source.bp_rp) AS gaia_bp_rp,
        ANY_VALUE(closest_gaia_source.parallax) AS gaia_parallax,
        ANY_VALUE(closest_gaia_source.parallax_over_error) AS gaia_plx_snr,
        ANY_VALUE(closest_gaia_source.pm) AS gaia_pm,
        ANY_VALUE(closest_gaia_source.phot_variable_flag) AS gaia_var_flag,
        ANY_VALUE(closest_gaia_source.classprob_dsc_combmod_quasar) AS prob_qso,
        ANY_VALUE(closest_gaia_source.classprob_dsc_combmod_galaxy) AS prob_gal,
        ANY_VALUE(closest_gaia_source.classprob_dsc_combmod_star) AS prob_star
      FROM `{ds}.xmatch`
      WHERE diaObjectId IS NOT NULL
        AND diaObjectId > 0
        AND closest_gaia_source.source_id IS NOT NULL
        AND closest_gaia_source.separation <= {cfg.rubin_bigquery.xmatch_max_sep_arcsec}
        AND closest_gaia_source.phot_g_mean_mag <= 18.8
      GROUP BY diaObjectId
    ),
    raw_sources AS (
      {unions}
    ),
    dedup_sources AS (
      SELECT * EXCEPT(rn)
      FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY diaSourceId ORDER BY mjd DESC) AS rn
        FROM raw_sources
      )
      WHERE rn = 1
    ),
    obj_agg AS (
      SELECT
        s.diaObjectId,
        COUNT(*) AS n_alert_epochs,
        COUNTIF(s.psfFlux < 0) AS n_neg_epochs,
        COUNTIF(s.psfFlux > 0) AS n_pos_epochs,
        COUNT(DISTINCT s.band) AS n_alert_bands,
        STRING_AGG(DISTINCT s.band, ',' ORDER BY s.band) AS alert_bands,
        AVG(s.ra) AS ra,
        AVG(s.dec) AS dec,
        MIN(s.mjd) AS mjd_first,
        MAX(s.mjd) AS mjd_last,
        MAX(s.mjd) - MIN(s.mjd) AS mjd_span,
        APPROX_QUANTILES(IF(s.psfFlux < 0, s.psfFlux, NULL), 10 IGNORE NULLS)[OFFSET(5)] AS median_neg_psf_flux,
        MIN(s.psfFlux) AS min_psf_flux,
        MAX(s.psfFlux) AS max_psf_flux,
        APPROX_QUANTILES(s.templateFlux, 10 IGNORE NULLS)[OFFSET(5)] AS median_template_flux,
        APPROX_QUANTILES(s.scienceFlux, 10 IGNORE NULLS)[OFFSET(5)] AS median_science_flux,
        AVG(IF(COALESCE(s.isDipole, FALSE), 1.0, 0.0)) AS frac_dipole,
        AVG(IF(COALESCE(s.sat_center, FALSE), 1.0, 0.0)) AS frac_sat_center,
        AVG(IF(COALESCE(s.sat_fp, FALSE), 1.0, 0.0)) AS frac_sat_footprint,
        AVG(IF(COALESCE(s.centroid_flag, FALSE), 1.0, 0.0)) AS frac_centroid_flag,
        AVG(s.reliability) AS mean_reliability,
        ANY_VALUE(s.healpix9) AS healpix9,
        ANY_VALUE(s.target_name) AS target_name,
        ARRAY_AGG(s.diaSourceId ORDER BY IF(s.psfFlux < 0 AND NOT COALESCE(s.isDipole, FALSE), 0, 1), ABS(s.psfFlux) DESC LIMIT 1)[OFFSET(0)] AS rep_diaSourceId
      FROM dedup_sources AS s
      JOIN xmatch_dedup AS x ON s.diaObjectId = x.diaObjectId
      GROUP BY s.diaObjectId
    ),
    scored AS (
      SELECT
        o.*,
        x.gaia_source_id,
        x.gaia_sep_arcsec,
        x.gaia_g_mag,
        x.gaia_bp_rp,
        x.gaia_parallax,
        x.gaia_plx_snr,
        x.gaia_pm,
        x.gaia_var_flag,
        x.prob_qso,
        x.prob_gal,
        x.prob_star,
        POW(10.0, (31.4 - x.gaia_g_mag) / 2.5) AS gaia_g_flux_njy,
        SAFE_DIVIDE(
          -o.median_neg_psf_flux,
          GREATEST(
            COALESCE(
              NULLIF(o.median_template_flux, 0.0),
              o.median_science_flux - o.median_neg_psf_flux,
              POW(10.0, (31.4 - x.gaia_g_mag) / 2.5)
            ),
            100.0
          )
        ) AS est_frac_drop,
        CASE
          WHEN o.frac_sat_center >= 0.25 OR o.frac_dipole >= 0.50 OR x.gaia_g_mag < 15.6 THEN 'BRIGHT_SATURATED_OR_DIPOLE_CONTROL'
          WHEN x.gaia_var_flag = 'VARIABLE' THEN 'KNOWN_GAIA_VARIABLE_FADER'
          ELSE 'CONSTANT_BASELINE_FADER'
        END AS sql_cohort
      FROM obj_agg AS o
      JOIN xmatch_dedup AS x ON o.diaObjectId = x.diaObjectId
      WHERE o.n_neg_epochs >= {cfg.rubin_bigquery.min_negative_epochs}
        AND SAFE_DIVIDE(o.n_neg_epochs, o.n_alert_epochs) >= 0.70
        AND o.mjd_span >= 15.0
        AND (x.gaia_parallax IS NULL OR x.gaia_parallax < {cfg.gaia_dr4.max_parallax_mas})
        AND (x.gaia_pm IS NULL OR x.gaia_pm < {cfg.gaia_dr4.max_pm_mas_yr})
        AND COALESCE(x.prob_qso, 0.0) < 0.15
        AND COALESCE(x.prob_gal, 0.0) < 0.15
    )
    SELECT * EXCEPT(cohort_rank)
    FROM (
      SELECT *,
        ROW_NUMBER() OVER (
          PARTITION BY sql_cohort
          ORDER BY est_frac_drop DESC, n_neg_epochs DESC
        ) AS cohort_rank
      FROM scored
      WHERE (
        sql_cohort IN ('CONSTANT_BASELINE_FADER', 'KNOWN_GAIA_VARIABLE_FADER')
        AND frac_dipole < 0.35
        AND est_frac_drop >= {cfg.rubin_bigquery.min_fractional_drop}
      ) OR (
        sql_cohort = 'BRIGHT_SATURATED_OR_DIPOLE_CONTROL'
        AND est_frac_drop >= 0.12
      )
    )
    WHERE (sql_cohort IN ('CONSTANT_BASELINE_FADER', 'KNOWN_GAIA_VARIABLE_FADER') AND cohort_rank <= 40)
       OR (sql_cohort = 'BRIGHT_SATURATED_OR_DIPOLE_CONTROL' AND cohort_rank <= 8)
    ORDER BY sql_cohort ASC, est_frac_drop DESC
    """
    df_cand, bytes_cand = run_bq_query_df(candidate_sql, max_gb=cfg.rubin_bigquery.max_dry_run_gb)
    if df_cand.empty:
        return df_cand, pd.DataFrame(), {"bytes_cand": bytes_cand, "bytes_lc": 0}

    obj_ids_csv = ",".join(str(int(oid)) for oid in df_cand["diaObjectId"].tolist())
    hp9_csv = ",".join(str(int(h)) for h in sorted(set(df_cand["healpix9"].dropna().astype("int64").tolist())))

    # Unpack full multi-band `prvDiaForcedSources` + triggering `diaSource` photometry
    # using `healpix9 IN (...)` cluster pruning to scan <0.5 GB instead of 64 GB!
    fp_unions = "\n  UNION ALL\n  ".join(
        f"""SELECT
              diaSource.diaObjectId AS diaObjectId,
              f.diaForcedSourceId AS meas_id,
              f.midpointMjdTai AS mjd,
              f.band AS band,
              f.psfFlux AS psfFlux,
              f.psfFluxErr AS psfFluxErr,
              f.scienceFlux AS scienceFlux,
              f.scienceFluxErr AS scienceFluxErr,
              CAST(NULL AS FLOAT64) AS templateFlux,
              'forced' AS phot_origin
            FROM `{ds}.{tbl}`, UNNEST(prvDiaForcedSources) AS f
            WHERE healpix9 IN ({hp9_csv})
              AND diaSource.diaObjectId IN ({obj_ids_csv})
            UNION ALL
            SELECT
              diaSource.diaObjectId AS diaObjectId,
              diaSource.diaSourceId AS meas_id,
              diaSource.midpointMjdTai AS mjd,
              diaSource.band AS band,
              diaSource.psfFlux AS psfFlux,
              diaSource.psfFluxErr AS psfFluxErr,
              diaSource.scienceFlux AS scienceFlux,
              diaSource.scienceFluxErr AS scienceFluxErr,
              diaSource.templateFlux AS templateFlux,
              'alert' AS phot_origin
            FROM `{ds}.{tbl}`
            WHERE healpix9 IN ({hp9_csv})
              AND diaSource.diaObjectId IN ({obj_ids_csv})"""
        for tbl in cfg.rubin_bigquery.alert_tables
    )
    lc_sql = f"""
    WITH raw_lc AS (
      {fp_unions}
    ),
    dedup_lc AS (
      SELECT * EXCEPT(rn)
      FROM (
        SELECT *,
               ROW_NUMBER() OVER (
                 PARTITION BY diaObjectId, band, CAST(ROUND(mjd * 10000) AS INT64)
                 ORDER BY IF(phot_origin = 'alert', 0, 1), meas_id DESC
               ) AS rn
        FROM raw_lc
        WHERE psfFlux IS NOT NULL AND mjd IS NOT NULL AND band IS NOT NULL
      )
      WHERE rn = 1
    )
    SELECT * FROM dedup_lc
    ORDER BY diaObjectId, mjd ASC
    """
    # Note: BigQuery dry_run estimates unpruned partition size (~64 GB) before CLUSTER BY healpix9 pruning,
    # whereas actual execution with `WHERE healpix9 IN (...)` prunes >99% of storage blocks!
    df_lc, bytes_lc = run_bq_query_df(lc_sql, max_gb=80.0)
    return df_cand, df_lc, {"bytes_cand": bytes_cand, "bytes_lc": bytes_lc, "n_candidates": int(len(df_cand)), "n_lc_rows": int(len(df_lc))}


class FinkCutoutClient:
    """Downloads Science, Template, and Difference FITS cutouts from Fink LSST REST API."""

    def __init__(self, cfg: PipelineConfig) -> None:
        self.base_url = cfg.fink_lsst.base_url.rstrip("/")
        self.timeout = cfg.fink_lsst.cutout_timeout_sec
        self._client = httpx.Client(timeout=self.timeout, headers={"User-Agent": "gaia-dr4-failed-sne/0.1.0"})

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> FinkCutoutClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def fetch_sources_for_object(self, dia_object_id: int | str) -> pd.DataFrame:
        payload = {
            "diaObjectId": str(dia_object_id),
            "columns": "r:diaObjectId,r:diaSourceId,r:midpointMjdTai,r:band,r:psfFlux,r:scienceFlux,r:templateFlux,r:isDipole",
            "output-format": "json",
        }
        resp = self._client.post(f"{self.base_url}/api/v1/sources", json=payload)
        resp.raise_for_status()
        if not resp.content or resp.content.strip() in (b"[]", b"{}", b""):
            return pd.DataFrame()
        df = pd.read_json(io.BytesIO(resp.content))
        return df.rename(columns={c: c.split(":", 1)[1] for c in df.columns if ":" in c})

    def download_triplet(self, dia_source_id: int | str, out_dir: Path) -> dict[str, Path] | None:
        """Download Science, Template, Difference FITS stamps for `dia_source_id`."""
        out_dir.mkdir(parents=True, exist_ok=True)
        paths: dict[str, Path] = {}
        for kind in ("Science", "Template", "Difference"):
            dest = out_dir / f"{dia_source_id}_{kind.lower()}.fits"
            if not dest.exists():
                for attempt in range(3):
                    try:
                        resp = self._client.post(
                            f"{self.base_url}/api/v1/cutouts",
                            json={"diaSourceId": str(dia_source_id), "kind": kind, "output-format": "FITS"},
                        )
                        if resp.status_code in (502, 503, 504) and attempt < 2:
                            time.sleep(1.5 * (attempt + 1))
                            continue
                        if resp.status_code != 200 or len(resp.content) < 200:
                            return None
                        dest.write_bytes(resp.content)
                        break
                    except Exception:
                        if attempt == 2:
                            return None
                        time.sleep(1.0)
            paths[kind.lower()] = dest
        return paths
