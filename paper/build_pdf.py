"""Render paper/main.tex + paper/references.bib into a publication-grade two-column PDF (paper/main.pdf)."""

from __future__ import annotations

import subprocess
from pathlib import Path

PAPER_DIR = Path(__file__).resolve().parent
HTML_OUT = PAPER_DIR / "main_print.html"
PDF_OUT = PAPER_DIR / "main.pdf"

HTML_DOC = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Searching for Failed Core-Collapse Supernovae in Gaia DR4 and Year-1 Rubin LSST Alerts</title>
<style>
  @page {
    size: letter;
    margin: 0.72in 0.70in 0.75in 0.70in;
  }
  body {
    font-family: "Georgia", "Times New Roman", serif;
    font-size: 9.5pt;
    line-height: 1.42;
    color: #161616;
    margin: 0;
  }
  header {
    text-align: center;
    margin-bottom: 13pt;
    border-bottom: 1px solid #d0d7de;
    padding-bottom: 9pt;
  }
  h1.title {
    font-size: 14.0pt;
    line-height: 1.24;
    margin: 0 0 6pt 0;
    font-weight: 700;
  }
  .author {
    font-size: 10.1pt;
    margin: 0 0 2pt 0;
  }
  .meta {
    font-size: 8.5pt;
    color: #4a5568;
    margin: 0;
  }
  .abstract {
    background: #f8fafc;
    border-left: 2.5pt solid #1d3557;
    padding: 8pt 11pt;
    margin: 0 0 13pt 0;
    font-size: 8.85pt;
    line-height: 1.38;
  }
  .abstract strong.label {
    font-family: "Segoe UI", Arial, sans-serif;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    font-size: 8.2pt;
    color: #1d3557;
  }
  .columns {
    column-count: 2;
    column-gap: 18pt;
  }
  h2 {
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 10.5pt;
    font-weight: 700;
    color: #1d3557;
    margin: 11pt 0 4pt 0;
    break-after: avoid;
  }
  h3 {
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 9.3pt;
    font-weight: 600;
    color: #2b4c7e;
    margin: 8pt 0 3pt 0;
    break-after: avoid;
  }
  p {
    margin: 0 0 6.5pt 0;
    text-align: justify;
    hyphens: auto;
  }
  ol, ul {
    margin: 3pt 0 7pt 15pt;
    padding: 0;
  }
  li {
    margin-bottom: 4pt;
    text-align: justify;
  }
  .eq {
    text-align: center;
    font-style: italic;
    margin: 6.5pt 0;
    font-size: 9.4pt;
    break-inside: avoid;
  }
  code {
    font-family: "Consolas", "Courier New", monospace;
    font-size: 8.2pt;
    background: #f1f5f9;
    padding: 0.5pt 2.5pt;
    border-radius: 2pt;
  }
  figure {
    margin: 8.5pt 0;
    break-inside: avoid;
    text-align: center;
  }
  figure.fullwidth {
    column-span: all;
    margin: 10pt 0 11pt 0;
  }
  figure img {
    max-width: 100%;
    height: auto;
    border: 0.5pt solid #e2e8f0;
  }
  figcaption {
    font-size: 8.1pt;
    line-height: 1.32;
    color: #334155;
    text-align: left;
    margin-top: 4pt;
  }
  .table-wrap {
    column-span: all;
    margin: 9pt 0 11pt 0;
    break-inside: avoid;
  }
  .table-wrap.single {
    column-span: none;
    margin: 8pt 0;
  }
  .table-caption {
    font-size: 8.4pt;
    font-weight: 600;
    margin-bottom: 4pt;
    color: #1e293b;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 7.9pt;
    line-height: 1.26;
  }
  th, td {
    padding: 3.2pt 4.2pt;
    border-bottom: 0.5pt solid #cbd5e1;
    text-align: left;
  }
  th {
    background: #f1f5f9;
    font-family: "Segoe UI", Arial, sans-serif;
    font-weight: 700;
    border-top: 1.2pt solid #1d3557;
    border-bottom: 1.0pt solid #1d3557;
  }
  td.num, th.num { text-align: right; }
  .refs {
    font-size: 8.0pt;
    line-height: 1.31;
  }
  .refs p {
    margin: 0 0 3.2pt 14pt;
    text-indent: -14pt;
    text-align: left;
  }
  a { color: #1d4ed8; text-decoration: none; }
</style>
</head>
<body>

<header>
  <h1 class="title">Searching for Failed Core-Collapse Supernovae in <i>Gaia</i> DR4 and Year-1 Rubin LSST Alerts: Pre-Template Blind-Spot Closure, Stroboscopic Pulsator False Positives, and Southern Rate Bounds</h1>
  <p class="author">David Wilson</p>
  <p class="meta">December 2026 &nbsp;&middot;&nbsp; Code, server-side queries, and reproducible catalogs: <a href="https://github.com/thedavidwilson/failed-supernovae">https://github.com/thedavidwilson/failed-supernovae</a></p>
</header>

<section class="abstract">
  <strong class="label">Abstract.</strong>
  Core-collapse models and the deficit of Type IIP progenitors above 17 <i>M</i><sub>&odot;</sub> indicate that 15%&ndash;30% of massive stars collapse directly into black holes without a bright supernova. We search the Southern sky for disappearing evolved stars using <i>Gaia</i> Data Release 4 supergiant and crowded-field (<code>SIF</code>) catalogs paired with Year-1 Vera C. Rubin Observatory LSST difference alerts in Pitt-Google BigQuery (<code>alerts_v10_0</code>&ndash;<code>v11_2</code>; 1,615.09 deg<sup>2</sup>, MJD 60973&ndash;61376). Server-side SQL cuts on negative PSF flux, persistence, and dipoles reduce 17,562,924 alerts and 807,750 <i>Gaia</i> matches to 31 faders (&Delta;<i>F</i>/<i>F</i><sub>0</sub> &ge; 0.25) plus 8 controls (11.42 MB local data). Light-curve fits, 87-channel <i>Gaia</i> XP bands (C<sub>2</sub>, CN, TiO), and calibrated cutout scoring leave four outliers. Archival Zwicky Transient Facility (2,930 epochs) and <code>NEOWISE-R</code> (827 exposures) data resolve all four without 8 m spectroscopy: one 2,956 <i>L</i><sub>&odot;</sub> oxygen-rich (TiO = 0.316) dusty supergiant/AGB (<i>P</i> = 288.8 d) and three uncataloged RRab pulsators (<i>P</i> = 0.478&ndash;0.644 d) sampled near minimum light. Comparing 2025 Rubin <code>templateFlux</code> to <i>Gaia</i> AB predictions across 47,355 alert-emitting stars (<i>r</i><sub>99</sub> &lt; 1.25 &times; 10<sup>&minus;5</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup>) and zero-alert 10-year <code>NEOWISE-R</code> fluxes across 200 supergiants (195/200 recovered, median &Delta;<i>W</i>1 = +0.011 mag) finds zero pre-template vanishings. Synthetic collapse injections (35,000 trials) set Year-1 99% limits of <i>r</i><sub>99,corr</sub> &lt; 1.80 &times; 10<sup>&minus;4</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup> (55,634 distant stars) and &lt; 9.01 &times; 10<sup>&minus;4</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup> (14,484 red evolved stars), projecting <i>f</i><sub>FccSN</sub> &lt; 0.27 by LSST Year 10.
  <br /><strong class="label">Unified Astronomy Thesaurus concepts:</strong> Core-collapse supernovae (304); Stellar-mass black holes (1611); Red supergiant stars (1375); Time domain astronomy (2109); Sky surveys (1464); RR Lyrae variable stars (1410).
</section>

<div class="columns">

<h2>1. Introduction</h2>
<p>Pre-explosion <i>Hubble Space Telescope</i> imaging of nearby core-collapse supernovae shows a deficit of red supergiant (RSG) progenitors above <i>M</i><sub>ZAMS</sub> &approx; 16.5&ndash;18 <i>M</i><sub>&odot;</sub> (log(<i>L</i>/<i>L</i><sub>&odot;</sub>) &gtrsim; 5.1; Smartt 2015), even though evolved RSGs up to 25&ndash;30 <i>M</i><sub>&odot;</sub> populate local star-forming galaxies (Smartt 2009). General-relativistic collapse simulations demonstrate that stars with high bounce core compactness resist neutrino-driven shock revival and form black holes (O&rsquo;Connor &amp; Ott 2011), while neutrino-transport explosion surveys across presupernova RSG models connect failed explosions above 18&ndash;20 <i>M</i><sub>&odot;</sub> to this missing progenitor population (Sukhbold et al. 2016). When neutrino mass loss unbinds the weakly bound hydrogen envelope during core collapse (Nadezhin 1980), hydrogen recombination powers at most a faint, cool (&sim;3000 K, 10<sup>39</sup>&ndash;10<sup>40</sup> erg s<sup>&minus;1</sup>) year-scale transient before the star vanishes optically (Lovegrove &amp; Woosley 2013).</p>

<p>Direct searches for disappearing massive stars avoid the selection biases of supernova-triggered surveys (Kochanek et al. 2008). In the Large Binocular Telescope (LBT) survey, Adams et al. (2017) confirmed the optical disappearance of the &sim;25 <i>M</i><sub>&odot;</sub> RSG candidate N6946-BH1, and Neustadt et al. (2021) analyzed 11 years of monitoring across 27 nearby galaxies to infer a failed core-collapse supernova (FccSN) fraction <i>f</i><sub>FccSN</sub> = 0.16<sup>+0.23</sup><sub>&minus;0.12</sub> (90% confidence), although late-time <i>JWST</i> infrared detections leave a dust-obscured surviving star or merger versus black hole fallback accretion under active debate (Beasor et al. 2024; Kochanek et al. 2024). More recently, De et al. (2026a,b) reported the bolometric disappearance of the luminous Andromeda star M31-2014-DS1 across optical and infrared bands. Within the Milky Way, Murakawa et al. (2026) fit a piecewise plateau-to-floor model across Northern ZTF photometry, isolated 125 candidate faders without a confirmed FccSN, bounded the Galactic rate below 147 century<sup>&minus;1</sup> (99% credibility), and predicted that Vera C. Rubin Observatory&rsquo;s Legacy Survey of Space and Time (LSST) would resolve stars out to 0.3 Mpc and expand FccSN searches to deeper nearby galaxies.</p>

<p>Together with the wide-fast-deep optical survey design described for the Large Synoptic Survey Telescope by Ivezi&cacute; et al. (2019), two late-2026 public data releases make a first Southern test possible. First, building on the all-sky spectrophotometry and multi-class variability catalog of <i>Gaia</i> DR3 (Gaia Collaboration et al. 2023), ESA <i>Gaia</i> Data Release 4 provides dedicated Magellanic-prior GSP-Phot parameters (<code>gaiadr4.lmc_smc_members</code>), 2D Sky Mapper Service Interface Function (<code>SIF</code>) crowded-field source recovery in the LMC, SMC, Baade&rsquo;s Window, and Sagittarius I (<code>gaiadr4.crowded_field_source</code>), and expanded BP/RP (<code>XP</code>) spectral coverage to fainter magnitudes (Gaia Collaboration et al. 2026), alongside archive tables for 87-channel XP spectra and R Coronae Borealis (RCB) and long-period variability classifications. Second, the Rubin LSST Year-1 alert stream, indexed in Pitt-Google BigQuery and served with FITS cutouts through the Fink community broker (M&ouml;ller et al. 2021), delivers negative-flux difference detections (<code>psfFlux &lt; 0</code>) whenever a cataloged star dims below its reference template.</p>

<p>Searching early difference-imaging streams for vanishing supergiants nevertheless faces three practical obstacles: (i) astrometric-registration dipoles and saturated cores outnumber real stellar fades by three orders of magnitude; (ii) episodic circumstellar dust condensation, exemplified by Betelgeuse&rsquo;s 2019&ndash;2020 dimming (Montarg&egrave;s et al. 2021), and long eclipses mimic sustained optical drops; and (iii) pure alert streams are blind to stars that collapsed between the <i>Gaia</i> epoch and Rubin template construction, where Science &minus; Template &approx; 0.</p>

<p>Here we address all three obstacles in a reproducible pipeline that keeps local disk usage to 11.42 MB. Section 2 defines our <i>Gaia</i> DR4 progenitor cohorts, maps the active Year-1 Rubin alert boundary, and details the server-side BigQuery SQL selection funnel. Section 3 describes our competing physical light-curve fits, <i>Gaia</i> XP molecular band diagnostics, WCS cutout vetting, and declarative multi-tier AI routing. Section 4 presents the 39 modeled targets, resolves all four non-artifact outliers using 12.5-year optical and mid-infrared light curves from the Zwicky Transient Facility (Bellm et al. 2019; Masci et al. 2019), the Wide-field Infrared Survey Explorer (WISE; Wright et al. 2010), and the reactivated NEOWISE mission (Mainzer et al. 2014), and characterizes a dust-reddened stroboscopic RR Lyrae false-positive channel. Section 5 derives Monte Carlo injection-recovery completeness, closes the 2017&ndash;2025 pre-template blind spot across 47,355 Rubin templates and 200 massive supergiants, and forecasts Year-10 LSST constraints. Section 6 summarizes our conclusions.</p>

<h2>2. Data Sources and Server-Side Selection</h2>
<h3>2.1. Gaia DR4 Southern Progenitors and Year-1 Rubin Footprint</h3>
<p>To keep downloaded tables below 50 MB (11.42 MB actual), we execute all spatial, astrometric, and photometric cuts server-side on the ESA <i>Gaia</i> DR4 TAP archive and Pitt-Google BigQuery (<code>pitt-alert-broker.lsst</code>). Across <code>alerts_v10_0</code>, <code>alerts_v11_0</code>, <code>alerts_v11_1</code>, and <code>alerts_v11_2</code> (MJD 60973.13&ndash;61376.11), we aggregate all 123,158 active nested HEALPix-9 (<code>nside=512</code>) pixels (1,615.09 deg<sup>2</sup> over &delta; &isin; [&minus;51.14&deg;, +10.17&deg;]; Figure 1). This Year-1 footprint covers the Southern Galactic Bulge, Scorpius&ndash;Sagittarius Dusty Plane, and Southern Deep Drilling Fields (<code>EDFS</code>, <code>ECDFS</code>, <code>ELAIS-S1</code>). Within these active pixels, Rubin monitors 55,634 unique distant (&varpi; &lt; 0.35 mas) <i>Gaia</i> stars at <i>G</i> &le; 17.0 and 14,484 red evolved stars (<i>G</i> &le; 16.5, <i>G</i><sub>BP</sub> &minus; <i>G</i><sub>RP</sub> &ge; 1.2).</p>

<figure class="fullwidth">
  <img src="../figures/fig1_sky_footprint_and_progenitors.png" alt="Sky distribution of Gaia DR4 supergiants and Rubin footprint" />
  <figcaption><b>Figure 1.</b> Sky distribution of <i>Gaia</i> DR4 luminous Southern supergiants, crowded-field (<code>SIF</code>) cohorts, and the active Year-1 Rubin LSST difference-alert footprint (123,158 HEALPix-9 pixels; 1,615.09 deg<sup>2</sup>, &delta; &isin; [&minus;51.14&deg;, +10.17&deg;]). Year-1 alert production densely samples the Southern Galactic Bulge, Scorpius&ndash;Sagittarius plane, and Deep Drilling Fields, while difference templates south of &delta; = &minus;51.14&deg; (LMC and SMC) await commissioning.</figcaption>
</figure>

<p>South of &delta; = &minus;51.14&deg;, Rubin reference templates had not yet entered alert production through <code>alerts_v11_2</code>. The LMC (&delta; = &minus;69.78&deg;) and SMC (&delta; = &minus;73.12&deg;) therefore contain zero alerts in Year 1, as verified independently via Fink LSST cone searches. We construct two complementary progenitor sets (Table 1). First, we assemble a Magellanic watchlist of 4,746 LMC and 1,521 SMC supergiants (<i>M</i><sub><i>G</i>,0</sub> &le; &minus;4.5, <i>G</i> &le; 15.8) from <code>gaiadr4.lmc_smc_members</code> (<i>D</i><sub>LMC</sub> = 49.6 kpc, <i>D</i><sub>SMC</sub> = 62.8 kpc; Gaia Collaboration et al. 2026) plus 5,000 non-spurious crowded-bar <code>SIF</code> sources from <code>gaiadr4.crowded_field_source</code>, tracked weekly via a HEALPix-pruned delta query (<code>failed-sne watch-delta</code>). Second, we extract 520 Galactic Disk and Bulge low-gravity supergiants (log <i>g</i> &le; 1.7, <i>M</i><sub><i>G</i>,0</sub> &le; &minus;3.5) across six 3.5&deg; Q3C cones inside the active Rubin footprint, joining 11 <i>Gaia</i> DR4 tables via primary-key B-tree lookups to avoid multi-billion-row table sorts.</p>

<div class="table-wrap">
  <div class="table-caption">Table 1. <i>Gaia</i> DR4 Southern progenitor cohorts and overlap with active Year-1 Rubin LSST alert production.</div>
  <table>
    <thead>
      <tr><th>Progenitor / Crowded-Field Cohort</th><th><i>Gaia</i> DR4 / Rubin Table(s)</th><th>Selection Criteria</th><th class="num">Rows</th><th class="num">In Year-1 Rubin</th></tr>
    </thead>
    <tbody>
      <tr><td>LMC Luminous Supergiants</td><td><code>lmc_smc_members</code> + <code>gaia_source</code></td><td><i>P</i><sub>LMC</sub> &ge; 0.5, <i>M</i><sub><i>G</i>,0</sub> &le; &minus;4.5, <i>G</i> &le; 15.8</td><td class="num">4,746</td><td class="num">0 (&delta; &lt; &minus;51.14&deg;)</td></tr>
      <tr><td>SMC Luminous Supergiants</td><td><code>lmc_smc_members</code> + <code>gaia_source</code></td><td><i>P</i><sub>SMC</sub> &ge; 0.5, <i>M</i><sub><i>G</i>,0</sub> &le; &minus;4.5, <i>G</i> &le; 15.8</td><td class="num">1,521</td><td class="num">0 (&delta; &lt; &minus;51.14&deg;)</td></tr>
      <tr><td>Magellanic Crowded-Bar (<code>SIF</code>)</td><td><code>crowded_field_source</code></td><td><code>is_spurious=false</code>, <i>G</i> &le; 15.8</td><td class="num">5,000</td><td class="num">0 (&delta; &lt; &minus;51.14&deg;)</td></tr>
      <tr><td>Disk/Bulge Low-log <i>g</i> Supergiants</td><td><code>gaia_source</code> (6 Q3C cones)</td><td>log <i>g</i> &le; 1.7, <i>M</i><sub><i>G</i>,0</sub> &le; &minus;3.5, &varpi; &lt; 0.5 mas</td><td class="num">520</td><td class="num">33</td></tr>
      <tr><td>Baade&rsquo;s Window &amp; SGR I (<code>SIF</code>)</td><td><code>crowded_field_source</code></td><td><code>is_spurious=false</code>, 12.5 &le; <i>G</i> &le; 16.2</td><td class="num">6,000</td><td class="num">0 (tile gap)</td></tr>
      <tr><td>Active Rubin Luminous Stars</td><td><code>lsst.xmatch</code></td><td><i>G</i> &le; 15.5, &varpi; &lt; 0.35 mas, &mu; &lt; 20 mas yr<sup>&minus;1</sup></td><td class="num">2,456</td><td class="num">2,456 (100%)</td></tr>
      <tr><td>Active Rubin Red Evolved Locus</td><td><code>lsst.xmatch</code></td><td><i>G</i> &le; 16.5, <i>G</i><sub>BP</sub>&minus;<i>G</i><sub>RP</sub> &ge; 1.2, &varpi; &lt; 0.35 mas</td><td class="num">14,484</td><td class="num">14,484 (100%)</td></tr>
      <tr><td>Active Rubin Distant Cohort</td><td><code>lsst.xmatch</code></td><td><i>G</i> &le; 17.0, &varpi; &lt; 0.35 mas, &mu; &lt; 20 mas yr<sup>&minus;1</sup></td><td class="num">55,634</td><td class="num">55,634 (100%)</td></tr>
    </tbody>
  </table>
</div>

<h3>2.2. BigQuery Negative-Flux Fader Selection Funnel</h3>
<p>Before running any cloud query, our pipeline verifies scanned byte volume via <code>QueryJobConfig(dry_run=True)</code> and restricts forced-photometry unnesting (<code>UNNEST(prvDiaForcedSources)</code>) to target <code>healpix9</code> partitions. Table 2 lists each selection stage across <code>alerts_v10_0..v11_2</code>. Starting from 17,562,924 difference-image alerts, 7,377,531 (42.0%) carry negative PSF difference flux (<code>diaSource.psfFlux &lt; 0</code>). Matching unique stellar objects (<code>COALESCE(ssObjectId, 0) = 0</code>) within 1.0&Prime; of a <i>Gaia</i> star at <i>G</i> &le; 18.8 yields 807,750 objects. Requiring at least <i>N</i><sub>neg</sub> &ge; 5 negative detections (53,317 objects), a predominantly negative alert history <i>N</i><sub>neg</sub>/<i>N</i><sub>tot</sub> &ge; 0.70 (32,870), and an alert baseline &Delta;<i>t</i><sub>alert</sub> &ge; 15.0 d (18,740) eliminates single-visit cosmic-ray oversubtractions and short eclipses.</p>

<div class="table-wrap single">
  <div class="table-caption">Table 2. Server-side BigQuery selection funnel across Year-1 Rubin alerts.</div>
  <table>
    <thead>
      <tr><th>Stage</th><th>Filter Criterion</th><th class="num">Survivors</th></tr>
    </thead>
    <tbody>
      <tr><td>0</td><td>Raw <code>alerts_v10_0..v11_2</code> stream</td><td class="num">17,562,924</td></tr>
      <tr><td>1</td><td>Negative flux (<code>psfFlux &lt; 0</code>)</td><td class="num">7,377,531</td></tr>
      <tr><td>2</td><td>Stellar <i>Gaia</i> match (&le; 1.0&Prime;, <i>G</i> &le; 18.8)</td><td class="num">807,750</td></tr>
      <tr><td>3</td><td>Persistent negative visits (<i>N</i><sub>neg</sub> &ge; 5)</td><td class="num">53,317</td></tr>
      <tr><td>4</td><td>Negative fraction <i>N</i><sub>neg</sub>/<i>N</i><sub>tot</sub> &ge; 0.70</td><td class="num">32,870</td></tr>
      <tr><td>5</td><td>Multi-week span &Delta;<i>t</i><sub>alert</sub> &ge; 15.0 d</td><td class="num">18,740</td></tr>
      <tr><td>6</td><td>Low dipole (<code>AVG(isDipole) &lt; 0.35</code>)</td><td class="num">1,528</td></tr>
      <tr><td>7</td><td>Distant star (&varpi; &lt; 0.5 mas, &mu; &lt; 20)</td><td class="num">561</td></tr>
      <tr><td>8</td><td>Fractional drop &ge; 0.25 (+8 controls)</td><td class="num">39</td></tr>
      <tr><td>9</td><td>Light-curve, XP, WISE &amp; cutout triage</td><td class="num">4</td></tr>
      <tr><td>10</td><td>12.5-yr ZTF DR + <code>NEOWISE-R</code> check</td><td class="num">0 FccSNe</td></tr>
    </tbody>
  </table>
</div>

<p>Stage 6 (<code>AVG(CAST(isDipole AS FLOAT64)) &lt; 0.35</code>) rejects astrometric-registration and Differential Chromatic Refraction (DCR) PSF dipoles directly in SQL, cutting the multi-week fader sample by 91.8% (from 18,740 to 1,528 objects). Enforcing distant stellar kinematics (&varpi; &lt; 0.5 mas, &mu; &lt; 20 mas yr<sup>&minus;1</sup>, <i>P</i><sub>QSO</sub> &lt; 0.15, <i>P</i><sub>Gal</sub> &lt; 0.15) leaves 561 sources, of which 31 exhibit median negative flux drops &minus;median(<i>F</i><sub>diff,neg</sub>)/<i>F</i><sub>ref</sub> &ge; 0.25. Adding 8 bright/dipole controls yields 39 fully modeled targets (Figure 2).</p>

<figure>
  <img src="../figures/fig2_gaia_dr4_cmd_faders.png" alt="Gaia DR4 CMD of Southern Supergiants and Vetted Rubin Faders" />
  <figcaption><b>Figure 2.</b> <i>Gaia</i> DR4 color-magnitude diagram comparing LMC/SMC supergiants (<code>lmc_smc_members</code>), Galactic Disk/Bulge low-log <i>g</i> supergiants, and the 39 modeled Rubin LSST Year-1 negative-flux targets color-coded by vetting disposition.</figcaption>
</figure>

<h2>3. Light-Curve, Spectrophotometric, and Stamp Vetting</h2>
<h3>3.1. Achromatic Disappearance versus Selective Dust Extinction</h3>
<p>For each of the 39 targets, we reconstruct positive multi-band <code>ugrizy</code> nanoJansky light curves from Rubin <code>scienceFlux</code>, <code>templateFlux + psfFlux</code>, trailing <code>prvDiaForcedSources</code>, and pre-2020 <i>Gaia</i> DR4 synthetic photometry (<code>synthetic_photometry_gspc</code>). Following Equation (2) of Murakawa et al. (2026), a direct collapse in band <i>b</i> transitions linearly from pre-collapse flux <i>F</i><sub>0,<i>b</i></sub> to a post-collapse floor <i>F</i><sub>0,<i>b</i></sub>(1 &minus; <i>f</i><sub>drop</sub>) over start epoch <i>t</i><sub>0</sub> and duration &Delta;<i>t</i> &gt; 0:</p>
<div class="eq">F<sub>b</sub>(t) = F<sub>0,b</sub> [1 &minus; f<sub>drop</sub> s(t; t<sub>0</sub>, &Delta;t)], &nbsp;&nbsp; s(t) = clip((t &minus; t<sub>0</sub>)/&Delta;t, 0, 1). &nbsp;(1)</div>
<p>Because the photosphere vanishes, <i>f</i><sub>drop</sub> = &Delta;<i>F</i><sub><i>b</i></sub>/<i>F</i><sub>0,<i>b</i></sub> is shared across all optical bands and settles onto a flat floor (<i>f</i><sub>drop</sub> = 1 for an isolated progenitor, or <i>f</i><sub>drop</sub> &lt; 1 when an unresolved companion or host knot contributes constant flux).</p>

<p>We fit Equation (1) against three competing physical models: (i) a chromatic circumstellar dust episode,</p>
<div class="eq">F<sub>b</sub>(t) = F<sub>0,b</sub> exp[&minus;0.921034 k<sub>b</sub>(R<sub>V</sub>) A<sub>V,max</sub> &phi;(t)], &nbsp;(2)</div>
<p>where <i>k</i><sub><i>b</i></sub>(<i>R</i><sub><i>V</i></sub>) = <i>A</i>(&lambda;<sub><i>b</i></sub>)/<i>A</i><sub><i>V</i></sub> follows the Cardelli et al. (1989) and O&rsquo;Donnell (1994) extinction law over <i>R</i><sub><i>V</i></sub> &isin; [2.1, 5.3] across &lambda;<sub>eff</sub> = 0.367&ndash;0.971 &mu;m; (ii) a symmetric Gaussian eclipse; and (iii) sinusoidal pulsation. Model preference is measured by &Delta;BIC<sub>achrom&minus;dust</sub> = BIC<sub>achrom</sub> &minus; BIC<sub>dust</sub>, where values above +6 favor selective dust reddening (&Delta;<i>m</i><sub><i>g</i></sub> &gt; &Delta;<i>m</i><sub><i>r</i></sub> &gt; &Delta;<i>m</i><sub><i>i</i></sub> &gt; &Delta;<i>m</i><sub><i>z</i></sub>).</p>

<h3>3.2. Gaia DR4 XP Molecular Bands and Mid-Infrared Excess</h3>
<p>Optically thick dust clumps can produce nearly gray optical dimming, while dust shells around failed-supernova candidates may be dominated by very large grains that lower visual opacity per unit mass (Kochanek et al. 2024). Independent chemical and bolometric vetoes are therefore required. From 87-channel <i>Gaia</i> DR4 <code>uca_neuron_xp_spectra</code> (336&ndash;1020 nm) and <code>tentative_parallax_bias</code>-corrected parallaxes, we measure continuum-normalized absorption depths at the C<sub>2</sub> Swan (516.5 nm), red CN (788&ndash;806 nm), and TiO (705.4 nm) bandheads. Requiring simultaneous C<sub>2</sub> and CN absorption isolates carbon-rich RCB and C-AGB stars without misclassifying normal K-giant MgH/Mg I <i>b</i> (517 nm) blends, while deep TiO indices flag cool oxygen-rich RSGs and Miras. Cross-matching <code>AllWISE</code> photometry in the mid-infrared WISE <i>W</i>1&ndash;<i>W</i>3 (3.4&ndash;12 &mu;m) bands (Wright et al. 2010) separates dust-enshrouded stars (<i>G</i> &minus; <i>W</i>1 &ge; 5.0 mag or <i>W</i>1 &minus; <i>W</i>2 &ge; 0.45 mag) from bare photospheres.</p>

<h3>3.3. WCS Cutout Diagnostics and Tiered Model Routing</h3>
<p>We retrieve 45 &times; 45 pixel FITS <code>Science</code>, <code>Template</code>, and <code>Difference</code> cutouts from the Fink broker (M&ouml;ller et al. 2021), project <i>Gaia</i> DR4 nominal and <code>SIF</code> neighbor positions via <code>astropy.wcs.WCS</code>, and compute positive-to-negative dipole lobe ratios and central saturation masks. Every AI call in the repository passes through a declarative six-stage router (<code>src/model_router.py</code> and <code>configs/pipeline.yaml</code>). Routine metadata triage maps to <code>gemini-3.5-flash-lite</code>, calibrated cutout scoring across all 39 4-panel vetting cards uses zero-output-token <code>gemini-decision-1</code> (<code>v1beta</code>), and multimodal stamp clustering uses <code>gemini-embedding-2</code>. Higher-tier synthesis (<code>gemini-4-hydrogen</code>) is restricted to 3-sentence dossiers for 6 shortlisted exemplars, and <code>gemini-4-carbon</code> is reserved for final rate-limit verification.</p>

<h2>4. Results and 12.5-Year Archival Resolution</h2>
<h3>4.1. Triage of the 39 Year-1 Rubin Fader Targets</h3>
<p>Combined light-curve, <i>Gaia</i> DR4 variability (<code>vari_classifier_result</code>), XP spectrophotometric, <code>AllWISE</code>, and <code>gemini-decision-1</code> stamp vetting classifies the 39 targets into three rejected contaminant groups and four surviving outliers (Figures 3 and 4; Table 3):</p>
<ol>
  <li><b>Cataloged Binaries, Pulsators, and Foreground Stars (31 objects):</b> 19 eclipsing binaries (<code>prob_ecl</code> or symmetric Gaussian eclipse minimum), 11 cataloged long-period or RR Lyrae variables (<code>vari_summary</code>), and 1 high-parallax foreground dwarf.</li>
  <li><b>Saturated-Core and Dipole Subtraction Artifacts (4 objects):</b> Bright control stars (16.28 &le; <i>G</i> &le; 17.81) flagged by <code>gemini-decision-1</code> with <i>P</i>(artifact) = 0.555&ndash;0.726, including <code>diaObject 170591519885492353</code> (<i>P</i>(artifact) = 0.726) and <code>170591513725632657</code> (0.651).</li>
  <li><b>Surviving Chromatic/Dust and Clean Achromatic Outliers (4 objects):</b> Two chromatic faders (<code>170455190843950218</code> and <code>170648686113587486</code>) and two clean monopolar achromatic faders (<code>170446321154524441</code> with <i>P</i>(clean fade) = 0.906, and <code>170587106595307841</code> with <i>P</i>(clean fade) = 0.831).</li>
</ol>

<figure>
  <img src="../figures/fig3_dust_vs_achromatic_and_gemini.png" alt="Chromatic Dust vs Achromatic BIC and Gemini Artifact Probability" />
  <figcaption><b>Figure 3.</b> Optical color change (&Delta;<i>m</i><sub>blue</sub> &minus; &Delta;<i>m</i><sub>red</sub>), dust-versus-achromatic &Delta;BIC, and calibrated <code>gemini-decision-1</code> artifact versus clean-monopolar-fade probabilities across all 39 modeled Rubin targets.</figcaption>
</figure>

<figure>
  <img src="../figures/fig4_xp_molecular_vetting.png" alt="Gaia DR4 XP Spectrophotometric Vetting" />
  <figcaption><b>Figure 4.</b> Continuum-normalized <i>Gaia</i> DR4 87-channel XP molecular absorption depths (C<sub>2</sub> 516.5 nm, CN 788&ndash;806 nm, and TiO 705.4 nm), separating the oxygen-rich dusty supergiant/AGB <code>170455190843950218</code> (TiO = 0.316) from warmer K/F photospheres without misclassifying K-star MgH blends as carbon/RCB stars.</figcaption>
</figure>

<div class="table-wrap">
  <div class="table-caption">Table 3. Representative shortlisted outliers and artifact controls from the 39 modeled Rubin Year-1 targets, together with their 12.5-year ZTF DR + <code>NEOWISE-R</code> archival resolution. The full 39-object catalog is provided in machine-readable format (<code>tab3_vetted_fader_candidates.mrt</code>).</div>
  <table>
    <thead>
      <tr><th><code>diaObjectId</code></th><th><i>Gaia</i> DR4 ID</th><th class="num"><i>G</i></th><th class="num"><i>G</i><sub>BP</sub>&minus;<i>G</i><sub>RP</sub></th><th class="num"><i>L</i><sub>FLAME</sub> (<i>L</i><sub>&odot;</sub>)</th><th class="num">&Delta;<i>F</i>/<i>F</i><sub>0</sub></th><th class="num">&Delta;(<i>m<sub>b</sub></i>&minus;<i>m<sub>r</sub></i>)</th><th class="num"><i>P</i><sub>art</sub></th><th class="num"><i>P</i><sub>fade</sub></th><th>Archival Resolution (<i>P</i>, <i>R</i><sup>2</sup>)</th></tr>
    </thead>
    <tbody>
      <tr><td><code>170446321154524441</code></td><td>6046159401149609728</td><td class="num">17.12</td><td class="num">1.16</td><td class="num">1,578</td><td class="num">0.286</td><td class="num">+0.069</td><td class="num">0.239</td><td class="num">0.906</td><td>Reddened RRab (0.6424 d, 0.972)</td></tr>
      <tr><td><code>170587106595307841</code></td><td>2596873875841756288</td><td class="num">16.50</td><td class="num">0.59</td><td class="num">80</td><td class="num">0.264</td><td class="num">&minus;0.333</td><td class="num">0.270</td><td class="num">0.831</td><td>Uncataloged RRab (0.6439 d, 0.982)</td></tr>
      <tr><td><code>170455190843950218</code></td><td>4126670965320326400</td><td class="num">16.62</td><td class="num">3.19</td><td class="num">2,956</td><td class="num">0.446</td><td class="num">+0.642</td><td class="num">0.101</td><td class="num">0.590</td><td>Dusty M-SG/AGB (288.8 d, 0.895)</td></tr>
      <tr><td><code>170648686113587486</code></td><td>6829385853367339136</td><td class="num">17.48</td><td class="num">0.55</td><td class="num">563</td><td class="num">0.384</td><td class="num">+0.251</td><td class="num">0.156</td><td class="num">0.910</td><td>Blazhko RRab (0.4775 d, 0.760)</td></tr>
      <tr><td><code>170591519885492353</code></td><td>4189156760875063040</td><td class="num">16.28</td><td class="num">0.77</td><td class="num">32</td><td class="num">0.001</td><td class="num">0.000</td><td class="num">0.726</td><td class="num">0.305</td><td>Dipole subtraction artifact</td></tr>
      <tr><td><code>170591513725632657</code></td><td>6872225991781643648</td><td class="num">17.81</td><td class="num">1.53</td><td class="num">1.6</td><td class="num">0.490</td><td class="num">0.000</td><td class="num">0.651</td><td class="num">0.827</td><td>Saturated/blended artifact</td></tr>
    </tbody>
  </table>
</div>

<p>On Rubin and <i>Gaia</i> data alone, <code>diaObject 170446321154524441</code> ((&alpha;, &delta;) = (249.86187&deg;, &minus;26.71578&deg;); <i>l</i> = 353.23&deg;, <i>b</i> = +13.18&deg;) closely resembles a partial or binary-diluted disappearance: it is absent from <code>gaiadr4.vari_summary</code>, has zero parallax (&varpi;<sub>corr</sub> = &minus;0.010 &plusmn; 0.088 mas), carries a single-star FLAME luminosity <i>L</i><sub>FLAME</sub> = 1,578 <i>L</i><sub>&odot;</sub> (<code>STAR_K_EARLY</code>), shows photospheric mid-IR color (<i>W</i>1 &minus; <i>W</i>2 = &minus;0.121 mag), and exhibits a &minus;218&sigma; monopolar negative Difference residual with a flat &minus;28.6% color-neutral floor (&Delta;<i>m</i><sub><i>i</i></sub> &minus; &Delta;<i>m</i><sub><i>z</i></sub> = +0.069 mag).</p>

<h3>4.2. Archival ZTF DR and NEOWISE-R Resolution: Stroboscopic RRab False Positives</h3>
<p>Because all four non-artifact outliers lie at &delta; &isin; [&minus;26.72&deg;, &minus;14.80&deg;] within Southern Palomar reach, we queried the IRSA ZTF public archive (<code>nph_light_curves</code>, building on the ZTF Science Data System of Masci et al. 2019) and single-exposure 3.4 and 4.6 &mu;m (<i>W</i>1/<i>W</i>2) observations from the reactivated NEOWISE mission (Mainzer et al. 2014) via IRSA Gator (<code>neowiser_p1bs_psd</code>), obtaining 2,930 calibrated optical epochs (2018.3&ndash;2025.7, <i>z<sub>g</sub></i>, <i>z<sub>r</sub></i>, <i>z<sub>i</sub></i>) and 827 mid-IR exposures (2014.2&ndash;2024.3, grouped into 17&ndash;21 six-month visibility seasons). Scanning <i>P</i> &isin; [0.20, 1000] d with Lomb&ndash;Scargle periodograms and fitting 4-harmonic Fourier series to break 1-day sidereal aliases resolves all four sources (Figure 5):</p>
<ul>
  <li><b>Confirmed Dusty M-Supergiant/AGB (<code>170455190843950218</code>):</b> Across 686 ZTF epochs and 350 <code>NEOWISE-R</code> exposures (21 seasons), this 2,956 <i>L</i><sub>&odot;</sub> oxygen-rich star (TiO = 0.316, <i>M</i><sub><i>G</i>,0</sub> = &minus;3.99 mag) oscillates on a 288.78 d double-wave period (2 &times; 144.4 d, 4-harmonic <i>R</i><sup>2</sup> = 0.895, RMS = 0.145 mag) with recurrent selective optical dust dimmings (&Delta;<i>z<sub>g</sub></i> = 2.23 mag, &Delta;<i>z<sub>r</sub></i> = 1.97 mag, Rubin reddening +0.642 mag) and a luminous infrared dust shell (<i>W</i>1 = 11.44 mag, &Delta;<i>W</i>1 = 0.36 mag).</li>
  <li><b>Stroboscopically Sampled Uncataloged RRab Pulsators (<code>170446321154524441</code>, <code>170587106595307841</code>, and <code>170648686113587486</code>):</b> All three remaining outliers fold cleanly onto sawtooth fundamental-mode RR Lyrae light curves omitted from <code>gaiadr4.vari_summary</code>: <i>P</i> = 0.6424182 d (690 ZTF epochs, &Delta;<i>z<sub>g</sub></i> = 1.30 mag, <i>R</i><sup>2</sup> = 0.972, RMS = 0.036 mag) for <code>170446321154524441</code>; <i>P</i> = 0.6438748 d (863 ZTF epochs, &Delta;<i>z<sub>g</sub></i> = 1.19 mag, <i>R</i><sup>2</sup> = 0.982, RMS = 0.030 mag) for <code>170587106595307841</code>; and <i>P</i> = 0.4775117 d (691 ZTF epochs, Blazhko-modulated <i>R</i><sup>2</sup> = 0.760) for <code>170648686113587486</code>.</li>
</ul>

<figure class="fullwidth">
  <img src="../figures/fig5_archival_16yr_baselines.png" alt="12.5-Year ZTF DR, Phase-Folded Fourier, and NEOWISE-R Baselines" />
  <figcaption><b>Figure 5.</b> Twelve-and-a-half-year multi-survey resolution (2,930 ZTF DR optical epochs spanning 2018&ndash;2025 plus 827 <code>NEOWISE-R</code> exposures spanning 2014&ndash;2024) of the four surviving Rubin Year-1 outliers. Four-harmonic Fourier phase folds identify <code>170455190843950218</code> as a 2,956 <i>L</i><sub>&odot;</sub> dust-forming M-supergiant/AGB (<i>P</i> = 288.8 d) and unmask the remaining three sources as uncataloged RRab pulsators caught at minimum phase during sparse Rubin visits.</figcaption>
</figure>

<p>Target <code>170446321154524441</code> illustrates an important false-positive mechanism for early Rubin supergiant searches. Behind the Scorpius&ndash;Ophiuchus dust screen (<i>E</i>(<i>B</i>&minus;<i>V</i>) &approx; 0.55 mag), foreground extinction reddens a horizontal-branch RRab star into the apparent early-K giant locus (<i>G</i><sub>BP</sub> &minus; <i>G</i><sub>RP</sub> = 1.16), and single-star FLAME modeling assigns 1,578 <i>L</i><sub>&odot;</sub>. Because the Rubin template captured near maximum light while sparse Year-1 alert visits sampled the broad minimum-light trough (0.45 &le; &phi; &le; 0.85), the difference stream mimicked a flat, color-neutral &minus;29% disappearance until resolved by high-cadence archival photometry.</p>

<h2>5. Completeness, Pre-Template Audit, and Rate Bounds</h2>
<h3>5.1. Synthetic Injection-Recovery and Year-1 to Year-10 Rate Limits</h3>
<p>Whereas Murakawa et al. (2026) derived ZTF rate limits assuming 100% recovery within the visible footprint and Neustadt et al. (2021) constrained the binomial failed-SN fraction across 27 galaxies, we quantify our Year-1 Rubin pipeline efficiency directly by injecting 22,500 primary synthetic Equation (1) collapses (500 Common-Random-Number realizations per (<i>G</i><sub>0</sub>, <i>f</i><sub>drop</sub>) cell across 14.5 &le; <i>G</i><sub>0</sub> &le; 22.5, 0.30 &le; <i>f</i><sub>drop</sub> &le; 1.00, and log-uniform &Delta;<i>t</i> &isin; [3, 120] d) plus 12,500 secondary timescale-grid trials at <i>f</i><sub>drop</sub> = 1.0 across &Delta;<i>t</i> &isin; {3, 15, 45, 120, 250} d (35,000 trials total) into our empirical Rubin Year-1 <code>(mjd, band, psfFluxErr)</code> visit sequences. Each trial propagates bright-star saturation survival, SQL persistence and dipole cuts, and multi-band achromaticity (Figure 6; Table 4).</p>

<figure class="fullwidth">
  <img src="../figures/fig6_injection_recovery_completeness.png" alt="Synthetic Murakawa Injection-Recovery Completeness and 10-Yr Forecast" />
  <figcaption><b>Figure 6.</b> End-to-end synthetic Murakawa collapse injection-recovery completeness (22,500 Monte Carlo trials) across <i>Gaia</i> magnitude <i>G</i><sub>0</sub>, fractional flux drop <i>f</i><sub>drop</sub>, and collapse timescale &Delta;<i>t</i>, together with the resulting Year-1 Southern Bayesian 99% rate upper limits and 10-year Rubin LSST Local Volume forecast.</figcaption>
</figure>

<p>Single 30 s Rubin visits define an unsaturated sensitivity window of 15.9 &le; <i>G</i> &le; 21.8 mag. Brighter than <i>G</i> &approx; 15.85 mag, central pixel saturation reduces recovery from 55%&ndash;61% (16.5 &le; <i>G</i> &le; 20.5) down to 20% at <i>G</i> = 15.5 and 1% at <i>G</i> = 14.5; fainter than <i>G</i> &approx; 21.8 mag, difference SNR drops below the &minus;5&sigma; alert threshold (22% recovery at <i>G</i> = 22.5). Across unsaturated supergiants (16.0 &le; <i>G</i> &le; 19.5), mean recovery is 59.4% for solitary collapses (<i>f</i><sub>drop</sub> = 1.0) and 58.4% when an uncollapsed binary companion contributes 18% residual flux (<i>f</i><sub>drop</sub> = 0.82). With zero confirmed &ge; 10 <i>M</i><sub>&odot;</sub> disappearances (&mu;<sub>99</sub> = 4.605 for a flat prior), our Year-1 completeness-corrected 99% upper limits are <i>r</i><sub>99,corr</sub> &lt; 9.01 &times; 10<sup>&minus;4</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup> across 14,484 red evolved stars (&epsilon;&#772; = 0.320, <i>E</i><sub>eff</sub> = 5,113.6 star-yr) and <i>r</i><sub>99,corr</sub> &lt; 1.80 &times; 10<sup>&minus;4</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup> across 55,634 distant <i>G</i> &le; 17.0 stars (&epsilon;&#772; = 0.418, <i>E</i><sub>eff</sub> = 25,636.5 star-yr). Because these color-parallax Year-1 alert cohorts include RGB and AGB giants alongside massive supergiants, those per-star limits apply to the monitored evolved/distant stellar population, whereas Channel B (200 luminous supergiants) and the Magellanic watchlist (6,267 stars) isolate high-luminosity massive progenitors directly. As an illustrative Year-10 sensitivity projection conditional on seasonal co-add difference imaging (<i>m</i><sub><i>i</i></sub> &le; 24.5, &epsilon;&#772; &approx; 0.75) across LMC/SMC watchlists plus &sim;1.5 &times; 10<sup>6</sup> resolved RSGs within <i>D</i> &le; 15 Mpc, reaching <i>E</i><sub>eff</sub> = 1.19 &times; 10<sup>7</sup> star-yr yields <i>r</i><sub>99</sub> &lt; 3.86 &times; 10<sup>&minus;7</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup> (subject to extragalactic spiral-disk crowding). For an adopted RSG lifetime &tau;<sub>RSG</sub> = 0.7 Myr, this projection corresponds to <i>f</i><sub>FccSN</sub> &lt; 0.27 and directly tests the LBT estimate <i>f</i><sub>FccSN</sub> = 0.16<sup>+0.23</sup><sub>&minus;0.12</sub> (Neustadt et al. 2021).</p>

<div class="table-wrap">
  <div class="table-caption">Table 4. Empirical Southern FccSN rate upper limits (99% Bayesian Poisson credibility) across Year-1 difference alerts, pre-template static baselines, 10-year bolometric hypergiant tracking, and Year-10 LSST projections.</div>
  <table>
    <thead>
      <tr><th>Monitored Cohort / Channel</th><th class="num">Stars (<i>N</i><sub>*</sub>)</th><th class="num">Mean &epsilon;&#772;</th><th class="num"><i>E</i><sub>eff</sub> (star-yr)</th><th class="num">Raw <i>r</i><sub>99</sub> (yr<sup>&minus;1</sup>)</th><th class="num">Corrected <i>r</i><sub>99</sub> (star<sup>&minus;1</sup> yr<sup>&minus;1</sup>)</th></tr>
    </thead>
    <tbody>
      <tr><td>Year-1 Red Evolved (<i>G</i> &le; 16.5, &varpi; &lt; 0.35 mas)</td><td class="num">14,484</td><td class="num">0.320</td><td class="num">5,113.6</td><td class="num">&lt; 2.88 &times; 10<sup>&minus;4</sup></td><td class="num">&lt; 9.01 &times; 10<sup>&minus;4</sup></td></tr>
      <tr><td>Year-1 Distant Stellar (<i>G</i> &le; 17.0, &varpi; &lt; 0.35 mas)</td><td class="num">55,634</td><td class="num">0.418</td><td class="num">25,636.5</td><td class="num">&lt; 7.50 &times; 10<sup>&minus;5</sup></td><td class="num">&lt; 1.80 &times; 10<sup>&minus;4</sup></td></tr>
      <tr><td>Channel A: 2017&ndash;2025 <code>templateFlux</code> vs. <i>Gaia</i> (alert-conditioned)</td><td class="num">47,355</td><td class="num">1.000</td><td class="num">369,369.0</td><td class="num">&lt; 1.25 &times; 10<sup>&minus;5</sup></td><td class="num">&lt; 1.25 &times; 10<sup>&minus;5</sup></td></tr>
      <tr><td>Channel B: 2014&ndash;2024 <code>NEOWISE-R</code> Supergiants (zero-alert)</td><td class="num">195</td><td class="num">1.000</td><td class="num">1,911.0</td><td class="num">&lt; 2.41 &times; 10<sup>&minus;3</sup></td><td class="num">&lt; 2.41 &times; 10<sup>&minus;3</sup></td></tr>
      <tr><td>Year-10 Projection: MW + LMC/SMC Alerts Only</td><td class="num">91,267</td><td class="num">0.750</td><td class="num">6.85 &times; 10<sup>5</sup></td><td class="num">&ndash;</td><td class="num">&lt; 6.72 &times; 10<sup>&minus;6</sup></td></tr>
      <tr><td>Year-10 Projection: Co-add Rubin + &le; 15 Mpc RSGs</td><td class="num">1.59 &times; 10<sup>6</sup></td><td class="num">0.750</td><td class="num">1.19 &times; 10<sup>7</sup></td><td class="num">&ndash;</td><td class="num">&lt; 3.86 &times; 10<sup>&minus;7</sup> (<i>f</i><sub>FccSN</sub> &lt; 0.27)</td></tr>
    </tbody>
  </table>
</div>

<h3>5.2. Closing the 2017&ndash;2025 Pre-Template Disappearance Blind Spot</h3>
<p>A star that collapsed after <i>Gaia</i> observations (2014&ndash;2020) but prior to 2025 Rubin template construction produces zero difference flux (Science &minus; Template = 0) and never triggers an alert. We close this 7.8-year blind spot via two independent audits (Figure 7):</p>
<ol>
  <li><b>Channel A (BigQuery 2025 <code>templateFlux</code> versus <i>Gaia</i> DR4 AB Scan; Alert-Conditioned):</b> We calibrate quadratic (<i>G</i>, <i>G</i><sub>BP</sub> &minus; <i>G</i><sub>RP</sub>) &rarr; (<i>g</i>, <i>r</i>, <i>i</i>, <i>z</i>)<sub>AB</sub> transformations against <code>gaiadr4.synthetic_photometry_gspc</code> (0.038&ndash;0.047 mag RMS) and compare 2025 Rubin <code>diaSource.templateFlux</code> to <i>Gaia</i> predictions across 47,355 unsaturated distant stars (&varpi; &lt; 0.35 mas, 16.0 &le; <i>G</i> &le; 18.5, separation &le; 0.45&Prime;, requiring &ge; 3 alert visits and <code>templateFlux &gt; 50</code> nJy). Ninety percent lie within <i>m</i><sub>tmpl</sub> &minus; <i>m</i><sub>Gaia</sub> &isin; [&minus;0.20, +0.03] mag (median &minus;0.086 mag). Only two stars show consistent &ge; 1.0 mag missing template flux across visits (<code>diaObject 170631098177947236</code> at +2.39 mag and <code>170609109332133338</code> at +1.67 mag); both match known large-amplitude <i>Gaia</i> variables (&Delta;<i>G</i><sub>FoV</sub> = 3.02 mag and 2.61 mag in <code>gaiadr4.vari_summary</code>) imaged near minimum during template construction. Because Channel A is conditioned on Year-1 alert emission and nonzero template flux, it constrains partial, binary-diluted, or residual-flux pre-template fades (&Delta;<i>m</i> &ge; 1.0 mag; <i>r</i><sub>99</sub> &lt; 1.25 &times; 10<sup>&minus;5</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup> across 369,369 star-yr), whereas full zero-alert optical closure for completely dark (<i>f</i><sub>drop</sub> = 1) solitary collapses will require static Rubin DR1 <code>Object</code> forced photometry.</li>
  <li><b>Channel B (Zero-Alert 10-Year <code>NEOWISE-R</code> Bolometric Survival):</b> With zero Rubin alert selection requirement, we audit 135 luminous cool LMC/SMC supergiants (<i>M</i><sub><i>G</i>,0</sub> down to &minus;8.55 mag, 13&ndash;35 <i>M</i><sub>&odot;</sub>, spanning the Smartt RSG Problem mass range) plus 65 low-log <i>g</i> Disk/Bulge supergiants across 2014&ndash;2017 versus 2023&ndash;2024 <code>NEOWISE-R</code> visibility seasons. Across these windows, 195/200 (97.5%) are recovered (191 spanning both epoch windows; 5 blended or faint in <i>W</i>1). Their mid-infrared fluxes remain stable over a decade (median &Delta;<i>W</i>1 = +0.011 mag, MAD = 0.033 mag), with two circumstellar dust brightenings (&Delta;<i>W</i>1 = &minus;0.64 to &minus;0.66 mag) and zero bolometric disappearances.</li>
</ol>

<figure class="fullwidth">
  <img src="../figures/fig7_pre_template_blindspot_audit.png" alt="Pre-Template Disappearance Blind-Spot Audit" />
  <figcaption><b>Figure 7.</b> Two-channel closure of the 2017&ndash;2025 pre-template disappearance blind spot. <b>Left/Center:</b> Rubin 2025 <code>templateFlux</code> minus calibrated <i>Gaia</i> DR4 AB magnitude across 47,355 distant Southern stars, isolating two template-epoch deficits that both resolve as cataloged &Delta;<i>G</i><sub>FoV</sub> = 2.6&ndash;3.0 mag <i>Gaia</i> variables (0 static vanishings; <i>r</i><sub>99</sub> &lt; 1.25 &times; 10<sup>&minus;5</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup>). <b>Right:</b> Ten-year <code>NEOWISE-R</code> <i>W</i>1 survival across 200 massive Magellanic and Southern Disk supergiants (13&ndash;35 <i>M</i><sub>&odot;</sub>), showing median &Delta;<i>W</i>1 = +0.011 mag and zero bolometric disappearances.</figcaption>
</figure>

<h2>6. Conclusions</h2>
<p>We have executed a Southern-sky search for failed core-collapse supernovae across <i>Gaia</i> DR4 and 17.56 million Year-1 Rubin LSST alerts, paired with 12.5-year ZTF DR and <code>NEOWISE-R</code> baselines. Our main findings are:</p>
<ol>
  <li>Server-side BigQuery SQL filtering (<code>psfFlux &lt; 0</code>, persistence, and <code>AVG(isDipole) &lt; 0.35</code>) and tiered <code>ModelRouter</code> cutout scoring compress 807,750 <i>Gaia</i>-matched stellar alert objects to 31 deep faders and 4 non-artifact outliers without exhausting frontier model quota.</li>
  <li>Multi-year ZTF DR and <code>NEOWISE-R</code> time series resolve all four outliers without 8 m spectroscopy: one 2,956 <i>L</i><sub>&odot;</sub> oxygen-rich M-supergiant/AGB star (<code>170455190843950218</code>, <i>P</i> = 288.8 d) undergoing 2.2 mag dust dips, and three uncataloged RRab pulsators (<i>P</i> = 0.478&ndash;0.644 d). Dust-reddened RRab stars omitted from <code>gaiadr4.vari_summary</code> behind low-latitude extinction screens (<code>170446321154524441</code>) represent a primary false-positive channel when sparse early Rubin alerts sample minimum light against a bright template.</li>
  <li>Synthetic collapse injections (22,500 trials) establish Year-1 completeness-corrected 99% upper bounds of <i>r</i><sub>99,corr</sub> &lt; 1.80 &times; 10<sup>&minus;4</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup> (55,634 distant stars) and &lt; 9.01 &times; 10<sup>&minus;4</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup> (14,484 red evolved stars). Static <code>templateFlux</code> comparisons across 47,355 stars (369,369 star-yr) tighten the 2017&ndash;2025 pre-template bound to <i>r</i><sub>99</sub> &lt; 1.25 &times; 10<sup>&minus;5</sup> star<sup>&minus;1</sup> yr<sup>&minus;1</sup>, and 10-year <code>NEOWISE-R</code> tracking confirms bolometric survival across 195/200 massive Magellanic and Disk supergiants.</li>
  <li>Once Rubin commissions difference templates south of &delta; = &minus;51.14&deg;, our automated delta monitor (<code>failed-sne watch-delta</code>) will immediately track all 6,267 LMC/SMC supergiants and 5,000 crowded-bar <code>SIF</code> stars, reaching sensitivity to <i>f</i><sub>FccSN</sub> &lt; 0.27 across the &le; 15 Mpc Southern Local Volume by LSST Year 10.</li>
</ol>

<h2>Note on the Use of AI</h2>
<p>This work was conducted with the use of AI across pipeline development, server-side SQL and ADQL query construction, multimodal stamp triage (<code>ModelRouter</code>), archival light-curve analysis, citation verification, and manuscript preparation. All queries, numerical measurements, statistical models, and astrophysical conclusions are reproducibly generated from public survey archives and verified by the automated test suite in the project repository.</p>

<h2>Acknowledgments</h2>
<p>This work uses public archive data from the European Space Agency <i>Gaia</i> mission (<i>Gaia</i> Data Release 4), the Vera C. Rubin Observatory Legacy Survey of Space and Time (LSST) alert stream served via the Pitt-Google Alert Broker and the Fink community broker, the Zwicky Transient Facility (ZTF) archive hosted at the NASA/IPAC Infrared Science Archive (IRSA), and the Wide-field Infrared Survey Explorer (WISE) and reactivated NEOWISE missions.<br />
<i>Facilities:</i> Gaia, Rubin:Simonyi (LSSTCam), PO:1.2m (ZTF), WISE, NEOWISE.<br />
<i>Software:</i> Astropy, Google Cloud BigQuery, Matplotlib, NumPy, Pandas, PyVO, SciPy.</p>

<h2>References</h2>
<div class="refs">
  <p>Adams, S. M., Kochanek, C. S., Gerke, J. R., Stanek, K. Z., &amp; Dai, X. 2017, &ldquo;The search for failed supernovae with the Large Binocular Telescope: confirmation of a disappearing star,&rdquo; MNRAS, 468, 4968&ndash;4981, doi:10.1093/mnras/stx816</p>
  <p>Beasor, E. R., Hosseinzadeh, G., Smith, N., et al. 2024, &ldquo;JWST Reveals a Luminous Infrared Source at the Position of the Failed Supernova Candidate N6946-BH1,&rdquo; ApJ, 964, 171, doi:10.3847/1538-4357/ad21fa</p>
  <p>Bellm, E. C., Kulkarni, S. R., Graham, M. J., et al. 2019, &ldquo;The Zwicky Transient Facility: System Overview, Performance, and First Results,&rdquo; PASP, 131, 018002, doi:10.1088/1538-3873/aaecbe</p>
  <p>Cardelli, J. A., Clayton, G. C., &amp; Mathis, J. S. 1989, &ldquo;The Relationship between Infrared, Optical, and Ultraviolet Extinction,&rdquo; ApJ, 345, 245&ndash;256, doi:10.1086/167900</p>
  <p>De, K., MacLeod, M., Jencson, J. E., et al. 2026a, &ldquo;Disappearance of a massive star in the Andromeda Galaxy due to formation of a black hole,&rdquo; Science, 391, 689&ndash;693, doi:10.1126/science.adt4853</p>
  <p>De, K., MacLeod, M., Jencson, J. E., et al. 2026b, &ldquo;Fading into Darkness: A Weak Mass Ejection and Low-efficiency Fallback Accompanying Black Hole Formation in M31-2014-DS1,&rdquo; ApJL, 999, L25, doi:10.3847/2041-8213/ae468d</p>
  <p>Gaia Collaboration, Vallenari, A., Brown, A. G. A., et al. 2023, &ldquo;Gaia Data Release 3. Summary of the content and survey properties,&rdquo; A&amp;A, 674, A1, doi:10.1051/0004-6361/202243940</p>
  <p>Gaia Collaboration, Jim&eacute;nez-Arranz, &Oacute;., Fouesneau, M., et al. 2026, &ldquo;Gaia Data Release 4: From the Magellanic Clouds to M31 and M33,&rdquo; A&amp;A, doi:10.1051/0004-6361/202662982 (https://arxiv.org/abs/2612.04025v1)</p>
  <p>Ivezi&cacute;, &Zcaron;., Kahn, S. M., Tyson, J. A., et al. 2019, &ldquo;LSST: From Science Drivers to Reference Design and Anticipated Data Products,&rdquo; ApJ, 873, 111, doi:10.3847/1538-4357/ab042c</p>
  <p>Kochanek, C. S., Beacom, J. F., Kistler, M. D., et al. 2008, &ldquo;A Survey About Nothing: Monitoring a Million Supergiants for Failed Supernovae,&rdquo; ApJ, 684, 1336&ndash;1342, doi:10.1086/590053</p>
  <p>Kochanek, C. S., Neustadt, J. M. M., &amp; Stanek, K. Z. 2024, &ldquo;The Search for Failed Supernovae with the Large Binocular Telescope: The Mid-infrared Counterpart to N6946-BH1,&rdquo; ApJ, 962, 145, doi:10.3847/1538-4357/ad18d7</p>
  <p>Lovegrove, E., &amp; Woosley, S. E. 2013, &ldquo;Very Low Energy Supernovae from Neutrino Mass Loss,&rdquo; ApJ, 769, 109, doi:10.1088/0004-637X/769/2/109</p>
  <p>Mainzer, A., Bauer, J., Cutri, R. M., et al. 2014, &ldquo;Initial Performance of the NEOWISE Reactivation Mission,&rdquo; ApJ, 792, 30, doi:10.1088/0004-637X/792/1/30</p>
  <p>Masci, F. J., Laher, R. R., Rusholme, B., et al. 2019, &ldquo;The Zwicky Transient Facility: Data Processing, Products, and Archive,&rdquo; PASP, 131, 018003, doi:10.1088/1538-3873/aae8ac</p>
  <p>M&ouml;ller, A., Peloton, J., Ishida, E. E. O., et al. 2021, &ldquo;Fink, a new generation of broker for the LSST community,&rdquo; MNRAS, 501, 3272&ndash;3288, doi:10.1093/mnras/staa3602</p>
  <p>Montarg&egrave;s, M., Cannon, E., Lagadec, E., et al. 2021, &ldquo;A dusty veil shading Betelgeuse during its Great Dimming,&rdquo; Nature, 594, 365&ndash;368, doi:10.1038/s41586-021-03546-8</p>
  <p>Murakawa, S., Draghis, P., Burdge, K., et al. 2026, &ldquo;Gone Without a Bang: A Search for Failed Core-Collapse Supernovae in ZTF and Predictions for Rubin and Roman,&rdquo; arXiv:2610.30276v1, doi:10.48550/arXiv.2610.30276 (https://arxiv.org/abs/2610.30276v1)</p>
  <p>Nadezhin, D. K. 1980, &ldquo;Some secondary indications of gravitational collapse,&rdquo; Ap&amp;SS, 69, 115&ndash;125, doi:10.1007/BF00638971</p>
  <p>Neustadt, J. M. M., Kochanek, C. S., Stanek, K. Z., et al. 2021, &ldquo;The search for failed supernovae with the Large Binocular Telescope: a new candidate and the failed SN fraction with 11 yr of data,&rdquo; MNRAS, 508, 516&ndash;528, doi:10.1093/mnras/stab2605</p>
  <p>O&rsquo;Connor, E., &amp; Ott, C. D. 2011, &ldquo;Black Hole Formation in Failing Core-Collapse Supernovae,&rdquo; ApJ, 730, 70, doi:10.1088/0004-637X/730/2/70</p>
  <p>O&rsquo;Donnell, J. E. 1994, &ldquo;R<sub>V</sub>-dependent Optical and Near-Ultraviolet Extinction,&rdquo; ApJ, 422, 158&ndash;163, doi:10.1086/173713</p>
  <p>Smartt, S. J. 2009, &ldquo;Progenitors of Core-Collapse Supernovae,&rdquo; ARA&amp;A, 47, 63&ndash;106, doi:10.1146/annurev-astro-082708-101737</p>
  <p>Smartt, S. J. 2015, &ldquo;Observational Constraints on the Progenitors of Core-Collapse Supernovae: The Case for Missing High-Mass Stars,&rdquo; PASA, 32, e016, doi:10.1017/pasa.2015.17</p>
  <p>Sukhbold, T., Ertl, T., Woosley, S. E., Brown, J. M., &amp; Janka, H.-T. 2016, &ldquo;Core-Collapse Supernovae from 9 to 120 Solar Masses Based on Neutrino-Powered Explosions,&rdquo; ApJ, 821, 38, doi:10.3847/0004-637X/821/1/38</p>
  <p>Wright, E. L., Eisenhardt, P. R. M., Mainzer, A. K., et al. 2010, &ldquo;The Wide-field Infrared Survey Explorer (WISE): Mission Description and Initial On-orbit Performance,&rdquo; AJ, 140, 1868&ndash;1881, doi:10.1088/0004-6256/140/6/1868</p>
</div>

</div>
</body>
</html>
"""


def main() -> None:
    HTML_OUT.write_text(HTML_DOC, encoding="utf-8")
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
        f"--print-to-pdf={PDF_OUT}",
        HTML_OUT.resolve().as_uri(),
    ]
    subprocess.run(cmd, check=True)
    HTML_OUT.unlink(missing_ok=True)
    print(f"Rendered {PDF_OUT} ({PDF_OUT.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
