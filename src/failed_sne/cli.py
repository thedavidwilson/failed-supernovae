"""CLI entrypoint for `failed-sne` end-to-end execution."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import numpy as np
import pandas as pd
import typer
from rich.console import Console

from failed_sne.archival_baseline import (
    analyze_archival_baseline,
    bin_wise_seasons,
    fetch_noirlab_nsc_lightcurve,
    fetch_wise_neowise_timeseries,
    fetch_ztf_lightcurve,
)
from failed_sne.completeness import (
    compute_completeness_corrected_rates,
    extract_empirical_cadences,
    run_injection_recovery_grid,
)
from failed_sne.config import check_footprint_mb, load_config
from failed_sne.gemini_vetting import GeminiFaderVetter
from failed_sne.io_gaia import (
    enrich_candidates_with_gaia_dr4,
    extract_magellanic_supergiant_watchlist,
    extract_southern_disk_supergiants,
    fetch_allwise_ir_photometry,
    fetch_local_gaia_and_sif_neighbors,
    fetch_xp_spectra_batch,
)
from failed_sne.io_rubin import (
    FinkCutoutClient,
    fetch_rubin_healpix9_coverage,
    query_pitt_google_faders,
)
from failed_sne.lightcurve_models import (
    compute_poisson_rate_limits,
    fit_candidate_lightcurve,
    mag_to_njy,
)
from failed_sne.m31_m33 import (
    audit_m31_2014_ds1_benchmark,
    audit_m31_2014_ds1_unwise_coadd,
    audit_m31_m33_survival,
    audit_m31_m33_unwise_coadd_survival,
    extract_m31_m33_supergiants,
)
from failed_sne.model_router import ModelRouter
from failed_sne.plotting import (
    plot_archival_16yr_baselines,
    plot_dust_vs_achromatic_plane,
    plot_gaia_cmd_faders,
    plot_injection_recovery_completeness,
    plot_m31_m33_supergiant_audit,
    plot_magellanic_unwise_coadd_audit,
    plot_pre_template_blindspot_audit,
    plot_roman_lmc_nir_audit,
    plot_sky_footprint_and_progenitors,
    plot_xp_molecular_diagnostics,
)
from failed_sne.pre_template_audit import (
    audit_neowise_bolometric_survival,
    query_rubin_template_deficits,
    select_bolometric_supergiant_cohort,
)
from failed_sne.roman_nir_audit import run_roman_lmc_crowded_bar_audit
from failed_sne.stamps import (
    compute_stamp_diagnostics,
    load_fits_cutout_bytes,
    render_vetting_card_png,
)
from failed_sne.watcher import run_watchlist_delta
from failed_sne.xp_vetting import evaluate_astrophysical_vetting

app = typer.Typer(help="Gaia DR4 x Rubin LSST Failed Supernovae Search Pipeline.")
console = Console()


@app.command("extract-gaia")
def cmd_extract_gaia(overwrite: bool = False) -> None:
    """Step 3: Extract Gaia DR4 Magellanic Cloud & Southern Sky/Disk luminous supergiants + SIF."""
    cfg = load_config()
    p_mc = cfg.raw_dir / "gaia_dr4_magellanic_supergiants.parquet"
    p_sif_mc = cfg.raw_dir / "gaia_dr4_sif_magellanic_bright.parquet"
    if overwrite or not (p_mc.exists() and p_sif_mc.exists()):
        console.print("[bold cyan]Querying ESA Gaia DR4 LMC/SMC supergiant watchlist + SIF crowded_field_source...[/]")
        df_mc, df_sif_mc = extract_magellanic_supergiant_watchlist(cfg)
        df_mc.to_parquet(p_mc, index=False)
        df_sif_mc.to_parquet(p_sif_mc, index=False)
    else:
        console.print("[green]Loaded cached Magellanic supergiant + SIF catalogs from data/raw/.[/]")
        df_mc = pd.read_parquet(p_mc)
        df_sif_mc = pd.read_parquet(p_sif_mc)

    p_disk = cfg.raw_dir / "gaia_dr4_southern_disk_supergiants.parquet"
    p_sif_b = cfg.raw_dir / "gaia_dr4_sif_bulge_bright.parquet"
    if overwrite or not p_disk.exists():
        console.print("[bold cyan]Querying ESA Gaia DR4 Southern Disk/Bulge supergiants + Baade's Window/SGR I SIF...[/]")
        need_sif = overwrite or not p_sif_b.exists()
        df_disk, df_sif_new = extract_southern_disk_supergiants(cfg, include_sif_bulge=need_sif)
        df_disk.to_parquet(p_disk, index=False)
        if need_sif:
            df_sif_new.to_parquet(p_sif_b, index=False)
            df_sif_bulge = df_sif_new
        else:
            df_sif_bulge = pd.read_parquet(p_sif_b)
    else:
        df_disk = pd.read_parquet(p_disk)
        df_sif_bulge = pd.read_parquet(p_sif_b)

    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    summary = {
        "n_magellanic_supergiants": int(len(df_mc)),
        "n_lmc_supergiants": int((df_mc["host_system"] == "LMC").sum()) if not df_mc.empty else 0,
        "n_smc_supergiants": int((df_mc["host_system"] == "SMC").sum()) if not df_mc.empty else 0,
        "n_magellanic_known_rcb": int((df_mc["prob_rcb"].fillna(0) >= 0.25).sum()) if not df_mc.empty else 0,
        "n_magellanic_known_ecl": int((df_mc["prob_ecl"].fillna(0) >= 0.35).sum()) if not df_mc.empty else 0,
        "n_sif_magellanic_bright": int(len(df_sif_mc)),
        "n_sif_magellanic_unmatched_new": int((~df_sif_mc["matched"].astype(bool)).sum()) if not df_sif_mc.empty else 0,
        "n_southern_disk_supergiants": int(len(df_disk)),
        "n_sif_bulge_bright": int(len(df_sif_bulge)),
        "data_footprint_mb": fp["total_mb"],
    }
    (cfg.processed_dir / "gaia_extraction_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    console.print_json(data=summary)


@app.command("crossmatch-rubin")
def cmd_crossmatch_rubin(top_n: int = 48, max_cutouts: int = 42) -> None:
    """Step 4: Map Rubin HEALPix-9 coverage, pre-filter BigQuery negative-flux faders, and fetch Fink cutouts."""
    cfg = load_config()
    p_hp = cfg.raw_dir / "rubin_healpix9_coverage.parquet"
    p_prev_sum = cfg.processed_dir / "rubin_crossmatch_summary.json"
    if p_hp.exists() and p_prev_sum.exists():
        console.print("[green]Loaded cached Rubin HEALPix-9 coverage map.[/]")
        df_hp = pd.read_parquet(p_hp)
        prev = json.loads(p_prev_sum.read_text(encoding="utf-8"))
        hp_summary = {k: prev[k] for k in prev if k in {
            "n_healpix9_pixels", "active_area_deg2", "total_alerts", "total_neg_alerts",
            "mjd_global_min", "mjd_global_max", "min_dec_deg", "max_dec_deg",
            "healpix9_unit_check_exact", "n_rubin_xmatch_distant_g17",
            "n_rubin_xmatch_distant_g155", "n_rubin_xmatch_red_supergiant_locus", "bytes_scanned",
        }}
    else:
        console.print("[bold cyan]Mapping Pitt-Google BigQuery Rubin HEALPix-9 sky coverage...[/]")
        df_hp, hp_summary = fetch_rubin_healpix9_coverage(cfg)
        df_hp.to_parquet(p_hp, index=False)

    # Cross-check forward overlap of Gaia DR4 supergiant cohorts with active Rubin HEALPix-9 pixels
    active_hp = set(df_hp["healpix9"].astype(int).tolist())
    df_mc = pd.read_parquet(cfg.raw_dir / "gaia_dr4_magellanic_supergiants.parquet")
    df_disk = pd.read_parquet(cfg.raw_dir / "gaia_dr4_southern_disk_supergiants.parquet")
    df_sif_b = pd.read_parquet(cfg.raw_dir / "gaia_dr4_sif_bulge_bright.parquet")

    hp_summary["n_mc_supergiants_in_active_rubin_hp9"] = int(df_mc["healpix9"].isin(active_hp).sum()) if not df_mc.empty else 0
    hp_summary["n_disk_supergiants_in_active_rubin_hp9"] = int(df_disk["healpix9"].isin(active_hp).sum()) if not df_disk.empty else 0
    hp_summary["n_sif_bulge_in_active_rubin_hp9"] = int(df_sif_b["healpix9"].isin(active_hp).sum()) if not df_sif_b.empty else 0

    p_cand = cfg.raw_dir / "rubin_fader_candidates_raw.parquet"
    p_lc = cfg.raw_dir / "rubin_fader_lightcurves_raw.parquet"
    if p_cand.exists() and p_lc.exists() and len(pd.read_parquet(p_cand)) > 0:
        console.print("[green]Loaded cached BigQuery fader candidates & multi-band light curves.[/]")
        df_cand = pd.read_parquet(p_cand)
        df_lc = pd.read_parquet(p_lc)
        bq_stats = {"bytes_cand": 0, "bytes_lc": 0, "n_candidates": int(len(df_cand)), "n_lc_rows": int(len(df_lc))}
    else:
        console.print("[bold cyan]Running server-side Pitt-Google BigQuery SQL fader pre-filter...[/]")
        df_cand, df_lc, bq_stats = query_pitt_google_faders(cfg, top_n=top_n)
        df_cand.to_parquet(p_cand, index=False)
        df_lc.to_parquet(p_lc, index=False)

    console.print(f"[bold cyan]Enriching {len(df_cand)} faders with Gaia DR4 AP/UCA/Variability, SIF neighbors, XP spectra & AllWISE...[/]")
    sids = df_cand["gaia_source_id"].dropna().astype("int64").tolist()
    p_enr = cfg.raw_dir / "fader_gaia_dr4_enrichment.parquet"
    if p_enr.exists():
        df_gaia_enr = pd.read_parquet(p_enr)
        if "neuron_uca_id" not in df_gaia_enr.columns and len(sids) > 0:
            from failed_sne.io_gaia import query_by_source_ids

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
                    df_gaia_enr = df_gaia_enr.merge(df_apc.drop_duplicates("source_id"), on="source_id", how="left")
                    df_gaia_enr.to_parquet(p_enr, index=False)
            except Exception as exc:
                console.print(f"[yellow]Optional ap_class lookup skipped ({exc}); keeping cached 10-table DR4 enrichment.[/]")
    else:
        df_gaia_enr = enrich_candidates_with_gaia_dr4(sids, cfg)
        df_gaia_enr.to_parquet(p_enr, index=False)

    target_dicts = [
        {"diaObjectId": int(r.diaObjectId), "ra": float(r.ra), "dec": float(r.dec), "source_id": int(r.gaia_source_id)}
        for r in df_cand.itertuples(index=False)
    ]
    p_nb = cfg.processed_dir / "fader_neighbors_sif.json"
    if p_nb.exists() and p_nb.stat().st_size > 10:
        neighbors_map = json.loads(p_nb.read_text(encoding="utf-8"))
    else:
        neighbors_map = fetch_local_gaia_and_sif_neighbors(target_dicts, cfg, radius_arcsec=4.5)
        p_nb.write_text(json.dumps(neighbors_map, indent=2), encoding="utf-8")

    p_wise = cfg.processed_dir / "fader_allwise_ir.json"
    if p_wise.exists() and p_wise.stat().st_size > 10:
        wise_map = json.loads(p_wise.read_text(encoding="utf-8"))
    else:
        wise_map = fetch_allwise_ir_photometry(target_dicts, radius_arcsec=2.5)
        p_wise.write_text(json.dumps(wise_map, indent=2), encoding="utf-8")

    xp_store = fetch_xp_spectra_batch(df_cand, df_gaia_enr, cfg)
    (cfg.processed_dir / "fader_xp_spectra.json").write_text(json.dumps(xp_store), encoding="utf-8")

    # Download 45x45 FITS Science/Template/Difference cutouts concurrently from Fink LSST
    cutouts_dir = cfg.raw_dir / "cutouts"
    cutout_manifest: dict[str, dict[str, str]] = {}
    console.print(f"[bold cyan]Downloading Fink LSST Science/Template/Difference FITS cutouts (up to {max_cutouts})...[/]")

    def _dl_one(row_tuple: Any) -> tuple[str, dict[str, str] | None]:
        oid_s = str(int(row_tuple.diaObjectId))
        dsid_i = int(row_tuple.rep_diaSourceId)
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

    rows_list = list(df_cand.head(max_cutouts).itertuples(index=False))
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_dl_one, rt) for rt in rows_list]
        for fut in as_completed(futs):
            oid_k, p_dict = fut.result()
            if p_dict is not None:
                cutout_manifest[oid_k] = p_dict

    (cfg.processed_dir / "cutout_manifest.json").write_text(json.dumps(cutout_manifest, indent=2), encoding="utf-8")
    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    crossmatch_summary = {
        **hp_summary,
        **bq_stats,
        "n_gaia_dr4_enriched": int(len(df_gaia_enr)),
        "n_xp_spectra_downloaded": len(xp_store),
        "n_allwise_matched": len(wise_map),
        "n_cutout_triplets_downloaded": len(cutout_manifest),
        "data_footprint_mb": fp["total_mb"],
    }
    (cfg.processed_dir / "rubin_crossmatch_summary.json").write_text(json.dumps(crossmatch_summary, indent=2), encoding="utf-8")
    console.print_json(data=crossmatch_summary)


@app.command("model-candidates")
def cmd_model_candidates() -> None:
    """Step 5: Run piecewise fading vs. CCM89 chromatic dust modeling, Gaia XP vetting, and stamp rendering."""
    cfg = load_config()
    df_cand = pd.read_parquet(cfg.raw_dir / "rubin_fader_candidates_raw.parquet")
    df_lc = pd.read_parquet(cfg.raw_dir / "rubin_fader_lightcurves_raw.parquet")
    df_enr = pd.read_parquet(cfg.raw_dir / "fader_gaia_dr4_enrichment.parquet")
    neighbors_map = json.loads((cfg.processed_dir / "fader_neighbors_sif.json").read_text(encoding="utf-8"))
    wise_map = json.loads((cfg.processed_dir / "fader_allwise_ir.json").read_text(encoding="utf-8"))
    xp_store = json.loads((cfg.processed_dir / "fader_xp_spectra.json").read_text(encoding="utf-8"))
    cutout_manifest = json.loads((cfg.processed_dir / "cutout_manifest.json").read_text(encoding="utf-8"))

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

        # 1. Reconstruct positive total flux light curve per band
        sub_lc = df_lc[df_lc["diaObjectId"] == oid].copy()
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
            # Reference template flux in this band: prefer Rubin templateFlux or scienceFlux - psfFlux,
            # and also cross-check Gaia DR4 XP synthetic_photometry_gspc pre-2020 baseline!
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

            # Use direct `scienceFlux` when finite and non-corrupted; otherwise `f_ref_b + psfFlux`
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

        if mjd_list:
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
        else:
            continue

        # 2. Gaia DR4 parallax + XP + WISE vetting
        xp_entry = xp_store.get(oid_str)
        xp_wl = np.array(xp_entry["wavelength_nm"]) if xp_entry else None
        xp_fl = np.array(xp_entry["flux"]) if xp_entry else None
        xp_vet = evaluate_astrophysical_vetting(row_full, xp_wl, xp_fl)

        # 3. FITS cutout diagnostics & 4-panel PNG card rendering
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
                card_path = cfg.stamps_dir / f"cand_{oid_str}.png"
                subtitle = (
                    f"Gaia DR4 {int(row_full['gaia_source_id'])} | G={float(row_full['phot_g_mean_mag']):.2f} | "
                    f"M_G~{xp_vet.absmag_g_est:.1f} | f_drop={lc_fit.f_drop_achrom:.2f} | {xp_vet.astrophysical_vetting_flag}"
                )
                render_vetting_card_png(
                    card_path,
                    f"diaObject {oid_str}",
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
                console.print(f"[yellow]Warning rendering stamp for {oid_str}: {exc}[/]")

        rec = {
            **row_full,
            **lc_fit.to_dict(),
            **xp_vet.to_dict(),
            **stamp_diag_dict,
            "n_neighbors_1p5arcsec": n_close_nb,
            "n_sif_neighbors_2arcsec": n_sif_nb,
        }
        records.append(rec)

    df_modeled = pd.DataFrame(records)
    # Serialize dict/list columns cleanly to JSON strings for Parquet compatibility
    for col in ("bands_present", "band_f_drops", "band_f0_njy", "cutout_shape"):
        if col in df_modeled.columns:
            df_modeled[col] = df_modeled[col].apply(lambda v: json.dumps(v) if isinstance(v, (dict, list)) else str(v))

    df_modeled.to_parquet(cfg.processed_dir / "fader_candidates_modeled.parquet", index=False)

    # Compute Bayesian Poisson exposure & rate upper limit on active Rubin evolved luminous progenitors
    xmatch_sum = json.loads((cfg.processed_dir / "rubin_crossmatch_summary.json").read_text(encoding="utf-8"))
    n_luminous_g155 = max(int(xmatch_sum.get("n_rubin_xmatch_distant_g155", 0)), 1)
    n_red_locus = max(int(xmatch_sum.get("n_rubin_xmatch_red_supergiant_locus", 0)), 1)
    rubin_span_yr = (float(xmatch_sum.get("mjd_global_max", 61376.1)) - float(xmatch_sum.get("mjd_global_min", 60973.1))) / 365.25
    rate_within_rubin_g155 = compute_poisson_rate_limits(0, n_luminous_g155, baseline_years=rubin_span_yr)
    rate_gaia_to_rubin_g155 = compute_poisson_rate_limits(0, n_luminous_g155, baseline_years=6.8)
    rate_gaia_to_rubin_red_locus = compute_poisson_rate_limits(0, n_red_locus, baseline_years=6.8)
    modeling_summary = {
        "n_modeled_candidates": int(len(df_modeled)),
        "mechanism_counts": df_modeled["lc_preferred_mechanism"].value_counts().to_dict() if not df_modeled.empty else {},
        "astrophysical_flag_counts": df_modeled["astrophysical_vetting_flag"].value_counts().to_dict() if not df_modeled.empty else {},
        "n_cards_rendered": int(df_modeled["has_cutout_triplet"].sum()) if not df_modeled.empty else 0,
        "rate_limits_within_rubin_luminous_g155": rate_within_rubin_g155,
        "rate_limits_gaia_to_rubin_luminous_g155": rate_gaia_to_rubin_g155,
        "rate_limits_gaia_to_rubin_red_supergiant_locus": rate_gaia_to_rubin_red_locus,
    }
    (cfg.processed_dir / "modeling_summary.json").write_text(json.dumps(modeling_summary, indent=2), encoding="utf-8")
    console.print_json(data=modeling_summary)


@app.command("vet-gemini")
def cmd_vet_gemini(max_hydrogen_notes: int = 6) -> None:
    """Step 6a: Multimodal stamp & candidate vetting with `gemini-decision-1` + `gemini-4-hydrogen`."""
    cfg = load_config()
    df_mod = pd.read_parquet(cfg.processed_dir / "fader_candidates_modeled.parquet")
    vetter = GeminiFaderVetter(cfg)

    with_cards = df_mod[df_mod["has_cutout_triplet"] == True].copy()  # noqa: E712
    # Prioritize constant-baseline & clean/ambiguous giants first so they receive gemini-4-hydrogen dossiers,
    # alongside top dust-obscured, eclipsing, and bright/saturated control exemplars
    priority_order = {
        "PASS_SUPERGIANT": 0,
        "AMBIGUOUS_GIANT": 1,
        "REJECT_RCB_CARBON": 2,
        "REJECT_LPV_AGB": 3,
        "REJECT_ECLIPSING": 4,
        "REJECT_FOREGROUND": 5,
    }
    with_cards["_sort_key"] = with_cards["astrophysical_vetting_flag"].map(lambda x: priority_order.get(str(x), 9))
    with_cards["_const_prio"] = np.where(with_cards["sql_cohort"] == "CONSTANT_BASELINE_FADER", 0, 1)
    with_cards = with_cards.sort_values(["_const_prio", "_sort_key", "f_drop_achrom"], ascending=[True, True, False]).head(
        cfg.gemini.max_candidates_to_vet
    )

    records_list = with_cards.to_dict(orient="records")
    # Select top `max_hydrogen_notes` indices spanning constant-baseline, ambiguous giants, LPV/dust, and saturated controls
    note_oids: set[str] = {"170446321154524441", "170455190843950218", "170648686113587486", "170587106595307841", "170591519885492353", "170507922954519579"}

    def _vet_one(item: tuple[int, dict[str, Any]]) -> dict[str, Any]:
        idx, row = item
        oid_str = str(int(row["diaObjectId"]))
        card_path = cfg.outputs_dir.parent / str(row["card_png_path"])
        telemetry = {
            "diaObjectId": oid_str,
            "sql_cohort": row.get("sql_cohort"),
            "phot_g_mean_mag": round(float(row.get("phot_g_mean_mag") or 0.0), 3),
            "bp_rp": round(float(row.get("bp_rp") or 0.0), 3) if pd.notna(row.get("bp_rp")) else None,
            "absmag_g_est": row.get("absmag_g_est"),
            "implied_distance_kpc": row.get("implied_distance_kpc"),
            "parallax_corr_mas": row.get("parallax_corr_mas") if pd.notna(row.get("parallax_corr_mas")) else None,
            "f_drop_achrom": row.get("f_drop_achrom"),
            "dt_days": row.get("dt_days"),
            "r2_achrom": row.get("r2_achrom"),
            "post_drop_slope_mag_per_100d": row.get("post_drop_slope_mag_per_100d"),
            "delta_bic_achrom_minus_dust": row.get("delta_bic_achrom_minus_dust"),
            "chromatic_color_excess_mag": row.get("chromatic_color_excess_mag"),
            "lc_preferred_mechanism": row.get("lc_preferred_mechanism"),
            "astrophysical_vetting_flag": row.get("astrophysical_vetting_flag"),
            "classifier_best_class_name": str(row.get("classifier_best_class_name") or ""),
            "classlabel_uca": str(row.get("classlabel_uca") or ""),
            "xp_spectral_class": row.get("xp_spectral_class"),
            "c2_swan_index": row.get("c2_swan_index"),
            "cn_red_index": row.get("cn_red_index"),
            "tio_705_index": row.get("tio_705_index"),
            "has_mid_ir_dust_shell": bool(row.get("has_mid_ir_dust_shell")),
            "frac_sat_center": round(float(row.get("frac_sat_center") or 0.0), 3),
            "frac_dipole": round(float(row.get("frac_dipole") or 0.0), 3),
            "pos_to_neg_lobe_ratio": row.get("pos_to_neg_lobe_ratio"),
            "diff_center_snr": row.get("diff_center_snr"),
            "n_neighbors_1p5arcsec": int(row.get("n_neighbors_1p5arcsec") or 0),
            "n_sif_neighbors_2arcsec": int(row.get("n_sif_neighbors_2arcsec") or 0),
        }
        out = vetter.vet_candidate(oid_str, card_path, telemetry, run_hydrogen_note=False)
        d_out = out.to_dict()
        d_out["class_probabilities"] = json.dumps(d_out["class_probabilities"])
        return d_out, telemetry, card_path

    ckpt_path = cfg.processed_dir / "gemini_checkpoints.jsonl"
    cached_vet: dict[str, dict[str, Any]] = {}
    if ckpt_path.exists():
        for ln in ckpt_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                obj = json.loads(ln)
                cached_vet[str(obj["dia_object_id"])] = obj

    vet_spec = vetter.router.spec_for_stage("stamp_vetting")
    dos_spec = vetter.router.spec_for_stage("candidate_dossier")
    print(
        f"Phase A [stage=stamp_vetting -> tier={vetter.router.tier_for_stage('stamp_vetting')} ({vet_spec.model}, {vet_spec.api_version})]: "
        f"Vetting all {len(records_list)} candidates...",
        flush=True,
    )
    vet_rows: list[dict[str, Any]] = []
    telem_by_oid: dict[str, tuple[dict[str, Any], Any]] = {}
    with ckpt_path.open("a", encoding="utf-8") as ckpt_f:
        for done_i, r in enumerate(records_list, start=1):
            oid_s = str(int(r["diaObjectId"]))
            if oid_s in cached_vet:
                res_row = cached_vet[oid_s]
            else:
                res_row, tel_d, c_path = _vet_one((done_i, r))
                telem_by_oid[oid_s] = (tel_d, c_path)
                ckpt_f.write(json.dumps(res_row) + "\n")
                ckpt_f.flush()
            vet_rows.append(res_row)
            if done_i % 5 == 0 or done_i == len(records_list):
                print(f"  [{done_i}/{len(records_list)}] {oid_s} -> {res_row['final_disposition']} (p_art={res_row['p_artifact']})", flush=True)

    print(
        f"Phase B [stage=candidate_dossier -> tier={vetter.router.tier_for_stage('candidate_dossier')} ({dos_spec.model})]: "
        f"Synthesizing {len(note_oids)} shortlisted dossiers...",
        flush=True,
    )
    for res_row in vet_rows:
        oid_s = str(res_row["dia_object_id"])
        if oid_s in note_oids and not res_row.get("hydrogen_scientific_note"):
            if oid_s not in telem_by_oid:
                match_r = next(x for x in records_list if str(int(x["diaObjectId"])) == oid_s)
                _, tel_d, c_path = _vet_one((0, match_r))
            else:
                tel_d, c_path = telem_by_oid[oid_s]
            res_row["hydrogen_scientific_note"] = vetter.generate_hydrogen_note(
                c_path,
                tel_d,
                str(res_row["predicted_class"]),
                float(res_row["p_artifact"]),
                float(res_row["p_clean_monopolar_fade"]),
                float(res_row["followup_priority_score"]),
            )
            print(f"  [dossier] {oid_s} complete.", flush=True)
    notes_used = sum(1 for r in vet_rows if r.get("hydrogen_scientific_note") and not str(r.get("hydrogen_scientific_note")).startswith("[Note unavailable"))

    df_vet_only = pd.DataFrame(vet_rows)
    df_mod["diaObjectId_str"] = df_mod["diaObjectId"].astype("int64").astype(str)
    if not df_vet_only.empty:
        df_final = df_mod.merge(df_vet_only, left_on="diaObjectId_str", right_on="dia_object_id", how="left")
    else:
        df_final = df_mod.copy()
        df_final["final_disposition"] = "UNVETTED"
        df_final["p_artifact"] = np.nan

    # Fill fallback disposition for rows beyond max_candidates_to_vet
    def _fallback_disp(r: pd.Series) -> str:
        if pd.notna(r.get("final_disposition")) and str(r.get("final_disposition")) != "":
            return str(r["final_disposition"])
        if bool(r.get("is_saturated_or_masked_core")) or bool(r.get("is_dipole_or_ringing_suspect")):
            return "REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT"
        af = str(r.get("astrophysical_vetting_flag"))
        if af == "REJECT_RCB_CARBON" or str(r.get("lc_preferred_mechanism")) == "chromatic_dust_obscuration":
            return "CLASSIFY_DUST_ENSHROUDED_STAR"
        if af in {"REJECT_ECLIPSING", "REJECT_LPV_AGB", "REJECT_FOREGROUND"}:
            return "REJECT_STELLAR_CONTAMINANT"
        return "WATCHLIST_AMBIGUOUS_FADER"

    df_final["final_disposition"] = df_final.apply(_fallback_disp, axis=1)
    df_final.to_parquet(cfg.processed_dir / "fader_candidates_vetted.parquet", index=False)
    df_final.to_csv(cfg.outputs_dir / "vetted_fader_candidates.csv", index=False)
    (cfg.outputs_dir / "vetted_fader_candidates.json").write_text(
        json.dumps(df_final.replace({np.nan: None}).to_dict(orient="records"), indent=2),
        encoding="utf-8",
    )

    vet_summary = {
        "n_total_candidates": int(len(df_final)),
        "n_gemini_decision1_vetted": int(len(df_vet_only)),
        "n_gemini_4_hydrogen_notes": notes_used,
        "disposition_counts": df_final["final_disposition"].value_counts().to_dict(),
    }
    (cfg.outputs_dir / "gemini_vetting_summary.json").write_text(json.dumps(vet_summary, indent=2), encoding="utf-8")
    console.print_json(data=vet_summary)


@app.command("generate-figures")
def cmd_generate_figures() -> None:
    """Step 6b: Render publication-quality diagnostic plots in `outputs/figures/` and `figures/`."""
    import shutil

    cfg = load_config()
    df_hp = pd.read_parquet(cfg.raw_dir / "rubin_healpix9_coverage.parquet")
    df_mc = pd.read_parquet(cfg.raw_dir / "gaia_dr4_magellanic_supergiants.parquet")
    df_disk = pd.read_parquet(cfg.raw_dir / "gaia_dr4_southern_disk_supergiants.parquet")
    df_vet = pd.read_parquet(cfg.processed_dir / "fader_candidates_vetted.parquet")

    f1 = plot_sky_footprint_and_progenitors(df_hp, df_mc, df_disk, df_vet, cfg.figures_dir / "fig1_sky_footprint_and_progenitors.png")
    f2 = plot_gaia_cmd_faders(df_mc, df_disk, df_vet, cfg.figures_dir / "fig2_gaia_dr4_cmd_faders.png")
    f3 = plot_dust_vs_achromatic_plane(df_vet, cfg.figures_dir / "fig3_dust_vs_achromatic_and_gemini.png")
    f4 = plot_xp_molecular_diagnostics(df_vet, cfg.figures_dir / "fig4_xp_molecular_vetting.png")

    top_fig_dir = cfg.outputs_dir.parent / "figures"
    top_fig_dir.mkdir(parents=True, exist_ok=True)
    for fp in (f1, f2, f3, f4):
        shutil.copy2(fp, top_fig_dir / fp.name)
    for oid in ("170446321154524441", "170455190843950218", "170587106595307841", "170591519885492353"):
        sp = cfg.stamps_dir / f"cand_{oid}.png"
        if sp.exists():
            shutil.copy2(sp, top_fig_dir / sp.name)
    console.print({"generated_figures": [str(p.name) for p in (f1, f2, f3, f4)], "synced_to": str(top_fig_dir)})


@app.command("archival-lightcurves")
def cmd_archival_lightcurves(force_refresh: bool = False) -> None:
    """Fetch 2010–2024 NEOWISE-R, AllWISE MEP, ZTF DR, and NOIRLab DECam baselines on the top 4 outliers."""
    import shutil

    cfg = load_config()
    df_vet = pd.read_parquet(cfg.processed_dir / "fader_candidates_vetted.parquet")
    df_rub_lc = pd.read_parquet(cfg.raw_dir / "rubin_fader_lightcurves_raw.parquet")

    target_oids = ["170446321154524441", "170587106595307841", "170455190843950218", "170648686113587486"]
    sub_targets = df_vet[df_vet["diaObjectId"].astype("int64").astype(str).isin(target_oids)].copy()
    sub_targets["_order"] = sub_targets["diaObjectId"].astype("int64").astype(str).apply(target_oids.index)
    sub_targets = sub_targets.sort_values("_order").drop(columns=["_order"]).reset_index(drop=True)

    p_arch = cfg.processed_dir / "archival_outlier_lightcurves.parquet"
    if p_arch.exists() and not force_refresh and len(pd.read_parquet(p_arch)) > 0:
        console.print("[green]Loaded cached archival multi-survey light curves.[/]")
        df_arch = pd.read_parquet(p_arch)
    else:
        arch_parts: list[pd.DataFrame] = []
        for _, row in sub_targets.iterrows():
            oid = str(int(row["diaObjectId"]))
            ra0, dec0 = float(row["ra"]), float(row["dec"])
            print(f"[archival] Querying WISE/NEOWISE, ZTF DR, and NOIRLab NSC DR2 for {oid} ({ra0:.5f}, {dec0:.5f})...", flush=True)
            df_w = fetch_wise_neowise_timeseries(oid, ra0, dec0)
            df_z = fetch_ztf_lightcurve(oid, ra0, dec0)
            df_n = fetch_noirlab_nsc_lightcurve(oid, ra0, dec0)
            print(
                f"  -> {oid}: WISE/NEOWISE={len(df_w)} single-exp, ZTF={len(df_z)} epochs, DECam NSC={len(df_n)} epochs",
                flush=True,
            )
            for part in (df_w, df_z, df_n):
                if not part.empty:
                    arch_parts.append(part)
        df_arch = pd.concat(arch_parts, ignore_index=True) if arch_parts else pd.DataFrame()
        df_arch.to_parquet(p_arch, index=False)

    df_wise_raw = df_arch[df_arch["regime"] == "mid_ir"].copy() if not df_arch.empty else pd.DataFrame()
    df_wise_seasons = bin_wise_seasons(df_wise_raw)
    if not df_wise_seasons.empty:
        df_wise_seasons.to_parquet(cfg.processed_dir / "archival_wise_seasons.parquet", index=False)

    summaries: list[dict[str, Any]] = []
    for _, row in sub_targets.iterrows():
        oid = str(int(row["diaObjectId"]))
        sub_a = df_arch[df_arch["diaObjectId"] == oid] if not df_arch.empty else pd.DataFrame()
        summaries.append(analyze_archival_baseline(oid, sub_a, df_wise_seasons, df_rub_lc, row.to_dict()))

    out_json = cfg.outputs_dir / "archival_outlier_baselines.json"
    out_json.write_text(json.dumps(summaries, indent=2), encoding="utf-8")

    fig5 = plot_archival_16yr_baselines(
        summaries,
        df_arch,
        df_wise_seasons,
        df_rub_lc,
        df_vet,
        cfg.figures_dir / "fig5_archival_16yr_baselines.png",
    )
    top_fig_dir = cfg.outputs_dir.parent / "figures"
    top_fig_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fig5, top_fig_dir / fig5.name)

    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    console.print_json(data={"archival_summaries": summaries, "figure": str(fig5.name), "data_footprint_mb": fp["total_mb"]})


@app.command("inject-recover")
def cmd_inject_recover(n_trials: int = 400, run_ai_audit: bool = True) -> None:
    """Run synthetic Murakawa injection-recovery completeness grid & `systematics_audit` rate bounds."""
    import shutil

    cfg = load_config()
    df_rub_lc = pd.read_parquet(cfg.raw_dir / "rubin_fader_lightcurves_raw.parquet")
    rub_sum = json.loads((cfg.processed_dir / "rubin_crossmatch_summary.json").read_text(encoding="utf-8"))
    gaia_sum = json.loads((cfg.processed_dir / "gaia_extraction_summary.json").read_text(encoding="utf-8"))

    cadences = extract_empirical_cadences(df_rub_lc)
    sim_res = run_injection_recovery_grid(cadences, n_trials_per_cell=n_trials)
    rate_res = compute_completeness_corrected_rates(
        sim_res["grid_g_vs_fdrop"],
        n_rubin_red_evolved_g165=int(rub_sum.get("n_rubin_xmatch_red_supergiant_locus", 14_484)),
        n_rubin_distant_g17=int(rub_sum.get("n_rubin_xmatch_distant_g17", 55_634)),
        n_magellanic_supergiants=int(gaia_sum.get("n_magellanic_supergiants", 6_267)),
    )

    pd.DataFrame(sim_res["grid_g_vs_fdrop"]).to_parquet(
        cfg.processed_dir / "injection_recovery_grid.parquet", index=False
    )
    fig6 = plot_injection_recovery_completeness(
        sim_res,
        rate_res,
        cfg.figures_dir / "fig6_injection_recovery_completeness.png",
    )
    top_fig_dir = cfg.outputs_dir.parent / "figures"
    top_fig_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fig6, top_fig_dir / fig6.name)

    audit_note = "Skipped AI audit."
    audit_model = "none"
    if run_ai_audit:
        router = ModelRouter.from_config(cfg.model_router)
        prompt = (
            "Audit these synthetic Murakawa failed-supernova injection-recovery completeness and Southern rate-limit "
            "results from our Gaia DR4 x Rubin LSST Year-1 pipeline in 4 concise, peer-reviewed sentences "
            "(no bullet points, no markdown headings, cite exact numbers):\n"
            f"- Stage survival (15.5<=G<=18.8, f_drop>=0.75): {json.dumps(sim_res['canonical_stage_survival_15p5_to_18p8'])}\n"
            f"- Completeness-corrected Year-1 rate bounds & 10-yr forecast: {json.dumps(rate_res)}\n"
            "- Key empirical systematics: (1) 30s Rubin single-visit saturation cliff below G~15.85, "
            "(2) difference-imaging template blind spot for collapses prior to template construction, "
            "(3) binary-companion residual flux (f_drop<1), and (4) reddened bulge-outskirts RRab stars "
            "(P=0.642418 d) omitted from gaiadr4.vari_summary mimicking flat plateaus in sparse Year-1 visits."
        )
        try:
            audit_note, audit_model = router.run_stage_text(
                "systematics_audit",
                prompt,
                system_instruction="You are a quantitative time-domain astrophysicist auditing survey completeness and Poisson rate bounds.",
            )
        except Exception as exc:
            audit_note = f"[Sandbox/offline fallback: {type(exc).__name__}]"
            audit_model = router.spec_for_stage("systematics_audit").model

    payload = {
        "canonical_stage_survival_15p5_to_18p8": sim_res["canonical_stage_survival_15p5_to_18p8"],
        "completeness_corrected_rates": rate_res,
        "grid_dt_vs_g": sim_res["grid_dt_vs_g"],
        "systematics_audit_tier": "deep_audit",
        "systematics_audit_model": audit_model,
        "systematics_audit_synthesis": audit_note,
    }
    (cfg.outputs_dir / "completeness_and_rate_audit.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )
    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    console.print_json(
        data={
            "stage_survival": sim_res["canonical_stage_survival_15p5_to_18p8"],
            "completeness_corrected_rates": rate_res,
            "audit_model": audit_model,
            "audit_synthesis": audit_note,
            "figure": str(fig6.name),
            "data_footprint_mb": fp["total_mb"],
        }
    )


@app.command("watch-delta")
def cmd_watch_delta(dry_check_only: bool = False, auto_git_sync: bool = True) -> None:
    """Run an incremental BigQuery delta check for LMC/SMC template activation & new Southern faders."""
    cfg = load_config()
    report = run_watchlist_delta(cfg, dry_check_only=dry_check_only, auto_git_sync=auto_git_sync)
    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    report["data_footprint_mb"] = fp["total_mb"]
    console.print_json(data=report)


@app.command("audit-pretemplate")
def cmd_audit_pretemplate(
    n_mc_top: int = 135,
    n_disk_top: int = 65,
    force_refresh: bool = False,
    refresh_neowise: bool = False,
) -> None:
    """Close the 2017–2025 pre-template blind spot via Rubin `templateFlux` + 10-yr NEOWISE-R survival."""
    import shutil

    cfg = load_config()
    p_def = cfg.processed_dir / "pre_template_rubin_deficits.parquet"
    p_neo = cfg.processed_dir / "pre_template_neowise_survival.parquet"
    p_out = cfg.outputs_dir / "pre_template_blindspot_audit.json"

    if p_def.exists() and p_out.exists() and not force_refresh:
        console.print("[green]Loaded cached Channel A BigQuery template-deficit scan.[/]")
        df_def = pd.read_parquet(p_def)
        prev_json = json.loads(p_out.read_text(encoding="utf-8"))
        tmpl_stats = prev_json["channel_a_rubin_template_vs_gaia"]
    else:
        print("[pre-template] Channel A: Scanning Pitt-Google BigQuery `templateFlux` vs. Gaia DR4 AB...", flush=True)
        df_def, tmpl_stats = query_rubin_template_deficits(cfg, min_deficit_mag=1.0)
        df_def.to_parquet(p_def, index=False)

    p_hp_live = cfg.processed_dir / "rubin_live_healpix9_coverage.parquet"
    df_hp = pd.read_parquet(p_hp_live if p_hp_live.exists() else (cfg.raw_dir / "rubin_healpix9_coverage.parquet"))
    df_mc = pd.read_parquet(cfg.raw_dir / "gaia_dr4_magellanic_supergiants.parquet")
    df_disk = pd.read_parquet(cfg.raw_dir / "gaia_dr4_southern_disk_supergiants.parquet")
    active_hp = set(df_hp["healpix9"].astype(int).tolist())

    if p_neo.exists() and not refresh_neowise and len(pd.read_parquet(p_neo)) > 0:
        console.print("[green]Loaded cached Channel B 10-yr NEOWISE-R bolometric survival audit.[/]")
        df_neo = pd.read_parquet(p_neo)
    else:
        targets_df = select_bolometric_supergiant_cohort(
            df_mc, df_disk, active_hp, n_mc_top=n_mc_top, n_disk_top=n_disk_top
        )
        print(
            f"[pre-template] Channel B: Auditing 2014–2024 NEOWISE-R bolometric survival on {len(targets_df)} massive supergiants...",
            flush=True,
        )
        df_neo = audit_neowise_bolometric_survival(targets_df, concurrency=8)
        df_neo.to_parquet(p_neo, index=False)

    neo_counts = df_neo["survival_status"].value_counts().to_dict() if not df_neo.empty else {}
    matched_neo = df_neo[df_neo["w1_early_vega"].notna() & df_neo["w1_late_vega"].notna()] if not df_neo.empty else pd.DataFrame()
    n_bol_survived = int(
        df_neo["survival_status"].isin(["SURVIVED_BOLOMETRICALLY_STABLE", "IR_BRIGHTENING_DUST_EPISODE"]).sum()
    ) if not df_neo.empty else 0

    # Combined 7.1-yr (2017.5 Gaia DR4 -> 2024.6 NEOWISE-R / 2025.8 Rubin Template) 99% Poisson rate bounds
    n_tmpl_stars = int(tmpl_stats.get("n_unsat_distant_stars_checked", 0))
    n_static_candidates = int(
        (df_def["deficit_disposition"] == "STATIC_PRETEMPLATE_DEFICIT_CANDIDATE").sum()
        if (not df_def.empty and "deficit_disposition" in df_def.columns)
        else 0
    )
    n_bol_vanished = int(
        df_neo["survival_status"].isin(["CANDIDATE_BOLOMETRIC_VANISHING", "CANDIDATE_DEEP_IR_FADE"]).sum()
        if not df_neo.empty
        else 0
    )

    pre_tmpl_rates = compute_poisson_rate_limits(0, max(n_tmpl_stars, 1), baseline_years=7.8, credibility=0.99)
    bol_hypergiant_rates = compute_poisson_rate_limits(0, max(n_bol_survived, 1), baseline_years=9.8, credibility=0.99)

    fig7 = plot_pre_template_blindspot_audit(
        df_def,
        tmpl_stats,
        df_neo,
        cfg.figures_dir / "fig7_pre_template_blindspot_audit.png",
    )
    top_fig_dir = cfg.outputs_dir.parent / "figures"
    top_fig_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fig7, top_fig_dir / fig7.name)

    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    summary = {
        "channel_a_rubin_template_vs_gaia": tmpl_stats,
        "n_unresolved_static_template_deficits": n_static_candidates,
        "channel_b_neowise_bolometric_survival": {
            "n_supergiants_targeted": int(len(df_neo)),
            "n_matched_early_and_2024": int(len(matched_neo)),
            "n_bolometrically_survived_through_2024": n_bol_survived,
            "n_bolometric_vanishing_candidates": n_bol_vanished,
            "median_delta_w1_mag": round(float(matched_neo["delta_w1_late_minus_early"].median()), 4) if not matched_neo.empty else None,
            "mad_delta_w1_mag": round(
                float(1.4826 * np.median(np.abs(matched_neo["delta_w1_late_minus_early"] - matched_neo["delta_w1_late_minus_early"].median()))),
                4,
            )
            if not matched_neo.empty
            else None,
            "status_counts": neo_counts,
        },
        "pre_template_7p8yr_rate_bound": pre_tmpl_rates,
        "bolometric_9p8yr_hypergiant_rate_bound": bol_hypergiant_rates,
        "figure": str(fig7.name),
        "data_footprint_mb": fp["total_mb"],
    }
    p_out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    console.print_json(data=summary)


@app.command("audit-m31-m33")
def cmd_audit_m31_m33(
    n_m31: int = typer.Option(70, help="Number of luminous M31 supergiants for single-exposure NEOWISE-R check."),
    n_m33: int = typer.Option(50, help="Number of luminous M33 supergiants for single-exposure NEOWISE-R check."),
    refresh_gaia: bool = typer.Option(False, help="Force re-querying Gaia DR4 TAP even if cached."),
    skip_single_exp: bool = typer.Option(False, help="Skip single-exposure IRSA Gator NEOWISE-R query and reuse cached table."),
) -> None:
    """Extend bolometric survival & unWISE co-add difference photometry to Gaia DR4 M31 & M33 supergiants."""
    import shutil

    cfg = load_config()
    cfg.raw_dir.mkdir(parents=True, exist_ok=True)
    cfg.processed_dir.mkdir(parents=True, exist_ok=True)
    cfg.figures_dir.mkdir(parents=True, exist_ok=True)

    gaia_cache = cfg.raw_dir / "gaia_dr4_m31_m33_supergiants.parquet"
    if gaia_cache.exists() and not refresh_gaia:
        console.print("[bold cyan]Stage 1: Loading cached Gaia DR4 M31 & M33 supergiants...[/bold cyan]")
        df_mem = pd.read_parquet(gaia_cache)
        mem_meta = {
            "catalog_source": "cached_gaia_dr4_m31_m33",
            "n_total": int(len(df_mem)),
            "n_m31": int((df_mem["galaxy"] == "M31").sum()),
            "n_m33": int((df_mem["galaxy"] == "M33").sum()),
        }
    else:
        console.print("[bold cyan]Stage 1: Extracting Gaia DR4 M31 & M33 luminous supergiants (per-galaxy ESA -> ARI)...[/bold cyan]")
        df_mem, mem_meta = extract_m31_m33_supergiants(cfg)
        df_mem.to_parquet(gaia_cache, index=False)

    console.print("[bold cyan]Stage 2: Running 14-yr unWISE (AllWISE-NEO11) co-add forced difference recovery on M31-2014-DS1...[/bold cyan]")
    df_ds1_coadd, ds1_coadd_summary = audit_m31_2014_ds1_unwise_coadd()
    df_ds1_coadd.to_parquet(cfg.processed_dir / "m31_2014_ds1_unwise_coadd.parquet", index=False)

    ds1_single_summary: dict[str, Any] = {}
    if not skip_single_exp:
        ds1_single_summary, df_ds1_wise, _ = audit_m31_2014_ds1_benchmark()
        if not df_ds1_wise.empty:
            df_ds1_wise.to_parquet(cfg.processed_dir / "m31_2014_ds1_neowise.parquet", index=False)

    console.print("[bold cyan]Stage 3: Auditing 10-yr unWISE co-add difference survival across all M31 & M33 supergiants...[/bold cyan]")
    df_coadd_surv, coadd_surv_summary = audit_m31_m33_unwise_coadd_survival(df_mem)
    df_coadd_surv.to_parquet(cfg.processed_dir / "m31_m33_unwise_coadd_survival.parquet", index=False)

    surv_cache = cfg.processed_dir / "m31_m33_neowise_survival.parquet"
    surv_summary: dict[str, Any] = {}
    if not skip_single_exp:
        console.print(f"[bold cyan]Stage 4: Auditing single-exposure NEOWISE-R ({n_m31} M31 + {n_m33} M33)...[/bold cyan]")
        df_surv, surv_summary = audit_m31_m33_survival(df_mem, n_m31=n_m31, n_m33=n_m33)
        df_surv.to_parquet(surv_cache, index=False)

    fig8 = plot_m31_m33_supergiant_audit(
        df_mem,
        ds1_coadd_summary,
        df_coadd_surv,
        cfg.figures_dir / "fig8_m31_m33_supergiant_audit.png",
    )

    top_fig_dir = cfg.outputs_dir.parent / "figures"
    top_fig_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fig8, top_fig_dir / fig8.name)

    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    out_summary = {
        "gaia_extraction": mem_meta,
        "m31_2014_ds1_unwise_coadd_benchmark": ds1_coadd_summary,
        "m31_2014_ds1_single_exp_benchmark": ds1_single_summary,
        "m31_m33_unwise_coadd_survival": coadd_surv_summary,
        "m31_m33_single_exp_survival": surv_summary,
        "figure": fig8.name,
        "data_footprint_mb": fp["total_mb"],
    }
    (cfg.outputs_dir / "m31_m33_supergiant_audit.json").write_text(
        json.dumps(out_summary, indent=2), encoding="utf-8"
    )
    console.print_json(data=out_summary)


@app.command("audit-magellanic-unwise")
def cmd_audit_magellanic_unwise() -> None:
    """Run 14-year (AllWISE->NEO11) and 10-year unWISE co-add difference photometry across LMC & SMC supergiants."""
    import shutil

    from failed_sne.unwise_coadd import (
        MAGELLANIC_TOP20_UNWISE_TILES,
        audit_cohort_unwise_difference,
    )

    cfg = load_config()
    cfg.processed_dir.mkdir(parents=True, exist_ok=True)
    cfg.figures_dir.mkdir(parents=True, exist_ok=True)

    mc_path = cfg.raw_dir / "gaia_dr4_magellanic_supergiants.parquet"
    df_mc = pd.read_parquet(mc_path).copy()
    df_mc["galaxy"] = np.where(df_mc["probability_lmc"].fillna(0) >= 0.5, "LMC", "SMC")
    df_mc["absmag_g_est"] = pd.to_numeric(df_mc["absmag_g_gspphot"], errors="coerce")

    console.print(
        f"[bold cyan]Auditing {len(df_mc)} LMC/SMC supergiants across {len(MAGELLANIC_TOP20_UNWISE_TILES)} unWISE tiles (14-yr + 10-yr)...[/bold cyan]"
    )
    df_diff = audit_cohort_unwise_difference(df_mc, tiles=MAGELLANIC_TOP20_UNWISE_TILES, band="w1")
    df_diff.to_parquet(cfg.processed_dir / "magellanic_unwise_coadd_survival.parquet", index=False)

    unsat_10 = df_diff[df_diff["coadd_status"] != "COADD_BRIGHT_SATURATED"]
    unsat_14 = df_diff[df_diff["coadd_status_14yr"] != "COADD_BRIGHT_SATURATED"]
    n_fade_10 = int((unsat_10["coadd_status"] == "COADD_FADE_CANDIDATE").sum())
    n_fade_14 = int((unsat_14["coadd_status_14yr"] == "COADD_FADE_CANDIDATE").sum())
    n_mon_10 = max(int(len(unsat_10)), 1)
    n_mon_14 = max(int(len(unsat_14)), 1)

    fig9 = plot_magellanic_unwise_coadd_audit(
        df_mc,
        df_diff,
        cfg.figures_dir / "fig9_magellanic_unwise_coadd_audit.png",
    )
    top_fig_dir = cfg.outputs_dir.parent / "figures"
    top_fig_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fig9, top_fig_dir / fig9.name)

    dw10 = unsat_10["delta_w1_coadd_mag"].dropna()
    dw14 = unsat_14["delta_w1_14yr_mag"].dropna()
    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    out_summary = {
        "n_watchlist_total": int(len(df_mc)),
        "n_audited_in_top20_tiles": int(len(df_diff)),
        "n_lmc_audited": int((df_diff["galaxy"] == "LMC").sum()),
        "n_smc_audited": int((df_diff["galaxy"] == "SMC").sum()),
        "n_unsaturated_10yr": n_mon_10,
        "n_unsaturated_14yr": n_mon_14,
        "status_counts_10yr": {str(k): int(v) for k, v in df_diff["coadd_status"].value_counts().items()},
        "status_counts_14yr": {str(k): int(v) for k, v in df_diff["coadd_status_14yr"].value_counts().items()},
        "median_delta_w1_10yr_mag": round(float(dw10.median()), 4) if not dw10.empty else None,
        "mad_delta_w1_10yr_mag": round(float(np.median(np.abs(dw10 - dw10.median()))), 4) if not dw10.empty else None,
        "median_delta_w1_14yr_mag": round(float(dw14.median()), 4) if not dw14.empty else None,
        "mad_delta_w1_14yr_mag": round(float(np.median(np.abs(dw14 - dw14.median()))), 4) if not dw14.empty else None,
        "raw_9p8yr_rate_bound": compute_poisson_rate_limits(n_fade_10, n_mon_10, baseline_years=9.8, credibility=0.99),
        "raw_13p3yr_rate_bound": compute_poisson_rate_limits(n_fade_14, n_mon_14, baseline_years=13.3, credibility=0.99),
        "figure": fig9.name,
        "data_footprint_mb": fp["total_mb"],
    }
    (cfg.outputs_dir / "magellanic_unwise_coadd_audit.json").write_text(
        json.dumps(out_summary, indent=2), encoding="utf-8"
    )
    console.print_json(data=out_summary)


@app.command("audit-roman-nir")
def cmd_audit_roman_nir(
    max_exposures_per_program: int = typer.Option(6, help="Number of stepped exposures per Roman LMC program."),
    force_refresh: bool = typer.Option(False, help="Re-stream Roman S3 catalogs even if cached output exists."),
) -> None:
    """Stream-and-discard Roman WFI F213 (2.13 um, 0.11\"/pix) L4 catalogs across the crowded LMC Bar."""
    import shutil

    cfg = load_config()
    p_surv = cfg.processed_dir / "roman_lmc_nir_survival.parquet"
    p_out = cfg.outputs_dir / "roman_lmc_nir_audit.json"

    # Remove legacy 31.4 MB smoke-test raw parquet cache if present
    roman_test_dir = cfg.data_dir / "roman_test"
    if roman_test_dir.exists():
        shutil.rmtree(roman_test_dir, ignore_errors=True)

    df_mc = pd.read_parquet(cfg.raw_dir / "gaia_dr4_magellanic_supergiants.parquet")
    df_sif = pd.read_parquet(cfg.raw_dir / "gaia_dr4_sif_magellanic_bright.parquet")

    if p_surv.exists() and p_out.exists() and not force_refresh:
        from failed_sne.roman_nir_audit import classify_roman_crowded_bar_survival

        console.print("[green]Loaded cached Roman WFI LMC crowded-bar NIR survival audit.[/]")
        df_audit = pd.read_parquet(p_surv)
        prev = json.loads(p_out.read_text(encoding="utf-8"))
        footprints = prev.get("detector_footprints", [])
        df_audit, rescored = classify_roman_crowded_bar_survival(df_audit)
        df_audit.to_parquet(p_surv, index=False)
        summary = {**prev, **rescored}
    else:
        print(
            "[roman-nir] Streaming Roman WFI F213 WCS + L4 catalogs across LMC Central Bar (Program 1006)...",
            flush=True,
        )
        df_audit, footprints, summary = run_roman_lmc_crowded_bar_audit(
            df_mc,
            df_sif,
            max_exposures_per_program=max_exposures_per_program,
        )
        df_audit.to_parquet(p_surv, index=False)

    fig10 = plot_roman_lmc_nir_audit(
        df_audit,
        footprints,
        summary,
        cfg.figures_dir / "fig10_roman_wfi_lmc_nir_audit.png",
    )
    top_fig_dir = cfg.outputs_dir.parent / "figures"
    top_fig_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fig10, top_fig_dir / fig10.name)

    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    out_payload = {
        **{k: v for k, v in summary.items() if k != "detector_footprints"},
        "figure": fig10.name,
        "data_footprint_mb": fp["total_mb"],
        "detector_footprints": footprints,
    }
    p_out.write_text(json.dumps(out_payload, indent=2), encoding="utf-8")
    console.print_json(data={k: v for k, v in out_payload.items() if k != "detector_footprints"})


@app.command("show-routes")
def cmd_show_routes() -> None:
    """Display the configured stage -> tier -> Gemini model routing table (`model_router`)."""
    cfg = load_config()
    router = ModelRouter.from_config(cfg.model_router, dry_run=True)
    console.print_json(data={"model_router": router.routing_summary()})


@app.command("check-footprint")
def cmd_check_footprint() -> None:
    """Verify total `data/` footprint strictly stays below `< 200 MB`."""
    cfg = load_config()
    fp = check_footprint_mb(cfg.data_dir, cfg.project.max_data_footprint_mb)
    console.print_json(data=fp)
    if not fp["within_budget"]:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
