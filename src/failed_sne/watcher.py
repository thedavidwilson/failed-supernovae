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
import logging
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from failed_sne.config import PipelineConfig
from failed_sne.io_rubin import run_bq_query_df

logger = logging.getLogger(__name__)

_ALERT_TABLE_VERSION_RE = re.compile(r"^alerts_v(\d+(?:_\d+)*)$")


def _alert_table_sort_key(table_name: str) -> tuple[int, tuple[int, ...], str]:
    """Sort `alerts_v<major>_<minor>` tables numerically rather than lexicographically."""
    match = _ALERT_TABLE_VERSION_RE.match(table_name.strip())
    if match:
        nums = tuple(int(part) for part in match.group(1).split("_"))
        return (0, nums, table_name)
    return (1, (), table_name)


README_DELTA_START = "<!-- WATCHLIST_DELTA_STATUS:START -->"
README_DELTA_END = "<!-- WATCHLIST_DELTA_STATUS:END -->"


def _event_has_findings(event: dict[str, Any]) -> bool:
    """Return True if a delta monitor run discovered new tables, Magellanic alerts, or new faders."""
    return bool(
        event.get("new_alert_tables_discovered")
        or event.get("magellanic_templates_active")
        or int(event.get("n_mc_alerts_total") or 0) > 0
        or int(event.get("n_new_southern_fader_candidates") or 0) > 0
        or event.get("new_candidates")
    )


def _format_candidate_brief(cand: dict[str, Any]) -> str:
    """Format a single fader candidate dict for concise README status reporting."""
    oid = cand.get("diaObjectId", "unknown")
    ra = cand.get("ra")
    dec = cand.get("dec")
    g_mag = cand.get("gaia_g_mag")
    drop = cand.get("est_frac_drop")
    parts = [f"`diaObjectId {oid}`"]
    details: list[str] = []
    if ra is not None and dec is not None:
        details.append(f"RA {float(ra):.4f}°, Dec {float(dec):.4f}°")
    if g_mag is not None:
        details.append(f"G={float(g_mag):.2f}")
    if drop is not None:
        details.append(f"drop={float(drop) * 100:.0f}%")
    vetting_note = str(cand.get("vetting_note") or "").strip()
    if vetting_note:
        details.append(vetting_note)
    if details:
        parts.append(f"({', '.join(details)})")
    return " ".join(parts)


def _summarize_delta_event(event: dict[str, Any], southernmost_dec_deg: float | None = None) -> str:
    """Summarize a single delta monitor event in plain prose."""
    new_tables = [str(t) for t in (event.get("new_alert_tables_discovered") or [])]
    mc_active = bool(event.get("magellanic_templates_active"))
    n_mc_alerts = int(event.get("n_mc_alerts_total") or 0)
    n_mc_neg = int(event.get("n_mc_neg_objects") or 0)
    n_hp9 = int(event.get("n_magellanic_healpix9_monitored") or 2389)
    n_faders = int(event.get("n_new_southern_fader_candidates") or 0)
    candidates = list(event.get("new_candidates") or [])
    dec_str = f"{southernmost_dec_deg:.3f}°" if southernmost_dec_deg is not None else "-51.14°"

    if not _event_has_findings(event):
        return (
            f"No new `alerts_v*` tables, Magellanic templates south of Dec = {dec_str} remain inactive "
            f"(0 alerts across {n_hp9:,} monitored HEALPix-9 pixels), and 0 new deep persistent Southern stellar faders."
        )

    parts: list[str] = []
    if new_tables:
        tables_fmt = ", ".join(f"`{t}`" for t in new_tables)
        parts.append(f"discovered new alert table(s) {tables_fmt}")
    if mc_active or n_mc_alerts > 0:
        parts.append(
            f"Magellanic templates active ({n_mc_alerts:,} alerts, {n_mc_neg:,} negative-flux objects "
            f"across {n_hp9:,} HEALPix-9 pixels)"
        )
    if n_faders > 0 or candidates:
        count = max(n_faders, len(candidates))
        if candidates:
            briefs = "; ".join(_format_candidate_brief(c) for c in candidates[:5])
            if len(candidates) > 5:
                briefs += f"; and {len(candidates) - 5} more"
            parts.append(f"{count} new deep persistent Southern fader(s): {briefs}")
        else:
            parts.append(f"{count} new deep persistent Southern fader(s)")
    summary = "; ".join(parts)
    return summary[0].upper() + summary[1:] + "."


def render_readme_delta_status(
    history_events: list[dict[str, Any]],
    state: dict[str, Any] | None = None,
) -> str:
    """Render the README status block for the weekly Magellanic & Southern watchlist delta monitor."""
    dec_val: float | None = None
    if state and state.get("southernmost_active_dec_deg") is not None:
        dec_val = float(state["southernmost_active_dec_deg"])

    lines = [
        README_DELTA_START,
        "> **Weekly Watchlist Delta Monitor (`failed-sne watch-delta`):** "
        "Each week, an automated Pitt-Google BigQuery delta monitor scans the Rubin LSST alert stream for new "
        "`alerts_v*` tables, checks 2,389 Magellanic HEALPix-9 pixels for difference-imaging template activation "
        "south of Dec = -51.14°, and flags newly arrived deep persistent Southern stellar faders (≥25% flux drop).",
    ]

    if not history_events:
        lines.append("> - **Last run:** Not yet executed.")
        lines.append("> - **Past findings:** None to date.")
    else:
        latest = history_events[-1]
        ts = latest.get("checked_utc", "unknown")
        mjd = latest.get("new_watermark_mjd")
        bytes_scanned = latest.get("bytes_scanned_total")
        meta_bits: list[str] = []
        if mjd is not None:
            meta_bits.append(f"watermark MJD `{float(mjd):.5f}`")
        if bytes_scanned is not None:
            meta_bits.append(f"{float(bytes_scanned) / 1e9:.2f} GB scanned")
        meta_str = f", {', '.join(meta_bits)}" if meta_bits else ""
        lines.append(f"> - **Last run (`{ts}`{meta_str}):** {_summarize_delta_event(latest, dec_val)}")

        past_with_findings = [ev for ev in history_events[:-1] if _event_has_findings(ev)]
        if not past_with_findings:
            lines.append("> - **Past findings:** None to date (prior runs with no findings omitted).")
        else:
            lines.append("> - **Past findings:**")
            for ev in reversed(past_with_findings):
                ev_ts = ev.get("checked_utc", "unknown")
                lines.append(f">   - `{ev_ts}`: {_summarize_delta_event(ev, dec_val)}")

    lines.append(README_DELTA_END)
    return "\n".join(lines)


def update_readme_delta_status(
    readme_path: Path,
    hist_path: Path,
    state: dict[str, Any] | None = None,
) -> bool:
    """Update the bounded weekly delta monitor status block at the top of README.md."""
    if not readme_path.exists():
        return False

    history_events: list[dict[str, Any]] = []
    if hist_path.exists():
        for raw_line in hist_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if line:
                history_events.append(json.loads(line))

    block = render_readme_delta_status(history_events, state=state)
    content = readme_path.read_text(encoding="utf-8")

    if README_DELTA_START in content and README_DELTA_END in content:
        start_idx = content.index(README_DELTA_START)
        end_idx = content.index(README_DELTA_END) + len(README_DELTA_END)
        new_content = content[:start_idx] + block + content[end_idx:]
    else:
        # Insert after the opening title/subtitle block (before the first blockquote or image)
        marker = "\n> **Note on the Use of AI:**"
        if marker in content:
            idx = content.index(marker)
            new_content = content[:idx] + "\n" + block + "\n" + content[idx:]
        else:
            lines = content.splitlines(keepends=True)
            if lines and lines[0].startswith("#"):
                new_content = lines[0] + "\n" + block + "\n\n" + "".join(lines[1:]).lstrip("\r\n")
            else:
                new_content = block + "\n\n" + content

    readme_path.write_text(new_content, encoding="utf-8")
    return True


def git_commit_and_push_delta(
    repo_root: Path,
    files: list[Path],
    checked_utc: str,
    *,
    push: bool = True,
    timeout_sec: float = 60.0,
) -> dict[str, Any]:
    """Stage, commit, and optionally push only the specified delta monitor files."""
    rel_paths: list[str] = []
    root_resolved = repo_root.resolve()
    for p in files:
        if p.exists():
            try:
                rel_paths.append(p.resolve().relative_to(root_resolved).as_posix())
            except ValueError:
                continue

    if not rel_paths:
        return {"committed": False, "pushed": False, "reason": "no_files"}

    def _run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=str(root_resolved),
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_sec,
        )

    try:
        add_res = _run_git(["add", "--", *rel_paths])
        if add_res.returncode != 0:
            return {
                "committed": False,
                "pushed": False,
                "error": (add_res.stderr or add_res.stdout).strip() or "git add failed",
            }

        diff_res = _run_git(["diff", "--cached", "--quiet", "--", *rel_paths])
        if diff_res.returncode == 0:
            return {"committed": False, "pushed": False, "reason": "no_changes"}

        msg = f"chore(watch-delta): update weekly status ({checked_utc})"
        commit_res = _run_git(["commit", "-m", msg, "--", *rel_paths])
        if commit_res.returncode != 0:
            return {
                "committed": False,
                "pushed": False,
                "error": (commit_res.stderr or commit_res.stdout).strip() or "git commit failed",
            }

        result: dict[str, Any] = {
            "committed": True,
            "pushed": False,
            "files": rel_paths,
            "message": msg,
        }
        if push:
            push_res = _run_git(["push"])
            if push_res.returncode == 0:
                result["pushed"] = True
            else:
                result["error"] = (push_res.stderr or push_res.stdout).strip() or "git push failed"
        return result
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"committed": False, "pushed": False, "error": str(exc)}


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
    limit: int = 100,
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

    # Incremental check on latest alert table(s): require >=1 new negative alert strictly
    # above `watermark_mjd`, while accumulating total epochs across `latest_tables` so slow
    # faders spanning multiple weekly runs still satisfy `n_total_neg >= 3`.
    ordered_tables = sorted(alert_tables, key=_alert_table_sort_key)
    latest_tables = ordered_tables[-2:] if len(ordered_tables) >= 2 else ordered_tables
    inc_unions = "\n  UNION ALL\n  ".join(
        f"""SELECT
              diaSource.diaObjectId AS diaObjectId,
              diaSource.ra AS ra,
              diaSource.dec AS dec,
              diaSource.midpointMjdTai AS mjd,
              diaSource.psfFlux AS psfFlux,
              diaSource.templateFlux AS templateFlux,
              IF(COALESCE(diaSource.isDipole, FALSE), 1.0, 0.0) AS is_dipole,
              IF(diaSource.midpointMjdTai > {float(watermark_mjd):.6f}, 1, 0) AS is_new_epoch
            FROM `{dataset}.{tbl}`
            WHERE COALESCE(diaSource.ssObjectId, 0) = 0
              AND COALESCE(diaSource.diaObjectId, 0) > 0"""
        for tbl in latest_tables
    )
    sql_inc = f"""
    WITH recent_a AS (
      {inc_unions}
    ),
    agg AS (
      SELECT
        diaObjectId,
        AVG(ra) AS ra,
        AVG(dec) AS dec,
        COUNTIF(is_new_epoch = 1) AS n_new_alerts,
        COUNTIF(is_new_epoch = 1 AND psfFlux < 0) AS n_new_neg,
        COUNT(*) AS n_total_alerts,
        COUNTIF(psfFlux < 0) AS n_total_neg,
        MAX(mjd) AS max_mjd,
        MIN(dec) AS min_dec,
        AVG(is_dipole) AS frac_dipole,
        APPROX_QUANTILES(IF(psfFlux < 0 AND templateFlux > 100, -psfFlux / templateFlux, NULL), 10)[OFFSET(5)] AS est_frac_drop
      FROM recent_a
      GROUP BY diaObjectId
      HAVING COUNTIF(is_new_epoch = 1 AND psfFlux < 0) >= 1
    ),
    xm_dedup AS (
      SELECT
        diaObjectId,
        ANY_VALUE(closest_gaia_source.source_id) AS gaia_source_id,
        ANY_VALUE(closest_gaia_source.phot_g_mean_mag) AS gaia_g_mag,
        ANY_VALUE(closest_gaia_source.parallax) AS gaia_parallax,
        ANY_VALUE(closest_gaia_source.pm) AS gaia_pm,
        ANY_VALUE(closest_gaia_source.separation) AS gaia_sep_arcsec,
        ANY_VALUE(closest_gaia_source.classprob_dsc_combmod_quasar) AS prob_qso,
        ANY_VALUE(closest_gaia_source.classprob_dsc_combmod_galaxy) AS prob_gal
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
      a.n_total_alerts,
      a.n_total_neg,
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
      AND a.n_total_neg >= 3
      AND SAFE_DIVIDE(a.n_total_neg, a.n_total_alerts) >= 0.70
      AND a.frac_dipole < 0.35
      AND COALESCE(a.est_frac_drop, 0.0) >= 0.25
      AND xm.gaia_g_mag BETWEEN 15.6 AND 18.8
      AND (xm.gaia_parallax IS NULL OR xm.gaia_parallax < 0.5)
      AND (xm.gaia_pm IS NULL OR xm.gaia_pm < 20.0)
      AND COALESCE(xm.prob_qso, 0.0) < 0.15
      AND COALESCE(xm.prob_gal, 0.0) < 0.15
    ORDER BY a.est_frac_drop DESC
    LIMIT {int(limit)}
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
        found = sorted(
            (str(t).strip() for t in df["table_name"].tolist() if str(t).strip()),
            key=_alert_table_sort_key,
        )
        return found if found else sorted(fallback_tables, key=_alert_table_sort_key)
    except Exception as exc:
        logger.warning(
            "Failed to discover alerts_v* tables from %s.INFORMATION_SCHEMA.TABLES (%s); falling back to %s",
            dataset,
            exc,
            fallback_tables,
        )
        return sorted(fallback_tables, key=_alert_table_sort_key)


def run_watchlist_delta(
    cfg: PipelineConfig,
    dry_check_only: bool = False,
    auto_git_sync: bool = True,
) -> dict[str, Any]:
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
            limit=cfg.rubin_bigquery.watcher_query_limit,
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
        limit=cfg.rubin_bigquery.watcher_query_limit,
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

    readme_path = cfg.outputs_dir.parent / "README.md"
    update_readme_delta_status(readme_path, hist_path, state=updated_state)

    if auto_git_sync:
        delta_event["git_sync"] = git_commit_and_push_delta(
            cfg.outputs_dir.parent,
            [readme_path, state_path, hist_path],
            now_utc,
            push=True,
        )

    return delta_event
