"""Build Paper 2 (M31 & M33) precompiled main.bbl, arXiv tarball, and two-column PDF preview."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

from PIL import Image

PAPER2_DIR = Path(__file__).resolve().parent
REPO_ROOT = PAPER2_DIR.parent
sys.path.insert(0, str(REPO_ROOT / "paper"))
from build_arxiv_bundle import (  # noqa: E402
    build_main_bbl,
    check_brace_and_env_balance,
    parse_bibtex_entries,
)


def build_bbl_and_tarball() -> dict[str, object]:
    tex_text = (PAPER2_DIR / "main.tex").read_text(encoding="utf-8")
    bib_text = (PAPER2_DIR / "references.bib").read_text(encoding="utf-8")

    cited: set[str] = set()
    for m in re.finditer(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}", tex_text):
        for k in m.group(1).split(","):
            cited.add(k.strip())
    entries = parse_bibtex_entries(bib_text)
    bib_keys = {e["ID"] for e in entries}
    missing = sorted(cited - bib_keys)
    if missing:
        raise ValueError(f"Missing BibTeX keys in paper_m31_m33/references.bib: {missing}")

    n_bbl = build_main_bbl(PAPER2_DIR / "references.bib", PAPER2_DIR / "main.bbl")
    brace_check = check_brace_and_env_balance(tex_text, "paper_m31_m33/main.tex")
    (PAPER2_DIR / "00README.XXX").write_text("main.tex toplevelfile\n", encoding="utf-8")

    fig_files = [
        "fig1_m31_m33_supergiant_audit.png",
        "fig2_outliers_cutouts_and_curves.png",
        "fig3_magellanic_unwise_coadd_audit.png",
    ]
    dpi_report = {}
    for fn in fig_files:
        p = PAPER2_DIR / fn
        if not p.exists():
            raise FileNotFoundError(p)
        with Image.open(p) as im:
            dpi_report[fn] = {
                "size": list(im.size),
                "dpi": [round(float(x), 1) for x in im.info.get("dpi", (0, 0))],
            }

    tar_path = PAPER2_DIR / "arxiv_submission_paper2.tar.gz"
    bundle_members = ["main.tex", "main.bbl", "00README.XXX", *fig_files]
    with tarfile.open(tar_path, "w:gz") as tf:
        for name in bundle_members:
            tf.add(PAPER2_DIR / name, arcname=name)

    report = {
        "n_citations": len(cited),
        "n_bbl_entries": n_bbl,
        "missing_citations": missing,
        "brace_and_env_check": brace_check,
        "figures": dpi_report,
        "tarball_bytes": tar_path.stat().st_size,
        "members": bundle_members,
    }
    (PAPER2_DIR / "arxiv_preflight_paper2.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


HTML_DOC = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>A 10-Year Time-Resolved unWISE and Gaia DR4 Census of Disappearing Massive Stars in M31 and M33</title>
<style>
  @page { size: letter; margin: 0.68in 0.65in 0.72in 0.65in; }
  body { font-family: "Georgia", "Times New Roman", serif; font-size: 9.2pt; line-height: 1.38; color: #111; }
  h1 { font-size: 14.5pt; text-align: center; margin: 0 0 6pt 0; line-height: 1.22; }
  .author { text-align: center; font-size: 10.2pt; margin: 0 0 2pt 0; }
  .affil { text-align: center; font-size: 8.5pt; font-style: italic; color: #444; margin: 0 0 10pt 0; }
  .abstract-box { margin: 0 16pt 10pt 16pt; font-size: 8.8pt; text-align: justify; }
  .abstract-title { text-align: center; font-weight: bold; font-size: 9.0pt; letter-spacing: 0.08em; margin-bottom: 4pt; }
  .keywords { font-size: 8.3pt; color: #333; margin: 4pt 16pt 10pt 16pt; }
  .cols { column-count: 2; column-gap: 0.24in; text-align: justify; }
  h2 { font-size: 10.2pt; text-transform: uppercase; letter-spacing: 0.04em; margin: 10pt 0 4pt 0; border-bottom: 0.5pt solid #bbb; padding-bottom: 1.5pt; break-after: avoid; }
  h3 { font-size: 9.2pt; font-style: italic; margin: 7pt 0 3pt 0; break-after: avoid; }
  p { margin: 0 0 5pt 0; text-indent: 10pt; }
  p.noindent { text-indent: 0; }
  .fig { column-span: all; margin: 8pt 0 10pt 0; break-inside: avoid; }
  .fig img { width: 100%; height: auto; display: block; border: 0.3pt solid #ddd; }
  .cap { font-size: 8.2pt; line-height: 1.32; color: #222; margin-top: 4pt; text-align: justify; }
  table { width: 100%; border-collapse: collapse; font-size: 7.9pt; margin: 6pt 0 8pt 0; break-inside: avoid; }
  .wide-table { column-span: all; }
  th, td { padding: 2.5pt 4pt; border-bottom: 0.4pt solid #ccc; }
  th { border-top: 1pt solid #111; border-bottom: 0.8pt solid #111; font-weight: bold; text-align: left; }
  td.num, th.num { text-align: right; }
  tr:last-child td { border-bottom: 1pt solid #111; }
  .eq { text-align: center; margin: 5pt 0; font-style: italic; }
  .refs { font-size: 8.0pt; line-height: 1.28; }
  .refs p { text-indent: -10pt; padding-left: 10pt; margin-bottom: 2.5pt; }
</style>
</head>
<body>
<h1>A 14-Year Time-Resolved unWISE and Gaia DR4 Census of 16,356 Supergiants Across M31, M33, the LMC, and the SMC: Blind Recovery of M31-2014-DS1</h1>
<div class="author">David Wilson</div>
<div class="affil">Independent Researcher; reproducible code and catalogs: https://github.com/thedavidwilson/failed-supernovae</div>

<div class="abstract-box">
  <div class="abstract-title">ABSTRACT</div>
  Failed core-collapse supernovae (FccSNe) that form black holes without an optical explosion leave a luminous evolved star missing across optical and infrared bands. In Paper I, we searched the Southern Milky Way and prepared a Magellanic watchlist using <i>Gaia</i> Data Release 4 (<i>Gaia</i> DR4) and Year-1 Vera C. Rubin Observatory LSST alerts. Here we present a unified four-galaxy Local Group mid-infrared census across M31 (<i>D</i> = 785 kpc), M33 (<i>D</i> = 840 kpc), the LMC (49.6 kpc), and the SMC (62.8 kpc) by pairing 17,088 <i>Gaia</i> DR4 luminous supergiant candidates with 14-year time-resolved <code>unWISE</code> cumulative co-add releases (<code>AllWISE</code> through <code>NEO11</code>, 2010&ndash;2024) across 27 tiles. Auditing 16,356 unsaturated supergiants (10,722 in M31/M33 and 5,634 in LMC/SMC; 217,534.8 star-yr over 13.3 yr) in dual-baseline <i>W1</i> difference imaging confirms M31-2014-DS1 (<i>Gaia</i> DR4 369287369785313152; &minus;88.0&sigma; over 10 yr, &minus;60.5&sigma; over 14 yr, 96.6&sigma; <i>W1</i> peak, zero post-2018 ZTF detections) as the single bolometric disappearance across M31 and M33 after eliminating 14/15 raw flags via ZTF and PSF offsets. Across the LMC and SMC, all 16/16 raw fade flags are hot blue classical Be/&gamma; Cas stars (<i>G</i><sub>BP</sub> &minus; <i>G</i><sub>RP</sub> &isin; [&minus;0.26, +0.04]) undergoing decretion-disk dissipation, leaving zero vanishings among all 2,811 cool Magellanic supergiants. Across all four galaxies (217,534.8 star-yr), recovering one confirmed collapse and zero uncataloged disappearances sets <i>r</i><sub>99,LG</sub> &isin; [2.30 &times; 10<sup>&minus;8</sup>, 3.42 &times; 10<sup>&minus;5</sup>] star<sup>&minus;1</sup> yr<sup>&minus;1</sup> and <i>r</i><sub>99,missed</sub> &lt; 2.12 &times; 10<sup>&minus;5</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup>.
</div>
<div class="keywords"><b>Keywords:</b> Core-collapse supernovae (304); Stellar-mass black holes (1611); Red supergiant stars (1375); Andromeda Galaxy (39); Triangulum Galaxy (1712); Infrared photometry (792)</div>

<div class="cols">
<h2>1. Introduction</h2>
<p class="noindent">Observational limits on Type IIP supernova progenitors show a shortage of exploding red supergiants (RSGs) above <i>M</i><sub>ZAMS</sub> &approx; 16.5&ndash;18 <i>M</i><sub>&odot;</sub> (Smartt 2015). Core-collapse models indicate that stars with compact inner cores fail to revive the stalled neutrino-driven shock and implode into stellar-mass black holes (O&rsquo;Connor &amp; Ott 2011; Sukhbold et al. 2016). When neutrino mass loss unbinds the loosely bound hydrogen envelope, recombination produces at most a faint, cool, year-scale infrared transient before the star disappears (Lovegrove &amp; Woosley 2013).</p>
<p>Direct monitoring of nearby galaxies for vanishing massive stars tests this black hole formation channel without relying on bright supernova triggers (Kochanek et al. 2008). Using 11 years of Large Binocular Telescope (LBT) imaging across 27 galaxies, Adams et al. (2017) and Neustadt et al. (2021) identified the candidate N6946-BH1 and inferred a failed core-collapse supernova (FccSN) fraction <i>f</i><sub>FccSN</sub> = 0.16 (+0.23/&minus;0.12), although late-time <i>JWST</i> mid-infrared emission leaves dust-enshrouded survival versus fallback accretion under debate (Beasor et al. 2024; Kochanek et al. 2024). Most recently, De et al. (2026a,b) reported the optical and mid-infrared disappearance of the supergiant M31-2014-DS1 in Andromeda (<i>D</i> = 785 kpc).</p>
<p>In Paper I (Wilson 2026a), we searched the Southern Milky Way and prepared a Magellanic Cloud watchlist using <i>Gaia</i> DR4 (Gaia Collaboration et al. 2026) and Year-1 Rubin LSST difference alerts, complementing Northern ZTF optical searches (Murakawa et al. 2026). Because Rubin does not observe M31 (&delta; = +41.27&deg;) or M33 (&delta; = +30.66&deg;), a Northern Local Group counterpart requires wide-field mid-infrared monitoring capable of penetrating circumstellar dust shells and resolving crowded spiral disks. Here we pair <i>Gaia</i> DR4 supergiant catalogs with 14-year incremental <code>unWISE</code> forced difference photometry (Lang 2014; Meisner et al. 2017, 2023).</p>

<h2>2. Gaia DR4 M31 and M33 Sample</h2>
<p class="noindent">We adopt <i>D</i><sub>M31</sub> = 785 kpc (&mu;<sub>0</sub> = 24.474, foreground floor <i>A<sub>G</sub></i> = 0.17 mag) and <i>D</i><sub>M33</sub> = 840 kpc (&mu;<sub>0</sub> = 24.621, <i>A<sub>G</sub></i> = 0.12 mag) from Gaia Collaboration et al. (2026). Our pipeline queries ESA <code>gaiadr4.m31_m33_members</code> separately for M31 and M33 with automatic failover to ARI Heidelberg&rsquo;s live <code>gaiadr4.gaia_source</code> TAP mirror when ESA&rsquo;s synchronous queue saturates. Across M31 (1.20&deg; cone) and M33 (0.55&deg; cone), ARI supplied 2,384 kinematic supergiant candidates (1,500 in M31, 884 in M33) satisfying 15.5 &le; <i>G</i> &le; 19.0 mag, <i>G</i><sub>BP</sub> &minus; <i>G</i><sub>RP</sub> &ge; 0.60 mag, &varpi; &lt; 0.25 mas, &mu; &lt; 1.2 mas yr<sup>&minus;1</sup>, and RUWE &lt; 1.4 (&minus;9.2 &lesssim; <i>M<sub>G,0</sub></i> &lesssim; &minus;5.5 mag; Table 1).</p>

<table>
  <tr><th>Property</th><th class="num">M31</th><th class="num">M33</th><th class="num">Total</th></tr>
  <tr><td>Adopted distance [kpc]</td><td class="num">785</td><td class="num">840</td><td class="num">&hellip;</td></tr>
  <tr><td><i>Gaia</i> DR4 candidates (<i>G</i> &le; 20.3)</td><td class="num">7,211</td><td class="num">3,610</td><td class="num">10,821</td></tr>
  <tr><td>Audited in 7 <code>unWISE</code> tiles</td><td class="num">7,120</td><td class="num">3,602</td><td class="num">10,722</td></tr>
  <tr><td>14-yr exposure [star-yr]</td><td class="num">94,696.0</td><td class="num">47,906.6</td><td class="num">142,602.6</td></tr>
  <tr><td>Unique fade flags (10-yr / 14-yr)</td><td class="num">12</td><td class="num">3</td><td class="num">15</td></tr>
  <tr><td>Eliminated by ZTF / PSF offset</td><td class="num">11</td><td class="num">3</td><td class="num">14</td></tr>
  <tr><td>Confirmed FccSNe (M31-2014-DS1)</td><td class="num">1</td><td class="num">0</td><td class="num">1</td></tr>
</table>

<div class="fig">
  <img src="fig1_m31_m33_supergiant_audit.png" alt="Figure 1" />
  <div class="cap"><b>Figure 1.</b> Northern Local Group <i>Gaia</i> DR4 and <code>unWISE</code> co-add supergiant audit across 10,821 candidates. <b>Panel A:</b> <i>Gaia</i> DR4 CMD of 7,211 M31 and 3,610 M33 supergiant candidates (<i>G</i> &le; 20.3). <b>Panel B:</b> Independent 14-year incremental <code>unWISE</code> (<code>AllWISE</code>&ndash;<code>NEO11</code>) forced difference flux light curve of M31-2014-DS1 in <i>W1</i> and <i>W2</i> relative to the 2023&ndash;2024 floor (96.6&sigma; <i>W1</i> peak in 2017, vanished below 3&sigma; in 2022&ndash;2024). <b>Panel C:</b> Distribution of 10-year <code>unWISE</code> <i>W1</i> difference SNR (2023&ndash;2024 minus 2014&ndash;2016) across all 10,722 audited supergiants (median &Delta;SNR = &minus;0.05&sigma;).</div>
</div>

<h2>3. Incremental unWISE Co-Add Photometry</h2>
<p class="noindent">Standard IRSA single-exposure <code>NEOWISE-R</code> catalog queries (<code>neowiser_p1bs_psd</code>) suffer severe completeness losses below <i>W1</i> &approx; 15.3 mag in M31&rsquo;s crowded disk: M31-2014-DS1 returned only 1 single-exposure <i>W1</i> detection (2016.02, <i>W1</i> = 13.48 mag) and 0 post-2018 ZTF detections, while 23 of 85 bright supergiants went unmatched. By contrast, NERSC&rsquo;s cumulative <code>unWISE</code> releases (<code>allwise</code>, <code>neo1</code>&ndash;<code>neo9</code>, <code>neo11</code> through July 2024) share identical 2048&times;2048 grids (2.75&Prime; pixel<sup>&minus;1</sup>).</p>
<p>From cumulative intensity <i>I<sub>k</sub></i> and frame count <i>N<sub>k</sub></i>, we reconstruct exact incremental epoch images:</p>
<div class="eq">I<sub>inc,k</sub> = (N<sub>k</sub> I<sub>k</sub> &minus; N<sub>k&minus;1</sub> I<sub>k&minus;1</sub>) / (N<sub>k</sub> &minus; N<sub>k&minus;1</sub>)</div>
<p class="noindent">Subtracting the 2014&ndash;2016 co-add (<code>neo3</code> minus <code>allwise</code>) from the 2023&ndash;2024 co-add (<code>neo11</code> minus <code>neo9</code>) cancels static crowded neighbors identically. Forced aperture photometry (<i>r</i><sub>ap</sub> = 2.0 px, sky annulus <i>r</i> &isin; [4.5, 7.5] px) flags fade candidates at &Delta;SNR &le; &minus;5.0 and &ge; 50% flux loss (&Delta;<i>W1</i> &ge; +0.75 mag), keeping the repository&rsquo;s local <code>data/</code> footprint to 11.88 MB.</p>

<h2>4. Results</h2>
<h3>4.1 Blind Recovery of M31-2014-DS1</h3>
<p class="noindent">Across four <code>unWISE</code> tiles (<code>0098p408</code>, <code>0118p408</code> in M31; <code>0226p302</code>, <code>0243p302</code> in M33), 1,945 of 2,384 <i>Gaia</i> DR4 supergiants fall inside tile interiors (1,080 M31, 865 M33; 19,061.0 star-yr). Exactly 1,943 remain bolometrically stable (median &Delta;<i>W1</i> = &minus;0.001 mag, MAD = 0.036 mag, median &Delta;SNR = +0.01&sigma;). The sole <code>COADD_FADE_CANDIDATE</code> across all 1,945 stars (zero false positives) is <i>Gaia</i> DR4 <code>369287369785313152</code> (<i>G</i> = 18.940, <i>G</i><sub>BP</sub> &minus; <i>G</i><sub>RP</sub> = 3.031, <i>M<sub>G,0</sub></i> = &minus;5.70, RUWE = 1.024, flagged <code>VARIABLE/LPV</code> in <i>Gaia</i> DR4), matching M31-2014-DS1 to 0.05&Prime; with &Delta;<i>F<sub>W1</sub></i> = &minus;2,386.3 &plusmn; 27.1 nmgy (&minus;88.0&sigma;, &Delta;<i>W1</i> = +0.978 mag).</p>
<p>Full 11-epoch incremental <code>unWISE</code> photometry on tile <code>0118p408</code> recovers the 2017 <code>neo4</code> peak at +3,217 &plusmn; 33 nmgy (96.6&sigma;, <i>W1</i> = 13.73) and +4,475 &plusmn; 84 nmgy (53.1&sigma;, <i>W2</i> = 13.37), followed by a +3.48 mag <i>W1</i> drop to 17.21 in 2021, <i>W1</i> &minus; <i>W2</i> dust-shell cooling from +0.36 to +2.14 mag, and disappearance below 3&sigma; in 2022&ndash;2024 (Figure 2, top row).</p>

<h3>4.2 Brightening Hypergiant Gaia DR4 369120145234465024</h3>
<p class="noindent">The sole positive outlier, <i>Gaia</i> DR4 <code>369120145234465024</code> (&varpi; = 0.003 &plusmn; 0.041 mas, &mu; = 0.055 mas yr<sup>&minus;1</sup>, RUWE = 1.091, <i>M<sub>G,0</sub></i> = &minus;7.98 mag, <i>G</i><sub>BP</sub> &minus; <i>G</i><sub>RP</sub> = 1.025 mag), rises smoothly from 9,879 nmgy (2010) and 10,550 nmgy (2014&ndash;16) to 19,386 nmgy (2023&ndash;24; +616.3&sigma;, &Delta;<i>W1</i> = &minus;0.661 mag; Figure 2, bottom row), characteristic of episodic circumstellar dust condensation in an M31 LBV or yellow hypergiant.</p>

<div class="fig">
  <img src="fig2_outliers_cutouts_and_curves.png" alt="Figure 2" />
  <div class="cap"><b>Figure 2.</b> <code>unWISE</code> <i>W1</i> (3.4 &mu;m) co-add cutouts (85&Prime; &times; 85&Prime;, green cross at the <i>Gaia</i> DR4 coordinate) and diagnostic curves for both significant M31 outliers. <b>Top row:</b> M31-2014-DS1 vanishes completely between 2014&ndash;16 and 2023&ndash;24 while adjacent spiral-arm neighbors subtract cleanly (&minus;88.0&sigma; blue core), with <i>W1</i> &minus; <i>W2</i> reddening from +0.36 to +2.14 mag. <b>Bottom row:</b> M31 hypergiant <i>Gaia</i> DR4 369120145234465024 (<i>M<sub>G,0</sub></i> = &minus;7.98 mag) nearly doubles in <i>W1</i> flux (+616.3&sigma; red core).</div>
</div>

<h2>4.3 LMC and SMC: Zero Cool Supergiant Vanishings</h2>
<p class="noindent">Across 20 Magellanic <code>unWISE</code> tiles covering 5,699 supergiants (4,378 LMC, 1,321 SMC), 5,634 unsaturated stars (74,932.2 star-yr) show median &Delta;<i>W1</i> = +0.025 &plusmn; 0.015 mag over 13.3 yr. All 16/16 raw mid-IR fade flags are hot blue classical Be/&gamma; Cas stars (<i>G</i><sub>BP</sub> &minus; <i>G</i><sub>RP</sub> &isin; [&minus;0.26, +0.04]) undergoing equatorial disk dissipation with 500&ndash;2,100 nmgy photospheric flux intact, leaving zero vanishings among all 2,811 unsaturated cool Magellanic supergiants (37,386.3 star-yr; <i>r</i><sub>99</sub> &lt; 1.23 &times; 10<sup>&minus;4</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup>).</p>

<div class="fig">
  <img src="fig3_magellanic_unwise_coadd_audit.png" alt="Figure 3" />
  <div class="cap"><b>Figure 3.</b> Magellanic Cloud 14-year <code>unWISE</code> co-add bolometric survival audit across 5,699 LMC and SMC supergiants. All 16 raw fade flags (red diamonds) are hot blue Be/&gamma; Cas disk-dissipation variables; zero cool supergiants vanished over 14 years.</div>
</div>

<h2>5. Combined Local Group Rate Bounds &amp; Conclusions</h2>
<p class="noindent">Combining all four Local Group galaxies (16,356 unsaturated supergiants; 217,534.8 star-yr over 13.3 yr) with <i>N</i> = 1 confirmed collapse (M31-2014-DS1) sets a two-sided 99% Poisson rate interval of <i>r</i><sub>99,LG</sub> &isin; [2.30 &times; 10<sup>&minus;8</sup>, 3.42 &times; 10<sup>&minus;5</sup>] star<sup>&minus;1</sup> yr<sup>&minus;1</sup> (median 7.72 &times; 10<sup>&minus;6</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup>), and zero additional uncataloged collapses across the remaining 16,355 supergiants set <i>r</i><sub>99,missed</sub> &lt; 2.12 &times; 10<sup>&minus;5</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup> (8.5&times; tighter than Paper I&rsquo;s Year-1 Rubin bound).</p>
<p class="noindent"><b>Note on the Use of AI:</b> This work was conducted with the use of AI across pipeline development, incremental <code>unWISE</code> difference-photometry implementation, archival data analysis, and manuscript drafting. All queries, tables, statistical bounds, and figures are reproducibly generated from public astronomical survey archives.</p>

<h2>References</h2>
<div class="refs">
  <p>Adams, S. M., et al. 2017, MNRAS, 468, 4968</p>
  <p>Beasor, E. R., et al. 2024, ApJ, 964, 171</p>
  <p>Bellm, E. C., et al. 2019, PASP, 131, 018002</p>
  <p>De, K., et al. 2026a, Science, 391, 689</p>
  <p>De, K., et al. 2026b, ApJL, 999, L25</p>
  <p>Gaia Collaboration, Jim&eacute;nez-Arranz, &Oacute;., et al. 2026, A&amp;A, arXiv:2612.04025</p>
  <p>Kochanek, C. S., et al. 2008, ApJ, 684, 1336</p>
  <p>Kochanek, C. S., Neustadt, J. M. M., &amp; Stanek, K. Z. 2024, ApJ, 962, 145</p>
  <p>Lang, D. 2014, AJ, 147, 108</p>
  <p>Lovegrove, E., &amp; Woosley, S. E. 2013, ApJ, 769, 109</p>
  <p>Mainzer, A., et al. 2014, ApJ, 792, 30</p>
  <p>Meisner, A. M., Lang, D., &amp; Schlegel, D. J. 2017, AJ, 154, 161</p>
  <p>Meisner, A. M., et al. 2023, AJ, 165, 36</p>
  <p>Murakawa, T., et al. 2026, arXiv:2610.30276</p>
  <p>Neustadt, J. M. M., et al. 2021, MNRAS, 508, 516</p>
  <p>O&rsquo;Connor, E., &amp; Ott, C. D. 2011, ApJ, 730, 70</p>
  <p>Smartt, S. J. 2015, PASA, 32, e016</p>
  <p>Sukhbold, T., et al. 2016, ApJ, 821, 38</p>
  <p>Wilson, D. 2026a, Paper I (v1.0.1), github.com/thedavidwilson/failed-supernovae</p>
  <p>Wright, E. L., et al. 2010, AJ, 140, 1868</p>
</div>
</div>
</body>
</html>
"""


def build_pdf_preview() -> Path:
    html_out = PAPER2_DIR / "main_print.html"
    pdf_out = PAPER2_DIR / "main.pdf"
    html_out.write_text(HTML_DOC, encoding="utf-8")

    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    browser = chrome if chrome.exists() else edge
    if not browser.exists():
        raise RuntimeError("Neither Chrome nor Edge found for headless PDF rendering.")
    cmd = [
        str(browser),
        "--headless=new",
        "--no-sandbox",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_out}",
        html_out.resolve().as_uri(),
    ]
    subprocess.run(cmd, check=True)
    html_out.unlink(missing_ok=True)
    return pdf_out


if __name__ == "__main__":
    rep = build_bbl_and_tarball()
    pdf = build_pdf_preview()
    print("Preflight:", json.dumps(rep, indent=2))
    print("Built PDF preview:", pdf, f"({pdf.stat().st_size / 1024:.1f} KB)")
