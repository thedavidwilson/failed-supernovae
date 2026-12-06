"""FITS cutout WCS parsing, Difference-stamp artifact diagnostics, and 3-panel rendering.

Renders WCS-aligned Rubin LSST Science | Template | Difference postage stamps overlaid with
Gaia DR4 nominal + SIF (`crowded_field_source`) neighbor crosshairs and multi-band light curves
for multimodal inspection by `gemini-decision-1` and `gemini-4-hydrogen`.
"""

from __future__ import annotations

import gzip
import io
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from astropy.io import fits
from astropy.visualization import AsinhStretch, AsymmetricPercentileInterval, ImageNormalize
from astropy.wcs import WCS

from failed_sne.lightcurve_models import RUBIN_EFF_WAVELENGTH_UM, piecewise_fader_profile


@dataclass
class StampDiagnostics:
    """Quantitative pixel-level Difference-image hygiene metrics."""

    cutout_shape: tuple[int, int]
    pixel_scale_arcsec: float
    diff_center_snr: float
    pos_to_neg_lobe_ratio: float       # > 0.35 indicates dipole / astrometric misregistration or ringing
    central_nan_or_sat_frac: float     # Fraction of NaN/Inf/masked pixels in central 7x7 box
    template_peak_to_bg_snr: float     # Confirms bright progenitor existed in Template image
    science_to_template_core_ratio: float
    is_dipole_or_ringing_suspect: bool
    is_saturated_or_masked_core: bool

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["cutout_shape"] = list(self.cutout_shape)
        return d


def load_fits_cutout_bytes(raw_bytes: bytes) -> tuple[np.ndarray, fits.Header]:
    """Unpack raw or gzip-compressed FITS cutout bytes into (2D float array, Header)."""
    buf = raw_bytes
    if raw_bytes[:2] == b"\x1f\x8b":
        buf = gzip.decompress(raw_bytes)
    with fits.open(io.BytesIO(buf), memmap=False) as hdul:
        for hdu in hdul:
            if hdu.data is not None and hdu.data.ndim == 2:
                return np.asarray(hdu.data, dtype=np.float64), hdu.header.copy()
    raise ValueError("No 2D image HDU found in FITS cutout bytes.")


def sky_to_stamp_xy(header: fits.Header, ra_deg: float, dec_deg: float, shape: tuple[int, int]) -> tuple[float, float]:
    """Project ICRS (ra, dec) to 0-indexed stamp pixel (x, y) via FITS WCS with tangent fallback."""
    try:
        wcs = WCS(header)
        if wcs.has_celestial:
            x, y = wcs.celestial.world_to_pixel_values(ra_deg, dec_deg)
            if np.isfinite(x) and np.isfinite(y):
                return float(x), float(y)
    except Exception:
        pass
    # Fallback centered on cutout
    ny, nx = shape
    return (nx - 1) / 2.0, (ny - 1) / 2.0


def compute_stamp_diagnostics(
    sci_img: np.ndarray,
    tmpl_img: np.ndarray,
    diff_img: np.ndarray,
    diff_header: fits.Header,
    target_ra: float,
    target_dec: float,
) -> StampDiagnostics:
    """Compute quantitative Difference-stamp dipole, saturation/mask, and flux-ratio diagnostics."""
    ny, nx = diff_img.shape
    cx, cy = sky_to_stamp_xy(diff_header, target_ra, target_dec, (ny, nx))
    ix = int(np.clip(round(cx), 3, nx - 4))
    iy = int(np.clip(round(cy), 3, ny - 4))

    # Estimate pixel scale from WCS or Rubin default 0.20 arcsec/pix
    pix_scale = 0.20
    try:
        wcs = WCS(diff_header)
        if wcs.has_celestial:
            scales = wcs.celestial.proj_plane_pixel_scales()
            pix_scale = float(np.mean([s.to("arcsec").value for s in scales]))
    except Exception:
        pass

    core_diff = diff_img[iy - 3 : iy + 4, ix - 3 : ix + 4]
    core_sci = sci_img[iy - 3 : iy + 4, ix - 3 : ix + 4]
    core_tmpl = tmpl_img[iy - 3 : iy + 4, ix - 3 : ix + 4]

    nan_frac = float(np.mean(~np.isfinite(core_diff) | ~np.isfinite(core_sci) | ~np.isfinite(core_tmpl)))

    # Robust background noise from outer border annulus
    border_mask = np.ones((ny, nx), dtype=bool)
    border_mask[max(0, iy - 8) : min(ny, iy + 9), max(0, ix - 8) : min(nx, ix + 9)] = False
    bg_diff = diff_img[border_mask & np.isfinite(diff_img)]
    sigma_diff = float(1.4826 * np.median(np.abs(bg_diff - np.median(bg_diff)))) if bg_diff.size > 10 else 1.0
    sigma_diff = max(sigma_diff, 1e-6)

    bg_tmpl = tmpl_img[border_mask & np.isfinite(tmpl_img)]
    med_tmpl_bg = float(np.median(bg_tmpl)) if bg_tmpl.size > 10 else 0.0
    sig_tmpl_bg = max(float(1.4826 * np.median(np.abs(bg_tmpl - med_tmpl_bg))) if bg_tmpl.size > 10 else 1.0, 1e-6)

    bg_sci = sci_img[border_mask & np.isfinite(sci_img)]
    med_sci_bg = float(np.median(bg_sci)) if bg_sci.size > 10 else 0.0

    # Positive-to-negative lobe ratio inside 11x11 box around centroid
    lobe_box = diff_img[max(0, iy - 5) : min(ny, iy + 6), max(0, ix - 5) : min(nx, ix + 6)]
    finite_lobe = lobe_box[np.isfinite(lobe_box)]
    if finite_lobe.size > 0:
        max_pos = max(0.0, float(np.max(finite_lobe)))
        max_neg = max(1e-6, float(-np.min(finite_lobe)))
        lobe_ratio = max_pos / max_neg
        min_center = float(np.nanmin(core_diff)) if np.any(np.isfinite(core_diff)) else 0.0
        center_snr = min_center / sigma_diff
    else:
        lobe_ratio = 9.99
        center_snr = 0.0

    tmpl_net = float(np.nansum(core_tmpl - med_tmpl_bg))
    sci_net = float(np.nansum(core_sci - med_sci_bg))
    tmpl_peak_snr = float((np.nanmax(core_tmpl) - med_tmpl_bg) / sig_tmpl_bg) if np.any(np.isfinite(core_tmpl)) else 0.0
    sci_to_tmpl = sci_net / max(tmpl_net, 1e-3) if tmpl_net > 0 else 1.0

    is_dipole = bool(lobe_ratio > 0.38)
    is_sat = bool(nan_frac > 0.05)

    return StampDiagnostics(
        cutout_shape=(int(ny), int(nx)),
        pixel_scale_arcsec=round(pix_scale, 4),
        diff_center_snr=round(center_snr, 2),
        pos_to_neg_lobe_ratio=round(lobe_ratio, 4),
        central_nan_or_sat_frac=round(nan_frac, 4),
        template_peak_to_bg_snr=round(tmpl_peak_snr, 2),
        science_to_template_core_ratio=round(sci_to_tmpl, 4),
        is_dipole_or_ringing_suspect=is_dipole,
        is_saturated_or_masked_core=is_sat,
    )


def render_vetting_card_png(
    output_path: Path,
    candidate_id: str,
    title_subtitle: str,
    sci_img: np.ndarray,
    tmpl_img: np.ndarray,
    diff_img: np.ndarray,
    headers: tuple[fits.Header, fits.Header, fits.Header],
    target_ra: float,
    target_dec: float,
    neighbors: list[dict[str, Any]] | None = None,
    lc_data: dict[str, Any] | None = None,
) -> Path:
    """Render 4-panel vetting card (Science | Template | Difference + Multi-band Light Curve)."""
    fig = plt.figure(figsize=(15.2, 4.4), dpi=140)
    gs = fig.add_gridspec(1, 4, width_ratios=[1.0, 1.0, 1.08, 1.68], wspace=0.38)

    panels = [
        ("Rubin Science (Visit)", sci_img, headers[0], "viridis"),
        ("Rubin Template (Ref)", tmpl_img, headers[1], "viridis"),
        ("Difference (Sci - Tmpl)", diff_img, headers[2], "RdBu_r"),
    ]

    # Shared normalization for Science & Template so fading is directly visible by eye!
    comb = np.concatenate([sci_img[np.isfinite(sci_img)], tmpl_img[np.isfinite(tmpl_img)]])
    if comb.size > 10:
        shared_norm = ImageNormalize(comb, interval=AsymmetricPercentileInterval(5.0, 99.5), stretch=AsinhStretch(0.15))
    else:
        shared_norm = None

    for idx, (label, img, hdr, cmap) in enumerate(panels):
        ax = fig.add_subplot(gs[0, idx])
        clean = np.where(np.isfinite(img), img, np.nan)
        if idx < 2:
            im = ax.imshow(clean, origin="lower", cmap=cmap, norm=shared_norm, interpolation="nearest")
        else:
            finite_d = clean[np.isfinite(clean)]
            vmax = float(np.percentile(np.abs(finite_d), 99.2)) if finite_d.size > 5 else 1.0
            vmax = max(vmax, 1e-3)
            im = ax.imshow(clean, origin="lower", cmap=cmap, vmin=-vmax, vmax=vmax, interpolation="nearest")
            plt.colorbar(im, ax=ax, fraction=0.046, pad=0.03)

        tx, ty = sky_to_stamp_xy(hdr, target_ra, target_dec, img.shape)
        # Open crosshair around Gaia DR4 progenitor so core pixels remain unobstructed
        gap, arm = 2.8, 6.5
        ax.plot([tx - arm, tx - gap], [ty, ty], color="#00ff88", lw=1.6)
        ax.plot([tx + gap, tx + arm], [ty, ty], color="#00ff88", lw=1.6)
        ax.plot([tx, tx], [ty - arm, ty - gap], color="#00ff88", lw=1.6)
        ax.plot([tx, tx], [ty + gap, ty + arm], color="#00ff88", lw=1.6)

        if neighbors:
            for nb in neighbors:
                nx_p, ny_p = sky_to_stamp_xy(hdr, float(nb["ra"]), float(nb["dec"]), img.shape)
                if 0 <= nx_p < img.shape[1] and 0 <= ny_p < img.shape[0]:
                    marker = "D" if nb.get("origin") == "SIF" else "o"
                    col = "#ffaa00" if nb.get("origin") == "SIF" else "#ff55ff"
                    ax.scatter([nx_p], [ny_p], s=42, facecolors="none", edgecolors=col, marker=marker, linewidths=1.3)

        ax.set_title(label, fontsize=9.5, fontweight="bold")
        ax.set_xticks([])
        ax.set_yticks([])

    # Panel 4: Multi-band total-flux light curve + piecewise fader fit
    ax_lc = fig.add_subplot(gs[0, 3])
    band_colors = {"u": "#7b2cbf", "g": "#0077b6", "r": "#2a9d8f", "i": "#e76f51", "z": "#d62828", "y": "#6c757d"}
    if lc_data and len(lc_data.get("mjd", [])) > 0:
        mjd = np.asarray(lc_data["mjd"], dtype=np.float64)
        flux = np.asarray(lc_data["flux_njy"], dtype=np.float64)
        ferr = np.asarray(lc_data["flux_err_njy"], dtype=np.float64)
        b_arr = np.asarray(lc_data["band"], dtype=str)
        f0_map = lc_data.get("band_f0_njy", {})
        for b in sorted(set(b_arr.tolist()), key=lambda k: RUBIN_EFF_WAVELENGTH_UM.get(k, 0.6)):
            m = b_arr == b
            scale = max(float(f0_map.get(b, np.max(flux[m]))), 1.0)
            ax_lc.errorbar(
                mjd[m],
                flux[m] / scale,
                yerr=ferr[m] / scale,
                fmt="o",
                ms=4.2,
                alpha=0.85,
                color=band_colors.get(b, "#333333"),
                label=f"{b} (F0={scale:.0f} nJy)",
            )
        if "t0_mjd" in lc_data and "dt_days" in lc_data and "f_drop_achrom" in lc_data:
            t_grid = np.linspace(float(np.min(mjd)) - 10.0, float(np.max(mjd)) + 10.0, 200)
            s_grid = piecewise_fader_profile(t_grid, float(lc_data["t0_mjd"]), float(lc_data["dt_days"]))
            ax_lc.plot(t_grid, 1.0 - float(lc_data["f_drop_achrom"]) * s_grid, "k--", lw=1.7, label="Piecewise fader")
        ax_lc.axhline(1.0, color="gray", ls=":", lw=0.9)
        ax_lc.axhline(0.0, color="gray", ls="-", lw=0.7, alpha=0.5)
        ax_lc.set_xlabel("MJD [days]", fontsize=8.5)
        ax_lc.set_ylabel("Normalized Total Flux F(t) / F0", fontsize=8.5)
        ax_lc.legend(fontsize=7.0, loc="best", framealpha=0.8)
        ax_lc.grid(alpha=0.25)
    ax_lc.set_title("Multi-band Flux & Fader Fit", fontsize=9.5, fontweight="bold")

    fig.suptitle(f"{candidate_id} — {title_subtitle}", fontsize=10.5, fontweight="bold", y=0.99)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return output_path
