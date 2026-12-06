"""Unit tests for the incremental Magellanic & Southern fader BigQuery delta watcher."""

from __future__ import annotations

from pathlib import Path

from failed_sne.watcher import build_magellanic_delta_sql, load_watcher_state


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
