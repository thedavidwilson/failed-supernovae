"""Cross-match and vet all weekly watchlist delta fader candidates (including truncated >25 ranks).

Executes the full Gaia DR4 + Pitt-Google BigQuery forced photometry + Fink LSST cutout +
Murakawa/CCM89 light-curve + Gemini (`gemini-decision-1` & `gemini-4-hydrogen`) + archival
DECam/WISE vetting pipeline without clobbering Paper 1's frozen Year-1 39-candidate catalog.
"""

from __future__ import annotations

import io
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd

from failed_sne.archival_baseline import (
    analyze_archival_baseline,
    bin_wise_seasons,
    fetch_noirlab_nsc_lightcurve,
    fetch_wise_neowise_timeseries,
)
from failed_sne.config import (
    PipelineConfig,
    check_footprint_mb,
    load_config,
    radec_to_healpix_nested,
)
from failed_sne.gemini_vetting import GeminiFaderVetter
from failed_sne.io_gaia import (
    IRSA_TAP_SYNC,
    enrich_candidates_with_gaia_dr4,
    fetch_local_gaia_and_sif_neighbors,
    fetch_xp_spectra_batch,
    query_by_source_ids,
)
from failed_sne.io_rubin import FinkCutoutClient, run_bq_query_df
from failed_sne.lightcurve_models import fit_candidate_lightcurve, mag_to_njy
from failed_sne.stamps import (
    compute_stamp_diagnostics,
    load_fits_cutout_bytes,
    render_vetting_card_png,
)
from failed_sne.xp_vetting import evaluate_astrophysical_vetting


def fetch_delta_rubin_telemetry_and_lc(
    cfg: PipelineConfig,
    df_delta: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fetch full Rubin alert summary + multi-band prvDiaForcedSources for delta candidates."""
    ds = cfg.rubin_bigquery.dataset
    oids = [int(x) for x in df_delta["diaObjectId"].tolist()]
    hp9s = sorted(
        set(
            int(h)
            for h in radec_to_healpix_nested(
                df_delta["ra"].to_numpy(dtype=float),
                df_delta["dec"].to_numpy(dtype=float),
                order=9,
            ).tolist()
        )
    )
    oids_csv = ", ".join(str(x) for x in oids)
    hp9_csv = ", ".join(str(h) for h in hp9s)

    unions = "\n  UNION ALL\n  ".join(
        f"""SELECT
              diaSourceId,
              healpix9,
              target_name,
              diaSource.diaObjectId AS diaObjectId,
              diaSource.ra AS ra,
              diaSource.dec AS dec,
              diaSource.midpointMjdTai AS mjd,
              diaSource.band AS band,
              diaSource.psfFlux AS psfFlux,
              diaSource.psfFluxErr AS psfFluxErr,
              diaSource.scienceFlux AS scienceFlux,
              diaSource.scienceFluxErr AS scienceFluxErr,
              diaSource.templateFlux AS templateFlux,
              diaSource.isDipole AS isDipole,
              diaSource.reliability AS reliability,
              diaSource.centroid_flag AS centroid_flag,
              diaSource.pixelFlags_saturated AS sat_fp,
              diaSource.pixelFlags_saturatedCenter AS sat_center
            FROM `{ds}.{tbl}`
            WHERE healpix9 IN ({hp9_csv})
              AND diaSource.diaObjectId IN ({oids_csv})"""
        for tbl in cfg.rubin_bigquery.alert_tables
    )

    obj_sql = f"""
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
      WHERE diaObjectId IN ({oids_csv})
        AND closest_gaia_source.source_id IS NOT NULL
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
      GROUP BY s.diaObjectId
    )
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
      CASE
        WHEN o.frac_sat_center >= 0.25 OR o.frac_dipole >= 0.50 OR x.gaia_g_mag < 15.6 THEN 'BRIGHT_SATURATED_OR_DIPOLE_CONTROL'
        WHEN x.gaia_var_flag = 'VARIABLE' THEN 'KNOWN_GAIA_VARIABLE_FADER'
        ELSE 'CONSTANT_BASELINE_FADER'
      END AS sql_cohort
    FROM obj_agg AS o
    LEFT JOIN xmatch_dedup AS x ON o.diaObjectId = x.diaObjectId
    """
    df_obj, _ = run_bq_query_df(obj_sql, max_gb=80.0)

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
              AND diaSource.diaObjectId IN ({oids_csv})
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
              AND diaSource.diaObjectId IN ({oids_csv})"""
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
    df_lc, _ = run_bq_query_df(lc_sql, max_gb=80.0)
    return df_obj, df_lc


def crossmatch_cached_cohorts(cfg: PipelineConfig, df: pd.DataFrame) -> pd.DataFrame:
    """Cross-match candidate Gaia DR4 source_ids against cached supergiant & unWISE cohorts."""
    out = df.copy()
    out["gaia_source_id"] = out["gaia_source_id"].astype("int64")

    p_mc = cfg.raw_dir / "gaia_dr4_magellanic_supergiants.parquet"
    if p_mc.exists():
        df_mc = pd.read_parquet(p_mc)
        mc_ids = set(df_mc["source_id"].dropna().astype("int64").tolist())
        out["in_mc_supergiant_watchlist"] = out["gaia_source_id"].isin(mc_ids)
        cols_keep = [c for c in ("source_id", "cloud", "absmag_g0", "teff_gspphot", "logg_gspphot") if c in df_mc.columns]
        if cols_keep and "source_id" in cols_keep:
            sub_mc = df_mc[cols_keep].drop_duplicates("source_id").rename(
                columns={c: f"mc_watchlist_{c}" for c in cols_keep if c != "source_id"}
            )
            out = out.merge(sub_mc, left_on="gaia_source_id", right_on="source_id", how="left").drop(columns=["source_id"], errors="ignore")
    else:
        out["in_mc_supergiant_watchlist"] = False

    p_sif = cfg.raw_dir / "gaia_dr4_sif_magellanic_bright.parquet"
    if p_sif.exists():
        df_sif = pd.read_parquet(p_sif)
        id_col = "source_id" if "source_id" in df_sif.columns else df_sif.columns[0]
        sif_ids = set(df_sif[id_col].dropna().astype("int64").tolist())
        out["in_sif_mc_bar"] = out["gaia_source_id"].isin(sif_ids)
    else:
        out["in_sif_mc_bar"] = False

    p_disk = cfg.raw_dir / "gaia_dr4_southern_disk_supergiants.parquet"
    if p_disk.exists():
        df_disk = pd.read_parquet(p_disk)
        disk_ids = set(df_disk["source_id"].dropna().astype("int64").tolist())
        out["in_southern_disk_supergiants"] = out["gaia_source_id"].isin(disk_ids)
    else:
        out["in_southern_disk_supergiants"] = False

    p_unw = cfg.processed_dir / "magellanic_unwise_coadd_survival.parquet"
    if p_unw.exists():
        df_unw = pd.read_parquet(p_unw)
        if "source_id" in df_unw.columns:
            cols_u = [c for c in ("source_id", "delta_w1_mag", "snr_diff_w1", "flux_neo11_w1_nmgy") if c in df_unw.columns]
            sub_u = df_unw[cols_u].drop_duplicates("source_id").rename(
                columns={c: f"unwise_{c}" for c in cols_u if c != "source_id"}
            )
            sub_u["in_magellanic_unwise_audit"] = True
            out = out.merge(sub_u, left_on="gaia_source_id", right_on="source_id", how="left").drop(columns=["source_id"], errors="ignore")
            out["in_magellanic_unwise_audit"] = out["in_magellanic_unwise_audit"].fillna(False)
    else:
        out["in_magellanic_unwise_audit"] = False

    return out


def _clean_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    try:
        if pd.isna(val):
            return ""
    except Exception:
        pass
    s = str(val).strip()
    return "" if s.lower() in {"nan", "none", "null"} else s


def build_concise_vetting_note(row: dict[str, Any]) -> str:
    """Build a short human-readable vetting verdict for watchlist_delta_history.jsonl and README."""
    disp = _clean_str(row.get("final_disposition"))
    var_cls = _clean_str(row.get("classifier_best_class_name")) or _clean_str(row.get("phot_variable_best_class"))
    chem = _clean_str(row.get("chemical_type"))
    sp_esp = _clean_str(row.get("spectraltype_espels"))
    ew_ha = row.get("ew_espels_halpha")
    ew_val = float(ew_ha) if (ew_ha is not None and not pd.isna(ew_ha)) else 0.0
    astro = _clean_str(row.get("astrophysical_vetting_flag"))
    mech = _clean_str(row.get("lc_preferred_mechanism"))
    p_art = row.get("p_artifact")
    n_pos = int(row.get("n_pos_forced_or_alert") or 0)
    rebound = bool(row.get("has_rebound_or_oscillation"))

    if disp == "REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT":
        reason = "dipole/crowded subtraction artifact" if float(row.get("frac_dipole") or 0) >= 0.2 else "template/saturation subtraction artifact"
        p_str = f", p_art={float(p_art):.2f}" if p_art is not None and not pd.isna(p_art) else ""
        return f"vetted: rejected ({reason}{p_str})"
    if chem == "C":
        cls_tag = f" {var_cls}" if var_cls else ""
        return f"vetted: rejected (C-rich dusty AGB{cls_tag} variable)"
    if var_cls:
        return f"vetted: rejected (known Gaia DR4 {var_cls} variable)"
    if sp_esp == "AGBC":
        return "vetted: rejected (Gaia DR4 C-rich AGB variable)"
    if sp_esp == "B" and ew_val < -0.25 and _clean_str(row.get("phot_variable_flag")) == "VARIABLE":
        return f"vetted: watchlist LMC Be/B-supergiant variable (EW_Ha={ew_val:.2f} nm, ΔG_Gaia={float(row.get('range_mag_g_fov') or 0):.2f} mag; monitor plateau)"
    if astro == "REJECT_ECLIPSING" or mech == "symmetric_eclipse":
        return "vetted: rejected (eclipsing binary light curve)"
    if astro == "REJECT_LPV_AGB":
        return "vetted: rejected (pulsating LPV/AGB giant)"
    if astro == "REJECT_FOREGROUND":
        if float(row.get("probability_lmc") or 0.0) >= 0.5:
            return f"vetted: watchlist low-luminosity LMC giant (M_G={float(row.get('absmag_g_est') or 0):.1f}, below ≥10 M_sun FccSN threshold)"
        return "vetted: rejected (foreground dwarf/subgiant)"
    if disp == "CLASSIFY_DUST_ENSHROUDED_STAR" or astro == "REJECT_RCB_CARBON" or mech == "chromatic_dust_obscuration":
        return "vetted: chromatic dust-dimming star (R CrB / mass-loss)"
    if rebound or n_pos >= 2:
        return "vetted: rejected (oscillating/rebounding variable in forced photometry)"
    if disp == "REJECT_STELLAR_CONTAMINANT":
        return "vetted: rejected (stellar variable contaminant)"
    if disp == "CANDIDATE_FAILED_SN_FOLLOWUP":
        return "vetted: watchlist supergiant fader (monitor multi-epoch survival)"
    return f"vetted: watchlist ambiguous early-template fader ({int(row.get('n_lc_epochs') or 0)} epochs)"


def main() -> None:
    cfg = load_config()
    raw_delta_path = cfg.processed_dir / "watchlist_delta_20261228_raw_candidates.parquet"
    df_raw = pd.read_parquet(raw_delta_path).sort_values("est_frac_drop", ascending=False).reset_index(drop=True)
    df_raw["delta_rank"] = np.arange(1, len(df_raw) + 1)
    df_raw["was_truncated_at_limit25"] = df_raw["delta_rank"] > 25

    print(f"[1/6] Cross-matching {len(df_raw)} delta candidates against cached Gaia DR4 & unWISE cohorts...", flush=True)
    df_xm = crossmatch_cached_cohorts(cfg, df_raw)

    p_obj = cfg.processed_dir / "watchlist_delta_20261228_obj_agg.parquet"
    p_lc = cfg.processed_dir / "watchlist_delta_20261228_lc.parquet"
    if p_obj.exists() and p_lc.exists():
        print("[2/6] Loading cached BigQuery object summary & forced-photometry light curves...", flush=True)
        df_obj = pd.read_parquet(p_obj)
        df_lc = pd.read_parquet(p_lc)
    else:
        print("[2/6] Querying Pitt-Google BigQuery for full object summary & prvDiaForcedSources light curves...", flush=True)
        df_obj, df_lc = fetch_delta_rubin_telemetry_and_lc(cfg, df_xm)
        df_obj.to_parquet(p_obj, index=False)
        df_lc.to_parquet(p_lc, index=False)

    # Merge delta ranks/est_frac_drop with full BigQuery object summary
    keep_delta_cols = [
        "diaObjectId",
        "delta_rank",
        "was_truncated_at_limit25",
        "n_new_alerts",
        "n_new_neg",
        "est_frac_drop",
        "in_mc_supergiant_watchlist",
        "in_sif_mc_bar",
        "in_southern_disk_supergiants",
        "in_magellanic_unwise_audit",
        *[c for c in df_xm.columns if c.startswith("mc_watchlist_") or c.startswith("unwise_")],
    ]
    df_cand = df_xm[keep_delta_cols].merge(df_obj, on="diaObjectId", how="left")
    df_cand = df_cand.sort_values("delta_rank").reset_index(drop=True)

    print("[3/6] Enriching all 37 candidates with ESA Gaia DR4 TAP (11 tables), SIF neighbors, AllWISE, and XP spectra...", flush=True)
    sids = df_cand["gaia_source_id"].dropna().astype("int64").tolist()
    p_enr = cfg.processed_dir / "watchlist_delta_20261228_gaia_enr.parquet"
    if p_enr.exists():
        df_enr = pd.read_parquet(p_enr)
    else:
        df_enr = enrich_candidates_with_gaia_dr4(sids, cfg)
        try:
            df_apc = query_by_source_ids(
                sids,
                """
                SELECT source_id, classlabel_dsc_joint,
                       classlabel_oa, neuron_oa_id,
                       classlabel_uca, som_uca_id, neuron_uca_id
                FROM gaiadr4.ap_class
                WHERE source_id IN ({id_list})
                """,
                tap_url=cfg.gaia_dr4.tap_sync_url,
                batch_size=500,
                timeout=45.0,
            )
            if not df_apc.empty:
                df_enr = df_enr.merge(df_apc.drop_duplicates("source_id"), on="source_id", how="left")
        except Exception as exc:
            print(f"  [warn] Optional ap_class lookup skipped: {exc}", flush=True)
        df_enr.to_parquet(p_enr, index=False)

    target_dicts = [
        {"diaObjectId": int(r.diaObjectId), "ra": float(r.ra), "dec": float(r.dec), "source_id": int(r.gaia_source_id)}
        for r in df_cand.itertuples(index=False)
    ]
    p_nb = cfg.processed_dir / "watchlist_delta_20261228_neighbors.json"
    if p_nb.exists():
        neighbors_map = json.loads(p_nb.read_text(encoding="utf-8"))
    else:
        neighbors_map = fetch_local_gaia_and_sif_neighbors(target_dicts, cfg, radius_arcsec=4.5)
        p_nb.write_text(json.dumps(neighbors_map, indent=2), encoding="utf-8")

    p_wise = cfg.processed_dir / "watchlist_delta_20261228_allwise.json"
    if p_wise.exists():
        wise_map = json.loads(p_wise.read_text(encoding="utf-8"))
    else:
        print("  -> Querying AllWISE IR photometry concurrently across 37 targets...", flush=True)
        wise_map: dict[str, dict[str, float]] = {}
        rad_deg = 2.5 / 3600.0

        def _wise_one(t: dict[str, Any]) -> tuple[str, dict[str, float] | None]:
            key = str(t["diaObjectId"])
            ra0, dec0 = float(t["ra"]), float(t["dec"])
            q = (
                "SELECT ra,dec,w1mpro,w2mpro,w3mpro,j_m_2mass,k_m_2mass "
                f"FROM allwise_p3as_psd WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra0:.7f}, {dec0:.7f}, {rad_deg:.6f})) = 1"
            )
            try:
                with httpx.Client(timeout=8.0, headers={"User-Agent": "failed-supernovae/0.1.0"}) as cl:
                    resp = cl.post(
                        IRSA_TAP_SYNC,
                        data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": q},
                    )
                if resp.status_code == 200 and resp.text.strip() and not resp.text.lstrip().startswith("<"):
                    df_w0 = pd.read_csv(io.StringIO(resp.text))
                    if not df_w0.empty:
                        df_w0["_sep"] = np.hypot(
                            (df_w0["ra"] - ra0) * np.cos(np.deg2rad(dec0)) * 3600.0,
                            (df_w0["dec"] - dec0) * 3600.0,
                        )
                        r0 = df_w0.sort_values("_sep").iloc[0]
                        return key, {
                            "w1mpro": float(r0["w1mpro"]) if pd.notna(r0.get("w1mpro")) else np.nan,
                            "w2mpro": float(r0["w2mpro"]) if pd.notna(r0.get("w2mpro")) else np.nan,
                            "w3mpro": float(r0["w3mpro"]) if pd.notna(r0.get("w3mpro")) else np.nan,
                            "j_m_2mass": float(r0["j_m_2mass"]) if pd.notna(r0.get("j_m_2mass")) else np.nan,
                            "k_m_2mass": float(r0["k_m_2mass"]) if pd.notna(r0.get("k_m_2mass")) else np.nan,
                        }
            except Exception:
                pass
            return key, None

        with ThreadPoolExecutor(max_workers=8) as pool:
            for k, val in pool.map(_wise_one, target_dicts):
                if val is not None:
                    wise_map[k] = val
        p_wise.write_text(json.dumps(wise_map, indent=2), encoding="utf-8")
        print(f"  -> AllWISE matched {len(wise_map)}/{len(target_dicts)} targets.", flush=True)

    p_xp = cfg.processed_dir / "watchlist_delta_20261228_xp.json"
    if p_xp.exists():
        xp_store = json.loads(p_xp.read_text(encoding="utf-8"))
    else:
        print("  -> Fetching Gaia DR4 XP spectra...", flush=True)
        xp_store = fetch_xp_spectra_batch(df_cand, df_enr, cfg)
        p_xp.write_text(json.dumps(xp_store), encoding="utf-8")
        print(f"  -> XP spectra retrieved for {len(xp_store)}/{len(df_cand)} targets.", flush=True)

    print("[4/6] Downloading Fink LSST Science/Template/Difference FITS cutouts...", flush=True)
    cutouts_dir = cfg.raw_dir / "cutouts_delta_20261228"
    cutouts_dir.mkdir(parents=True, exist_ok=True)
    p_man = cfg.processed_dir / "watchlist_delta_20261228_cutouts.json"
    if p_man.exists() and len(json.loads(p_man.read_text(encoding="utf-8"))) >= len(df_cand) // 2:
        cutout_manifest = json.loads(p_man.read_text(encoding="utf-8"))
    else:
        cutout_manifest = {}

        def _dl_one(row_t: Any) -> tuple[str, dict[str, str] | None]:
            oid_s = str(int(row_t.diaObjectId))
            dsid_i = int(row_t.rep_diaSourceId)
            with FinkCutoutClient(cfg) as fink:
                paths = fink.download_triplet(dsid_i, cutouts_dir)
                if paths is None:
                    try:
                        f_src = fink.fetch_sources_for_object(oid_s)
                        if not f_src.empty and "diaSourceId" in f_src.columns:
                            neg_rows = f_src[f_src["psfFlux"] < 0] if "psfFlux" in f_src.columns else f_src
                            alt_id = int((neg_rows if not neg_rows.empty else f_src).iloc[0]["diaSourceId"])
                            paths = fink.download_triplet(alt_id, cutouts_dir)
                    except Exception:
                        paths = None
                if paths is not None:
                    return oid_s, {k: str(v.relative_to(cfg.raw_dir)) for k, v in paths.items()}
                return oid_s, None

        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [pool.submit(_dl_one, rt) for rt in df_cand.itertuples(index=False)]
            for fut in as_completed(futs):
                oid_k, p_dict = fut.result()
                if p_dict is not None:
                    cutout_manifest[oid_k] = p_dict
        p_man.write_text(json.dumps(cutout_manifest, indent=2), encoding="utf-8")
    print(f"  -> Cutout triplets available for {len(cutout_manifest)}/{len(df_cand)} candidates.", flush=True)

    print("[5/6] Running Murakawa/CCM89 light-curve modeling, XP vetting, and stamp card rendering...", flush=True)
    merged = df_cand.merge(df_enr, left_on="gaia_source_id", right_on="source_id", how="left", suffixes=("", "_dr4"))
    records: list[dict[str, Any]] = []

    for row_s in merged.to_dict(orient="records"):
        oid = int(row_s["diaObjectId"])
        oid_str = str(oid)
        wise_info = wise_map.get(oid_str, {})
        row_full = {**row_s, **wise_info}
        if pd.isna(row_full.get("phot_g_mean_mag")):
            row_full["phot_g_mean_mag"] = row_full.get("gaia_g_mag")
        if pd.isna(row_full.get("bp_rp")):
            row_full["bp_rp"] = row_full.get("gaia_bp_rp")
        if pd.isna(row_full.get("parallax")):
            row_full["parallax"] = row_full.get("gaia_parallax")

        sub_lc = df_lc[df_lc["diaObjectId"] == oid].copy()
        n_pos_lc = int((sub_lc["psfFlux"] > 3.0 * sub_lc["psfFluxErr"].fillna(50.0)).sum()) if not sub_lc.empty else 0
        has_rebound = False
        if not sub_lc.empty and len(sub_lc) >= 4:
            sub_sorted = sub_lc.sort_values("mjd")
            # Check if difference flux returns near zero or positive (> -0.05 * template) after deep negative visits
            min_idx = int(np.argmin(sub_sorted["psfFlux"].to_numpy(dtype=float)))
            if min_idx < len(sub_sorted) - 1:
                after_min = sub_sorted.iloc[min_idx + 1 :]
                if (after_min["psfFlux"] > 0).any():
                    has_rebound = True

        g_flux_ref = float(mag_to_njy(float(row_full.get("phot_g_mean_mag") or 17.5)))
        gspc_band_map = {
            "u": row_full.get("u_sdss_mag"),
            "g": row_full.get("g_sdss_mag"),
            "r": row_full.get("r_sdss_mag"),
            "i": row_full.get("i_sdss_mag"),
            "z": row_full.get("z_sdss_mag"),
        }
        prior_f0: dict[str, float] = {}
        tot_flux_list, tot_err_list, mjd_list, band_list = [], [], [], []

        for b_name, grp in sub_lc.groupby("band"):
            implied_tmpl = (grp["scienceFlux"] - grp["psfFlux"]).dropna()
            alert_tmpl = grp["templateFlux"].dropna()
            gspc_mag = gspc_band_map.get(str(b_name))
            gspc_flux = float(mag_to_njy(float(gspc_mag))) if (gspc_mag is not None and pd.notna(gspc_mag)) else 0.0

            if len(alert_tmpl) > 0 and float(np.median(alert_tmpl)) > 50.0:
                f_ref_b = max(float(np.median(alert_tmpl)), gspc_flux)
            elif len(implied_tmpl) > 0 and float(np.median(implied_tmpl)) > 50.0:
                f_ref_b = max(float(np.median(implied_tmpl)), gspc_flux)
            elif gspc_flux > 50.0:
                f_ref_b = gspc_flux
            else:
                f_ref_b = g_flux_ref
            prior_f0[str(b_name)] = f_ref_b

            sci_ok = grp["scienceFlux"].notna() & (grp["scienceFlux"] > -0.25 * f_ref_b)
            f_tot_b = np.where(sci_ok, grp["scienceFlux"].to_numpy(dtype=float), f_ref_b + grp["psfFlux"].to_numpy(dtype=float))
            f_tot_b = np.maximum(f_tot_b, 1.0)
            f_err_b = np.where(
                sci_ok & grp["scienceFluxErr"].notna(),
                grp["scienceFluxErr"].to_numpy(dtype=float),
                grp["psfFluxErr"].fillna(50.0).to_numpy(dtype=float),
            )
            mjd_list.append(grp["mjd"].to_numpy(dtype=float))
            tot_flux_list.append(f_tot_b)
            tot_err_list.append(np.maximum(f_err_b, 5.0))
            band_list.append(np.full(len(grp), str(b_name), dtype=object))

        if not mjd_list:
            continue

        mjd_arr = np.concatenate(mjd_list)
        flux_arr = np.concatenate(tot_flux_list)
        ferr_arr = np.concatenate(tot_err_list)
        b_arr = np.concatenate(band_list).astype(str)
        lc_fit = fit_candidate_lightcurve(
            mjd_arr,
            flux_arr,
            ferr_arr,
            b_arr,
            prior_f0_by_band_njy=prior_f0,
            rv_grid=cfg.modeling.rv_grid,
        )

        xp_entry = xp_store.get(oid_str)
        xp_wl = np.array(xp_entry["wavelength_nm"]) if xp_entry else None
        xp_fl = np.array(xp_entry["flux"]) if xp_entry else None
        xp_vet = evaluate_astrophysical_vetting(row_full, xp_wl, xp_fl)

        nbs = neighbors_map.get(oid_str, [])
        n_sif_nb = sum(1 for n in nbs if n.get("origin") == "SIF" and float(n.get("sep_arcsec", 99)) <= 2.0)
        n_close_nb = sum(1 for n in nbs if float(n.get("sep_arcsec", 99)) <= 1.5)

        stamp_diag_dict: dict[str, Any] = {
            "has_cutout_triplet": False,
            "is_dipole_or_ringing_suspect": bool(float(row_full.get("frac_dipole") or 0.0) > 0.3),
            "is_saturated_or_masked_core": bool(float(row_full.get("frac_sat_center") or 0.0) > 0.2),
            "pos_to_neg_lobe_ratio": np.nan,
            "diff_center_snr": np.nan,
            "card_png_path": "",
        }
        if oid_str in cutout_manifest:
            paths = cutout_manifest[oid_str]
            try:
                sci_img, sci_hdr = load_fits_cutout_bytes((cfg.raw_dir / paths["science"]).read_bytes())
                tmpl_img, tmpl_hdr = load_fits_cutout_bytes((cfg.raw_dir / paths["template"]).read_bytes())
                diff_img, diff_hdr = load_fits_cutout_bytes((cfg.raw_dir / paths["difference"]).read_bytes())
                target_ra = float(row_full.get("gaia_dr4_ra") or row_full["ra"])
                target_dec = float(row_full.get("gaia_dr4_dec") or row_full["dec"])
                sdiag = compute_stamp_diagnostics(sci_img, tmpl_img, diff_img, diff_hdr, target_ra, target_dec)
                card_path = cfg.stamps_dir / f"delta_20261228_{oid_str}.png"
                subtitle = (
                    f"Gaia DR4 {int(row_full['gaia_source_id'])} | G={float(row_full['phot_g_mean_mag']):.2f} | "
                    f"M_G~{xp_vet.absmag_g_est:.1f} | f_drop={lc_fit.f_drop_achrom:.2f} | {xp_vet.astrophysical_vetting_flag}"
                )
                render_vetting_card_png(
                    card_path,
                    f"diaObject {oid_str} (Delta #{int(row_full['delta_rank'])})",
                    subtitle,
                    sci_img,
                    tmpl_img,
                    diff_img,
                    (sci_hdr, tmpl_hdr, diff_hdr),
                    target_ra,
                    target_dec,
                    neighbors=nbs,
                    lc_data={
                        "mjd": mjd_arr,
                        "flux_njy": flux_arr,
                        "flux_err_njy": ferr_arr,
                        "band": b_arr,
                        "band_f0_njy": lc_fit.band_f0_njy,
                        "t0_mjd": lc_fit.t0_mjd,
                        "dt_days": lc_fit.dt_days,
                        "f_drop_achrom": lc_fit.f_drop_achrom,
                    },
                )
                stamp_diag_dict = {
                    "has_cutout_triplet": True,
                    **sdiag.to_dict(),
                    "card_png_path": str(card_path.relative_to(cfg.outputs_dir.parent)),
                }
            except Exception as exc:
                print(f"  [warn] Stamp render failed for {oid_str}: {exc}", flush=True)

        records.append(
            {
                **row_full,
                **lc_fit.to_dict(),
                **xp_vet.to_dict(),
                **stamp_diag_dict,
                "n_lc_epochs": int(len(mjd_arr)),
                "n_pos_forced_or_alert": n_pos_lc,
                "has_rebound_or_oscillation": has_rebound,
                "n_neighbors_1p5arcsec": n_close_nb,
                "n_sif_neighbors_2arcsec": n_sif_nb,
            }
        )

    df_mod = pd.DataFrame(records).sort_values("delta_rank").reset_index(drop=True)

    print("[6/6] Running Gemini multimodal vetting (`gemini-decision-1` + `gemini-4-hydrogen` on shortlisted targets)...", flush=True)
    vetter = GeminiFaderVetter(cfg)
    ckpt_path = cfg.processed_dir / "watchlist_delta_20261228_gemini_ckpt.jsonl"
    cached_vet: dict[str, dict[str, Any]] = {}
    if ckpt_path.exists():
        for ln in ckpt_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                obj = json.loads(ln)
                cached_vet[str(obj["dia_object_id"])] = obj

    vet_rows: list[dict[str, Any]] = []
    telem_by_oid: dict[str, tuple[dict[str, Any], Path]] = {}

    to_vet_items: list[tuple[str, Path, dict[str, Any]]] = []
    for r in df_mod.to_dict(orient="records"):
        oid_s = str(int(r["diaObjectId"]))
        if not bool(r.get("has_cutout_triplet")):
            continue
        card_path = cfg.outputs_dir.parent / str(r["card_png_path"])
        telemetry = {
            "diaObjectId": oid_s,
            "delta_rank": int(r["delta_rank"]),
            "in_mc_supergiant_watchlist": bool(r.get("in_mc_supergiant_watchlist")),
            "sql_cohort": r.get("sql_cohort"),
            "phot_g_mean_mag": round(float(r.get("phot_g_mean_mag") or 0.0), 3),
            "bp_rp": round(float(r.get("bp_rp") or 0.0), 3) if pd.notna(r.get("bp_rp")) else None,
            "absmag_g_est": r.get("absmag_g_est"),
            "implied_distance_kpc": r.get("implied_distance_kpc"),
            "parallax_corr_mas": r.get("parallax_corr_mas") if pd.notna(r.get("parallax_corr_mas")) else None,
            "f_drop_achrom": r.get("f_drop_achrom"),
            "dt_days": r.get("dt_days"),
            "r2_achrom": r.get("r2_achrom"),
            "n_lc_epochs": int(r.get("n_lc_epochs") or 0),
            "n_pos_forced_or_alert": int(r.get("n_pos_forced_or_alert") or 0),
            "has_rebound_or_oscillation": bool(r.get("has_rebound_or_oscillation")),
            "post_drop_slope_mag_per_100d": r.get("post_drop_slope_mag_per_100d"),
            "delta_bic_achrom_minus_dust": r.get("delta_bic_achrom_minus_dust"),
            "chromatic_color_excess_mag": r.get("chromatic_color_excess_mag"),
            "lc_preferred_mechanism": r.get("lc_preferred_mechanism"),
            "astrophysical_vetting_flag": r.get("astrophysical_vetting_flag"),
            "classifier_best_class_name": str(r.get("classifier_best_class_name") or ""),
            "classlabel_uca": str(r.get("classlabel_uca") or ""),
            "xp_spectral_class": r.get("xp_spectral_class"),
            "c2_swan_index": r.get("c2_swan_index"),
            "cn_red_index": r.get("cn_red_index"),
            "tio_705_index": r.get("tio_705_index"),
            "has_mid_ir_dust_shell": bool(r.get("has_mid_ir_dust_shell")),
            "frac_sat_center": round(float(r.get("frac_sat_center") or 0.0), 3),
            "frac_dipole": round(float(r.get("frac_dipole") or 0.0), 3),
            "pos_to_neg_lobe_ratio": r.get("pos_to_neg_lobe_ratio"),
            "diff_center_snr": r.get("diff_center_snr"),
            "n_neighbors_1p5arcsec": int(r.get("n_neighbors_1p5arcsec") or 0),
            "n_sif_neighbors_2arcsec": int(r.get("n_sif_neighbors_2arcsec") or 0),
        }
        telem_by_oid[oid_s] = (telemetry, card_path)
        if oid_s in cached_vet:
            vet_rows.append(cached_vet[oid_s])
        else:
            to_vet_items.append((oid_s, card_path, telemetry))

    def _run_vet_item(item: tuple[str, Path, dict[str, Any]]) -> dict[str, Any]:
        import time

        oid_k, cp, tel = item
        for attempt in range(1, 5):
            try:
                out = vetter.vet_candidate(oid_k, cp, tel, run_hydrogen_note=False)
                d = out.to_dict()
                d["class_probabilities"] = json.dumps(d["class_probabilities"])
                return d
            except Exception as exc:
                if ("429" in str(exc) or "RateLimit" in type(exc).__name__) and attempt < 4:
                    time.sleep(20.0 * attempt)
                    continue
                raise

    if to_vet_items:
        with ckpt_path.open("a", encoding="utf-8") as ckpt_f, ThreadPoolExecutor(max_workers=2) as pool:
            futs = [pool.submit(_run_vet_item, it) for it in to_vet_items]
            for done_n, fut in enumerate(as_completed(futs), start=1):
                res_row = fut.result()
                ckpt_f.write(json.dumps(res_row) + "\n")
                ckpt_f.flush()
                vet_rows.append(res_row)
                if done_n % 5 == 0 or done_n == len(to_vet_items):
                    print(f"  [vetted {done_n}/{len(to_vet_items)}] {res_row['dia_object_id']} -> {res_row['final_disposition']} (p_art={res_row['p_artifact']})", flush=True)

    # Generate gemini-4-hydrogen notes for top surviving non-artifact / non-contaminant candidates (up to 6)
    shortlisted = [
        r
        for r in vet_rows
        if r.get("final_disposition") in {"CANDIDATE_FAILED_SN_FOLLOWUP", "WATCHLIST_AMBIGUOUS_FADER", "CLASSIFY_DUST_ENSHROUDED_STAR"}
    ]
    shortlisted = sorted(shortlisted, key=lambda x: float(x.get("followup_priority_score") or 0.0), reverse=True)[:6]
    for r in shortlisted:
        oid_s = str(r["dia_object_id"])
        if not r.get("hydrogen_scientific_note") and oid_s in telem_by_oid:
            tel_d, c_path = telem_by_oid[oid_s]
            r["hydrogen_scientific_note"] = vetter.generate_hydrogen_note(
                c_path,
                tel_d,
                str(r["predicted_class"]),
                float(r["p_artifact"]),
                float(r["p_clean_monopolar_fade"]),
                float(r["followup_priority_score"]),
            )
            print(f"  [hydrogen dossier] {oid_s} synthesized.", flush=True)

    df_vet_only = pd.DataFrame(vet_rows)
    df_mod["diaObjectId_str"] = df_mod["diaObjectId"].astype("int64").astype(str)
    if not df_vet_only.empty:
        df_final = df_mod.merge(df_vet_only, left_on="diaObjectId_str", right_on="dia_object_id", how="left")
    else:
        df_final = df_mod.copy()
        df_final["final_disposition"] = ""

    def _fallback_disp(r: pd.Series) -> str:
        var_cls = _clean_str(r.get("classifier_best_class_name")) or _clean_str(r.get("phot_variable_best_class"))
        sp_esp = _clean_str(r.get("spectraltype_espels"))
        ew_ha = r.get("ew_espels_halpha")
        ew_val = float(ew_ha) if (ew_ha is not None and not pd.isna(ew_ha)) else 0.0

        if _clean_str(r.get("final_disposition")):
            disp_cur = _clean_str(r.get("final_disposition"))
            if disp_cur in {"CANDIDATE_FAILED_SN_FOLLOWUP", "WATCHLIST_AMBIGUOUS_FADER"}:
                if var_cls:
                    return "REJECT_STELLAR_CONTAMINANT"
                if bool(r.get("has_rebound_or_oscillation")) and int(r.get("n_pos_forced_or_alert") or 0) >= 2:
                    return "REJECT_STELLAR_CONTAMINANT"
                # Known Gaia DR4 variable hot B star with H-alpha emission & redder-deeper (z > i) free-free disk fade:
                # keep on WATCHLIST_AMBIGUOUS_FADER rather than confirmed bolometric collapse
                if sp_esp == "B" and ew_val < -0.25 and _clean_str(r.get("phot_variable_flag")) == "VARIABLE":
                    return "WATCHLIST_AMBIGUOUS_FADER"
            if disp_cur == "CLASSIFY_DUST_ENSHROUDED_STAR" and _clean_str(r.get("astrophysical_vetting_flag")) == "REJECT_FOREGROUND":
                if float(r.get("probability_lmc") or 0.0) >= 0.5:
                    return "WATCHLIST_AMBIGUOUS_FADER"
                return "REJECT_STELLAR_CONTAMINANT"
            return disp_cur
        if bool(r.get("is_saturated_or_masked_core")) or bool(r.get("is_dipole_or_ringing_suspect")):
            return "REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT"
        af = _clean_str(r.get("astrophysical_vetting_flag"))
        if af == "REJECT_RCB_CARBON" or _clean_str(r.get("lc_preferred_mechanism")) == "chromatic_dust_obscuration":
            return "CLASSIFY_DUST_ENSHROUDED_STAR"
        if af in {"REJECT_ECLIPSING", "REJECT_LPV_AGB", "REJECT_FOREGROUND"} or var_cls:
            return "REJECT_STELLAR_CONTAMINANT"
        return "WATCHLIST_AMBIGUOUS_FADER"

    df_final["final_disposition"] = df_final.apply(_fallback_disp, axis=1)

    # Archival WISE/NEOWISE + NOIRLab DECam NSC follow-up on any surviving CANDIDATE / WATCHLIST_AMBIGUOUS / MC supergiant
    surv_mask = (
        df_final["final_disposition"].isin(["CANDIDATE_FAILED_SN_FOLLOWUP", "WATCHLIST_AMBIGUOUS_FADER", "CLASSIFY_DUST_ENSHROUDED_STAR"])
        | (df_final["in_mc_supergiant_watchlist"] == True)  # noqa: E712
    )
    surv_df = df_final[surv_mask].head(10)
    archival_notes: dict[str, str] = {}
    archival_summaries: list[dict[str, Any]] = []
    prev_sum_path = cfg.outputs_dir / "watchlist_delta_20261228_summary.json"
    cached_arch_by_oid: dict[str, dict[str, Any]] = {}
    if prev_sum_path.exists():
        try:
            for item in json.loads(prev_sum_path.read_text(encoding="utf-8")).get("archival_summaries", []):
                cached_arch_by_oid[str(item.get("diaObjectId"))] = item
        except Exception:
            pass

    if not surv_df.empty:
        print(f"[6b/6] Querying 14-yr WISE/NEOWISE + NOIRLab NSC DR2 DECam archival baselines for {len(surv_df)} shortlisted targets...", flush=True)

        def _arch_one(srow_d: dict[str, Any]) -> tuple[str, str, dict[str, Any] | None]:
            oid_s = str(int(srow_d["diaObjectId"]))
            if oid_s in cached_arch_by_oid:
                asum = cached_arch_by_oid[oid_s]
                return oid_s, f"WISE_exp={asum.get('n_wise_single_exposures', 0)}, DECam_NSC={asum.get('n_nsc_epochs', 0)}; {asum.get('archival_classification', '')}", asum
            ra0, dec0 = float(srow_d["ra"]), float(srow_d["dec"])
            try:
                df_w = fetch_wise_neowise_timeseries(oid_s, ra0, dec0)
                df_n = fetch_noirlab_nsc_lightcurve(oid_s, ra0, dec0)
                parts = [p for p in (df_w, df_n) if not p.empty]
                df_a = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
                df_ws = bin_wise_seasons(df_w) if not df_w.empty else pd.DataFrame()
                asum = analyze_archival_baseline(oid_s, df_a, df_ws, df_lc, srow_d)
                return oid_s, f"WISE_exp={len(df_w)}, DECam_NSC={len(df_n)}; {asum.get('archival_classification', '')}", asum
            except Exception as exc:
                return oid_s, f"archival_lookup_error: {type(exc).__name__}", None

        with ThreadPoolExecutor(max_workers=5) as pool:
            for oid_k, note_s, asum_d in pool.map(_arch_one, surv_df.to_dict(orient="records")):
                archival_notes[oid_k] = note_s
                if asum_d is not None:
                    archival_summaries.append(asum_d)

    df_final["archival_followup"] = df_final["diaObjectId_str"].map(lambda k: archival_notes.get(k, ""))
    df_final["vetting_note"] = [build_concise_vetting_note(r) for r in df_final.to_dict(orient="records")]

    for col in ("bands_present", "band_f_drops", "band_f0_njy", "cutout_shape"):
        if col in df_final.columns:
            df_final[col] = df_final[col].apply(lambda v: json.dumps(v) if isinstance(v, (dict, list)) else str(v))

    df_final.to_parquet(cfg.processed_dir / "watchlist_delta_20261228_modeled.parquet", index=False)
    df_final.to_csv(cfg.outputs_dir / "watchlist_delta_20261228_vetted.csv", index=False)
    (cfg.outputs_dir / "watchlist_delta_20261228_vetted.json").write_text(
        json.dumps(df_final.replace({np.nan: None}).to_dict(orient="records"), indent=2),
        encoding="utf-8",
    )

    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    summary = {
        "n_total_delta_candidates": int(len(df_final)),
        "n_original_limit25": int((~df_final["was_truncated_at_limit25"]).sum()),
        "n_recovered_truncated_26_to_37": int(df_final["was_truncated_at_limit25"].sum()),
        "n_in_mc_supergiant_watchlist": int(df_final["in_mc_supergiant_watchlist"].sum()),
        "n_in_sif_mc_bar": int(df_final["in_sif_mc_bar"].sum()),
        "n_in_southern_disk_supergiants": int(df_final["in_southern_disk_supergiants"].sum()),
        "n_in_magellanic_unwise_audit": int(df_final["in_magellanic_unwise_audit"].sum()),
        "n_cutout_triplets": int(df_final["has_cutout_triplet"].sum()),
        "disposition_counts": df_final["final_disposition"].value_counts().to_dict(),
        "astrophysical_flag_counts": df_final["astrophysical_vetting_flag"].value_counts().to_dict(),
        "gaia_vari_class_counts": df_final["classifier_best_class_name"].fillna("UNCATALOGED").replace("", "UNCATALOGED").value_counts().to_dict(),
        "archival_summaries": archival_summaries,
        "data_footprint_mb": fp["total_mb"],
        "footprint_limit_mb": fp["limit_mb"],
        "within_budget": fp["within_budget"],
    }
    (cfg.outputs_dir / "watchlist_delta_20261228_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
