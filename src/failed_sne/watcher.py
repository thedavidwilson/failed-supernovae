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

from failed_sne.config import PipelineConfig, radec_to_healpix_nested
from failed_sne.io_gaia import enrich_candidates_with_gaia_dr4
from failed_sne.io_rubin import run_bq_query_df
from failed_sne.lightcurve_models import mag_to_njy
from failed_sne.xp_vetting import evaluate_astrophysical_vetting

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
    tracked_targets: list[dict[str, Any]] | None = None,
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
        "south of Dec = -51.14°, and flags newly arrived deep persistent Southern and bright unsaturated ($G < 15.6$) stellar faders, "
        "deduplicating previously vetted variables and auto-vetting new candidates against Gaia DR4.",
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

        if tracked_targets:
            t_briefs = []
            for t in tracked_targets:
                oid = t.get("diaObjectId")
                lbl = t.get("label", "watchlist star")
                g_m = float(t.get("g_mag") or 0.0)
                nep = int(t.get("n_epochs") or 0)
                lmjd = float(t.get("latest_mjd") or 0.0)
                lf = float(t.get("latest_f_over_f0") or 0.0)
                lband = t.get("latest_band", "")
                st = t.get("status", "MONITORING_WATCHLIST")
                b_tag = f" [{lband}]" if lband else ""
                t_briefs.append(
                    f"`diaObjectId {oid}` ({lbl}, G={g_m:.2f}, {nep} epochs through MJD `{lmjd:.2f}`, "
                    f"latest F/F0={lf:.2f}{b_tag}, `{st}`)"
                )
            lines.append(f"> - **Tracked LMC watchlist targets ({len(tracked_targets)}):** " + "; ".join(t_briefs) + ".")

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
    tracked_path: Path | None = None,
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

    tracked_targets: list[dict[str, Any]] | None = None
    t_file = tracked_path or (hist_path.parent / "watchlist_tracked_targets.json")
    if t_file.exists():
        try:
            tracked_targets = json.loads(t_file.read_text(encoding="utf-8"))
        except Exception:
            tracked_targets = None

    block = render_readme_delta_status(history_events, state=state, tracked_targets=tracked_targets)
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
    excluded_dia_object_ids: list[int] | None = None,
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
    # Also includes the bright-progenitor (9.5 <= G < 15.6) unsaturated-Science collapse branch
    # (`frac_sat_center < 0.25` and `est_frac_drop >= 0.40`) and excludes already-vetted objects.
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
              IF(COALESCE(diaSource.pixelFlags_saturatedCenter, FALSE), 1.0, 0.0) AS sat_center,
              IF(diaSource.midpointMjdTai > {float(watermark_mjd):.6f}, 1, 0) AS is_new_epoch
            FROM `{dataset}.{tbl}`
            WHERE COALESCE(diaSource.ssObjectId, 0) = 0
              AND COALESCE(diaSource.diaObjectId, 0) > 0"""
        for tbl in latest_tables
    )
    excl_clause = ""
    if excluded_dia_object_ids:
        excl_csv = ", ".join(str(int(oid)) for oid in sorted(set(excluded_dia_object_ids)))
        excl_clause = f"\n      AND a.diaObjectId NOT IN ({excl_csv})"

    drop_expr = (
        "SAFE_DIVIDE(a.med_neg_abs_flux, "
        "GREATEST(COALESCE(NULLIF(a.med_tmpl_flux, 0.0), POW(10.0, (31.4 - xm.gaia_g_mag) / 2.5)), 100.0))"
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
        AVG(sat_center) AS frac_sat_center,
        APPROX_QUANTILES(IF(psfFlux < 0, -psfFlux, NULL), 10 IGNORE NULLS)[OFFSET(5)] AS med_neg_abs_flux,
        APPROX_QUANTILES(templateFlux, 10 IGNORE NULLS)[OFFSET(5)] AS med_tmpl_flux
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
      a.frac_sat_center,
      {drop_expr} AS est_frac_drop,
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
      AND (
        (xm.gaia_g_mag BETWEEN 15.6 AND 18.8 AND COALESCE({drop_expr}, 0.0) >= 0.25)
        OR (xm.gaia_g_mag BETWEEN 9.5 AND 15.6 AND a.frac_sat_center < 0.25 AND COALESCE({drop_expr}, 0.0) >= 0.40)
      )
      AND (xm.gaia_parallax IS NULL OR xm.gaia_parallax < 0.5)
      AND (xm.gaia_pm IS NULL OR xm.gaia_pm < 20.0)
      AND COALESCE(xm.prob_qso, 0.0) < 0.15
      AND COALESCE(xm.prob_gal, 0.0) < 0.15{excl_clause}
    ORDER BY est_frac_drop DESC
    LIMIT {int(limit)}
    """
    return sql_mc, sql_inc


def _clean_tag(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    try:
        if pd.isna(val):
            return ""
    except Exception:
        pass
    s = str(val).strip()
    return "" if s.lower() in {"nan", "none", "null"} else s


def load_vetted_ledger(ledger_path: Path) -> dict[str, dict[str, Any]]:
    """Load persistent deduplication ledger mapping `str(diaObjectId)` -> vetted verdict."""
    if not ledger_path.exists():
        return {}
    try:
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def excluded_ids_for_delta(
    ledger: dict[str, dict[str, Any]],
    tracked_targets: list[dict[str, Any]],
) -> list[int]:
    """Return `diaObjectId`s already vetted/rejected or already enrolled in active tracking."""
    out: set[int] = set()
    for oid_s, entry in ledger.items():
        disp = str(entry.get("final_disposition") or "")
        if disp.startswith(("REJECT_", "CLASSIFY_DUST")):
            out.add(int(oid_s))
    for t in tracked_targets:
        if t.get("diaObjectId") is not None:
            out.add(int(t["diaObjectId"]))
    return sorted(out)


def auto_vet_new_delta_candidates(
    df_new: pd.DataFrame,
    cfg: PipelineConfig,
    now_utc: str,
    ledger: dict[str, dict[str, Any]],
    tracked_targets: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Batch-vet newly discovered delta candidates against Gaia DR4 TAP & enroll survivors."""
    if df_new.empty:
        return [], ledger, tracked_targets

    sids = sorted({int(x) for x in df_new["gaia_source_id"].dropna().tolist() if int(x) > 0})
    try:
        df_enr = enrich_candidates_with_gaia_dr4(sids, cfg)
    except Exception as exc:
        logger.warning("Gaia DR4 auto-vetting TAP query failed (%s); keeping raw candidates.", exc)
        df_enr = pd.DataFrame()

    enr_by_sid = {int(r["source_id"]): r for r in df_enr.to_dict(orient="records")} if not df_enr.empty else {}
    tracked_by_oid = {int(t["diaObjectId"]): t for t in tracked_targets if t.get("diaObjectId") is not None}
    vetted_records: list[dict[str, Any]] = []

    for raw_r in df_new.to_dict(orient="records"):
        oid = int(raw_r["diaObjectId"])
        oid_s = str(oid)
        sid = int(raw_r["gaia_source_id"])
        er = enr_by_sid.get(sid, {})
        merged_r = {**raw_r, **er}
        if pd.isna(merged_r.get("phot_g_mean_mag")):
            merged_r["phot_g_mean_mag"] = raw_r.get("gaia_g_mag")
        if pd.isna(merged_r.get("parallax")):
            merged_r["parallax"] = raw_r.get("gaia_parallax")

        xp_vet = evaluate_astrophysical_vetting(merged_r, None, None)
        var_cls = _clean_tag(er.get("classifier_best_class_name")) or _clean_tag(er.get("phot_variable_best_class"))
        chem = _clean_tag(er.get("chemical_type"))
        sp_esp = _clean_tag(er.get("spectraltype_espels"))
        ew_raw = er.get("ew_espels_halpha")
        ew_val = float(ew_raw) if (ew_raw is not None and not pd.isna(ew_raw)) else 0.0
        p_lmc = float(er.get("probability_lmc") or 0.0) if pd.notna(er.get("probability_lmc")) else 0.0
        p_smc = float(er.get("probability_smc") or 0.0) if pd.notna(er.get("probability_smc")) else 0.0
        frac_sat = float(raw_r.get("frac_sat_center") or 0.0)
        frac_dip = float(raw_r.get("frac_dipole") or 0.0)

        if frac_sat >= 0.25 or frac_dip >= 0.35:
            disp = "REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT"
            note = "vetted: rejected (saturation/dipole subtraction artifact)"
        elif chem == "C" or xp_vet.astrophysical_vetting_flag == "REJECT_RCB_CARBON":
            disp = "CLASSIFY_DUST_ENSHROUDED_STAR"
            cls_tag = f" {var_cls}" if var_cls else ""
            note = f"vetted: rejected (C-rich dusty AGB{cls_tag} variable)"
        elif var_cls:
            disp = "REJECT_STELLAR_CONTAMINANT"
            note = f"vetted: rejected (known Gaia DR4 {var_cls} variable)"
        elif sp_esp == "AGBC":
            disp = "CLASSIFY_DUST_ENSHROUDED_STAR"
            note = "vetted: rejected (Gaia DR4 C-rich AGB variable)"
        elif xp_vet.astrophysical_vetting_flag in {"REJECT_ECLIPSING", "REJECT_LPV_AGB"}:
            disp = "REJECT_STELLAR_CONTAMINANT"
            note = f"vetted: rejected ({xp_vet.astrophysical_vetting_flag.lower().replace('reject_', '')} variable)"
        elif xp_vet.astrophysical_vetting_flag == "REJECT_FOREGROUND" and max(p_lmc, p_smc) < 0.5:
            disp = "REJECT_STELLAR_CONTAMINANT"
            note = "vetted: rejected (foreground dwarf/subgiant)"
        elif sp_esp == "B" and ew_val < -0.25 and _clean_tag(er.get("phot_variable_flag")) == "VARIABLE":
            disp = "WATCHLIST_AMBIGUOUS_FADER"
            note = f"vetted: watchlist Be/B-supergiant variable (EW_Ha={ew_val:.2f} nm; enrolled for tracking)"
        else:
            disp = "WATCHLIST_AMBIGUOUS_FADER"
            note = f"vetted: watchlist candidate (M_G~{xp_vet.absmag_g_est:.1f}; enrolled for tracking)"

        rec_out = {
            **raw_r,
            "final_disposition": disp,
            "vetting_note": note,
        }
        vetted_records.append(rec_out)
        ledger[oid_s] = {
            "diaObjectId": oid,
            "gaia_source_id": sid,
            "gaia_g_mag": float(raw_r.get("gaia_g_mag") or 0.0),
            "final_disposition": disp,
            "vetting_note": note,
            "vetted_utc": now_utc,
            "last_mjd": float(raw_r.get("max_mjd") or 0.0),
        }

        if disp in {"WATCHLIST_AMBIGUOUS_FADER", "CANDIDATE_FAILED_SN_FOLLOWUP"} and oid not in tracked_by_oid:
            hp9_val = int(radec_to_healpix_nested(float(raw_r["ra"]), float(raw_r["dec"]), order=9)[0])
            f0_est = 1.0 - float(raw_r.get("est_frac_drop") or 0.3)
            cloud = "LMC" if p_lmc >= 0.5 else ("SMC" if p_smc >= 0.5 else "Southern")
            tracked_by_oid[oid] = {
                "diaObjectId": oid,
                "gaia_source_id": sid,
                "label": f"{cloud} watchlist fader (M_G~{xp_vet.absmag_g_est:.1f})",
                "ra": float(raw_r["ra"]),
                "dec": float(raw_r["dec"]),
                "healpix9": hp9_val,
                "g_mag": round(float(raw_r.get("gaia_g_mag") or 0.0), 3),
                "m_g_est": round(float(xp_vet.absmag_g_est), 2),
                "enrolled_utc": now_utc,
                "enrolled_n_epochs": int(raw_r.get("n_total_alerts") or 3),
                "enrolled_f_over_f0": round(f0_est, 3),
                "n_epochs": int(raw_r.get("n_total_alerts") or 3),
                "latest_mjd": round(float(raw_r.get("max_mjd") or 0.0), 5),
                "latest_band": "",
                "latest_f_over_f0": round(f0_est, 3),
                "min_f_over_f0": round(f0_est, 3),
                "status": "MONITORING_WATCHLIST",
            }

    return vetted_records, ledger, list(tracked_by_oid.values())


def refresh_tracked_watchlist_targets(
    tracked_targets: list[dict[str, Any]],
    ledger: dict[str, dict[str, Any]],
    dataset: str,
    alert_tables: list[str],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], int]:
    """Refresh multi-epoch photometry & plateau/rebound/collapse status for tracked watchlist stars."""
    if not tracked_targets:
        return [], ledger, 0

    oids = [int(t["diaObjectId"]) for t in tracked_targets if t.get("diaObjectId") is not None]
    hp9s = sorted(
        {
            int(t.get("healpix9") or radec_to_healpix_nested(float(t["ra"]), float(t["dec"]), order=9)[0])
            for t in tracked_targets
        }
    )
    if not oids or not hp9s:
        return tracked_targets, ledger, 0

    oids_csv = ", ".join(str(x) for x in oids)
    hp9_csv = ", ".join(str(h) for h in hp9s)
    fp_unions = "\n  UNION ALL\n  ".join(
        f"""SELECT
              diaSource.diaObjectId AS diaObjectId,
              f.midpointMjdTai AS mjd,
              f.band AS band,
              f.psfFlux AS psfFlux,
              f.scienceFlux AS scienceFlux,
              CAST(NULL AS FLOAT64) AS templateFlux,
              'forced' AS phot_origin
            FROM `{dataset}.{tbl}`, UNNEST(prvDiaForcedSources) AS f
            WHERE healpix9 IN ({hp9_csv})
              AND diaSource.diaObjectId IN ({oids_csv})
            UNION ALL
            SELECT
              diaSource.diaObjectId AS diaObjectId,
              diaSource.midpointMjdTai AS mjd,
              diaSource.band AS band,
              diaSource.psfFlux AS psfFlux,
              diaSource.scienceFlux AS scienceFlux,
              diaSource.templateFlux AS templateFlux,
              'alert' AS phot_origin
            FROM `{dataset}.{tbl}`
            WHERE healpix9 IN ({hp9_csv})
              AND diaSource.diaObjectId IN ({oids_csv})"""
        for tbl in alert_tables
    )
    sql = f"""
    WITH raw_lc AS (
      {fp_unions}
    ),
    dedup AS (
      SELECT * EXCEPT(rn)
      FROM (
        SELECT *,
               ROW_NUMBER() OVER (
                 PARTITION BY diaObjectId, band, CAST(ROUND(mjd * 10000) AS INT64)
                 ORDER BY IF(phot_origin = 'alert', 0, 1)
               ) AS rn
        FROM raw_lc
        WHERE psfFlux IS NOT NULL AND mjd IS NOT NULL AND band IS NOT NULL
      )
      WHERE rn = 1
    )
    SELECT * FROM dedup
    ORDER BY diaObjectId, mjd ASC
    """
    df_lc, bytes_tr = run_bq_query_df(sql, max_gb=80.0)
    if df_lc.empty:
        return tracked_targets, ledger, int(bytes_tr)

    updated_list: list[dict[str, Any]] = []
    for t in tracked_targets:
        oid = int(t["diaObjectId"])
        sub = df_lc[df_lc["diaObjectId"] == oid].sort_values("mjd")
        if sub.empty:
            updated_list.append(t)
            continue

        g_ref = float(mag_to_njy(float(t.get("g_mag") or 17.0)))
        ratios: list[tuple[float, str, float]] = []
        for b_name, grp in sub.groupby("band"):
            tmpl_vals = grp["templateFlux"].dropna()
            imp_vals = (grp["scienceFlux"] - grp["psfFlux"]).dropna()
            if len(tmpl_vals) > 0 and float(tmpl_vals.median()) > 50.0:
                f0 = float(tmpl_vals.median())
            elif len(imp_vals) > 0 and float(imp_vals.median()) > 50.0:
                f0 = float(imp_vals.median())
            else:
                f0 = g_ref
            for row_lc in grp.itertuples(index=False):
                if pd.notna(row_lc.scienceFlux) and float(row_lc.scienceFlux) > -0.25 * f0:
                    f_tot = max(float(row_lc.scienceFlux), 0.0)
                else:
                    f_tot = max(f0 + float(row_lc.psfFlux), 0.0)
                ratios.append((float(row_lc.mjd), str(b_name), f_tot / max(f0, 100.0)))

        ratios.sort(key=lambda x: x[0])
        r_vals = [x[2] for x in ratios]
        min_idx = int(min(range(len(r_vals)), key=lambda i: r_vals[i]))
        min_ratio = float(r_vals[min_idx])
        latest_mjd, latest_band, latest_ratio = ratios[-1]
        enrolled_ep = int(t.get("enrolled_n_epochs") or len(ratios))
        enrolled_f = float(t.get("enrolled_f_over_f0") or latest_ratio)

        if min_idx < len(ratios) - 1 and min_ratio < 0.80 and latest_ratio >= 0.90:
            status = "REBOUNDED_VARIABLE_REJECTED"
            ledger[str(oid)] = {
                "diaObjectId": oid,
                "gaia_source_id": int(t.get("gaia_source_id") or 0),
                "gaia_g_mag": float(t.get("g_mag") or 0.0),
                "final_disposition": "REJECT_STELLAR_CONTAMINANT",
                "vetting_note": f"vetted: rejected (rebounded to F/F0={latest_ratio:.2f} at MJD {latest_mjd:.2f})",
                "last_mjd": round(latest_mjd, 5),
            }
        elif latest_ratio <= 0.25 and latest_ratio < enrolled_f - 0.15:
            status = "DEEPENING_COLLAPSE_ALERT"
        elif len(ratios) > enrolled_ep:
            status = "PLATEAUED_WATCHLIST"
        else:
            status = "MONITORING_WATCHLIST"

        updated_list.append(
            {
                **t,
                "n_epochs": len(ratios),
                "latest_mjd": round(latest_mjd, 5),
                "latest_band": latest_band,
                "latest_f_over_f0": round(latest_ratio, 4),
                "min_f_over_f0": round(min_ratio, 4),
                "status": status,
            }
        )

    return updated_list, ledger, int(bytes_tr)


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
    ledger_path = cfg.outputs_dir / "watchlist_vetted_ledger.json"
    tracked_path = cfg.outputs_dir / "watchlist_tracked_targets.json"
    rub_sum_path = cfg.processed_dir / "rubin_crossmatch_summary.json"

    state = load_watcher_state(state_path, rub_sum_path, cfg.rubin_bigquery.alert_tables)
    ledger = load_vetted_ledger(ledger_path)
    tracked_targets: list[dict[str, Any]] = []
    if tracked_path.exists():
        try:
            tracked_targets = json.loads(tracked_path.read_text(encoding="utf-8"))
        except Exception:
            tracked_targets = []
    excl_ids = excluded_ids_for_delta(ledger, tracked_targets)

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
            excluded_dia_object_ids=excl_ids,
        )
        return {
            "mode": "dry_check_only",
            "n_magellanic_healpix9_monitored": len(mc_hp9),
            "n_excluded_vetted_objects": len(excl_ids),
            "n_tracked_watchlist_targets": len(tracked_targets),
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
        excluded_dia_object_ids=excl_ids,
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
    vetted_new_candidates, ledger, tracked_targets = auto_vet_new_delta_candidates(
        df_new_faders,
        cfg,
        now_utc,
        ledger,
        tracked_targets,
    )
    tracked_targets, ledger, bytes_tracked = refresh_tracked_watchlist_targets(
        tracked_targets,
        ledger,
        cfg.rubin_bigquery.dataset,
        active_tables,
    )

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
    ledger_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
    tracked_path.write_text(json.dumps(tracked_targets, indent=2), encoding="utf-8")

    delta_event = {
        "checked_utc": now_utc,
        "previous_watermark_mjd": state["watermark_mjd"],
        "new_watermark_mjd": updated_state["watermark_mjd"],
        "new_alert_tables_discovered": new_schema_tables,
        "n_magellanic_healpix9_monitored": len(mc_hp9),
        "magellanic_templates_active": mc_active,
        "n_mc_alerts_total": n_mc_alerts,
        "n_mc_neg_objects": n_mc_neg_obj,
        "n_new_southern_fader_candidates": len(vetted_new_candidates),
        "new_candidates": vetted_new_candidates,
        "n_tracked_watchlist_targets": len(tracked_targets),
        "bytes_scanned_total": int(bytes_mc + bytes_inc + bytes_tip + bytes_tracked),
    }
    with hist_path.open("a", encoding="utf-8") as hf:
        hf.write(json.dumps(delta_event) + "\n")

    readme_path = cfg.outputs_dir.parent / "README.md"
    update_readme_delta_status(readme_path, hist_path, state=updated_state, tracked_path=tracked_path)

    if auto_git_sync:
        delta_event["git_sync"] = git_commit_and_push_delta(
            cfg.outputs_dir.parent,
            [readme_path, state_path, hist_path, ledger_path, tracked_path],
            now_utc,
            push=True,
        )

    return delta_event
