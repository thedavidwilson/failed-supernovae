"""Generate 300 DPI Figure 2 for Paper 2: unWISE W1 difference cutouts & diagnostics for both M31 outliers."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from failed_sne.unwise_coadd import (
    compute_incremental_coadd,
    forced_aperture_photometry,
    load_unwise_cumulative_tile,
)


def _cutout(img: np.ndarray, x: float, y: float, half: int = 15) -> np.ndarray:
    ix, iy = int(round(x)), int(round(y))
    return img[iy - half : iy + half + 1, ix - half : ix + half + 1]


def main() -> None:
    repo = Path(__file__).resolve().parent.parent
    out_dir = repo / "paper_m31_m33"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load cached tiles for M31-2014-DS1 (0118p408) and brightening hypergiant (0098p408)
    targets = [
        ("M31-2014-DS1 (Gaia DR4 369287369785313152)", 11.306145, 41.542540, "0118p408"),
        ("M31 Brightening Hypergiant (Gaia DR4 369120145234465024)", 10.567168, 40.326635, "0098p408"),
    ]

    fig, axes = plt.subplots(2, 4, figsize=(15.2, 7.2), dpi=300)

    df_ds1 = pd.read_parquet(repo / "data" / "processed" / "m31_2014_ds1_unwise_coadd.parquet")

    for row_idx, (title, ra, dec, tile) in enumerate(targets):
        img_a, n_a, iv_a, wcs = load_unwise_cumulative_tile("allwise", tile, band="w1")
        img_n3, n_n3, iv_n3, _ = load_unwise_cumulative_tile("neo3", tile, band="w1")
        img_n9, n_n9, iv_n9, _ = load_unwise_cumulative_tile("neo9", tile, band="w1")
        img_n11, n_n11, iv_n11, _ = load_unwise_cumulative_tile("neo11", tile, band="w1")

        early_img, early_var = compute_incremental_coadd(img_n3, n_n3, iv_n3, img_a, n_a, iv_a)
        late_img, late_var = compute_incremental_coadd(img_n11, n_n11, iv_n11, img_n9, n_n9, iv_n9)
        allw_img, allw_var = compute_incremental_coadd(img_a, n_a, iv_a, None, None, None)
        diff_img = late_img - early_img
        diff_var = early_var + late_var

        x, y = wcs.all_world2pix(ra, dec, 0)
        xf, yf = float(x), float(y)

        c_early = _cutout(early_img, xf, yf, half=15)
        c_late = _cutout(late_img, xf, yf, half=15)
        c_diff = _cutout(diff_img, xf, yf, half=15)

        vmin, vmax = np.nanpercentile(c_early, [5, 99.2])
        dlim = max(abs(np.nanpercentile(c_diff, 1)), abs(np.nanpercentile(c_diff, 99)), 80.0)

        for col_idx, (stamp, stitle, cmap, lo, hi) in enumerate([
            (c_early, "2014-16 unWISE W1", "magma", vmin, vmax),
            (c_late, "2023-24 unWISE W1", "magma", vmin, vmax),
            (c_diff, "Diff (2023-24 minus 2014-16)", "RdBu_r", -dlim, dlim),
        ]):
            ax = axes[row_idx, col_idx]
            ax.imshow(stamp, origin="lower", cmap=cmap, vmin=lo, vmax=hi)
            ax.plot(15, 15, "+", color="#22c55e", ms=10, mew=1.5)
            ax.set_xticks([])
            ax.set_yticks([])
            ax.set_title(stitle, fontsize=8.8, fontweight="bold")
            if col_idx == 0:
                ax.set_ylabel(title.split("(")[0].strip(), fontsize=8.5, fontweight="bold")

        ax_p = axes[row_idx, 3]
        if row_idx == 0:
            w1 = df_ds1[df_ds1["band"] == "W1"].sort_values("year")
            w2 = df_ds1[df_ds1["band"] == "W2"].sort_values("year")
            merged = w1.merge(w2, on="year", suffixes=("_w1", "_w2"))
            valid = merged[merged["mag_diff_vega_w1"].notna() & merged["mag_diff_vega_w2"].notna()]
            color_w1_w2 = valid["mag_diff_vega_w1"] - valid["mag_diff_vega_w2"]
            ax_p.plot(valid["year"], color_w1_w2, "-o", color="#7c3aed", lw=1.8, ms=5.5, label=r"$W1 - W2$ [Vega]")
            ax_p.axvline(2017.5, color="#6b7280", ls="--", lw=1.0, label="2017 Peak (NEO4)")
            ax_p.set_xlabel("Year", fontsize=8.5)
            ax_p.set_ylabel(r"Difference Color $W1 - W2$ [mag]", fontsize=8.5)
            ax_p.set_title("Dust-Shell Cooling (M31-2014-DS1)", fontsize=8.8, fontweight="bold")
            ax_p.grid(alpha=0.25)
            ax_p.legend(fontsize=7.2, loc="upper left")
        else:
            ap0 = forced_aperture_photometry(allw_img, allw_var, xf, yf)
            ap1 = forced_aperture_photometry(early_img, early_var, xf, yf)
            ap2 = forced_aperture_photometry(late_img, late_var, xf, yf)
            ap_d = forced_aperture_photometry(diff_img, diff_var, xf, yf)
            yrs = [2010.5, 2015.5, 2023.8]
            flx = [ap0["flux_nmgy"], ap1["flux_nmgy"], ap2["flux_nmgy"]]
            err = [ap0["flux_err_nmgy"], ap1["flux_err_nmgy"], ap2["flux_err_nmgy"]]
            print(
                f"Brightening hypergiant W1 flux: 2010={flx[0]:.1f}+/-{err[0]:.1f}, "
                f"2014-16={flx[1]:.1f}+/-{err[1]:.1f}, 2023-24={flx[2]:.1f}+/-{err[2]:.1f}, "
                f"diff={ap_d['flux_nmgy']:+.1f}+/-{ap_d['flux_err_nmgy']:.1f} ({ap_d['snr']:+.1f} sigma)"
            )
            ax_p.errorbar(yrs, flx, yerr=err, fmt="-s", color="#2563eb", lw=1.8, ms=6.0, capsize=3.0, label=r"unWISE $W1$ Flux")
            ax_p.set_xlabel("Year", fontsize=8.5)
            ax_p.set_ylabel(r"Aperture $W1$ Flux [nmgy]", fontsize=8.5)
            ax_p.set_title(r"Gaia DR4 369120145234465024 ($M_{G,0}=-7.98$)", fontsize=8.5, fontweight="bold")
            ax_p.grid(alpha=0.25)
            ax_p.legend(fontsize=7.2, loc="upper left")

    fig.tight_layout()
    out_png = out_dir / "fig2_outliers_cutouts_and_curves.png"
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)
    print("Saved:", out_png)


if __name__ == "__main__":
    main()
