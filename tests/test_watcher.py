"""Unit tests for the incremental Magellanic & Southern fader BigQuery delta watcher."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from failed_sne.watcher import (
    README_DELTA_END,
    README_DELTA_START,
    _alert_table_sort_key,
    auto_vet_new_delta_candidates,
    build_magellanic_delta_sql,
    discover_rubin_alert_tables,
    excluded_ids_for_delta,
    git_commit_and_push_delta,
    load_watcher_state,
    refresh_tracked_watchlist_targets,
    update_readme_delta_status,
)


def test_alert_table_numeric_sorting_and_fallback_logging(monkeypatch, caplog) -> None:
    unsorted = ["alerts_v11_10", "alerts_v11_2", "alerts_v10_0", "alerts_v12_0", "alerts_v11_1"]
    assert sorted(unsorted, key=_alert_table_sort_key) == [
        "alerts_v10_0",
        "alerts_v11_1",
        "alerts_v11_2",
        "alerts_v11_10",
        "alerts_v12_0",
    ]

    # Verify build_magellanic_delta_sql selects the two numerically newest tables
    _, sql_inc = build_magellanic_delta_sql(
        "pitt-alert-broker.lsst",
        ["alerts_v11_10", "alerts_v11_2", "alerts_v10_0", "alerts_v11_1"],
        [2890123],
        61380.0,
    )
    assert "alerts_v11_10" in sql_inc
    assert "alerts_v11_2" in sql_inc
    assert "alerts_v10_0" not in sql_inc
    assert "HAVING COUNTIF(is_new_epoch = 1 AND psfFlux < 0) >= 1" in sql_inc
    assert "AND a.n_total_neg >= 3" in sql_inc
    assert "COALESCE(xm.prob_qso, 0.0) < 0.15" in sql_inc
    assert "COALESCE(xm.prob_gal, 0.0) < 0.15" in sql_inc

    # Verify discover_rubin_alert_tables logs a warning and returns numerically sorted fallback on error
    def _boom(*args, **kwargs):
        raise RuntimeError("simulated BQ error")

    monkeypatch.setattr("failed_sne.watcher.run_bq_query_df", _boom)
    with caplog.at_level("WARNING", logger="failed_sne.watcher"):
        res = discover_rubin_alert_tables("pitt-alert-broker.lsst", ["alerts_v11_10", "alerts_v11_2"])
    assert res == ["alerts_v11_2", "alerts_v11_10"]
    assert any("simulated BQ error" in rec.message for rec in caplog.records)


def test_watcher_state_and_cluster_pruned_sql(tmp_path: Path) -> None:
    state = load_watcher_state(
        tmp_path / "missing_state.json",
        tmp_path / "missing_summary.json",
        ["alerts_v10_0", "alerts_v11_2"],
    )
    assert state["watermark_mjd"] == 61376.105
    assert state["magellanic_templates_active"] is False

    sql_mc, sql_inc = build_magellanic_delta_sql(
        "pitt-alert-broker.lsst",
        ["alerts_v10_0", "alerts_v11_2"],
        [2890123, 2890124],
        61376.105,
    )
    assert "WHERE healpix9 IN (2890123, 2890124)" in sql_mc
    assert "diaSource.midpointMjdTai > 61376.105000" in sql_inc
    assert "COALESCE(diaSource.ssObjectId, 0) = 0" in sql_inc
    assert "LIMIT 100" in sql_inc
    assert "xm.gaia_g_mag BETWEEN 9.5 AND 15.6 AND a.frac_sat_center < 0.25" in sql_inc

    _, sql_excl = build_magellanic_delta_sql(
        "pitt-alert-broker.lsst",
        ["alerts_v10_0", "alerts_v11_2"],
        [2890123],
        61376.105,
        excluded_dia_object_ids=[111, 222],
    )
    assert "AND a.diaObjectId NOT IN (111, 222)" in sql_excl


def test_dedup_auto_vet_and_tracked_rebound(monkeypatch) -> None:
    import pandas as pd

    from failed_sne.config import PipelineConfig

    ledger = {
        "100": {"diaObjectId": 100, "final_disposition": "REJECT_STELLAR_CONTAMINANT"},
        "200": {"diaObjectId": 200, "final_disposition": "CLASSIFY_DUST_ENSHROUDED_STAR"},
        "300": {"diaObjectId": 300, "final_disposition": "WATCHLIST_AMBIGUOUS_FADER"},
    }
    tracked = [{"diaObjectId": 300, "ra": 81.5, "dec": -66.7, "healpix9": 2890123, "g_mag": 16.0}]
    assert excluded_ids_for_delta(ledger, tracked) == [100, 200, 300]

    # Auto-vetting classifies known ECL as REJECT_STELLAR_CONTAMINANT and uncataloged LMC star as WATCHLIST
    df_new = pd.DataFrame(
        [
            {"diaObjectId": 401, "ra": 81.0, "dec": -66.5, "gaia_source_id": 9001, "gaia_g_mag": 16.5, "gaia_parallax": 0.0, "est_frac_drop": 0.4, "n_total_alerts": 3, "max_mjd": 61405.0},
            {"diaObjectId": 402, "ra": 82.0, "dec": -67.0, "gaia_source_id": 9002, "gaia_g_mag": 15.9, "gaia_parallax": -0.02, "est_frac_drop": 0.35, "n_total_alerts": 3, "max_mjd": 61405.0},
        ]
    )
    fake_enr = pd.DataFrame(
        [
            {"source_id": 9001, "phot_g_mean_mag": 16.5, "parallax": 0.0, "classifier_best_class_name": "ECL", "probability_lmc": 0.99},
            {"source_id": 9002, "phot_g_mean_mag": 15.9, "parallax": -0.02, "classifier_best_class_name": None, "probability_lmc": 0.99, "absmag_g_gspphot": -4.6},
        ]
    )
    monkeypatch.setattr("failed_sne.watcher.enrich_candidates_with_gaia_dr4", lambda sids, cfg: fake_enr)
    vet_recs, new_ledger, new_tracked = auto_vet_new_delta_candidates(df_new, PipelineConfig(), "2026-12-28T18:00:00Z", {}, [])
    assert vet_recs[0]["final_disposition"] == "REJECT_STELLAR_CONTAMINANT"
    assert vet_recs[1]["final_disposition"] == "WATCHLIST_AMBIGUOUS_FADER"
    assert "401" in new_ledger and "402" in new_ledger
    assert len(new_tracked) == 1 and new_tracked[0]["diaObjectId"] == 402

    # Tracked target rebounding to F/F0 >= 0.90 transitions to REBOUNDED_VARIABLE_REJECTED
    fake_lc = pd.DataFrame(
        [
            {"diaObjectId": 402, "mjd": 61401.0, "band": "i", "psfFlux": -400000.0, "scienceFlux": 600000.0, "templateFlux": 1000000.0, "phot_origin": "alert"},
            {"diaObjectId": 402, "mjd": 61408.0, "band": "i", "psfFlux": -30000.0, "scienceFlux": 970000.0, "templateFlux": 1000000.0, "phot_origin": "forced"},
        ]
    )
    monkeypatch.setattr("failed_sne.watcher.run_bq_query_df", lambda sql, max_gb=80.0: (fake_lc, 1234))
    upd_tr, upd_led, _ = refresh_tracked_watchlist_targets(new_tracked, new_ledger, "pitt-alert-broker.lsst", ["alerts_v11_2"])
    assert upd_tr[0]["status"] == "REBOUNDED_VARIABLE_REJECTED"
    assert upd_led["402"]["final_disposition"] == "REJECT_STELLAR_CONTAMINANT"


def test_update_readme_delta_status_omits_empty_past_runs(tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text(
        "# Test Project\n\nIntro line.\n\n> **Note on the Use of AI:** Note text.\n",
        encoding="utf-8",
    )
    hist = tmp_path / "watchlist_delta_history.jsonl"
    empty_run_1 = {
        "checked_utc": "2026-12-06T15:44:43Z",
        "new_watermark_mjd": 61380.32805,
        "new_alert_tables_discovered": [],
        "n_magellanic_healpix9_monitored": 2389,
        "magellanic_templates_active": False,
        "n_mc_alerts_total": 0,
        "n_mc_neg_objects": 0,
        "n_new_southern_fader_candidates": 0,
        "new_candidates": [],
        "bytes_scanned_total": 1280285479,
    }
    empty_run_2 = {
        **empty_run_1,
        "checked_utc": "2026-12-07T16:01:34Z",
        "bytes_scanned_total": 1433108678,
    }
    hist.write_text(
        json.dumps(empty_run_1) + "\n" + json.dumps(empty_run_2) + "\n",
        encoding="utf-8",
    )
    state = {"southernmost_active_dec_deg": -51.141}

    assert update_readme_delta_status(readme, hist, state=state) is True
    text = readme.read_text(encoding="utf-8")
    assert README_DELTA_START in text
    assert README_DELTA_END in text
    assert "2026-12-07T16:01:34Z" in text
    assert "2026-12-06T15:44:43Z" not in text
    assert "None to date" in text

    # Add a run with findings, followed by another empty run:
    # the finding run must appear in Past findings, while empty_run_1 and empty_run_2 stay omitted.
    finding_run = {
        "checked_utc": "2026-12-14T16:00:00Z",
        "new_watermark_mjd": 61387.12345,
        "new_alert_tables_discovered": ["alerts_v11_3"],
        "n_magellanic_healpix9_monitored": 2389,
        "magellanic_templates_active": True,
        "n_mc_alerts_total": 18,
        "n_mc_neg_objects": 2,
        "n_new_southern_fader_candidates": 1,
        "new_candidates": [
            {
                "diaObjectId": 999888777,
                "ra": 81.28,
                "dec": -69.78,
                "gaia_g_mag": 16.5,
                "est_frac_drop": 0.42,
            }
        ],
        "bytes_scanned_total": 1500000000,
    }
    empty_run_3 = {
        **empty_run_2,
        "checked_utc": "2026-12-21T16:00:00Z",
        "new_watermark_mjd": 61394.5,
    }
    hist.write_text(
        "\n".join(json.dumps(r) for r in [empty_run_1, empty_run_2, finding_run, empty_run_3]) + "\n",
        encoding="utf-8",
    )
    assert update_readme_delta_status(readme, hist, state={"southernmost_active_dec_deg": -69.78}) is True
    text2 = readme.read_text(encoding="utf-8")
    assert text2.count(README_DELTA_START) == 1
    assert "2026-12-21T16:00:00Z" in text2
    assert "2026-12-14T16:00:00Z" in text2
    assert "alerts_v11_3" in text2
    assert "diaObjectId 999888777" in text2
    assert "2026-12-06T15:44:43Z" not in text2
    assert "2026-12-07T16:01:34Z" not in text2


def test_git_commit_and_push_delta_scoped_to_watchlist_files(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=work, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=work, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=work, check=True)

    readme = work / "README.md"
    state = work / "outputs" / "watchlist_delta_state.json"
    hist = work / "outputs" / "watchlist_delta_history.jsonl"
    unrelated = work / "paper" / "arxiv_submission.tar.gz"
    state.parent.mkdir(parents=True, exist_ok=True)
    unrelated.parent.mkdir(parents=True, exist_ok=True)

    readme.write_text("# Init\n", encoding="utf-8")
    state.write_text('{"total_runs": 1}\n', encoding="utf-8")
    hist.write_text('{"run": 1}\n', encoding="utf-8")
    unrelated.write_bytes(b"v1")
    subprocess.run(["git", "add", "."], cwd=work, check=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=work, check=True, capture_output=True)

    # Modify watchlist files AND unrelated file
    readme.write_text("# Updated\n", encoding="utf-8")
    state.write_text('{"total_runs": 2}\n', encoding="utf-8")
    hist.write_text('{"run": 1}\n{"run": 2}\n', encoding="utf-8")
    unrelated.write_bytes(b"v2-should-stay-unstaged")

    res = git_commit_and_push_delta(work, [readme, state, hist], "2026-12-14T16:00:00Z", push=False)
    assert res["committed"] is True
    assert res["pushed"] is False
    assert set(res["files"]) == {
        "README.md",
        "outputs/watchlist_delta_state.json",
        "outputs/watchlist_delta_history.jsonl",
    }

    # Verify unrelated file stayed modified/unstaged and was NOT in the commit
    show_files = subprocess.run(
        ["git", "show", "--name-only", "--pretty=format:", "HEAD"],
        cwd=work,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert "paper/arxiv_submission.tar.gz" not in show_files
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=work,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert " M paper/arxiv_submission.tar.gz" in status

    # Second call with no new changes to the watchlist files should be a clean no-op
    res2 = git_commit_and_push_delta(work, [readme, state, hist], "2026-12-14T16:05:00Z", push=False)
    assert res2["committed"] is False
    assert res2["pushed"] is False
    assert res2["reason"] == "no_changes"


def test_git_commit_and_push_delta_push_result_handling(tmp_path: Path, monkeypatch) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("# Updated\n", encoding="utf-8")
    calls: list[list[str]] = []

    def _fake_run_ok(cmd, **_kwargs):
        calls.append(cmd)
        rc = 1 if cmd[1] == "diff" else 0
        return subprocess.CompletedProcess(cmd, rc, stdout="", stderr="")

    monkeypatch.setattr("failed_sne.watcher.subprocess.run", _fake_run_ok)
    res_ok = git_commit_and_push_delta(tmp_path, [readme], "2026-12-14T16:00:00Z", push=True)
    assert res_ok["committed"] is True
    assert res_ok["pushed"] is True
    assert calls[-1] == ["git", "push"]

    def _fake_run_push_fail(cmd, **_kwargs):
        if cmd[1] == "diff":
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
        if cmd[1] == "push":
            return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="fatal: network unreachable")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr("failed_sne.watcher.subprocess.run", _fake_run_push_fail)
    res_fail = git_commit_and_push_delta(tmp_path, [readme], "2026-12-14T16:00:00Z", push=True)
    assert res_fail["committed"] is True
    assert res_fail["pushed"] is False
    assert "network unreachable" in res_fail["error"]
