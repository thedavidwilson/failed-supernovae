"""Publication-quality diagnostic figures for the Gaia DR4 x Rubin Failed-SNe survey."""

from __future__ import annotations

from pathlib import Path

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
) -> Path:
    """Plot Rubin Year-1 alert sky coverage, Gaia DR4 supergiant cohorts, and fader candidates."""
    fig, ax = plt.subplots(figsize=(11.5, 5.6), dpi=150)

    if not hp_df.empty:
        sc = ax.scatter(
            hp_df["mean_ra"],
            hp_df["mean_dec"],
            c=np.log10(np.maximum(hp_df["n_neg_alerts"].to_numpy(dtype=float), 1.0)),
            s=5.5,
            cmap="Blues",
            alpha=0.65,
             edgecolors="none",
            label="Rubin LSST Active HEALPix-9 (log10 N_neg alerts)",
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
            label=f"Shortlisted Negative-Flux Stellar Faders (N={len(cand_df)})",
        )

    ax.axhline(-51.16, color="#d62828", ls="--", lw=1.1, alpha=0.8, label="Year-1 Rubin Alert Southern Limit (Dec = -51.2 deg)")
    ax.annotate("LMC (SIF + lmc_smc_members)", xy=(81.3, -69.8), xytext=(105, -73), fontsize=8.0, fontweight="bold", color="#5a189a", arrowprops={"arrowstyle": "->", "color": "#5a189a", "lw": 0.9})
    ax.annotate("SMC", xy=(12.8, -73.1), xytext=(28, -78), fontsize=8.0, fontweight="bold", color="#5a189a", arrowprops={"arrowstyle": "->", "color": "#5a189a", "lw": 0.9})
    ax.annotate("Baade's Window / SGR I (SIF + Rubin Bulge)", xy=(270.3, -30.1), xytext=(190, -58), fontsize=8.0, fontweight="bold", color="#b54500", arrowprops={"arrowstyle": "->", "color": "#b54500", "lw": 0.9})

    ax.set_xlim(360, 0)
    ax.set_ylim(-85, 18)
    ax.set_xlabel("Right Ascension [deg, ICRS]", fontsize=9.5)
    ax.set_ylabel("Declination [deg, ICRS]", fontsize=9.5)
    ax.set_title("Gaia DR4 Southern Supergiant Progenitors vs. Live Rubin LSST Negative-Flux Alert Footprint", fontsize=11, fontweight="bold")
    ax.grid(alpha=0.25)
    ax.legend(loc="upper left", fontsize=7.8, framealpha=0.9)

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
    fig, ax = plt.subplots(figsize=(8.0, 6.4), dpi=150)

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
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.8), dpi=150)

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
    fig, ax = plt.subplots(figsize=(6.8, 5.2), dpi=150)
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
