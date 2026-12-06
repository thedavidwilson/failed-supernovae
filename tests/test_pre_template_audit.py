"""Unit tests for the 2017–2025 pre-template disappearance blind-spot audit."""

from __future__ import annotations

import pandas as pd

from failed_sne.pre_template_audit import (
    build_template_deficit_sql,
    predict_gaia_ab_mag,
    select_bolometric_supergiant_cohort,
)


def test_predict_gaia_ab_mag_and_sql() -> None:
    # Check solar/K-giant color sanity (BP - RP = 1.0, G = 17.0)
    r_ab = float(predict_gaia_ab_mag(17.0, 1.0, "r"))
    g_ab = float(predict_gaia_ab_mag(17.0, 1.0, "g"))
    i_ab = float(predict_gaia_ab_mag(17.0, 1.0, "i"))
    assert g_ab > r_ab > i_ab
    assert 16.8 < r_ab < 17.2

    sql = build_template_deficit_sql("pitt-alert-broker.lsst", ["alerts_v10_0", "alerts_v11_2"], min_deficit_mag=1.0)
    assert "diaSource.templateFlux > 50.0" in sql
    assert "p.median_tmpl_minus_gaia_mag >= 1.000" in sql


def test_select_bolometric_supergiant_cohort() -> None:
    df_mc = pd.DataFrame(
        {
            "source_id": [1, 2, 3],
            "ra": [81.0, 81.2, 13.1],
            "dec": [-69.5, -69.7, -72.8],
            "phot_g_mean_mag": [12.5, 13.0, 13.2],
            "bp_rp": [1.8, 1.6, 1.5],
            "absmag_g_gspphot": [-8.2, -7.5, -6.9],
            "prob_rcb": [0.0, 0.8, 0.0],
            "prob_ecl": [0.0, 0.0, 0.0],
            "host_system": ["LMC", "LMC", "SMC"],
        }
    )
    df_disk = pd.DataFrame(
        {
            "source_id": [10, 11],
            "ra": [255.0, 161.0],
            "dec": [-22.0, -59.5],
            "phot_g_mean_mag": [14.5, 14.8],
            "bp_rp": [2.1, 1.9],
            "absmag_g_gspphot": [-5.2, -5.8],
            "healpix9": [100, 200],
        }
    )
    picked = select_bolometric_supergiant_cohort(df_mc, df_disk, active_rubin_hp9={100}, n_mc_top=2, n_disk_top=2)
    # RCB star (source_id=2) must be excluded; remaining 2 MC + 2 Disk = 4
    assert len(picked) == 4
    assert 2 not in set(picked["source_id"].tolist())
    assert "DISK_SG_IN_RUBIN" in set(picked["cohort"].tolist())
