"""Incremental Pitt-Google BigQuery delta monitor (`failed-sne watch-delta`).

Designed for lightweight (< 1 MB local state, < 2.5 GB BigQuery scan via `healpix9` cluster pruning)
scheduled runs that:
  1. Auto-discover any newly added `alerts_v*` schema tables in `pitt-alert-broker.lsst`.
  2. Detect the moment Rubin activates difference-imaging templates south of Dec = -51.14 deg
     overlapping our cached 6,267 Gaia DR4 LMC/SMC supergiants + 5,000 SIF bar stars.
  3. Flag any newly arrived (`midpointMjdTai > watermark_mjd`) deep persistent stellar faders.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from failed_sne.config import PipelineConfig
from failed_sne.io_rubin import run_bq_query_df


def load_watcher_state(state_path: Path, rubin_summary_path: Path, configured_tables: list[str]) -> dict[str, Any]:
    """Load incremental MJD & table watermark state, seeding from Year-1 baseline if new."""
    if state_path.exists():
        return json.loads(state_path.read_text(encoding="utf-8"))
    seed_mjd = 61376.105
    seed_min_dec = -51.141
    if rubin_summary_path.exists():
        prev = json.loads(rubin_summary_path.read_text(encoding="utf-8"))
        seed_mjd = float(prev.get("mjd_global_max", seed_mjd))
        seed_min_dec = float(prev.get("min_dec_deg", seed_min_dec))
    return {
        "watermark_mjd": seed_mjd,
        "southernmost_active_dec_deg": seed_min_dec,
        "known_alert_tables": list(configured_tables),
        "magellanic_templates_active": False,
        "total_runs": 0,
        "last_checked_utc": None,
    }


def build_magellanic_delta_sql(
    dataset: str,
    alert_tables: list[str],
    magellanic_healpix9: list[int],
    watermark_mjd: float,
) -> tuple[str, str]:
    """Build cluster-pruned SQL queries for (A) Magellanic template activation & (B) new Southern faders."""
    hp_csv = ", ".join(str(int(h)) for h in sorted(set(magellanic_healpix9)))
    if not hp_csv:
        hp_csv = "-1"

    mc_unions = "\n  UNION ALL\n  ".join(
        f"""SELECT
              healpix9,
              diaSource.diaObjectId AS diaObjectId,
              diaSource.ra AS ra,
              diaSource.dec AS dec,
              diaSource.midpointMjdTai AS mjd,
              diaSource.band AS band,
              diaSource.psfFlux AS psfFlux,
              diaSource.psfFluxErr AS psfFluxErr,
              IF(COALESCE(diaSource.isDipole, FALSE), 1.0, 0.0) AS is_dipole
            FROM `{dataset}.{tbl}`
            WHERE healpix9 IN ({hp_csv})"""
        for tbl in alert_tables
    )
    sql_mc = f"""
    WITH mc_alerts AS (
      {mc_unions}
    )
    SELECT
      COUNT(*) AS n_mc_alerts_total,
      COUNTIF(psfFlux < 0) AS n_mc_neg_alerts,
      COUNT(DISTINCT healpix9) AS n_mc_active_hp9,
      COUNT(DISTINCT IF(psfFlux < 0 AND is_dipole < 0.5, diaObjectId, NULL)) AS n_mc_neg_objects,
      MIN(dec) AS min_mc_dec,
      MAX(mjd) AS max_mc_mjd
    FROM mc_alerts
    """

    # Incremental check on latest alert table(s) strictly above `watermark_mjd`
    latest_tables = alert_tables[-2:] if len(alert_tables) >= 2 else alert_tables
    inc_unions = "\n  UNION ALL\n  ".join(
        f"""SELECT
              diaSource.diaObjectId AS diaObjectId,
              diaSource.ra AS ra,
              diaSource.dec AS dec,
              diaSource.midpointMjdTai AS mjd,
              diaSource.psfFlux AS psfFlux,
              diaSource.templateFlux AS templateFlux,
              IF(COALESCE(diaSource.isDipole, FALSE), 1.0, 0.0) AS is_dipole
            FROM `{dataset}.{tbl}`
            WHERE diaSource.midpointMjdTai > {float(watermark_mjd):.6f}
              AND COALESCE(diaSource.ssObjectId, 0) = 0
              AND COALESCE(diaSource.diaObjectId, 0) > 0"""
        for tbl in latest_tables
    )
    sql_inc = f"""
    WITH new_a AS (
      {inc_unions}
    ),
    agg AS (
      SELECT
        diaObjectId,
        AVG(ra) AS ra,
        AVG(dec) AS dec,
        COUNT(*) AS n_new_alerts,
        COUNTIF(psfFlux < 0) AS n_new_neg,
        MAX(mjd) AS max_mjd,
        MIN(dec) AS min_dec,
        AVG(is_dipole) AS frac_dipole,
        APPROX_QUANTILES(IF(psfFlux < 0 AND templateFlux > 100, -psfFlux / templateFlux, NULL), 10)[OFFSET(5)] AS est_frac_drop
      FROM new_a
      GROUP BY diaObjectId
    ),
    xm_dedup AS (
      SELECT
        diaObjectId,
        ANY_VALUE(closest_gaia_source.source_id) AS gaia_source_id,
        ANY_VALUE(closest_gaia_source.phot_g_mean_mag) AS gaia_g_mag,
        ANY_VALUE(closest_gaia_source.parallax) AS gaia_parallax,
        ANY_VALUE(closest_gaia_source.pm) AS gaia_pm,
        ANY_VALUE(closest_gaia_source.separation) AS gaia_sep_arcsec
      FROM `{dataset}.xmatch`
      WHERE closest_gaia_source.source_id IS NOT NULL
        AND closest_gaia_source.separation <= 1.0
      GROUP BY diaObjectId
    )
    SELECT
      a.diaObjectId,
      a.ra,
      a.dec,
      a.n_new_alerts,
      a.n_new_neg,
      a.max_mjd,
      a.frac_dipole,
      a.est_frac_drop,
      xm.gaia_source_id,
      xm.gaia_g_mag,
      xm.gaia_parallax
    FROM agg AS a
    INNER JOIN xm_dedup AS xm
      ON a.diaObjectId = xm.diaObjectId
    WHERE a.dec <= -5.0
      AND a.n_new_neg >= 3
      AND SAFE_DIVIDE(a.n_new_neg, a.n_new_alerts) >= 0.70
      AND a.frac_dipole < 0.35
      AND COALESCE(a.est_frac_drop, 0.0) >= 0.25
      AND xm.gaia_g_mag BETWEEN 15.6 AND 18.8
      AND (xm.gaia_parallax IS NULL OR xm.gaia_parallax < 0.5)
      AND (xm.gaia_pm IS NULL OR xm.gaia_pm < 20.0)
    ORDER BY a.est_frac_drop DESC
    LIMIT 25
    """
    return sql_mc, sql_inc


def discover_rubin_alert_tables(dataset: str, fallback_tables: list[str]) -> list[str]:
    """Discover all `alerts_v*` tables in `pitt-alert-broker.lsst` via INFORMATION_SCHEMA."""
    sql = f"""
    SELECT table_name
    FROM `{dataset}.INFORMATION_SCHEMA.TABLES`
    WHERE STARTS_WITH(table_name, 'alerts_v')
    ORDER BY table_name
    """
    try:
        df, _ = run_bq_query_df(sql, max_gb=0.2)
        found = [str(t) for t in df["table_name"].tolist() if str(t).strip()]
        return found if found else list(fallback_tables)
    except Exception:
        return list(fallback_tables)


def run_watchlist_delta(cfg: PipelineConfig, dry_check_only: bool = False) -> dict[str, Any]:
    """Execute one incremental Magellanic template & Southern fader delta check."""
    state_path = cfg.outputs_dir / "watchlist_delta_state.json"
    hist_path = cfg.outputs_dir / "watchlist_delta_history.jsonl"
    rub_sum_path = cfg.processed_dir / "rubin_crossmatch_summary.json"

    state = load_watcher_state(state_path, rub_sum_path, cfg.rubin_bigquery.alert_tables)

    # Load unique HEALPix-9 pixels covering our 6,267 LMC/SMC supergiants + 5,000 SIF bar stars
    mc_hp9: set[int] = set()
    for fname in ("gaia_dr4_magellanic_supergiants.parquet", "gaia_dr4_sif_magellanic_bright.parquet"):
        p = cfg.raw_dir / fname
        if p.exists():
            df_p = pd.read_parquet(p, columns=["healpix9"])
            mc_hp9.update(df_p["healpix9"].dropna().astype(int).tolist())

    if dry_check_only:
        sql_mc, sql_inc = build_magellanic_delta_sql(
            cfg.rubin_bigquery.dataset,
            state["known_alert_tables"],
            sorted(mc_hp9),
            float(state["watermark_mjd"]),
        )
        return {
            "mode": "dry_check_only",
            "n_magellanic_healpix9_monitored": len(mc_hp9),
            "watermark_mjd": state["watermark_mjd"],
            "sql_mc_chars": len(sql_mc),
            "sql_inc_chars": len(sql_inc),
        }

    active_tables = discover_rubin_alert_tables(cfg.rubin_bigquery.dataset, cfg.rubin_bigquery.alert_tables)
    new_schema_tables = [t for t in active_tables if t not in set(state["known_alert_tables"])]

    sql_mc, sql_inc = build_magellanic_delta_sql(
        cfg.rubin_bigquery.dataset,
        active_tables,
        sorted(mc_hp9),
        float(state["watermark_mjd"]),
    )
    df_mc_stat, bytes_mc = run_bq_query_df(sql_mc, max_gb=2.5)
    df_new_faders, bytes_inc = run_bq_query_df(sql_inc, max_gb=2.5)

    tip_sql = f"""
    SELECT
      MAX(diaSource.midpointMjdTai) AS stream_max_mjd,
      MIN(diaSource.dec) AS stream_min_dec
    FROM `{cfg.rubin_bigquery.dataset}.{active_tables[-1]}`
    WHERE diaSource.midpointMjdTai > {float(state["watermark_mjd"]):.6f}
    """
    df_tip, bytes_tip = run_bq_query_df(tip_sql, max_gb=1.0)
    tip_row = df_tip.iloc[0].to_dict() if not df_tip.empty else {}

    mc_row = df_mc_stat.iloc[0].to_dict() if not df_mc_stat.empty else {}
    n_mc_alerts = int(mc_row.get("n_mc_alerts_total") or 0)
    n_mc_neg_obj = int(mc_row.get("n_mc_neg_objects") or 0)
    mc_active = n_mc_alerts > 0

    new_watermark = float(state["watermark_mjd"])
    if pd.notna(tip_row.get("stream_max_mjd")):
        new_watermark = max(new_watermark, float(tip_row["stream_max_mjd"]))
    if not df_new_faders.empty and pd.notna(df_new_faders["max_mjd"].max()):
        new_watermark = max(new_watermark, float(df_new_faders["max_mjd"].max()))
    if pd.notna(mc_row.get("max_mc_mjd")):
        new_watermark = max(new_watermark, float(mc_row["max_mc_mjd"]))

    min_dec_candidates = [float(state["southernmost_active_dec_deg"])]
    if pd.notna(tip_row.get("stream_min_dec")):
        min_dec_candidates.append(float(tip_row["stream_min_dec"]))
    if pd.notna(mc_row.get("min_mc_dec")):
        min_dec_candidates.append(float(mc_row["min_mc_dec"]))

    now_utc = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    updated_state = {
        "watermark_mjd": round(new_watermark, 5),
        "southernmost_active_dec_deg": round(min(min_dec_candidates), 3),
        "known_alert_tables": active_tables,
        "magellanic_templates_active": mc_active,
        "total_runs": int(state["total_runs"]) + 1,
        "last_checked_utc": now_utc,
    }
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(updated_state, indent=2), encoding="utf-8")

    delta_event = {
        "checked_utc": now_utc,
        "previous_watermark_mjd": state["watermark_mjd"],
        "new_watermark_mjd": updated_state["watermark_mjd"],
        "new_alert_tables_discovered": new_schema_tables,
        "n_magellanic_healpix9_monitored": len(mc_hp9),
        "magellanic_templates_active": mc_active,
        "n_mc_alerts_total": n_mc_alerts,
        "n_mc_neg_objects": n_mc_neg_obj,
        "n_new_southern_fader_candidates": int(len(df_new_faders)),
        "new_candidates": df_new_faders.to_dict(orient="records") if not df_new_faders.empty else [],
        "bytes_scanned_total": int(bytes_mc + bytes_inc + bytes_tip),
    }
    with hist_path.open("a", encoding="utf-8") as hf:
        hf.write(json.dumps(delta_event) + "\n")

    return delta_event
