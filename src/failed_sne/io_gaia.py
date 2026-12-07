"""ESA Gaia DR4 TAP (Fast Streaming + Indexed B-Tree Queries), SIF, DataLink XP, and IRSA AllWISE.

Avoids unindexed `ORDER BY` full-table sorts on billion-row Gaia tables and throttles polite
batched primary-key `source_id IN (...)` lookups with exponential backoff on HTTP 429/503.
"""

from __future__ import annotations

import io
import time
from typing import Any

import httpx
import numpy as np
import pandas as pd
from astropy.io.votable import parse as parse_votable

from failed_sne.config import PipelineConfig, radec_to_healpix_nested

IRSA_TAP_SYNC = "https://irsa.ipac.caltech.edu/TAP/sync"
_LAST_GAIA_REQ = 0.0


def tap_query_df(
    adql: str,
    tap_url: str = "https://gea.esac.esa.int/tap-server/tap/sync",
    timeout: float = 120.0,
    min_delay: float = 0.55,
    max_attempts: int = 5,
) -> pd.DataFrame:
    """Execute a synchronous ADQL query against ESA Gaia DR4 TAP with polite throttling & retry."""
    global _LAST_GAIA_REQ
    last_err: Exception | None = None
    for attempt in range(max_attempts):
        elapsed = time.monotonic() - _LAST_GAIA_REQ
        if elapsed < min_delay:
            time.sleep(min_delay - elapsed)
        try:
            with httpx.Client(timeout=timeout, headers={"User-Agent": "failed-supernovae/0.1.0"}) as client:
                _LAST_GAIA_REQ = time.monotonic()
                resp = client.post(
                    tap_url,
                    data={
                        "REQUEST": "doQuery",
                        "LANG": "ADQL",
                        "FORMAT": "csv",
                        "MAXREC": "50000",
                        "QUERY": adql,
                    },
                )
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < 4:
                    time.sleep(2.5 * (2**attempt))
                    continue
                if resp.status_code >= 400:
                    raise RuntimeError(f"TAP HTTP {resp.status_code}: {resp.text[:500]}")
                text = resp.text.strip()
                if not text:
                    return pd.DataFrame()
                header_line = text.splitlines()[0]
                cols = [c.strip() for c in header_line.split(",")]
                dtype_map = {c: "int64" for c in cols if c in {"source_id", "solution_id", "cf_source_id", "sea_source_id"}}
                return pd.read_csv(io.StringIO(text), dtype=dtype_map)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_err = exc
            if attempt < 4:
                time.sleep(2.5 * (2**attempt))
                continue
            raise
        except Exception as exc:
            last_err = exc
            if attempt < 4 and "TAP HTTP 50" in str(exc):
                time.sleep(2.5 * (2**attempt))
                continue
            raise
    if last_err:
        raise last_err
    return pd.DataFrame()


def query_by_source_ids(
    source_ids: list[int],
    adql_template: str,
    tap_url: str,
    batch_size: int = 1500,
    timeout: float = 90.0,
) -> pd.DataFrame:
    """Run fast indexed `source_id IN ({id_list})` B-tree queries in polite batches."""
    clean_ids = sorted({int(x) for x in source_ids if x is not None and int(x) > 0})
    if not clean_ids:
        return pd.DataFrame()
    parts: list[pd.DataFrame] = []
    for start in range(0, len(clean_ids), batch_size):
        id_csv = ",".join(str(x) for x in clean_ids[start : start + batch_size])
        df_p = tap_query_df(adql_template.format(id_list=id_csv), tap_url=tap_url, timeout=timeout)
        if not df_p.empty:
            parts.append(df_p)
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True)


def extract_magellanic_supergiant_watchlist(cfg: PipelineConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Extract Gaia DR4 LMC/SMC core-collapse supergiant progenitors (`lmc_smc_members` + `SIF`)."""
    url = cfg.gaia_dr4.tap_sync_url

    # Stage 1A: Streaming scan of `gaiadr4.lmc_smc_members` for M_G <= -4.5 supergiants (no slow ORDER BY)
    adql_mc = """
    SELECT TOP 8000
        source_id,
        probability_lmc, probability_smc,
        teff_gspphot, logg_gspphot, mh_gspphot,
        av_gspphot, ag_gspphot, absmag_g_gspphot,
        radius_gspphot, mass_gspphot, h_alpha
    FROM gaiadr4.lmc_smc_members
    WHERE (probability_lmc >= 0.5 OR probability_smc >= 0.5)
      AND absmag_g_gspphot <= -4.5
    """
    df_mc = tap_query_df(adql_mc, tap_url=url, timeout=90.0)

    if not df_mc.empty:
        mc_ids = df_mc["source_id"].astype("int64").tolist()
        df_gs = query_by_source_ids(
            mc_ids,
            """
            SELECT source_id, ra, dec, l, b,
                   parallax, parallax_error, tentative_parallax_bias,
                   pm, pmra, pmdec, ruwe,
                   phot_g_mean_mag, bp_rp,
                   phot_variable_flag, phot_variable_best_class
            FROM gaiadr4.gaia_source
            WHERE source_id IN ({id_list})
              AND phot_g_mean_mag <= 15.8
            """,
            tap_url=url,
            batch_size=1600,
        )
        df_mc = df_mc.merge(df_gs, on="source_id", how="inner")

        # Only query vari_classifier_result & vari_long_period_variable for flagged variables!
        var_ids = df_mc.loc[df_mc["phot_variable_flag"] == "VARIABLE", "source_id"].astype("int64").tolist()
        df_vc = query_by_source_ids(
            var_ids,
            """
            SELECT source_id, classifier_best_class_name,
                   prob_rcb, prob_ecl, prob_ea_eb, prob_lpv, prob_m
            FROM gaiadr4.vari_classifier_result
            WHERE source_id IN ({id_list})
            """,
            tap_url=url,
            batch_size=1600,
        )
        df_lpv = query_by_source_ids(
            var_ids,
            """
            SELECT source_id, chemical_type
            FROM gaiadr4.vari_long_period_variable
            WHERE source_id IN ({id_list})
            """,
            tap_url=url,
            batch_size=1600,
        )
        if not df_vc.empty:
            df_mc = df_mc.merge(df_vc.drop_duplicates("source_id"), on="source_id", how="left")
        else:
            for c in ("classifier_best_class_name", "prob_rcb", "prob_ecl", "prob_ea_eb", "prob_lpv", "prob_m"):
                df_mc[c] = np.nan
        if not df_lpv.empty:
            df_mc = df_mc.merge(df_lpv.drop_duplicates("source_id"), on="source_id", how="left")
        else:
            df_mc["chemical_type"] = None

        if not df_mc.empty:
            df_mc = df_mc.sort_values("absmag_g_gspphot", ascending=True).reset_index(drop=True)
            df_mc["healpix9"] = radec_to_healpix_nested(df_mc["ra"].to_numpy(), df_mc["dec"].to_numpy(), order=9)
            df_mc["host_system"] = np.where(df_mc["probability_lmc"].fillna(0) >= 0.5, "LMC", "SMC")

    # Stage 1B: Q3C-indexed spatial scan of `gaiadr4.crowded_field_source` (SIF) in LMC & SMC
    adql_sif_mc = """
    SELECT TOP 5000
        source_id, region_name, matched, is_spurious,
        ra, dec, l, b, parallax, parallax_error, pm,
        phot_g_mean_mag, phot_g_mean_flux_over_error, astrometric_excess_noise
    FROM gaiadr4.crowded_field_source
    WHERE (
        1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', 81.28, -69.78, 3.5))
        OR 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', 12.75, -73.12, 2.5))
      )
      AND is_spurious = 'false'
      AND phot_g_mean_mag <= 15.8
    """
    df_sif_mc = tap_query_df(adql_sif_mc, tap_url=url, timeout=90.0)
    if not df_sif_mc.empty:
        df_sif_mc = df_sif_mc.sort_values("phot_g_mean_mag", ascending=True).reset_index(drop=True)
        df_sif_mc["healpix9"] = radec_to_healpix_nested(df_sif_mc["ra"].to_numpy(), df_sif_mc["dec"].to_numpy(), order=9)

    return df_mc, df_sif_mc


def extract_southern_disk_supergiants(cfg: PipelineConfig, include_sif_bulge: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Q3C-indexed extraction of Southern Sky / Galactic Disk & Bulge luminous evolved supergiants."""
    url = cfg.gaia_dr4.tap_sync_url

    # Fast 3.5-deg Q3C spatial cones sampling Rubin's active Bulge, Dusty Plane, EDFS, and Carina fields
    cones = [
        (255.0, -22.2, 3.5, 2500),  # Rubin `bulgy` Scorpius-Ophiuchus core
        (248.6, -18.0, 3.5, 2000),  # Rubin `dusty_plane` inner disk
        (269.8, -29.6, 3.2, 2500),  # Rubin Baade's Window / SGR I inner bulge
        (285.2, -20.6, 3.5, 2000),  # Rubin Scutum-Sagittarius transition
        (61.2, -48.5, 3.5, 1500),   # Rubin EDFS-a/b Southern WFD/DDF
        (161.2, -59.7, 2.8, 2000),  # Eta Carinae / Southern Carina massive-star complex
    ]
    gs_parts: list[pd.DataFrame] = []
    for ra0, dec0, rad_deg, cap in cones:
        adql_cone = f"""
        SELECT TOP {cap}
            source_id, ra, dec, l, b,
            parallax, parallax_error, tentative_parallax_bias,
            pm, pmra, pmdec, ruwe,
            phot_g_mean_mag, bp_rp,
            phot_variable_flag, phot_variable_best_class,
            teff, logg, mh, ag, ebpminrp
        FROM gaiadr4.gaia_source
        WHERE 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra0:.2f}, {dec0:.2f}, {rad_deg:.2f}))
          AND phot_g_mean_mag BETWEEN 11.5 AND 17.4
          AND logg <= 1.7
          AND (parallax IS NULL OR parallax < {cfg.gaia_dr4.max_parallax_mas})
          AND (pm IS NULL OR pm < {cfg.gaia_dr4.max_pm_mas_yr})
        """
        df_c = tap_query_df(adql_cone, tap_url=url, timeout=60.0)
        if not df_c.empty:
            gs_parts.append(df_c)

    df_disk = pd.concat(gs_parts, ignore_index=True).drop_duplicates("source_id") if gs_parts else pd.DataFrame()
    if not df_disk.empty:
        plx_c = (df_disk["parallax"].fillna(0.10) - df_disk["tentative_parallax_bias"].fillna(0.0)).clip(lower=0.06)
        dm_approx = 5.0 * np.log10(1000.0 / plx_c) - 5.0
        df_disk["absmag_g_gspphot"] = df_disk["phot_g_mean_mag"] - dm_approx - df_disk["ag"].fillna(0.8)
        df_disk = df_disk[df_disk["absmag_g_gspphot"] <= cfg.gaia_dr4.disk_supergiant_absmag_g_max].copy()
        df_disk = df_disk.sort_values("absmag_g_gspphot", ascending=True).reset_index(drop=True)
        df_disk["healpix9"] = radec_to_healpix_nested(df_disk["ra"].to_numpy(), df_disk["dec"].to_numpy(), order=9)

    if not include_sif_bulge:
        return df_disk, pd.DataFrame()

    # Q3C-indexed spatial scan of SIF crowded-field bright giants in Baade's Window (270.35, -30.09) & SGR I (269.75, -29.20)
    adql_sif_bulge = """
    SELECT TOP 6000
        source_id, region_name, matched, is_spurious,
        ra, dec, l, b, parallax, parallax_error, pm,
        phot_g_mean_mag, phot_g_mean_flux_over_error, astrometric_excess_noise
    FROM gaiadr4.crowded_field_source
    WHERE 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', 270.05, -29.65, 1.8))
      AND is_spurious = 'false'
      AND phot_g_mean_mag BETWEEN 12.5 AND 16.2
    """
    df_sif_bulge = tap_query_df(adql_sif_bulge, tap_url=url, timeout=90.0)
    if not df_sif_bulge.empty:
        df_sif_bulge = df_sif_bulge.sort_values("phot_g_mean_mag", ascending=True).reset_index(drop=True)
        df_sif_bulge["healpix9"] = radec_to_healpix_nested(df_sif_bulge["ra"].to_numpy(), df_sif_bulge["dec"].to_numpy(), order=9)

    return df_disk, df_sif_bulge


def enrich_candidates_with_gaia_dr4(source_ids: list[int], cfg: PipelineConfig) -> pd.DataFrame:
    """Batch-enrich candidate Gaia source_ids across Gaia DR4 tables using fast single-table B-tree lookups."""
    url = cfg.gaia_dr4.tap_sync_url
    clean_ids = sorted({int(s) for s in source_ids if s is not None and int(s) > 0})
    if not clean_ids:
        return pd.DataFrame()

    queries = [
        """
        SELECT source_id,
               ra AS gaia_dr4_ra, dec AS gaia_dr4_dec, l, b,
               parallax, parallax_error, tentative_parallax_bias,
               pm, pmra, pmdec, ruwe, astrometric_excess_noise,
               phot_g_mean_mag, phot_bp_mean_mag, phot_rp_mean_mag, bp_rp,
               phot_variable_flag, phot_variable_best_class,
               teff, logg, mh, ag, ebpminrp
        FROM gaiadr4.gaia_source
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id, has_xp, in_qso_candidates, in_galaxy_candidates, non_single_star
        FROM gaiadr4.all_source_flags
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id, classlabel_dsc_joint,
               classlabel_oa, neuron_oa_id,
               classlabel_uca, som_uca_id, neuron_uca_id
        FROM gaiadr4.ap_class
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id,
               u_sdss_mag, g_sdss_mag, r_sdss_mag, i_sdss_mag, z_sdss_mag
        FROM gaiadr4.synthetic_photometry_gspc
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id,
               teff_gspphot, logg_gspphot, mh_gspphot,
               ag_gspphot, av_gspphot, ebpminrp_gspphot,
               absmag_g_gspphot, distance_gspphot,
               lum_flame, mass_flame, radius_flame, evolstage_flame,
               ew_espels_halpha, spectraltype_espels
        FROM gaiadr4.ap_xp
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id, teff_esphs, logg_esphs, av_esphs
        FROM gaiadr4.ap_hot
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id, probability_lmc, probability_smc
        FROM gaiadr4.lmc_smc_members
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id, range_mag_g_fov, std_dev_mag_g_fov,
               in_vari_eclipsing_binary, in_vari_long_period_variable
        FROM gaiadr4.vari_summary
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id, classifier_best_class_name, classifier_best_class_prob,
               prob_rcb, prob_ecl, prob_ea_eb, prob_ew,
               prob_lpv, prob_m, prob_agn, prob_yso, prob_cep, prob_sdor
        FROM gaiadr4.vari_classifier_result
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id, chemical_type,
               model_phot_frequency AS lpv_freq, model_g_amplitude AS lpv_g_amp
        FROM gaiadr4.vari_long_period_variable
        WHERE source_id IN ({id_list})
        """,
        """
        SELECT source_id, frequency AS ecl_freq, derived_primary_ecl_depth AS ecl_depth
        FROM gaiadr4.vari_eclipsing_binary
        WHERE source_id IN ({id_list})
        """,
    ]

    merged = pd.DataFrame({"source_id": clean_ids})
    for q_tmpl in queries:
        sub = query_by_source_ids(clean_ids, q_tmpl, tap_url=url, batch_size=800, timeout=60.0)
        if not sub.empty:
            merged = merged.merge(sub.drop_duplicates("source_id"), on="source_id", how="left")

    if "ag_gspphot" in merged.columns and "ag" in merged.columns:
        merged["ag_gspphot"] = merged["ag_gspphot"].fillna(merged["ag"])
    if "logg_gspphot" in merged.columns and "logg" in merged.columns:
        merged["logg_gspphot"] = merged["logg_gspphot"].fillna(merged["logg"])
    return merged


def fetch_local_gaia_and_sif_neighbors(
    targets: list[dict[str, Any]],
    cfg: PipelineConfig,
    radius_arcsec: float = 4.0,
) -> dict[str, list[dict[str, Any]]]:
    """Query both `gaiadr4.gaia_source` and `gaiadr4.crowded_field_source` (SIF) within `radius_arcsec`."""
    rad_deg = radius_arcsec / 3600.0
    out: dict[str, list[dict[str, Any]]] = {str(t["diaObjectId"]): [] for t in targets}
    if not targets:
        return out

    # Combine spatial cones with OR clauses in batches of 12 targets so 48 targets = only 4 TAP queries instead of 96!
    batch = 12
    for start in range(0, len(targets), batch):
        sub_t = targets[start : start + batch]
        or_gs = " OR ".join(
            f"1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {float(t['ra']):.7f}, {float(t['dec']):.7f}, {rad_deg:.6f}))"
            for t in sub_t
        )
        try:
            df_gs = tap_query_df(
                f"SELECT source_id, ra, dec, phot_g_mean_mag FROM gaiadr4.gaia_source WHERE {or_gs}",
                cfg.gaia_dr4.tap_sync_url,
                timeout=45.0,
            )
        except Exception:
            df_gs = pd.DataFrame()

        try:
            df_sif = tap_query_df(
                f"SELECT source_id, region_name, matched, ra, dec, phot_g_mean_mag FROM gaiadr4.crowded_field_source WHERE is_spurious = 'false' AND ({or_gs})",
                cfg.gaia_dr4.tap_sync_url,
                timeout=45.0,
            )
        except Exception:
            df_sif = pd.DataFrame()

        for t in sub_t:
            key = str(t["diaObjectId"])
            ra0, dec0 = float(t["ra"]), float(t["dec"])
            primary_sid = int(t.get("source_id") or -1)
            cos_d = np.cos(np.deg2rad(dec0))
            if not df_gs.empty:
                seps = np.hypot((df_gs["ra"] - ra0) * cos_d * 3600.0, (df_gs["dec"] - dec0) * 3600.0)
                near = df_gs[seps <= radius_arcsec].copy()
                near["sep_arcsec"] = seps[seps <= radius_arcsec]
                for r in near.sort_values("sep_arcsec").itertuples(index=False):
                    if int(r.source_id) != primary_sid:
                        out[key].append(
                            {
                                "source_id": int(r.source_id),
                                "ra": float(r.ra),
                                "dec": float(r.dec),
                                "g_mag": float(r.phot_g_mean_mag) if pd.notna(r.phot_g_mean_mag) else np.nan,
                                "sep_arcsec": round(float(r.sep_arcsec), 3),
                                "origin": "gaia_source",
                            }
                        )
            if not df_sif.empty:
                seps_s = np.hypot((df_sif["ra"] - ra0) * cos_d * 3600.0, (df_sif["dec"] - dec0) * 3600.0)
                near_s = df_sif[seps_s <= radius_arcsec].copy()
                near_s["sep_arcsec"] = seps_s[seps_s <= radius_arcsec]
                for r in near_s.sort_values("sep_arcsec").itertuples(index=False):
                    if int(r.source_id) != primary_sid:
                        out[key].append(
                            {
                                "source_id": int(r.source_id),
                                "ra": float(r.ra),
                                "dec": float(r.dec),
                                "g_mag": float(r.phot_g_mean_mag) if pd.notna(r.phot_g_mean_mag) else np.nan,
                                "sep_arcsec": round(float(r.sep_arcsec), 3),
                                "origin": "SIF",
                                "region_name": str(r.region_name),
                            }
                        )
    return out


def _parse_pg_float_array(val: Any) -> np.ndarray:
    """Parse TAP CSV array string like '(336.0, 338.0, ...)' or '[...]' into float64 ndarray."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return np.array([], dtype=np.float64)
    s = str(val).strip().strip("()[]{}").strip()
    if not s:
        return np.array([], dtype=np.float64)
    return np.fromstring(s.replace(";", ","), sep=",", dtype=np.float64)


def fetch_xp_spectra_batch(
    cand_df: pd.DataFrame,
    enr_df: pd.DataFrame,
    cfg: PipelineConfig,
) -> dict[str, dict[str, Any]]:
    """Fetch Gaia DR4 XP spectra (336-1020 nm) via fast DataLink probe with TAP UCA/OA SOM fallback."""
    out: dict[str, dict[str, Any]] = {}
    if cand_df.empty:
        return out

    # 1. Probe DataLink once with short 4s timeout to see if ESA /data-server gateway is healthy
    datalink_healthy = False
    first_sid = int(cand_df.iloc[0]["gaia_source_id"])
    try:
        with httpx.Client(timeout=4.0, headers={"User-Agent": "failed-supernovae/0.1.0"}) as cl:
            r0 = cl.get(
                cfg.gaia_dr4.datalink_url,
                params={"ID": f"Gaia DR4 {first_sid}", "RETRIEVAL_TYPE": "XP_SAMPLED", "LINKING_PARAMETER": "SOURCE_ID"},
            )
            datalink_healthy = r0.status_code == 200 and len(r0.content) > 200
    except Exception:
        datalink_healthy = False

    if datalink_healthy:
        for r in cand_df.itertuples(index=False):
            spec = fetch_xp_sampled_spectrum(int(r.gaia_source_id), cfg)
            if spec is not None:
                out[str(int(r.diaObjectId))] = {
                    "wavelength_nm": [round(float(x), 2) for x in spec[0]],
                    "flux": [float(x) for x in spec[1]],
                    "xp_source": "datalink_xp_sampled",
                }
        if out:
            return out

    # 2. TAP SQL retrieval from `gaiadr4.uca_neuron_xp_spectra` & `gaiadr4.oa_neuron_xp_spectra`
    if enr_df.empty or "neuron_uca_id" not in enr_df.columns:
        return out

    uca_ids = sorted({int(round(float(x))) for x in enr_df["neuron_uca_id"].dropna().tolist()})
    uca_map: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    if uca_ids:
        id_csv = ",".join(str(x) for x in uca_ids)
        try:
            df_uca = tap_query_df(
                f"""
                SELECT neuron_id, xp_spectrum_prototype_wavelength, xp_spectrum_prototype_flux
                FROM gaiadr4.uca_neuron_xp_spectra
                WHERE neuron_id IN ({id_csv})
                """,
                tap_url=cfg.gaia_dr4.tap_sync_url,
                timeout=45.0,
            )
            if not df_uca.empty:
                # Handle both scalar-per-wavelength-row (87 rows/neuron) and array-per-row formats
                first_wl = _parse_pg_float_array(df_uca.iloc[0]["xp_spectrum_prototype_wavelength"])
                if first_wl.size >= 20:
                    for row in df_uca.itertuples(index=False):
                        wl = _parse_pg_float_array(row.xp_spectrum_prototype_wavelength)
                        fl = _parse_pg_float_array(row.xp_spectrum_prototype_flux)
                        if wl.size >= 20 and wl.size == fl.size:
                            uca_map[int(round(float(row.neuron_id)))] = (wl, fl)
                else:
                    df_uca["_nid"] = df_uca["neuron_id"].apply(lambda v: int(round(float(v))))
                    df_uca["_wl"] = pd.to_numeric(df_uca["xp_spectrum_prototype_wavelength"], errors="coerce")
                    df_uca["_fl"] = pd.to_numeric(df_uca["xp_spectrum_prototype_flux"], errors="coerce")
                    for nid, grp in df_uca.dropna(subset=["_wl", "_fl"]).groupby("_nid"):
                        g_s = grp.sort_values("_wl")
                        if len(g_s) >= 20:
                            # Convert m -> nm if wavelengths are in meters (< 1e-4) or um (< 5.0)
                            wl_v = g_s["_wl"].to_numpy(dtype=np.float64)
                            if np.nanmedian(wl_v) < 1e-4:
                                wl_v = wl_v * 1e9
                            elif np.nanmedian(wl_v) < 5.0:
                                wl_v = wl_v * 1e3
                            uca_map[int(nid)] = (wl_v, g_s["_fl"].to_numpy(dtype=np.float64))
        except Exception:
            pass

    oa_ids = sorted({int(x) for x in enr_df["neuron_oa_id"].dropna().tolist()}) if "neuron_oa_id" in enr_df.columns else []
    oa_map: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    if oa_ids:
        id_csv_oa = ",".join(str(x) for x in oa_ids)
        try:
            df_oa = tap_query_df(
                f"""
                SELECT neuron_id, xp_spectrum_prototype_wavelength, xp_spectrum_prototype_flux
                FROM gaiadr4.oa_neuron_xp_spectra
                WHERE neuron_id IN ({id_csv_oa})
                """,
                tap_url=cfg.gaia_dr4.tap_sync_url,
                timeout=45.0,
            )
            for row in df_oa.itertuples(index=False):
                wl = _parse_pg_float_array(row.xp_spectrum_prototype_wavelength)
                fl = _parse_pg_float_array(row.xp_spectrum_prototype_flux)
                if wl.size >= 30 and wl.size == fl.size:
                    oa_map[int(row.neuron_id)] = (wl, fl)
        except Exception:
            pass

    sid_to_enr = {int(r["source_id"]): r for r in enr_df.to_dict(orient="records")}
    for r in cand_df.itertuples(index=False):
        sid = int(r.gaia_source_id)
        oid_str = str(int(r.diaObjectId))
        er = sid_to_enr.get(sid, {})
        n_uca = er.get("neuron_uca_id")
        n_oa = er.get("neuron_oa_id")
        if pd.notna(n_uca) and int(round(float(n_uca))) in uca_map:
            wl, fl = uca_map[int(round(float(n_uca)))]
            out[oid_str] = {
                "wavelength_nm": [round(float(x), 2) for x in wl],
                "flux": [float(x) for x in fl],
                "xp_source": "gaiadr4_uca_som_xp",
            }
        elif pd.notna(n_oa) and int(n_oa) in oa_map:
            wl, fl = oa_map[int(n_oa)]
            out[oid_str] = {
                "wavelength_nm": [round(float(x), 2) for x in wl],
                "flux": [float(x) for x in fl],
                "xp_source": "gaiadr4_oa_som_xp",
            }
    return out


def fetch_xp_sampled_spectrum(source_id: int, cfg: PipelineConfig) -> tuple[np.ndarray, np.ndarray] | None:
    """Fetch calibrated Gaia DR4 (or DR3 fallback) `XP_SAMPLED` VOTable spectrum via ESA DataLink."""
    time.sleep(0.15)
    with httpx.Client(timeout=25.0, headers={"User-Agent": "failed-supernovae/0.1.0"}) as client:
        for release_tag in ("Gaia DR4", "Gaia DR3"):
            try:
                resp = client.get(
                    cfg.gaia_dr4.datalink_url,
                    params={
                        "ID": f"{release_tag} {int(source_id)}",
                        "RETRIEVAL_TYPE": "XP_SAMPLED",
                        "LINKING_PARAMETER": "SOURCE_ID",
                    },
                )
                if resp.status_code != 200 or len(resp.content) < 200:
                    continue
                vot = parse_votable(io.BytesIO(resp.content))
                tbl = vot.get_first_table().to_table(use_names_over_ids=True)
                cols_lower = {c.lower(): c for c in tbl.colnames}
                fl_col = cols_lower.get("flux")
                wl_col = cols_lower.get("wavelength")
                if fl_col is None:
                    continue
                fl_raw = np.asarray(tbl[fl_col])
                fl_arr = np.asarray(fl_raw[0], dtype=np.float64) if fl_raw.ndim == 2 else np.asarray(fl_raw, dtype=np.float64)
                if wl_col is not None:
                    wl_raw = np.asarray(tbl[wl_col])
                    wl_arr = np.asarray(wl_raw[0], dtype=np.float64) if wl_raw.ndim == 2 else np.asarray(wl_raw, dtype=np.float64)
                else:
                    wl_param = None
                    for p in vot.get_first_table().params:
                        if p.name.lower() == "wavelength" and p.value is not None:
                            wl_param = np.asarray(p.value, dtype=np.float64)
                            break
                    wl_arr = wl_param if (wl_param is not None and wl_param.size == fl_arr.size) else np.linspace(336.0, 1020.0, fl_arr.size)
                if wl_arr.size >= 30 and wl_arr.size == fl_arr.size:
                    return wl_arr, fl_arr
            except Exception:
                continue
    return None


def fetch_allwise_ir_photometry(targets: list[dict[str, Any]], radius_arcsec: float = 3.0) -> dict[str, dict[str, float]]:
    """Query NASA/IPAC IRSA TAP (`allwise_p3as_psd`) for mid-IR dust shell diagnostics (W1, W2, W3, 2MASS J/Ks)."""
    out: dict[str, dict[str, float]] = {}
    rad_deg = radius_arcsec / 3600.0
    with httpx.Client(timeout=20.0, headers={"User-Agent": "failed-supernovae/0.1.0"}) as client:
        for t in targets:
            key = str(t["diaObjectId"])
            ra0, dec0 = float(t["ra"]), float(t["dec"])
            q = (
                "SELECT ra,dec,w1mpro,w2mpro,w3mpro,j_m_2mass,k_m_2mass "
                f"FROM allwise_p3as_psd WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra0:.7f}, {dec0:.7f}, {rad_deg:.6f})) = 1"
            )
            try:
                resp = client.post(
                    IRSA_TAP_SYNC,
                    data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": q},
                )
                if resp.status_code == 200 and resp.text.strip() and not resp.text.lstrip().startswith("<"):
                    df = pd.read_csv(io.StringIO(resp.text))
                    if not df.empty:
                        df["_sep"] = np.hypot(
                            (df["ra"] - ra0) * np.cos(np.deg2rad(dec0)) * 3600.0,
                            (df["dec"] - dec0) * 3600.0,
                        )
                        r0 = df.sort_values("_sep").iloc[0]
                        out[key] = {
                            "w1mpro": float(r0["w1mpro"]) if pd.notna(r0.get("w1mpro")) else np.nan,
                            "w2mpro": float(r0["w2mpro"]) if pd.notna(r0.get("w2mpro")) else np.nan,
                            "w3mpro": float(r0["w3mpro"]) if pd.notna(r0.get("w3mpro")) else np.nan,
                            "j_m_2mass": float(r0["j_m_2mass"]) if pd.notna(r0.get("j_m_2mass")) else np.nan,
                            "k_m_2mass": float(r0["k_m_2mass"]) if pd.notna(r0.get("k_m_2mass")) else np.nan,
                        }
            except Exception:
                continue
    return out
