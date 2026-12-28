# Results & Candidate Catalog

[← Back to Project Overview](../README.md) · [Process & Pipeline](process.md) · [The Science](science.md) · [Acronyms](acronyms.md)

> **Note on the Use of AI:** This work was conducted with the use of AI across pipeline development, multimodal candidate triage, data analysis, and documentation. All catalog statistics and figures below are reproducibly generated from public survey data.

## 1. Summary of Candidate Selection

Server-side pre-filtering in Pitt-Google BigQuery (`pitt-alert-broker.lsst.alerts_v10_0` through `alerts_v11_2` joined with `lsst.xmatch`) screened 17.56 million Year-1 Rubin LSST difference-image alerts down to 39 fully modeled targets (expanded in December 2026 to 19.82 million alerts across $2,959.97\text{ deg}^2$ including newly activated Magellanic Cloud templates and 37 vetted delta faders). Archival 12.5-year ZTF DR + NEOWISE-R light curves resolved all 4 surviving Year-1 outliers, a two-channel pre-template audit checked 49,337 Rubin reference templates (including 1,255 Magellanic templates) plus 200 massive Magellanic/Disk supergiants, a four-galaxy Local Group `unWISE` co-add census audited 16,356 unsaturated supergiants across M31, M33, the LMC, and the SMC, and a $0.11''/\mathrm{pix}$ Roman WFI `F213` audit verified survival of 841 crowded LMC Central Bar `SIF` stars within a **24.68 MB** (`< 200 MB`) local `data/` footprint.

| Stage | Filter / Check | Surviving Sources |
| :--- | :--- | ---: |
| 0. Raw Rubin Alert Stream | `alerts_v10_0` + `v11_0` + `v11_1` + `v11_2` (MJD 60973.13–61376.11; $1,615.09\text{ deg}^2$) | 17,562,924 alerts |
| 1. Negative Difference Polarity | `diaSource.psfFlux < 0` ("fader" alerts) | 7,377,531 alerts |
| 2. Bright Gaia Stellar Match | Unique `diaObjectId` (`COALESCE(ssObjectId, 0) = 0`) within $\le 1.0''$ of Gaia star ($G \le 18.8$) | 807,750 objects |
| 3. Persistent Negative Visits | $N_{\mathrm{neg}} \ge 5$ negative difference detections | 53,317 objects |
| 4. Predominantly Negative History | $N_{\mathrm{neg}} / N_{\mathrm{tot}} \ge 0.70$ | 32,870 objects |
| 5. Multi-Week Baseline | $\Delta t_{\mathrm{alert}} = \mathrm{MJD}_{\max} - \mathrm{MJD}_{\min} \ge 15.0\text{ d}$ | 18,740 objects |
| 6. Astrometric / DCR Dipole Filter | `AVG(isDipole) < 0.35` (removes 91.8% of PSF registration dipoles in SQL) | 1,528 objects |
| 7. Distant, Low-PM, Stellar Filter | $\varpi < 0.5\text{ mas}$, $\mu < 20\text{ mas yr}^{-1}$, $P_{\mathrm{QSO}} < 0.15$, $P_{\mathrm{Gal}} < 0.15$ | 561 objects |
| 8. Deep Fractional Drop | $-\mathrm{median}(F_{\mathrm{diff,neg}}) / F_{\mathrm{ref}} \ge 0.25$ (+ 8 bright/dipole controls) | **31 science + 8 control = 39** |
| 9. Light-Curve, XP, WISE & Gemini Vetting | Reject eclipsing/pulsating/foreground (31) & stamp artifacts (4); isolate 2 dust + 2 clean achromatic | **4 surviving outliers queued for archival baseline check** |
| 10. 12.5-Yr ZTF DR + NEOWISE-R Archival Check | Break 1-day aliases via 4-harmonic Fourier fits across 2,930 ZTF + 827 NEOWISE epochs | **1 confirmed $2,956\,L_\odot$ dusty supergiant/AGB; 3 uncataloged RRab pulsators; 0 $\ge 10\,M_\odot$ FccSNe** |

## 2. Gaia DR4 Progenitor Cohorts & Year-1 Rubin Footprint Boundary

Mapping all 123,158 active HEALPix-9 (`nside=512`, nested ICRS) pixels across `pitt-alert-broker.lsst` and verifying against Fink LSST cone searches showed that Year-1 Rubin difference-image alert production spans $\delta \in [-51.14^\circ, +10.17^\circ]$. This footprint covers the Southern Galactic Bulge, Scorpius–Sagittarius Dusty Plane, and Southern Deep Drilling Fields (`EDFS`, `ECDFS`, `ELAIS-S1`), where Rubin monitors **55,634** unique distant ($\varpi < 0.35\text{ mas}$) Gaia stars brighter than $G = 17.0$. South of $\delta = -51.14^\circ$, difference-image templates had not yet entered alert production through `alerts_v11_2`, so the LMC ($\delta = -69.78^\circ$) and SMC ($\delta = -73.12^\circ$) contain zero alerts in Year 1. We therefore compiled a Magellanic supergiant watchlist from `gaiadr4.lmc_smc_members` (reprocessed by Gaia DPAC with Magellanic distance priors $D_{\mathrm{LMC}} = 49.6\text{ kpc}$ and $D_{\mathrm{SMC}} = 62.8\text{ kpc}$) and `gaiadr4.crowded_field_source` (`SIF`).

| Progenitor / Crowded-Field Cohort | Gaia DR4 Source Table(s) | Selection Criteria | Extracted Rows | In Active Year-1 Rubin HEALPix-9 |
| :--- | :--- | :--- | ---: | ---: |
| LMC Luminous Supergiants | `lmc_smc_members` + `gaia_source` | $P_{\mathrm{LMC}} \ge 0.5,\; M_{G,0} \le -4.5,\; G \le 15.8$ | 4,746 | 0 ($\delta < -51.14^\circ$) |
| SMC Luminous Supergiants | `lmc_smc_members` + `gaia_source` | $P_{\mathrm{SMC}} \ge 0.5,\; M_{G,0} \le -4.5,\; G \le 15.8$ | 1,521 | 0 ($\delta < -51.14^\circ$) |
| Magellanic Crowded-Bar Bright (`SIF`) | `crowded_field_source` (`LMC`, `SMC`) | `is_spurious=false`, $G \le 15.8$ | 5,000 | 0 ($\delta < -51.14^\circ$) |
| Southern Disk/Bulge Low-$\log g$ Supergiants | `gaia_source` (6 targeted Q3C cones) | $\log g \le 1.7,\; M_{G,0} \le -3.5,\; \varpi < 0.5\text{ mas}$ | 520 | 33 |
| Baade's Window & SGR I Bright (`SIF`) | `crowded_field_source` | `is_spurious=false`, $12.5 \le G \le 16.2$ | 6,000 | 0 (adjacent Bulge tile gap) |
| Full Active Rubin Footprint Luminous Stars | `pitt-alert-broker.lsst.xmatch` | $G \le 15.5,\; \varpi < 0.35\text{ mas},\; \mu < 20\text{ mas yr}^{-1}$ | 2,456 | 2,456 (100%) |
| Full Active Rubin Red Evolved Locus | `pitt-alert-broker.lsst.xmatch` | $G \le 16.5,\; G_{\mathrm{BP}}-G_{\mathrm{RP}} \ge 1.2,\; \varpi < 0.35\text{ mas}$ | 14,484 | 14,484 (100%) |

![Gaia DR4 CMD of Southern Supergiants and Vetted Rubin Faders](../figures/fig2_gaia_dr4_cmd_faders.png)

## 3. Top Candidates, Dust-Obscured Analogs & Control Rejections

All 39 targets were evaluated on 4-panel WCS-aligned `Science | Template | Difference | Light-Curve` cards via `ModelRouter` (`stamp_vetting` $\to$ `gemini-decision-1` on `v1beta`; complete catalog in [`../outputs/vetted_fader_candidates.csv`](../outputs/vetted_fader_candidates.csv)).

| `diaObjectId` | Gaia DR4 `source_id` | Cohort | $G$ [mag] | $G_{\mathrm{BP}}-G_{\mathrm{RP}}$ | $M_{G,0}$ [mag] | $L_{\mathrm{FLAME}}$ [$L_\odot$] | $\Delta F / F_0$ | $\Delta m_{\mathrm{blue}}-\Delta m_{\mathrm{red}}$ | `gemini-decision-1` $P(\text{artifact})$ | `gemini-decision-1` $P(\text{clean fade})$ | Final Disposition |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`170446321154524441`** | `6046159401149609728` | Constant Baseline | 17.12 | 1.16 | $-2.46$ | 1,578 | 0.287 | $+0.069$ | 0.239 | **0.906** | `CANDIDATE_FAILED_SN_FOLLOWUP` |
| **`170587106595307841`** | `2596873875841756288` | Bright Control | 16.50 | 0.59 | $-0.16$ | 80 | 0.264 | $-0.333$ | 0.270 | **0.831** | `CANDIDATE_FAILED_SN_FOLLOWUP` |
| **`170455190843950218`** | `4126670965320326400` | Gaia Variable | 16.62 | 3.19 | $-3.99$ | 2,956 | 0.446 | **$+0.642$** | 0.101 | 0.590 | `CLASSIFY_DUST_ENSHROUDED_STAR` |
| **`170648686113587486`** | `6829385853367339136` | Gaia Variable | 17.48 | 0.55 | $-2.24$ | 563 | 0.384 | $+0.251$ | 0.156 | 0.911 | `CLASSIFY_DUST_ENSHROUDED_STAR` |
| **`170591519885492353`** | `4189156760875063040` | Bright Control | 16.28 | 0.77 | $+0.84$ | 32 | 0.001 | $0.000$ | **0.726** | 0.305 | `REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT` |
| **`170591513725632657`** | `6872225991781643648` | Bright Control | 17.81 | 1.53 | $+4.22$ | 1.6 | 0.490 | $0.000$ | **0.651** | 0.827 | `REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT` |

![Chromatic Dust vs Achromatic BIC and Gemini Artifact Probability](../figures/fig3_dust_vs_achromatic_and_gemini.png)

![Gaia DR4 XP Spectrophotometric Vetting](../figures/fig4_xp_molecular_vetting.png)

### Vetting Card Comparison: Top Clean Achromatic Fader vs. Dust-Obscured Luminous M-Supergiant/AGB

![Top Clean Achromatic Fader diaObject 170446321154524441](../figures/cand_170446321154524441.png)

*Above (`diaObject 170446321154524441`, `Gaia DR4 6046159401149609728`):* Located at $(\alpha, \delta) = (249.86187^\circ, -26.71578^\circ)$ in the northern Scorpius bulge outskirts ($l = 353.23^\circ, b = +13.18^\circ$). Constant across Gaia DR4, zero parallax ($\varpi_{\mathrm{corr}} = -0.010 \pm 0.088\text{ mas}$), $L_{\mathrm{FLAME}} = 1,578\,L_\odot$ (`STAR_K_EARLY`), photospheric AllWISE colors ($W1 - W2 = -0.121\text{ mag}$), $-218\sigma$ monopolar negative Difference core (`p_clean_monopolar_fade = 0.906`), and a $28.6\%$ color-neutral fade ($\Delta m_i - \Delta m_z = +0.069\text{ mag}$) to a flat floor.

![Dust-Obscured Luminous M-Supergiant/AGB diaObject 170455190843950218](../figures/cand_170455190843950218.png)

*Above (`diaObject 170455190843950218`, `Gaia DR4 4126670965320326400`):* Luminous evolved oxygen-rich M star ($M_{G,0} = -3.99\text{ mag}$, $L_{\mathrm{FLAME}} = 2,956\,L_\odot$, XP $\mathrm{TiO}\;705\text{ nm} = 0.316$) fading by $44.6\%$ over $39.2\text{ d}$. Selective optical reddening ($+0.642\text{ mag}$), `prob_lpv = 0.9993`, and an AllWISE hot-dust excess ($G - W1 = 5.28\text{ mag}$, $W1 - W2 = +0.16\text{ mag}$) separate this star from direct collapse.

## 4. 12.5-Year ZTF DR + NEOWISE-R Archival Resolution of the Top 4 Outliers

All four non-artifact outliers lie at $\delta \in [-26.72^\circ, -14.80^\circ]$ within Southern Palomar coverage. We retrieved **2,930** calibrated AB optical epochs (`2018.3–2025.7`, `zg, zr, zi`) from IRSA ZTF DR and **827** quality-filtered single-frame `W1/W2` exposures (`2014.2–2024.3`, binned into 17–21 visibility seasons) from IRSA Gator `neowiser_p1bs_psd` ([`archival_outlier_baselines.json`](../outputs/archival_outlier_baselines.json)). Lomb–Scargle periodograms over $P \in [0.20, 1000]\text{ d}$ and 4-harmonic Fourier series fits (`src/failed_sne/archival_baseline.py`) broke 1-day sidereal aliases and resolved every outlier without 8m spectroscopic time:

| `diaObjectId` | Rubin + Gaia Disposition | ZTF Epochs ($7.3\text{ yr}$) | NEOWISE-R ($10.0\text{ yr}$) | Peak-to-Peak $\Delta z_g / \Delta z_r$ | Best Period $P$ [d] | 4-Harmonic $R^2$ ($\mathrm{RMS}$) | Archival Astrophysical Resolution |
| :--- | :--- | ---: | ---: | :--- | ---: | ---: | :--- |
| **`170446321154524441`** | `CANDIDATE_FAILED_SN_FOLLOWUP` | 690 | 211 (21 seasons) | $1.30 / 0.90\text{ mag}$ | **0.6424182** | **0.972** ($0.036\text{ mag}$) | Dust-reddened bulge-outskirts **RRab** (`in_vari_summary=False`); stroboscopic Rubin minimum-light alias |
| **`170587106595307841`** | `CANDIDATE_FAILED_SN_FOLLOWUP` | 863 | 225 (21 seasons) | $1.19 / 0.86\text{ mag}$ | **0.6438748** | **0.982** ($0.030\text{ mag}$) | Uncataloged **RRab** (`in_vari_summary=False`); Rubin template near peak vs. minimum-phase alerts |
| **`170455190843950218`** | `CLASSIFY_DUST_ENSHROUDED_STAR` | 686 | 350 (21 seasons) | **$2.23 / 1.97\text{ mag}$** | **288.778** ($2\times 144.4$) | **0.895** ($0.145\text{ mag}$) | **Confirmed $2,956\,L_\odot$ dusty M-supergiant/AGB**; recurrent 2 mag optical dust dips + $\Delta W1 = 0.36\text{ mag}$ IR shell |
| **`170648686113587486`** | `CLASSIFY_DUST_ENSHROUDED_STAR` | 691 | 41 (17 seasons) | $1.53 / 1.12\text{ mag}$ | **0.4775117** | **0.760** ($0.127\text{ mag}$) | **Blazhko-modulated halo RRab**; amplitude-modulated rising branch mimicked chromatic fade |

![12.5-Year ZTF DR, Phase-Folded Fourier, and NEOWISE-R Baselines](../figures/fig5_archival_16yr_baselines.png)

## 5. Synthetic Injection-Recovery Completeness & Southern Rate Bounds

To convert raw star-year exposure into completeness-corrected rate limits comparable to Murakawa et al. (`arXiv:2610.30276v1`) and the LBT 11-year survey (Neustadt et al. 2021), we injected **22,500** primary synthetic piecewise direct-collapse light curves (`500` Common-Random-Number trials per $(G_0, f_{\mathrm{drop}})$ cell across $14.5 \le G_0 \le 22.5$, $0.30 \le f_{\mathrm{drop}} \le 1.00$, and log-uniform $\Delta t \in [3, 120]\text{ d}$) plus **12,500** secondary timescale-grid trials at $f_{\mathrm{drop}} = 1.0$ across $\Delta t \in \{3, 15, 45, 120, 250\}\text{ d}$ (**35,000** trials total) into our empirical Rubin Year-1 `(mjd, band, psfFluxErr)` visit sequences ([`completeness_and_rate_audit.json`](../outputs/completeness_and_rate_audit.json)).

* **Single-Visit Sensitivity Window ($15.9 \le G \le 21.8\text{ mag}$):** Below $G \approx 15.85\text{ mag}$, 30 s Rubin visits saturate central pixels (`eff_recovered = 1%` at $G = 14.5$, rising through `20%` at $G = 15.5$ to `55%–61%` across $16.5 \le G \le 20.5$). Above $G \approx 21.8\text{ mag}$, difference-flux SNR falls below the $-5\sigma$ alert threshold (`22%` solitary recovery at $G = 22.5$). Across unsaturated supergiants ($16.0 \le G \le 19.5$), mean end-to-end recovery is **59.4%** for solitary collapses ($f_{\mathrm{drop}} = 1.0$) and **58.4%** when an uncollapsed binary companion contributes $18\%$ residual flux ($f_{\mathrm{drop}} = 0.82$).

| Monitored Southern Cohort / Forecast | Stars ($N_*$) | Mean Completeness ($\bar{\epsilon}$) | Effective Exposure ($\mathcal{E}_{\mathrm{eff}}$) | Raw 99% Limit | Completeness-Corrected 99% Limit ($r_{99,\mathrm{corr}}$) |
| :--- | ---: | ---: | ---: | :--- | :--- |
| Year-1 Red Evolved Locus ($G \le 16.5, \varpi < 0.35\text{ mas}$) | 14,484 | 0.320 | 5,113.6 star-yr | $< 2.88 \times 10^{-4}\text{ yr}^{-1}$ | **$< 9.01 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$** |
| Year-1 Distant Stellar Cohort ($G \le 17.0, \varpi < 0.35\text{ mas}$) | 55,634 | 0.418 | 25,636.5 star-yr | $< 7.50 \times 10^{-5}\text{ yr}^{-1}$ | **$< 1.80 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$** |
| Year-10 Forecast: MW + LMC/SMC Alert Stream Only | 91,267 | 0.750 | $6.85 \times 10^5$ star-yr | N/A | $< 6.72 \times 10^{-6}\text{ star}^{-1}\text{ yr}^{-1}$ |
| Year-10 Forecast: Southern Rubin + $\le 15\text{ Mpc}$ Resolved RSGs | $1.59 \times 10^6$ | 0.750 | $1.19 \times 10^7$ star-yr | N/A | **$< 3.86 \times 10^{-7}\text{ star}^{-1}\text{ yr}^{-1}$ ($f_{\mathrm{FccSN}} < 0.27$)** |

![Synthetic Murakawa Injection-Recovery Completeness and 10-Yr Forecast](../figures/fig6_injection_recovery_completeness.png)

## 6. Closing the 2017–2026 Pre-Template Disappearance Blind Spot

Pure difference-alert searches (`psfFlux < 0`) are blind to stars that collapsed *prior* to Rubin reference-template construction (`Science - Template = 0 - 0 = 0`). Following the December 2026 activation of Magellanic Cloud reference templates south of $\delta = -51.14^\circ$, we refreshed this pre-template audit across two independent channels ([`pre_template_blindspot_audit.json`](../outputs/pre_template_blindspot_audit.json)):

1. **Channel A: BigQuery `templateFlux` vs. Gaia DR4 AB Scan (`49,337` Alert-Emitting Distant Stars, Including `1,255` Magellanic Templates).** Using quadratic Gaia $(G, G_{\mathrm{BP}}-G_{\mathrm{RP}}) \to (g, r, i, z)_{\mathrm{AB}}$ polynomials calibrated against `gaiadr4.synthetic_photometry_gspc` (`0.038–0.047 mag` RMS), 90% of all **49,337** unsaturated, alert-emitting distant stars ($\varpi < 0.35\text{ mas}$, $16.0 \le G \le 18.5$, $\text{sep} \le 0.45''$, `>= 3` alert visits and `templateFlux > 50 nJy`, including **1,255** newly activated Magellanic $\delta \le -51.14^\circ$ stars) lie within $m_{\mathrm{tmpl}} - m_{\mathrm{Gaia}} \in [-0.20, +0.04]\text{ mag}$ (median $-0.085\text{ mag}$). All **7** objects showing consistent $\ge 1.0\text{ mag}$ missing template light across visits (`5` in Magellanic templates and `2` in the Year-1 Southern footprint) cross-match to known large-amplitude Gaia DR4 variables (`5` LPVs, `1` S-type variable, and `1` $\Delta G_{\mathrm{FoV}} = 3.02\text{ mag}$ variable) caught near minimum during template construction. Conditioned on alert emission and nonzero template flux, **0** unresolved pre-template deficits across `384,828.6 star-yr` ($7.8\text{ yr}$) set an alert-conditioned 99% upper bound on partial/residual-flux pre-template fades of **$r_{99} < 1.20 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$** (full zero-alert optical closure requires static Rubin DR1 `Object` forced photometry).
2. **Channel B: Zero-Alert 10-Year NEOWISE-R Bolometric Survival (`200` Massive LMC, SMC & Southern Disk Supergiants).** With zero requirement of any Rubin alert, we audited 135 luminous cool LMC/SMC supergiants ($M_{G,0}$ down to $-8.55\text{ mag}$, $13\text{--}35\,M_\odot$, inside the Smartt Red Supergiant Problem mass range) plus 65 low-$\log g$ Southern Disk/Bulge supergiants. Across `2014–2024`, **195 / 200** are recovered in NEOWISE-R (`191` spanning both `2014–2017` and `2023–2024`, $\mathrm{median}\,\Delta W1 = +0.011\text{ mag}$, $\mathrm{MAD} = 0.033\text{ mag}$). Two active-Rubin Disk supergiants brightened by $0.64\text{--}0.66\text{ mag}$ in $W1$ during dust episodes, and **0** vanished bolometrically.

![Pre-Template Disappearance Blind-Spot Audit](../figures/fig7_pre_template_blindspot_audit.png)

## 7. Northern Local Group Extension: M31 & M33 14-Year `unWISE` Co-Add Audit (`failed-sne audit-m31-m33`)

For the companion four-galaxy Local Group study (Paper 2: [`paper_m31_m33/main.pdf`](../paper_m31_m33/main.pdf)), we extracted **10,821** *Gaia* DR4 supergiant candidates ($15.5 \le G \le 20.3$) across **M31** (`7,211` stars, $D = 785\text{ kpc}$, $\mu_0 = 24.474$) and **M33** (`3,610` stars, $D = 840\text{ kpc}$, $\mu_0 = 24.621$) using `src/failed_sne/m31_m33.py` and ran dual-baseline 10-year (`2014–16 → 2023–24`) and 14-year (`2010 AllWISE → 2023–24 NEO11`) `photutils.aperture` forced difference photometry (`src/failed_sne/unwise_coadd.py`; full summary in [`m31_m33_supergiant_audit.json`](../outputs/m31_m33_supergiant_audit.json)).

* **10,722-Star Dual-Baseline Audit & ZTF Vetting of All 15 Raw Fade Flags:** Across seven `unWISE` disk tiles (`0098p408`, `0118p408`, `0101p424`, `0121p424`, `0226p302`, `0243p302`, `0229p318`), **10,722** supergiants (`7,120` M31 + `3,602` M33; `105,075.6 star-yr` over 9.8 yr and `142,602.6 star-yr` over 13.3 yr) yielded `10,707` bolometrically stable stars ($\mathrm{median}\,\Delta W1 = +0.003\text{ mag}$, $\mathrm{MAD} = 0.059\text{ mag}$). Only **15** unique stars triggered raw mid-IR fade criteria across either baseline; ZTF DR (`2018–2025`) optical light curves and PSF centroid checks ([`m31_m33_15_fade_candidates_vetted.json`](../outputs/m31_m33_15_fade_candidates_vetted.json)) eliminated **14 / 15** as optically surviving variables (`8–473` detections in `2023–2025`) or crowded-neighbor blends (`3.9"–10.5"` offsets). The **single surviving bolometric disappearance** is **`Gaia DR4 369287369785313152` = M31-2014-DS1** ($0.05''$ from De et al. 2026a,b; $-88.0\sigma$ over 10 yr, $-60.5\sigma$ over 14 yr, `0` post-2018 ZTF detections), setting $r_{99} \in [3.52 \times 10^{-8},\; 5.21 \times 10^{-5}]\text{ star}^{-1}\text{ yr}^{-1}$ ($r_{99,\mathrm{missed}} < 3.23 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$).
* **Full 14-Year `unWISE` (`AllWISE–NEO11`) Light Curve of M31-2014-DS1:** Reconstructing all 11 incremental `unWISE` co-add epochs at M31-2014-DS1 (`0118p408`) cleanly recovers the 2017 `NEO4` mid-IR peak brightening (`+3,217 ± 33 nmgy`, `W1 = 13.73 mag`; `+4,475 ± 84 nmgy`, `W2 = 13.37 mag`), its dust-shell cooling (`W1 - W2` reddening from `+0.36` to `+2.14 mag`), and its disappearance below $3\sigma$ in 2022–2024.

![Gaia DR4 M31 and M33 unWISE Co-Add Supergiant Audit and M31-2014-DS1 Recovery](../figures/fig8_m31_m33_supergiant_audit.png)

## 8. Magellanic Cloud 14-Year `unWISE` Co-Add Sweep (`failed-sne audit-magellanic-unwise`)

Ahead of Rubin template commissioning south of $\delta = -51.14^\circ$, we ran the same dual-baseline incremental `unWISE` (`2010 AllWISE → 2023–24 NEO11` and `2014–16 → 2023–24`) forced difference pipeline across the top **20** LMC and SMC tiles covering **5,699** (`90.9%`) of our 6,267 *Gaia* DR4 Magellanic supergiants (`4,378` LMC + `1,321` SMC; full summary in [`magellanic_unwise_coadd_audit.json`](../outputs/magellanic_unwise_coadd_audit.json)). Excluding 65 heavily saturated cores ($W1 < 8.25\text{ mag}$), the **5,634** unsaturated stars (`74,932.2 star-yr`) show $\mathrm{median}\,\Delta W1 = +0.025\text{ mag}$ ($\mathrm{MAD} = 0.015\text{ mag}$) over 13.3 yr and $+0.010 \pm 0.011\text{ mag}$ over 9.8 yr. All **16 / 16** raw mid-IR fade flags are hot blue classical Be / $\gamma$~Cas stars ($G_{\mathrm{BP}}-G_{\mathrm{RP}} \in [-0.26, +0.04]$) exhibiting equatorial decretion-disk dissipation with residual photospheric flux (`500–2,100 nmgy`). Across all **2,811** unsaturated cool Magellanic supergiants ($G_{\mathrm{BP}}-G_{\mathrm{RP}} \ge 1.0$: `2,031` LMC + `780` SMC; `37,386.3 star-yr`), **0** vanished ($r_{99} < 1.23 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$; $r_{99} < 6.15 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$ across all 5,634 unsaturated supergiants).

![Magellanic Cloud 14-Year unWISE Co-Add Bolometric Survival Audit](../figures/fig9_magellanic_unwise_coadd_audit.png)

## 9. Live December 2026 Magellanic Template Activation, Bright-Progenitor Audit & Systematics

* **Stroboscopic Reddened RRab False-Positive Channel (`diaObject 170446321154524441`):** Behind the Scorpius/Ophiuchus dust screen ($l = 353.23^\circ, b = +13.18^\circ$), foreground extinction ($E(B-V) \approx 0.55\text{ mag}$) reddened an uncataloged $P = 0.642418\text{ d}$ horizontal-branch RRab star into the apparent early-K giant locus ($G_{\mathrm{BP}}-G_{\mathrm{RP}} = 1.16$). Single-star Gaia FLAME modeling therefore overestimated its luminosity ($1,578\,L_\odot$). When early Rubin templates capture near maximum light and sparse alert visits sample minimum phase, the resulting $-218\sigma$ monopolar residual mimics a flat $-29\%$ disappearance until resolved by high-cadence archival photometry (`ZTF DR`, `DECam`, or multi-year Rubin forced light curves).
* **Live Magellanic Rubin Footprint (`2,959.97 deg^2`) & Vetting of All 37 Delta Faders:** Between MJD `61376.11` and `61402.31` (December 2026), Rubin LSST difference-image alert production expanded from `123,158` to **`225,711` HEALPix-9 pixels** ($2,959.97\text{ deg}^2$; **19,820,471** total alerts, **8,231,077** negative-flux alerts, $\delta_{\min} = -89.44^\circ$; [`rubin_live_coverage_summary.json`](../outputs/rubin_live_coverage_summary.json)), bringing **4,359 / 6,267** (`69.6%`) Magellanic supergiants into active difference-imaging coverage. The weekly delta monitor (`failed-sne watch-delta`) detected **37** newly arrived deep persistent Southern faders ($\Delta F / F_0 \ge 0.25$; [`watchlist_delta_20261228_vetted.json`](../outputs/watchlist_delta_20261228_vetted.json)). Cross-matching all 11 Gaia DR4 variability/XP tables plus Fink LSST cutouts and `gemini-decision-1` scoring rejected **34 / 37** (`26` LPV/C-rich dusty AGB pulsators, `3` eclipsing binaries, `1` ellipsoidal binary, `1` Galactic RSG variable, and `3` saturated/dipole subtraction artifacts) and placed **3** unsaturated LMC targets (`diaObjectId 171391907353069049`, `171374297556190930`, and `171374297895404996`) into automated multi-visit tracking ([`watchlist_tracked_targets.json`](../outputs/watchlist_tracked_targets.json)).
* **Closing the Bright Unsaturated ($9.5 \le G < 15.6$) Progenitor Window:** Querying all Southern alerts for bright distant stars ($9.5 \le G < 15.6$, $\varpi < 0.5\text{ mas}$) escaping central saturation (`AVG(isSaturatedCenter) <= 0.25`, $\Delta F / F_0 \ge 0.40$; [`bright_progenitor_blindspot_audit.json`](../outputs/bright_progenitor_blindspot_audit.json)) yielded only **3** objects, all known extreme-red Galactic Mira LPVs ($G_{\mathrm{BP}}-G_{\mathrm{RP}} = 5.16\text{--}5.66$), and **0** bright Magellanic or Disk collapses.

## 10. Roman WFI `F213` ($2.13\,\mu\mathrm{m}$, $0.11''/\mathrm{pix}$) LMC Crowded-Bar Survival Audit (`failed-sne audit-roman-nir`)

Inside the ultra-dense LMC Central Bar ($\alpha \in [79.46^\circ, 81.31^\circ],\; \delta \in [-69.92^\circ, -69.06^\circ]$, $\gtrsim 10^6\text{ stars deg}^{-2}$), overlapping dispersed Gaia `BP/RP` prism windows prevent `GSP-Phot` solutions, leaving zero `gaiadr4.lmc_smc_members` entries inside the bar core while `gaiadr4.crowded_field_source` (`SIF` onboard 2D image reconstruction) catalogs **841** bright interior stars ($9.96 \le G \le 15.80\text{ mag}$, $M_{G,0,\mathrm{est}} \in [-8.87, -3.03]\text{ mag}$). At $6''$ FWHM, WISE/`unWISE` cannot resolve individual bar stars, so we audited this crowded regime using public Nancy Grace Roman Space Telescope Wide Field Instrument (`WFI`) `F213` ($2.13\,\mu\mathrm{m}$, $0.11''/\mathrm{pix}$, $\sim 55\times$ sharper than WISE) commissioning data on AWS Open Data (`s3://stpubdata/roman/public/1006/`, [`roman_lmc_nir_audit.json`](../outputs/roman_lmc_nir_audit.json)):

* **Zero-Storage S3 Stream-and-Discard Architecture:** Downloaded `96` lightweight (`~50 KB`) Level-2 `_f213_wcs.asdf` detector WCS models from calibrated Program `1006` to verify exact interior pixel containment ($40\text{ pix}$ edge margin, eliminating inter-chip gap false dropouts), selected a greedy set-cover of `52` Level-4 `_f213_cat.parquet` catalogs, and streamed **3,633,132** Roman `F213` detections through an ephemeral temporary directory (`0 MB` retained raw S3 data; total repository `data/` footprint `24.68 MB`).
* **100% Crowded-Bar Survival (`841 / 841`) & Empirical `F213` Saturation Cliff:** Calibrating archival 2MASS $K_s$ (`818 / 841` matched within $2.2''$; empirical zero-point $F213_{\mathrm{AB}} - K_{s,\mathrm{Vega}} = +2.026\text{ mag}$) and Gaia DR4 $G$ baselines against Roman `F213` yields a **`48 mas`** (`0.0480"`) median astrometric offset and $\mathrm{median}\,\Delta m_{F213} = +0.0132\text{ mag}$ ($\mathrm{MAD} = 0.1916\text{ mag}$) across unsaturated survivors. Below $F213_{\mathrm{AB}} \approx 13.7\text{ mag}$ ($K_{s,\mathrm{Vega}} \approx 11.7\text{ mag}$), Roman `F213` exposures enter detector core saturation (`112` bright cores recovered with non-zero `image_flags`). Eight hot O/B bar stars (`image_flags = 4`, $80\text{--}178\text{ mas}$ offset) whose archival $2.5''$ 2MASS apertures blended adjacent red bar giants were cleanly deblended by Roman's $0.11''/\mathrm{pix}$ PSF onto their expected Rayleigh–Jeans photospheres ($F213_{\mathrm{AB}} \approx G + 2.6\text{ to }3.3\text{ mag}$). With **841 / 841** stars surviving (`0` NIR dropouts across `7,905.4 star-yr` over `9.4 yr`), the zero-event 99% upper bound in the crowded LMC Bar is **$r_{99} < 5.83 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$**.

![Roman WFI F213 LMC Central Bar Survival Audit](../figures/fig10_roman_wfi_lmc_nir_audit.png)
