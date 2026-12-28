"""Publication-quality diagnostic figures for the Gaia DR4 x Rubin Failed-SNe survey."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def plot_sky_footprint_and_progenitors(
    hp_df: pd.DataFrame,
    mc_df: pd.DataFrame,
    disk_df: pd.DataFrame,
    cand_df: pd.DataFrame,
    out_path: Path,
    delta_cand_df: pd.DataFrame | None = None,
) -> Path:
    """Plot Rubin alert sky coverage (through Dec 2026 Magellanic activation), Gaia DR4 supergiants, and faders."""
    fig, ax = plt.subplots(figsize=(11.5, 5.8), dpi=300)

    if not hp_df.empty:
        sc = ax.scatter(
            hp_df["mean_ra"],
            hp_df["mean_dec"],
            c=np.log10(np.maximum(hp_df["n_neg_alerts"].to_numpy(dtype=float), 1.0)),
            s=5.5,
            cmap="Blues",
            alpha=0.65,
            edgecolors="none",
            label=f"Rubin LSST Active HEALPix-9 (N={len(hp_df):,} px)",
        )
        cbar = plt.colorbar(sc, ax=ax, pad=0.015, fraction=0.035)
        cbar.set_label("log10(Negative-Flux Alerts per HEALPix-9)", fontsize=8.5)

    if not disk_df.empty:
        sub_d = disk_df.iloc[:: max(1, len(disk_df) // 2500)]
        ax.scatter(
            sub_d["ra"],
            sub_d["dec"],
            s=4.0,
            color="#f4a261",
            alpha=0.35,
            label=f"Gaia DR4 Southern Supergiants (N={len(disk_df):,})",
        )

    if not mc_df.empty:
        sub_m = mc_df.iloc[:: max(1, len(mc_df) // 2000)]
        ax.scatter(
            sub_m["ra"],
            sub_m["dec"],
            s=4.5,
            color="#9d4edd",
            alpha=0.45,
            label=f"Gaia DR4 LMC/SMC Supergiant Watchlist (N={len(mc_df):,})",
        )

    if not cand_df.empty:
        ax.scatter(
            cand_df["ra"],
            cand_df["dec"],
            s=52,
            marker="*",
            color="#e63946",
            edgecolors="black",
            linewidths=0.6,
            zorder=6,
            label=f"Year-1 Vetted Stellar Faders (N={len(cand_df)})",
        )

    if delta_cand_df is not None and not delta_cand_df.empty:
        ax.scatter(
            delta_cand_df["ra"],
            delta_cand_df["dec"],
            s=36,
            marker="D",
            color="#00bbf9",
            edgecolors="black",
            linewidths=0.55,
            zorder=7,
            label=f"Dec 2026 Magellanic/Southern Delta Faders (N={len(delta_cand_df)})",
        )

    min_dec_live = float(hp_df["mean_dec"].min()) if not hp_df.empty else -51.14
    lim_label = (
        f"Year-1 Alert Boundary (Dec = -51.14 deg; extended to {min_dec_live:.1f} deg Dec 2026)"
        if min_dec_live < -55.0
        else "Year-1 Rubin Alert Southern Limit (Dec = -51.2 deg)"
    )
    ax.axhline(-51.14, color="#d62828", ls="--", lw=1.0, alpha=0.75, label=lim_label)
    ax.annotate("LMC (SIF + lmc_smc_members — Active)", xy=(81.3, -69.8), xytext=(150, -79), fontsize=8.0, fontweight="bold", color="#5a189a", arrowprops={"arrowstyle": "->", "color": "#5a189a", "lw": 0.9})
    ax.annotate("SMC (Active)", xy=(12.8, -73.1), xytext=(48, -84), fontsize=8.0, fontweight="bold", color="#5a189a", arrowprops={"arrowstyle": "->", "color": "#5a189a", "lw": 0.9})
    ax.annotate("Baade's Window / SGR I (SIF + Rubin Bulge)", xy=(270.3, -30.1), xytext=(225, -45), fontsize=8.0, fontweight="bold", color="#b54500", arrowprops={"arrowstyle": "->", "color": "#b54500", "lw": 0.9})

    ax.set_xlim(360, 0)
    ax.set_ylim(-90, 18)
    ax.set_xlabel("Right Ascension [deg, ICRS]", fontsize=9.5)
    ax.set_ylabel("Declination [deg, ICRS]", fontsize=9.5)
    ax.set_title("Gaia DR4 Southern Supergiant Progenitors vs. Live Rubin LSST Negative-Flux Alert Footprint", fontsize=11, fontweight="bold")
    ax.grid(alpha=0.25)
    ax.legend(loc="upper left", fontsize=7.5, framealpha=0.92)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_gaia_cmd_faders(
    mc_df: pd.DataFrame,
    disk_df: pd.DataFrame,
    vetted_df: pd.DataFrame,
    out_path: Path,
) -> Path:
    """Plot extinction-corrected Gaia DR4 Color-Magnitude Diagram of progenitors and faders."""
    fig, ax = plt.subplots(figsize=(8.0, 6.4), dpi=300)

    if not mc_df.empty and "bp_rp" in mc_df.columns and "absmag_g_gspphot" in mc_df.columns:
        ebp = (mc_df["ag_gspphot"].fillna(0.25) * 0.52).to_numpy()
        c0 = mc_df["bp_rp"].to_numpy() - ebp
        mg = mc_df["absmag_g_gspphot"].to_numpy()
        m = np.isfinite(c0) & np.isfinite(mg)
        ax.scatter(c0[m][::3], mg[m][::3], s=3, color="#cdb4db", alpha=0.35, label="Gaia DR4 LMC/SMC Supergiants")

    if not disk_df.empty and "bp_rp" in disk_df.columns and "absmag_g_gspphot" in disk_df.columns:
        ag_series = disk_df["ag_gspphot"] if "ag_gspphot" in disk_df.columns else disk_df["ag"]
        ebp = (ag_series.fillna(0.5) * 0.52).to_numpy()
        c0 = disk_df["bp_rp"].to_numpy() - ebp
        mg = disk_df["absmag_g_gspphot"].to_numpy()
        m = np.isfinite(c0) & np.isfinite(mg)
        ax.scatter(c0[m][::3], mg[m][::3], s=3, color="#bde0fe", alpha=0.35, label="Gaia DR4 Southern Disk/Bulge Supergiants")

    if not vetted_df.empty:
        disp_styles = {
            "CANDIDATE_FAILED_SN_FOLLOWUP": ("*", "#d62828", 130, "Failed-SN Candidate (Follow-up)"),
            "WATCHLIST_AMBIGUOUS_FADER": ("D", "#f77f00", 65, "Ambiguous Monotonic Fader (Watchlist)"),
            "CLASSIFY_DUST_ENSHROUDED_STAR": ("s", "#6a4c93", 62, "Dust-Obscured Star (RCB / Mass-Loss)"),
            "REJECT_STELLAR_CONTAMINANT": ("^", "#2a9d8f", 58, "Variable / Eclipsing / Foreground"),
            "REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT": ("X", "#6c757d", 60, "Saturated / Bad-Template / Dipole Artifact"),
        }
        ag_est = vetted_df["ag_gspphot"].fillna(0.0) if "ag_gspphot" in vetted_df.columns else 0.0
        bp_rp_raw = vetted_df["bp_rp"] if "bp_rp" in vetted_df.columns else vetted_df["gaia_bp_rp"]
        c0_v = bp_rp_raw.fillna(1.2) - 0.52 * ag_est
        mg_v = vetted_df["absmag_g_est"]
        for disp, (mk, col, sz, lbl) in disp_styles.items():
            sub = vetted_df["final_disposition"] == disp
            if np.any(sub):
                ax.scatter(
                    c0_v[sub],
                    mg_v[sub],
                    marker=mk,
                    color=col,
                    s=sz,
                    edgecolors="black",
                    linewidths=0.65,
                    zorder=5,
                    label=f"{lbl} (n={int(np.sum(sub))})",
                )

    ax.axhline(-3.5, color="#333333", ls="--", lw=1.0, alpha=0.7, label="Evolved Supergiant Luminosity Cut (M_G = -3.5)")
    ax.invert_yaxis()
    ax.set_xlim(-0.7, 3.8)
    ax.set_ylim(5.5, -10.5)
    ax.set_xlabel("Intrinsic Color (G_BP - G_RP)_0 [mag]", fontsize=9.5)
    ax.set_ylabel("Extinction-Corrected Absolute Magnitude M_{G,0} [mag]", fontsize=9.5)
    ax.set_title("Gaia DR4 CMD of Southern Supergiants & Vetted Rubin Faders", fontsize=11, fontweight="bold")
    ax.grid(alpha=0.25)
    ax.legend(loc="lower left", fontsize=7.8, framealpha=0.92)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_dust_vs_achromatic_plane(vetted_df: pd.DataFrame, out_path: Path) -> Path:
    """Plot Delta BIC (Achromatic vs CCM89 Dust) against Chromatic Color Excess & Fractional Drop."""
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.8), dpi=300)

    if not vetted_df.empty:
        colors = {
            "CANDIDATE_FAILED_SN_FOLLOWUP": "#d62828",
            "WATCHLIST_AMBIGUOUS_FADER": "#f77f00",
            "CLASSIFY_DUST_ENSHROUDED_STAR": "#6a4c93",
            "REJECT_STELLAR_CONTAMINANT": "#2a9d8f",
            "REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT": "#6c757d",
        }
        c_list = [colors.get(str(d), "#333333") for d in vetted_df["final_disposition"]]

        ax0 = axes[0]
        ax0.scatter(
            vetted_df["chromatic_color_excess_mag"],
            vetted_df["delta_bic_achrom_minus_dust"],
            c=c_list,
            s=58,
            edgecolors="black",
            linewidths=0.6,
            alpha=0.9,
        )
        ax0.axhline(6.0, color="#6a4c93", ls="--", lw=1.1, label="Strong Dust Preference (Delta BIC = +6)")
        ax0.axhline(0.0, color="gray", ls=":", lw=0.9)
        ax0.axvline(0.20, color="#6a4c93", ls=":", lw=1.0, label="Selective Reddening > 0.20 mag")
        ax0.set_yscale("symlog", linthresh=20.0)
        ax0.set_xlim(-1.0, 2.5)
        ax0.set_xlabel("Measured Optical Reddening During Fade (Delta m_blue - Delta m_red) [mag]", fontsize=8.8)
        ax0.set_ylabel("BIC(Achromatic) - BIC(CCM89 Dust)", fontsize=8.8)
        ax0.set_title("Chromatic Dust Obscuration vs. Achromatic Disappearance", fontsize=9.8, fontweight="bold")
        ax0.grid(alpha=0.25)
        ax0.legend(fontsize=7.5)

        ax1 = axes[1]
        ax1.scatter(
            vetted_df["f_drop_achrom"],
            vetted_df["p_artifact"],
            c=c_list,
            s=58,
            edgecolors="black",
            linewidths=0.6,
            alpha=0.9,
        )
        ax1.axhline(0.60, color="#d62828", ls="--", lw=1.1, label="gemini-decision-1 Artifact Reject Cut (0.60)")
        ax1.axvline(0.25, color="#2a9d8f", ls=":", lw=1.0, label="Murakawa Fractional Drop Cut (0.25)")
        ax1.set_xlabel("Fitted Fractional Flux Drop (Delta F / F_0)", fontsize=8.8)
        ax1.set_ylabel("gemini-decision-1 P(Saturation / Subtraction Artifact)", fontsize=8.8)
        ax1.set_title("Multimodal Stamp Artifact Probability vs. Fade Depth", fontsize=9.8, fontweight="bold")
        ax1.grid(alpha=0.25)
        ax1.legend(fontsize=7.5)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_xp_molecular_diagnostics(vetted_df: pd.DataFrame, out_path: Path) -> Path:
    """Plot Gaia DR4 XP C2 Swan + CN carbon index vs. TiO oxygen-rich index."""
    fig, ax = plt.subplots(figsize=(6.8, 5.2), dpi=300)
    sub = vetted_df[vetted_df["has_xp_spectrum"] == True] if (not vetted_df.empty and "has_xp_spectrum" in vetted_df.columns) else pd.DataFrame()  # noqa: E712
    if not sub.empty:
        carbon_sum = sub["c2_swan_index"] + sub["cn_red_index"]
        sc = ax.scatter(
            sub["tio_705_index"],
            carbon_sum,
            c=sub["absmag_g_est"],
            cmap="plasma_r",
            s=68,
            edgecolors="black",
            linewidths=0.65,
        )
        cbar = plt.colorbar(sc, ax=ax)
        cbar.set_label("Estimated M_{G,0} [mag]", fontsize=8.5)
    ax.axhline(0.18, color="#6a4c93", ls="--", lw=1.1, label="Carbon-Star / R CrB C2+CN Threshold")
    ax.axvline(0.12, color="#e76f51", ls=":", lw=1.1, label="Cool Oxygen-Rich TiO 705 nm Threshold")
    ax.set_xlabel("Gaia DR4 XP TiO (705 nm) Band Depth Index", fontsize=9.2)
    ax.set_ylabel("Gaia DR4 XP C2 Swan (516.5 nm) + CN (790 nm) Index", fontsize=9.2)
    ax.set_title("Gaia DR4 XP Spectrophotometric Carbon (RCB) vs. Oxygen Vetting", fontsize=10.2, fontweight="bold")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8.0, loc="upper right")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_archival_16yr_baselines(
    target_summaries: list[dict],
    df_arch: pd.DataFrame,
    df_wise_seasons: pd.DataFrame,
    df_rubin_lc: pd.DataFrame,
    vetted_df: pd.DataFrame,
    out_path: Path,
) -> Path:
    """Render a 4x3 multi-wavelength optical (2018-2026), phase-folded Fourier, & mid-IR (2014-2024) figure."""
    from failed_sne.archival_baseline import fit_fourier_harmonics

    oids = [str(s["diaObjectId"]) for s in target_summaries]
    n_rows = max(len(oids), 1)
    fig, axes = plt.subplots(n_rows, 3, figsize=(16.2, 2.95 * n_rows), dpi=300)
    if n_rows == 1:
        axes = np.asarray([axes])

    opt_palette = {
        "zg": "#2a9d8f",
        "zr": "#e63946",
        "zi": "#f4a261",
        "nsc_g": "#52b788",
        "nsc_r": "#d62828",
        "nsc_i": "#e76f51",
        "nsc_z": "#8d99ae",
        "rubin_g": "#1d3557",
        "rubin_r": "#9b2226",
        "rubin_i": "#ca6702",
        "rubin_z": "#3a0ca3",
    }

    def _mjd_to_year(mjd_arr: np.ndarray | float) -> np.ndarray | float:
        return 2000.0 + (np.asarray(mjd_arr, dtype=np.float64) - 51544.5) / 365.25

    for idx, summary in enumerate(target_summaries):
        oid = str(summary["diaObjectId"])
        ax_opt, ax_fold, ax_ir = axes[idx, 0], axes[idx, 1], axes[idx, 2]
        crow = vetted_df[vetted_df["diaObjectId"].astype("int64").astype(str) == oid]
        arch_cls = str(summary.get("archival_classification", ""))

        # Col 1: Optical AB light curve (2018-2026)
        sub_opt = df_arch[(df_arch["diaObjectId"] == oid) & (df_arch["regime"] == "optical")] if not df_arch.empty else pd.DataFrame()
        for bname in ("nsc_g", "nsc_r", "nsc_i", "zg", "zr", "zi"):
            bpts = sub_opt[sub_opt["band"] == bname] if not sub_opt.empty else pd.DataFrame()
            if bpts.empty:
                continue
            marker = "s" if bname.startswith("nsc_") else "o"
            ms = 3.4 if bname.startswith("nsc_") else 2.4
            ax_opt.errorbar(
                _mjd_to_year(bpts["mjd"].to_numpy()),
                bpts["mag_ab"].to_numpy(),
                yerr=bpts["mag_err"].to_numpy(),
                fmt=marker,
                ms=ms,
                alpha=0.55,
                color=opt_palette.get(bname, "#555555"),
                elinewidth=0.45,
                label=bname.replace("nsc_", "DECam "),
            )

        rsub = df_rubin_lc[df_rubin_lc["diaObjectId"].astype("int64").astype(str) == oid] if not df_rubin_lc.empty else pd.DataFrame()
        if not rsub.empty and "scienceFlux" in rsub.columns:
            for rb in ("g", "r", "i", "z"):
                rb_pts = rsub[(rsub["band"].astype(str) == rb) & (pd.to_numeric(rsub["scienceFlux"], errors="coerce") > 15.0)]
                if rb_pts.empty:
                    continue
                sf = pd.to_numeric(rb_pts["scienceFlux"], errors="coerce").to_numpy(dtype=np.float64)
                sfe = pd.to_numeric(rb_pts.get("scienceFluxErr", 0.0), errors="coerce").fillna(0.0).to_numpy(dtype=np.float64)
                rmag = 31.4 - 2.5 * np.log10(sf)
                rmag_err = np.clip(1.0857 * sfe / np.maximum(sf, 1.0), 0.01, 0.35)
                ax_opt.errorbar(
                    _mjd_to_year(rb_pts["mjd"].to_numpy()),
                    rmag,
                    yerr=rmag_err,
                    fmt="*",
                    ms=6.5,
                    color=opt_palette.get(f"rubin_{rb}", "#111111"),
                    markeredgecolor="black",
                    markeredgewidth=0.35,
                    label=f"Rubin {rb}",
                    zorder=5,
                )

        if not crow.empty and pd.notna(crow["r_sdss_mag"].iloc[0]):
            ax_opt.axhline(
                float(crow["r_sdss_mag"].iloc[0]),
                color="#9b2226",
                ls="--",
                lw=0.9,
                alpha=0.65,
                label="Gaia DR4 r_synth",
            )

        ax_opt.axvline(2025.8, color="#333333", ls=":", lw=0.9, alpha=0.7)
        ax_opt.invert_yaxis()
        ax_opt.set_ylabel("Optical AB [mag]", fontsize=8.4)
        ax_opt.set_title(f"diaObject {oid} — ZTF + Rubin Optical", fontsize=8.6, fontweight="bold")
        ax_opt.grid(alpha=0.25)
        ax_opt.legend(fontsize=6.2, ncol=3, loc="best")

        # Col 2: Phase-folded optical waveform at best Fourier period P
        per = summary.get("best_period_days")
        r2_val = summary.get("fourier_r2_4harm")
        if per is not None and not sub_opt.empty:
            t0_ref = float(sub_opt["mjd"].min())
            for fb, fc in [("zg", "#2a9d8f"), ("zr", "#e63946")]:
                fpts = sub_opt[sub_opt["band"] == fb]
                if fpts.empty:
                    continue
                phase = ((fpts["mjd"].to_numpy(dtype=np.float64) - t0_ref) / float(per)) % 1.0
                mags = fpts["mag_ab"].to_numpy(dtype=np.float64)
                ax_fold.scatter(np.concatenate([phase, phase + 1.0]), np.concatenate([mags, mags]), s=5.5, alpha=0.45, color=fc, label=fb)
                if fb == "zr" and len(fpts) >= 20:
                    _, _, beta = fit_fourier_harmonics(fpts["mjd"].to_numpy(dtype=np.float64) - t0_ref, mags, float(per), n_harmonics=4)
                    ph_grid = np.linspace(0.0, 2.0, 300)
                    t_grid = ph_grid * float(per)
                    cols = [np.ones_like(t_grid)]
                    for k in range(1, 5):
                        cols.append(np.cos(2.0 * np.pi * k * t_grid / float(per)))
                        cols.append(np.sin(2.0 * np.pi * k * t_grid / float(per)))
                    y_curve = np.column_stack(cols) @ beta
                    ax_fold.plot(ph_grid, y_curve, color="#111111", lw=1.35, label="4-Harmonic Fit")
            ax_fold.invert_yaxis()
            short_cls = arch_cls.replace("REJECT_PULSATOR_", "").replace("CONFIRMED_", "")
            ax_fold.set_title(
                f"Folded P = {float(per):.6f} d (R^2 = {float(r2_val or 0):.3f}, {short_cls})",
                fontsize=8.5,
                fontweight="bold",
            )
            ax_fold.set_xlim(0.0, 2.0)
            ax_fold.grid(alpha=0.25)
            ax_fold.legend(fontsize=6.5, loc="best")
        else:
            ax_fold.text(0.5, 0.5, "Insufficient archival epochs", ha="center", va="center", transform=ax_fold.transAxes)

        # Col 3: WISE / NEOWISE 2014-2024 single exposures + seasonal medians
        sub_ir_raw = df_arch[(df_arch["diaObjectId"] == oid) & (df_arch["regime"] == "mid_ir")] if not df_arch.empty else pd.DataFrame()
        sub_ir_sea = df_wise_seasons[df_wise_seasons["diaObjectId"] == oid] if not df_wise_seasons.empty else pd.DataFrame()
        ir_colors = {"W1": "#1d3557", "W2": "#d62828"}
        for wb in ("W1", "W2"):
            rpts = sub_ir_raw[sub_ir_raw["band"] == wb] if not sub_ir_raw.empty else pd.DataFrame()
            if not rpts.empty:
                ax_ir.scatter(
                    _mjd_to_year(rpts["mjd"].to_numpy()),
                    rpts["mag_native"].to_numpy(),
                    s=7,
                    alpha=0.18,
                    color=ir_colors[wb],
                )
            spts = sub_ir_sea[sub_ir_sea["band"] == wb] if not sub_ir_sea.empty else pd.DataFrame()
            if not spts.empty:
                ax_ir.errorbar(
                    _mjd_to_year(spts["mjd"].to_numpy()),
                    spts["mag_vega"].to_numpy(),
                    yerr=spts["mag_err"].to_numpy(),
                    fmt="o-",
                    ms=4.0,
                    lw=1.1,
                    color=ir_colors[wb],
                    label=f"NEOWISE {wb} (seasonal)",
                )
        ax_ir.invert_yaxis()
        ax_ir.set_ylabel("Mid-IR Vega [mag]", fontsize=8.4)
        w1_ptp = summary.get("w1_peak_to_peak_mag")
        ptp_str = f"Delta W1 = {w1_ptp:.2f} mag" if w1_ptp is not None else "No WISE match"
        ax_ir.set_title(f"10-Yr NEOWISE-R Mid-IR ({ptp_str})", fontsize=8.6, fontweight="bold")
        ax_ir.grid(alpha=0.25)
        if not sub_ir_sea.empty:
            ax_ir.legend(fontsize=6.8, loc="best")

    axes[-1, 0].set_xlabel("Epoch [Julian Year]", fontsize=9.0)
    axes[-1, 1].set_xlabel("Pulsation Phase (Two Cycles)", fontsize=9.0)
    axes[-1, 2].set_xlabel("Epoch [Julian Year]", fontsize=9.0)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_injection_recovery_completeness(
    sim_result: dict,
    rate_summary: dict,
    out_path: Path,
) -> Path:
    """Render a 3-panel Murakawa injection-recovery completeness & 10-yr Southern FccSN forecast figure."""
    fig, axes = plt.subplots(1, 3, figsize=(15.8, 4.9), dpi=300)

    df_gf = pd.DataFrame(sim_result["grid_g_vs_fdrop"])
    piv = df_gf.pivot(index="f_drop", columns="g_mag", values="eff_recovered").sort_index(ascending=True)

    # Panel A: 2D Heatmap over uniform (G_0, f_drop) grid
    ax0 = axes[0]
    g_vals = piv.columns.to_numpy(dtype=float)
    f_vals = piv.index.to_numpy(dtype=float)
    dg = float(g_vals[1] - g_vals[0]) * 0.5 if len(g_vals) > 1 else 0.5
    df_step = float(f_vals[1] - f_vals[0]) * 0.5 if len(f_vals) > 1 else 0.09
    im = ax0.imshow(
        piv.to_numpy(dtype=float),
        origin="lower",
        aspect="auto",
        cmap="viridis",
        vmin=0.0,
        vmax=1.0,
        extent=[g_vals.min() - dg, g_vals.max() + dg, f_vals.min() - df_step, f_vals.max() + df_step],
    )
    cbar = plt.colorbar(im, ax=ax0, fraction=0.046, pad=0.03)
    cbar.set_label("End-to-End Recovery Completeness", fontsize=8.4)
    for i_f, fv in enumerate(f_vals):
        for j_g, gv in enumerate(g_vals):
            val = float(piv.iloc[i_f, j_g])
            txt_col = "white" if val < 0.45 else "black"
            ax0.text(gv, fv, f"{val:.2f}", ha="center", va="center", fontsize=6.6, color=txt_col, fontweight="bold")
    ax0.axvline(15.85, color="#ff595e", ls="--", lw=1.2, label="30s Saturation Cliff (G~15.85)")
    ax0.axvline(21.8, color="#ffd166", ls=":", lw=1.2, label="5-sigma Alert Limit (G~21.8)")
    ax0.set_xlabel("Baseline Progenitor Gaia G [mag]", fontsize=8.8)
    ax0.set_ylabel("Fractional Flux Disappearance (f_drop)", fontsize=8.8)
    ax0.set_title("A. Murakawa Collapse Completeness (G vs. f_drop)", fontsize=9.4, fontweight="bold")
    ax0.legend(loc="lower center", fontsize=6.8, framealpha=0.9)

    # Panel B: Stage-by-Stage Survival at Solitary Collapse (f_drop = 1.0) + Binary Companion
    ax1 = axes[1]
    sol = df_gf[np.isclose(df_gf["f_drop"], 1.0)].sort_values("g_mag")
    ax1.plot(sol["g_mag"], sol["eff_unsat"], "o--", color="#6c757d", lw=1.2, ms=4.5, label="1. Unsaturated Core Gate")
    ax1.plot(sol["g_mag"], sol["eff_alert_persist"], "s-.", color="#457b9d", lw=1.3, ms=4.5, label="2. >=5 Neg Alerts & Span >=15d")
    ax1.plot(sol["g_mag"], sol["eff_sql_prefilter"], "^:", color="#e9c46a", lw=1.4, ms=5.0, label="3. + Dipole (<0.35) & Drop (>=25%)")
    ax1.plot(sol["g_mag"], sol["eff_recovered"], "*-", color="#d62828", lw=1.9, ms=7.0, label="4. Final Recovered (f_drop=1.0)")

    nearest_bin = float(df_gf.iloc[(df_gf["f_drop"] - 0.82).abs().argsort()]["f_drop"].iloc[0])
    bin_sub = df_gf[np.isclose(df_gf["f_drop"], nearest_bin)].sort_values("g_mag")
    ax1.plot(bin_sub["g_mag"], bin_sub["eff_recovered"], "d-", color="#2a9d8f", lw=1.3, ms=4.5, label=f"Binary Companion (f_drop={nearest_bin:.2f})")
    ax1.set_ylim(-0.03, 1.05)
    ax1.set_xlabel("Baseline Progenitor Gaia G [mag]", fontsize=8.8)
    ax1.set_ylabel("Cumulative Selection Efficiency", fontsize=8.8)
    ax1.set_title("B. Single-Visit Rubin Detection Window (15.9 <= G <= 21.8)", fontsize=9.4, fontweight="bold")
    ax1.grid(alpha=0.25)
    ax1.legend(fontsize=6.9, loc="upper right")

    # Panel C: Completeness-Corrected Southern Rate Upper Bound & 10-Yr Forecast vs. LBT
    ax2 = axes[2]
    df_fc = pd.DataFrame(rate_summary["rubin_10yr_southern_forecast"])
    yrs = df_fc["survey_year"].to_numpy(dtype=float)
    r99_gal = df_fc["rate_99_gal_mc_per_star_yr"].to_numpy(dtype=float)
    r99_lv = df_fc["rate_99_upper_per_star_yr"].to_numpy(dtype=float)
    ax2.plot(yrs, r99_gal, "s--", color="#457b9d", lw=1.5, ms=5.0, label="MW + LMC/SMC Alert Stream Only")
    ax2.plot(yrs, r99_lv, "o-", color="#1d3557", lw=2.0, ms=6.0, label="Southern Rubin + <15 Mpc RSGs")
    y1_g170 = float(rate_summary["year1_distant_stellar_g170"]["completeness_corrected_rate_99_upper"])
    ax2.scatter([1.0], [y1_g170], marker="*", s=115, color="#e63946", zorder=6, label=f"Year-1 Distant G<=17 ({y1_g170:.2e})")

    r_cc = 1.43e-6
    ax2.axhline(r_cc, color="#6c757d", ls=":", lw=1.1, label="100% RSG Collapse (tau_RSG = 0.7 Myr)")
    ax2.axhspan(0.04 * r_cc, 0.39 * r_cc, color="#2a9d8f", alpha=0.20, label="LBT 11-Galaxy Band (f_FccSN = 0.16+0.23/-0.12)")
    ax2.axhline(0.16 * r_cc, color="#2a9d8f", ls="-.", lw=1.2)
    ax2.set_yscale("log")
    ax2.set_xlim(0.6, 10.5)
    ax2.set_ylim(3e-8, 3e-3)
    ax2.set_xlabel("Rubin LSST Survey Year (LMC/SMC + LV Active Yr >= 2)", fontsize=8.8)
    ax2.set_ylabel("FccSN Rate per Monitored Star [star^-1 yr^-1]", fontsize=8.8)
    ax2.set_title("C. Completeness-Corrected Rate vs. LBT & RSG Problem", fontsize=9.4, fontweight="bold")
    ax2.grid(alpha=0.25, which="both")
    ax2.legend(fontsize=6.6, loc="upper right")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_pre_template_blindspot_audit(
    df_def: pd.DataFrame,
    tmpl_stats: dict,
    df_neo: pd.DataFrame,
    out_path: Path,
) -> Path:
    """Render a 3-panel figure closing the 2017–2025 pre-template disappearance blind spot."""
    fig, axes = plt.subplots(1, 3, figsize=(15.8, 4.9), dpi=300)

    # Panel A: Channel A — 2025 Rubin templateFlux vs. Gaia DR4 Synthetic AB Deficit Scan
    ax0 = axes[0]
    p05 = float(tmpl_stats.get("p05_tmpl_minus_gaia_mag", -0.15))
    p50 = float(tmpl_stats.get("p50_tmpl_minus_gaia_mag", 0.0))
    p95 = float(tmpl_stats.get("p95_tmpl_minus_gaia_mag", 0.20))
    ax0.axhspan(p05, p95, color="#a8dadc", alpha=0.45, label=f"90% Stellar Locus ([{p05:+.2f}, {p95:+.2f}] mag)")
    ax0.axhline(p50, color="#1d3557", ls="-", lw=1.2, label=f"Population Median ({p50:+.3f} mag)")
    ax0.axhline(1.0, color="#d62828", ls="--", lw=1.2, label=">=60% Missing Template Light (+1.0 mag)")
    if not df_def.empty:
        is_static = df_def["deficit_disposition"] == "STATIC_PRETEMPLATE_DEFICIT_CANDIDATE"
        var_pts = df_def[~is_static]
        stat_pts = df_def[is_static]
        if not var_pts.empty:
            ax0.scatter(
                var_pts["gaia_g_mag"],
                var_pts["median_tmpl_minus_gaia_mag"],
                s=48,
                color="#f4a261",
                edgecolors="black",
                linewidths=0.55,
                label=f"Variables / Deblends (N={len(var_pts)})",
            )
        if not stat_pts.empty:
            ax0.scatter(
                stat_pts["gaia_g_mag"],
                stat_pts["median_tmpl_minus_gaia_mag"],
                s=75,
                marker="*",
                color="#e63946",
                edgecolors="black",
                linewidths=0.65,
                label=f"Static Deficit Candidates (N={len(stat_pts)})",
            )
    ax0.set_xlim(15.85, 18.65)
    ax0.set_ylim(-0.5, max(3.2, float(df_def["median_tmpl_minus_gaia_mag"].max()) + 0.35 if not df_def.empty else 3.2))
    n_chk = int(tmpl_stats.get("n_unsat_distant_stars_checked", 0))
    ax0.set_xlabel("Gaia DR4 Baseline G [mag]", fontsize=8.8)
    ax0.set_ylabel("m_Rubin_Template(2025) - m_Gaia_AB(2017-20) [mag]", fontsize=8.6)
    ax0.set_title(f"A. Rubin Template Deficit Scan (N={n_chk:,} Stars)", fontsize=9.3, fontweight="bold")
    ax0.grid(alpha=0.25)
    ax0.legend(fontsize=6.8, loc="upper left")

    # Panel B: Channel B — 2014–2017 Early vs. 2023–2024 Final NEOWISE-R Bolometric Survival
    ax1 = axes[1]
    valid_ir = df_neo[df_neo["w1_early_vega"].notna() & df_neo["w1_late_vega"].notna()].copy() if not df_neo.empty else pd.DataFrame()
    cohort_colors = {
        "LMC_SUPERGIANT": "#7209b7",
        "SMC_SUPERGIANT": "#4361ee",
        "DISK_SG_IN_RUBIN": "#e63946",
        "DISK_SG_SOUTHERN": "#2a9d8f",
    }
    if not valid_ir.empty:
        for cname, cgrp in valid_ir.groupby("cohort"):
            ax1.scatter(
                cgrp["w1_early_vega"],
                cgrp["delta_w1_late_minus_early"],
                s=34,
                alpha=0.82,
                color=cohort_colors.get(str(cname), "#555555"),
                edgecolors="black",
                linewidths=0.4,
                label=f"{cname} (N={len(cgrp)})",
            )
    ax1.axhline(0.0, color="#1d3557", ls=":", lw=1.0)
    ax1.axhline(1.0, color="#d62828", ls="--", lw=1.2, label="Bolometric Disappearance Cut (+1.0 mag)")
    ax1.axhline(-0.6, color="#6a4c93", ls="-.", lw=1.1, label="IR Dust Brightening (-0.6 mag)")
    ax1.set_ylim(-1.3, 1.6)
    ax1.invert_xaxis()
    ax1.set_xlabel("Early NEOWISE W1 (2014–2017 Median) [Vega mag]", fontsize=8.8)
    ax1.set_ylabel("Delta W1 (2023–2024 minus 2014–2017) [mag]", fontsize=8.8)
    ax1.set_title("B. 10-Yr NEOWISE-R Bolometric Survival (Zero Alert Bias)", fontsize=9.3, fontweight="bold")
    ax1.grid(alpha=0.25)
    ax1.legend(fontsize=6.6, loc="upper left")

    # Panel C: Progenitor CMD Coverage of the Audited Zero-Alert Supergiant Sample
    ax2 = axes[2]
    if not df_neo.empty:
        survived = df_neo[df_neo["survival_status"].isin(["SURVIVED_BOLOMETRICALLY_STABLE", "IR_BRIGHTENING_DUST_EPISODE"])]
        other = df_neo[~df_neo["survival_status"].isin(["SURVIVED_BOLOMETRICALLY_STABLE", "IR_BRIGHTENING_DUST_EPISODE"])]
        if not other.empty:
            ax2.scatter(other["bp_rp"], other["absmag_g0"], s=28, color="#adb5bd", alpha=0.7, label=f"Unmatched/Crowded IR (N={len(other)})")
        if not survived.empty:
            sc = ax2.scatter(
                survived["bp_rp"],
                survived["absmag_g0"],
                c=survived["delta_w1_late_minus_early"].fillna(0.0),
                cmap="coolwarm",
                vmin=-0.6,
                vmax=0.6,
                s=44,
                edgecolors="black",
                linewidths=0.45,
                label=f"Bolometrically Survived 2024 (N={len(survived)})",
            )
            cbar = plt.colorbar(sc, ax=ax2, fraction=0.046, pad=0.03)
            cbar.set_label("Delta W1 (2023-24 - 2014-17) [mag]", fontsize=8.2)
    ax2.invert_yaxis()
    ax2.axhspan(-9.0, -6.2, color="#ffd166", alpha=0.14, label="Smartt RSG Problem Regime (~17-30 M_sun)")
    ax2.set_xlabel("Gaia DR4 G_BP - G_RP [mag]", fontsize=8.8)
    ax2.set_ylabel("Extinction-Corrected M_{G,0} [mag]", fontsize=8.8)
    ax2.set_title("C. Audited Supergiant CMD (LMC, SMC & Southern Disk)", fontsize=9.3, fontweight="bold")
    ax2.grid(alpha=0.25)
    ax2.legend(fontsize=6.6, loc="lower left")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_m31_m33_supergiant_audit(
    df_members: pd.DataFrame,
    ds1_summary: dict[str, Any],
    df_surv: pd.DataFrame,
    out_path: Path,
) -> Path:
    """3-panel 300 DPI figure: M31/M33 Gaia DR4 CMD, M31-2014-DS1 recovery, and NEOWISE-R survival."""
    fig, axes = plt.subplots(1, 3, figsize=(15.8, 4.9), dpi=300)

    # Panel A: M31 & M33 Gaia DR4 CMD
    ax0 = axes[0]
    if not df_members.empty:
        for gal, col, mk in [("M31", "#2563eb", "o"), ("M33", "#059669", "^")]:
            sub = df_members[df_members["galaxy"] == gal]
            if not sub.empty:
                ax0.scatter(
                    sub["bp_rp"],
                    sub["absmag_g_est"],
                    s=12,
                    alpha=0.55,
                    color=col,
                    marker=mk,
                    label=f"{gal} Gaia DR4 (N={len(sub)})",
                )
    ax0.invert_yaxis()
    ax0.axhspan(-9.2, -6.0, color="#ffd166", alpha=0.16, label="Luminous Supergiant Regime")
    ax0.set_xlabel(r"Gaia DR4 $G_{\mathrm{BP}} - G_{\mathrm{RP}}$ [mag]", fontsize=8.8)
    ax0.set_ylabel(r"$M_{G,0}$ [mag] ($D_{\mathrm{M31}}=785$, $D_{\mathrm{M33}}=840$ kpc)", fontsize=8.5)
    ax0.set_title("A. Gaia DR4 M31 & M33 Evolved Supergiants", fontsize=9.3, fontweight="bold")
    ax0.grid(alpha=0.25)
    ax0.legend(fontsize=7.0, loc="lower left")

    # Panel B: M31-2014-DS1 Independent 14-Yr unWISE Co-Add Difference Recovery
    ax1 = axes[1]
    w1_curve = ds1_summary.get("w1_curve", [])
    w2_curve = ds1_summary.get("w2_curve", [])
    if w1_curve:
        yrs1 = [c["year"] for c in w1_curve]
        flx1 = [c["flux_diff_vs_2024_nmgy"] for c in w1_curve]
        err1 = [c["flux_diff_err_nmgy"] for c in w1_curve]
        ax1.errorbar(yrs1, flx1, yerr=err1, fmt="-o", color="#dc2626", lw=1.8, ms=5.0, capsize=2.5, label=r"unWISE $W1$ (3.4 $\mu$m) $\Delta F$")
    if w2_curve:
        yrs2 = [c["year"] for c in w2_curve]
        flx2 = [c["flux_diff_vs_2024_nmgy"] for c in w2_curve]
        err2 = [c["flux_diff_err_nmgy"] for c in w2_curve]
        ax1.errorbar(yrs2, flx2, yerr=err2, fmt="--s", color="#ea580c", lw=1.5, ms=4.5, capsize=2.5, alpha=0.88, label=r"unWISE $W2$ (4.6 $\mu$m) $\Delta F$")
    ax1.axhline(0.0, color="black", ls=":", lw=1.0, label="2023-24 Zero-Flux Floor (NEO11)")
    ax1.axvline(2017.5, color="#6b7280", ls="--", lw=1.0, label="Peak MIR Brightening (NEO4)")
    ax1.set_xlim(2009.8, 2024.6)
    status_txt = "RECOVERED" if ds1_summary.get("recovered_in_unwise_coadd") else "CHECK"
    pk_snr = ds1_summary.get("peak_w1_snr", 0.0)
    dw1_drop = ds1_summary.get("delta_w1_peak_to_2021_mag")
    annot = f"Benchmark: {status_txt}\nPeak W1 SNR = {pk_snr:.1f} sigma"
    if dw1_drop is not None:
        annot += f"\nPeak -> 2021 drop = +{dw1_drop:.2f} mag"
    annot += "\n2022-24 W1: < 3 sigma (vanished)"
    ax1.text(
        0.04,
        0.06,
        annot,
        transform=ax1.transAxes,
        fontsize=7.2,
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#ecfdf5" if status_txt == "RECOVERED" else "#fef2f2", "edgecolor": "#059669" if status_txt == "RECOVERED" else "#dc2626", "alpha": 0.92},
    )
    ax1.set_xlabel("Year (AllWISE - NEO11 Co-Adds)", fontsize=8.8)
    ax1.set_ylabel(r"Difference Flux vs. 2023-24 [nmgy]", fontsize=8.8)
    ax1.set_title("B. M31-2014-DS1 unWISE Co-Add Recovery", fontsize=9.3, fontweight="bold")
    ax1.grid(alpha=0.25)
    ax1.legend(fontsize=6.5, loc="upper right")

    # Panel C: 10-Yr unWISE Co-Add Difference SNR across M31 & M33 Supergiants
    ax2 = axes[2]
    if not df_surv.empty and "delta_snr" in df_surv.columns:
        valid = df_surv[df_surv["delta_snr"].notna()].copy()
        if not valid.empty:
            for gal, col in [("M31", "#2563eb"), ("M33", "#059669")]:
                gvals = valid.loc[valid["galaxy"] == gal, "delta_snr"].clip(-12.0, 12.0)
                if not gvals.empty:
                    ax2.hist(gvals, bins=30, range=(-10.0, 10.0), alpha=0.55, color=col, edgecolor="black", lw=0.4, label=f"{gal} (N={len(gvals)})")
            med = float(valid["delta_snr"].median())
            ax2.axvline(med, color="black", ls="-", lw=1.3, label=rf"Median $\Delta$SNR = {med:+.2f}$\sigma$")
            ax2.axvline(-5.0, color="#dc2626", ls="--", lw=1.3, label=r"Fader Trigger ($-5\sigma$)")
        ax2.set_xlabel(r"unWISE $W1$ Difference SNR (2023-24 minus 2014-16) [$\sigma$]", fontsize=8.4)
    elif not df_surv.empty and "delta_w1_mag" in df_surv.columns:
        valid = df_surv[df_surv["delta_w1_mag"].notna()].copy()
        if not valid.empty:
            for gal, col in [("M31", "#2563eb"), ("M33", "#059669")]:
                gvals = valid.loc[valid["galaxy"] == gal, "delta_w1_mag"]
                if not gvals.empty:
                    ax2.hist(gvals, bins=22, range=(-1.0, 1.2), alpha=0.55, color=col, edgecolor="black", lw=0.4, label=f"{gal} (N={len(gvals)})")
            med = float(valid["delta_w1_mag"].median())
            ax2.axvline(med, color="black", ls="-", lw=1.3, label=rf"Median $\Delta W1 = {med:+.3f}$ mag")
            ax2.axvline(0.80, color="#dc2626", ls="--", lw=1.3, label="Fader Trigger (+0.80 mag)")
        ax2.set_xlabel(r"$\Delta W1$ (2023-24 minus 2014-17) [mag]", fontsize=8.8)
    ax2.set_ylabel("Number of M31 / M33 Supergiants", fontsize=8.8)
    ax2.set_title("C. 10-Yr unWISE Co-Add Difference Survival", fontsize=9.3, fontweight="bold")
    ax2.grid(alpha=0.25)
    ax2.legend(fontsize=6.8, loc="upper right")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_magellanic_unwise_coadd_audit(
    df_mc: pd.DataFrame,
    df_surv: pd.DataFrame,
    out_path: Path,
) -> Path:
    """3-panel 300 DPI figure: LMC/SMC Gaia DR4 CMD, 10-yr vs 14-yr Delta W1, and 14-yr survival."""
    fig, axes = plt.subplots(1, 3, figsize=(15.8, 4.9), dpi=300)

    ax0 = axes[0]
    for gal, col, mk in [("LMC", "#2563eb", "o"), ("SMC", "#059669", "^")]:
        sub = df_mc[df_mc["galaxy"] == gal]
        if not sub.empty:
            ax0.scatter(
                sub["bp_rp"],
                sub["absmag_g_est"],
                s=9,
                alpha=0.45,
                color=col,
                marker=mk,
                label=f"{gal} Gaia DR4 (N={len(sub)})",
            )
    ax0.invert_yaxis()
    ax0.set_xlabel(r"Gaia DR4 $G_{\mathrm{BP}} - G_{\mathrm{RP}}$ [mag]", fontsize=8.8)
    ax0.set_ylabel(r"$M_{G,0}$ [mag] ($D_{\mathrm{LMC}}=49.6$, $D_{\mathrm{SMC}}=62.8$ kpc)", fontsize=8.4)
    ax0.set_title("A. Gaia DR4 LMC & SMC Supergiants", fontsize=9.3, fontweight="bold")
    ax0.grid(alpha=0.25)
    ax0.legend(fontsize=7.2, loc="lower left")

    ax1 = axes[1]
    valid = df_surv[df_surv["delta_w1_coadd_mag"].notna() & df_surv["delta_w1_14yr_mag"].notna()].copy()
    if not valid.empty:
        stable = valid[
            (valid["coadd_status"] != "COADD_FADE_CANDIDATE")
            & (valid["coadd_status_14yr"] != "COADD_FADE_CANDIDATE")
        ]
        faders = valid[
            (valid["coadd_status"] == "COADD_FADE_CANDIDATE")
            | (valid["coadd_status_14yr"] == "COADD_FADE_CANDIDATE")
        ]
        ax1.scatter(
            stable["delta_w1_coadd_mag"].clip(-1.5, 1.5),
            stable["delta_w1_14yr_mag"].clip(-1.5, 1.5),
            s=8,
            alpha=0.35,
            color="#3b82f6",
            label=f"Stable / Variable (N={len(stable)})",
        )
        if not faders.empty:
            ax1.scatter(
                faders["delta_w1_coadd_mag"].clip(-1.5, 1.5),
                faders["delta_w1_14yr_mag"].clip(-1.5, 1.5),
                s=36,
                color="#dc2626",
                marker="D",
                edgecolor="black",
                lw=0.6,
                zorder=5,
                label=f"Raw Fade Flags (N={len(faders)})",
            )
    ax1.axvline(0.75, color="#dc2626", ls="--", lw=1.0, alpha=0.75)
    ax1.axhline(0.75, color="#dc2626", ls="--", lw=1.0, alpha=0.75, label="Fader Trigger (+0.75 mag)")
    ax1.set_xlim(-1.2, 1.4)
    ax1.set_ylim(-1.2, 1.4)
    ax1.set_xlabel(r"10-Yr $\Delta W1$ (2023-24 minus 2014-16) [mag]", fontsize=8.5)
    ax1.set_ylabel(r"14-Yr $\Delta W1$ (2023-24 minus 2010 AllWISE) [mag]", fontsize=8.5)
    ax1.set_title("B. Dual-Baseline unWISE Co-Add Stability", fontsize=9.3, fontweight="bold")
    ax1.grid(alpha=0.25)
    ax1.legend(fontsize=6.8, loc="upper left")

    ax2 = axes[2]
    dw14 = df_surv[
        df_surv["delta_w1_14yr_mag"].notna()
        & (df_surv["coadd_status_14yr"] != "COADD_BRIGHT_SATURATED")
    ]
    if not dw14.empty:
        for gal, col in [("LMC", "#2563eb"), ("SMC", "#059669")]:
            gvals = dw14.loc[dw14["galaxy"] == gal, "delta_w1_14yr_mag"].clip(-1.0, 1.2)
            if not gvals.empty:
                ax2.hist(gvals, bins=32, range=(-1.0, 1.2), alpha=0.55, color=col, edgecolor="black", lw=0.4, label=f"{gal} (N={len(gvals)})")
        med = float(dw14["delta_w1_14yr_mag"].median())
        ax2.axvline(med, color="black", ls="-", lw=1.3, label=rf"Median $\Delta W1_{{14}} = {med:+.3f}$ mag")
        ax2.axvline(0.75, color="#dc2626", ls="--", lw=1.3, label="Fader Trigger (+0.75 mag)")
    ax2.set_xlabel(r"14-Yr $\Delta W1$ (2023-24 minus 2010 AllWISE) [mag]", fontsize=8.5)
    ax2.set_ylabel("Number of LMC / SMC Supergiants", fontsize=8.8)
    ax2.set_title("C. 14-Yr LMC & SMC Bolometric Survival", fontsize=9.3, fontweight="bold")
    ax2.grid(alpha=0.25)
    ax2.legend(fontsize=6.8, loc="upper right")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_roman_lmc_nir_audit(
    df_audit: pd.DataFrame,
    detector_footprints: list[dict[str, Any]],
    summary: dict[str, Any],
    out_path: Path,
) -> Path:
    """Plot 3-panel Roman WFI F213 (0.11\"/pix) LMC crowded-bar supergiant & SIF survival audit."""
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.3), dpi=300)

    ax0 = axes[0]
    for k, fp in enumerate(detector_footprints):
        lbl = "Roman WFI F213 Detectors (0.11\"/pix)" if k == 0 else None
        ax0.plot(fp["corners_ra"], fp["corners_dec"], color="#2563eb", lw=0.75, alpha=0.45, label=lbl)
    if not df_audit.empty:
        sg = df_audit[df_audit["cohort"] == "LMC_SUPERGIANT"]
        sif = df_audit[df_audit["cohort"] == "SIF_CROWDED_BAR"]
        if not sif.empty:
            ax0.scatter(
                sif["ra"],
                sif["dec"],
                s=18,
                color="#059669",
                alpha=0.75,
                label=f"Gaia DR4 SIF Bar Stars (N={len(sif)})",
            )
        if not sg.empty:
            ax0.scatter(
                sg["ra"],
                sg["dec"],
                s=34,
                marker="*",
                color="#9333ea",
                edgecolors="black",
                lw=0.4,
                zorder=5,
                label=f"LMC Supergiants (N={len(sg)})",
            )
    ax0.invert_xaxis()
    ax0.set_xlabel("Right Ascension [deg, ICRS]", fontsize=8.5)
    ax0.set_ylabel("Declination [deg, ICRS]", fontsize=8.5)
    ax0.set_title("A. Roman WFI F213 LMC Central Bar Mosaic", fontsize=9.3, fontweight="bold")
    ax0.grid(alpha=0.25)
    ax0.legend(fontsize=6.8, loc="best")

    ax1 = axes[1]
    if not df_audit.empty:
        valid = df_audit[df_audit["arch_nir_mag"].notna() & df_audit["roman_nir_mag"].notna()]
        for coh, col, mk, lbl in [
            ("SIF_CROWDED_BAR", "#059669", "o", "SIF Crowded-Bar"),
            ("LMC_SUPERGIANT", "#9333ea", "s", "LMC Supergiant"),
        ]:
            sub = valid[valid["cohort"] == coh]
            if not sub.empty:
                ax1.scatter(
                    sub["arch_nir_mag"],
                    sub["roman_nir_mag"],
                    s=20,
                    marker=mk,
                    color=col,
                    alpha=0.72,
                    label=f"{lbl} (N={len(sub)})",
                )
        ax1.plot([10.5, 21.0], [10.5, 21.0], color="black", lw=1.1, ls="-", label="1:1 Bolometric Survival")
        ax1.plot([10.5, 21.0], [12.0, 22.5], color="#dc2626", lw=1.0, ls="--", label="Fade Trigger (+1.5 mag)")
    ax1.set_xlim(19.5, 11.0)
    ax1.set_ylim(20.5, 11.0)
    ax1.set_xlabel(r"Archival Calibrated $F213_{\mathrm{AB}}$ (2MASS $K_s$ / Gaia DR4) [mag]", fontsize=8.5)
    ax1.set_ylabel(r"Roman WFI $F213_{\mathrm{AB}}$ ($2.13\,\mu\mathrm{m}$, $0.11''/\mathrm{pix}$) [mag]", fontsize=8.5)
    ax1.set_title("B. 0.11\"/pix Crowded-Bar NIR Survival", fontsize=9.3, fontweight="bold")
    ax1.grid(alpha=0.25)
    ax1.legend(fontsize=6.8, loc="upper left")

    ax2 = axes[2]
    if not df_audit.empty:
        unsat = df_audit[
            (df_audit["nir_status"] == "SURVIVED_NIR")
            & df_audit["delta_nir_mag"].notna()
            & (df_audit["arch_nir_mag"] > 14.5)
        ]["delta_nir_mag"].clip(-1.5, 1.8)
        if not unsat.empty:
            ax2.hist(
                unsat,
                bins=24,
                range=(-1.5, 1.8),
                color="#2563eb",
                alpha=0.62,
                edgecolor="black",
                lw=0.45,
                label=f"Unsaturated Survivors (N={len(unsat)})",
            )
            med_dm = float(unsat.median())
            ax2.axvline(med_dm, color="black", lw=1.2, label=rf"Median $\Delta m_{{F213}} = {med_dm:+.3f}$ mag")
        ax2.axvline(1.5, color="#dc2626", ls="--", lw=1.2, label="Fader Trigger (+1.5 mag)")
    med_sep = summary.get("median_sep_arcsec")
    sep_txt = (
        f"Median astrometric offset: {float(med_sep)*1000:.0f} mas\n"
        f"{summary.get('n_survived_nir', 0)}/{summary.get('n_audited', 0)} survived"
        if med_sep
        else ""
    )
    if sep_txt:
        ax2.text(
            0.04,
            0.82,
            sep_txt,
            transform=ax2.transAxes,
            fontsize=7.4,
            bbox={"boxstyle": "round,pad=0.3", "fc": "#f8fafc", "ec": "#cbd5e1"},
        )
    ax2.set_xlabel(r"$\Delta m_{F213} = m_{\mathrm{Roman}} - m_{\mathrm{archival}}$ [mag]", fontsize=8.5)
    ax2.set_ylabel("Audited LMC Bar Progenitors", fontsize=8.8)
    ax2.set_title("C. Roman F213 Residual & Zero-Dropout Bound", fontsize=9.3, fontweight="bold")
    ax2.grid(alpha=0.25)
    ax2.legend(fontsize=6.8, loc="upper right")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path
