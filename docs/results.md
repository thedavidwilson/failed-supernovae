# Results & Candidate Catalog

[← Back to Project Overview](../README.md) · [Process & Pipeline](process.md) · [The Science](science.md)

> **Note on the Use of AI:** This work was conducted with the use of AI across pipeline development, multimodal candidate triage, data analysis, and documentation. All catalog statistics and figures below are reproducibly generated from public survey data.

## 1. Summary of Candidate Selection

Server-side pre-filtering in Pitt-Google BigQuery (`pitt-alert-broker.lsst.alerts_v10_0` through `alerts_v11_2` joined with `lsst.xmatch`) screened 17.56 million Rubin LSST difference-image alerts down to 39 fully modeled targets. Archival 12.5-year ZTF DR + NEOWISE-R light curves resolved all 4 surviving outliers, a two-channel pre-template audit checked 47,355 Rubin reference templates plus 200 massive Magellanic/Disk supergiants for pre-2025 vanishings, and a Northern Local Group `unWISE` co-add extension audited 1,945 M31 and M33 supergiants within an **11.88 MB** (`< 50 MB`) local `data/` budget.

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

## 6. Closing the 2017–2025 Pre-Template Disappearance Blind Spot

Pure difference-alert searches (`psfFlux < 0`) are blind to stars that collapsed *prior* to Rubin reference-template construction (`Science - Template = 0 - 0 = 0`). We closed this 2017–2025 gap via two independent checks ([`pre_template_blindspot_audit.json`](../outputs/pre_template_blindspot_audit.json)):

1. **Channel A: BigQuery 2025 `templateFlux` vs. Gaia DR4 AB Scan (`47,355` Alert-Emitting Distant Stars).** Using quadratic Gaia $(G, G_{\mathrm{BP}}-G_{\mathrm{RP}}) \to (g, r, i, z)_{\mathrm{AB}}$ polynomials calibrated against `gaiadr4.synthetic_photometry_gspc` (`0.038–0.047 mag` RMS), 90% of all 47,355 unsaturated, alert-emitting distant stars ($\varpi < 0.35\text{ mas}$, $16.0 \le G \le 18.5$, $\text{sep} \le 0.45''$, `>= 3` alert visits and `templateFlux > 50 nJy`) lie within $m_{\mathrm{tmpl}} - m_{\mathrm{Gaia}} \in [-0.20, +0.03]\text{ mag}$ (median $-0.086\text{ mag}$). Only **2** objects show consistent $\ge 1.0\text{ mag}$ missing template light across visits (`diaObject 170631098177947236` at $+2.39\text{ mag}$ and `170609109332133338` at $+1.67\text{ mag}$). Cross-matching `gaiadr4.vari_summary` shows both are large-amplitude Gaia variables ($\Delta G_{\mathrm{FoV}} = 3.02\text{ mag}$ and $2.61\text{ mag}$) caught near minimum during template building. Conditioned on Year-1 alert emission and nonzero template flux, zero unresolved pre-template deficits across `369,369 star-yr` ($7.8\text{ yr}$) set an alert-conditioned 99% upper bound on partial/residual-flux pre-template fades of **$r_{99} < 1.25 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$** (full zero-alert optical closure requires static Rubin DR1 `Object` forced photometry).
2. **Channel B: Zero-Alert 10-Year NEOWISE-R Bolometric Survival (`200` Massive LMC, SMC & Southern Disk Supergiants).** With zero requirement of any Rubin alert, we audited 135 luminous cool LMC/SMC supergiants ($M_{G,0}$ down to $-8.55\text{ mag}$, $13\text{--}35\,M_\odot$, inside the Smartt Red Supergiant Problem mass range) plus 65 low-$\log g$ Southern Disk/Bulge supergiants. Across `2014–2024`, **195 / 200** are recovered in NEOWISE-R (`191` spanning both `2014–2017` and `2023–2024`, $\mathrm{median}\,\Delta W1 = +0.011\text{ mag}$, $\mathrm{MAD} = 0.033\text{ mag}$). Two active-Rubin Disk supergiants brightened by $0.64\text{--}0.66\text{ mag}$ in $W1$ during dust episodes, and **0** vanished bolometrically.

![Pre-Template Disappearance Blind-Spot Audit](../figures/fig7_pre_template_blindspot_audit.png)

## 7. Northern Local Group Extension: M31 & M33 `unWISE` Co-Add Difference Audit (`failed-sne audit-m31-m33`)

To establish the Northern Local Group companion study (planned as Paper 2 alongside the Southern Rubin Paper 1), we extracted **2,384** *Gaia* DR4 luminous supergiant candidates across **M31** (`1,500` stars, $D = 785\text{ kpc}$, $\mu_0 = 24.474$) and **M33** (`884` stars, $D = 840\text{ kpc}$, $\mu_0 = 24.621$) using `src/failed_sne/m31_m33.py` (per-galaxy ESA `gaiadr4.m31_m33_members` query with automatic failover to ARI Heidelberg's live `gaiadr4.gaia_source` TAP mirror when ESA's synchronous queue saturates) and ran 14-year incremental `unWISE` (`AllWISE` through `NEO11`, `2010–2024`) forced difference photometry (`src/failed_sne/unwise_coadd.py`; full summary in [`m31_m33_supergiant_audit.json`](../outputs/m31_m33_supergiant_audit.json)).

* **Blind Recovery of M31-2014-DS1 with Zero False Positives (`1,945` Supergiants Audited):** Measuring `2023–24` (`NEO11` minus `NEO9`) minus `2014–16` (`NEO3` minus `AllWISE`) forced difference photometry across four unWISE tiles (`0098p408`, `0118p408`, `0226p302`, `0243p302`) audited **1,945** *Gaia* DR4 supergiants (`1,080` M31 + `865` M33; `19,061.0 star-yr`). Exactly **1,943** remained bolometrically stable ($\mathrm{median}\,\Delta W1 = -0.001\text{ mag}$, $\mathrm{MAD} = 0.036\text{ mag}$, $\mathrm{median}\,\Delta\mathrm{SNR} = +0.01\sigma$), **1** brightened in the mid-IR (`Gaia DR4 369120145234465024` in M31, $\Delta W1 = -0.661\text{ mag}$), and the **single, unique** `COADD_FADE_CANDIDATE` recovered blindly across the entire catalog is **`Gaia DR4 369287369785313152` = M31-2014-DS1** ($0.05''$ from De et al. 2026a,b; $\Delta F = -2,386 \pm 27\text{ nmgy}$, $-88.0\sigma$, $\Delta W1 = +0.978\text{ mag}$). Including this 1 recovered collapse yields an empirical 99% Poisson interval of $r_{99} \in [2.63 \times 10^{-7},\; 3.90 \times 10^{-4}]\text{ star}^{-1}\text{ yr}^{-1}$ (and $0$ additional uncataloged collapses across the remaining `1,944` supergiants).
* **Full 14-Year `unWISE` (`AllWISE–NEO11`) Light Curve of M31-2014-DS1:** Reconstructing all 11 incremental `unWISE` co-add epochs at M31-2014-DS1 (`0118p408`) cleanly recovers both the 2017 `NEO4` mid-IR peak brightening (**`+3,217 ± 33 nmgy`**, **$96.6\sigma$**, `W1 = 13.73 mag`; **`+4,475 ± 84 nmgy`**, **$53.1\sigma$**, `W2 = 13.37 mag`) and its subsequent cooling and disappearance (`+3.48 mag` drop to `W1 = 17.21 mag` in 2021, vanishing below $3\sigma$ in 2022–2024). By contrast, IRSA's single-exposure `NEOWISE-R` catalog (`W1 ~ 15.3` completeness limit in M31's crowded disk) recorded only 1 single-frame detection near peak (`2016.02`), showing why co-added difference photometry is required to recover `12–13 M_sun` failed supernovae at `D ~ 0.8 Mpc`.

![Gaia DR4 M31 and M33 unWISE Co-Add Supergiant Audit and M31-2014-DS1 Recovery](../figures/fig8_m31_m33_supergiant_audit.png)

## 8. Magellanic Cloud 14-Year `unWISE` Co-Add Sweep (`failed-sne audit-magellanic-unwise`)

Ahead of Rubin template commissioning south of $\delta = -51.14^\circ$, we ran the same dual-baseline incremental `unWISE` (`2010 AllWISE → 2023–24 NEO11` and `2014–16 → 2023–24`) forced difference pipeline across the top **20** LMC and SMC tiles covering **5,699** (`90.9%`) of our 6,267 *Gaia* DR4 Magellanic supergiants (`4,378` LMC + `1,321` SMC; full summary in [`magellanic_unwise_coadd_audit.json`](../outputs/magellanic_unwise_coadd_audit.json)). Excluding 65 heavily saturated cores ($W1 < 8.25\text{ mag}$), the **5,634** unsaturated stars (`74,932.2 star-yr`) show $\mathrm{median}\,\Delta W1 = +0.025\text{ mag}$ ($\mathrm{MAD} = 0.015\text{ mag}$) over 13.3 yr and $+0.010 \pm 0.011\text{ mag}$ over 9.8 yr. All **16 / 16** raw mid-IR fade flags are hot blue classical Be / $\gamma$~Cas stars ($G_{\mathrm{BP}}-G_{\mathrm{RP}} \in [-0.26, +0.04]$) exhibiting equatorial decretion-disk dissipation with residual photospheric flux (`500–2,100 nmgy`). Across all **2,811** unsaturated cool Magellanic supergiants ($G_{\mathrm{BP}}-G_{\mathrm{RP}} \ge 1.0$: `2,031` LMC + `780` SMC; `37,386.3 star-yr`), **0** vanished ($r_{99} < 1.23 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$; $r_{99} < 6.15 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$ across all 5,634 unsaturated supergiants).

![Magellanic Cloud 14-Year unWISE Co-Add Bolometric Survival Audit](../figures/fig9_magellanic_unwise_coadd_audit.png)

## 9. Key Systematics Lesson & Future Magellanic Monitoring

* **Stroboscopic Reddened RRab False-Positive Channel (`diaObject 170446321154524441`):** Behind the Scorpius/Ophiuchus dust screen ($l = 353.23^\circ, b = +13.18^\circ$), foreground extinction ($E(B-V) \approx 0.55\text{ mag}$) reddened an uncataloged $P = 0.642418\text{ d}$ horizontal-branch RRab star into the apparent early-K giant locus ($G_{\mathrm{BP}}-G_{\mathrm{RP}} = 1.16$). Single-star Gaia FLAME modeling therefore overestimated its luminosity ($1,578\,L_\odot$). When early Rubin templates capture near maximum light and sparse alert visits sample minimum phase, the resulting $-218\sigma$ monopolar residual mimics a flat $-29\%$ disappearance until resolved by high-cadence archival photometry (`ZTF DR`, `DECam`, or multi-year Rubin forced light curves).
* **Magellanic Cloud Template Activation:** Re-running `uv run failed-sne crossmatch-rubin` once Rubin commissions difference-image templates south of $\delta = -52^\circ$ will immediately evaluate all 6,267 Magellanic supergiants in `data/raw/gaia_dr4_magellanic_supergiants.parquet`.
