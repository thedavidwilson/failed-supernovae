# Results & Candidate Catalog

[← Back to Project Overview](../README.md) · [Process & Pipeline](process.md) · [The Science](science.md)

## 1. Summary of Candidate Selection

Server-side pre-filtering in Pitt-Google BigQuery (`pitt-alert-broker.lsst.alerts_v10_0` through `alerts_v11_2` joined with `lsst.xmatch`) screened 17.56 million Rubin LSST difference-image alerts down to 39 fully modeled targets while keeping the local `data/` footprint to **11.17 MB** (`< 50 MB` cap).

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
| 9. Light-Curve, XP, WISE & Gemini Vetting | Reject eclipsing/pulsating/foreground (31) & stamp artifacts (4); classify dust (2) | **2 clean achromatic watchlist; 0 complete $\ge 10\,M_\odot$ FccSNe** |

## 2. Gaia DR4 Progenitor Cohorts & Year-1 Rubin Footprint Boundary

Mapping all 123,158 active HEALPix-9 (`nside=512`, nested ICRS) pixels across `pitt-alert-broker.lsst` and verifying against Fink LSST cone searches revealed that Year-1 Rubin difference-image alert production spans $\delta \in [-51.14^\circ, +10.17^\circ]$. This footprint covers the Southern Galactic Bulge, Scorpius–Sagittarius Dusty Plane, and Southern Deep Drilling Fields (`EDFS`, `ECDFS`, `ELAIS-S1`), monitoring **55,634** unique distant ($\varpi < 0.35\text{ mas}$) Gaia stars brighter than $G = 17.0$. South of $\delta = -51.14^\circ$, difference-image templates had not yet entered alert production through `alerts_v11_2`, resulting in zero alerts in the LMC ($\delta = -69.78^\circ$) and SMC ($\delta = -73.12^\circ$). We therefore compiled a clean Magellanic supergiant watchlist from `gaiadr4.lmc_smc_members` (reprocessed by Gaia DPAC with Magellanic distance priors $D_{\mathrm{LMC}} = 49.6\text{ kpc}$ and $D_{\mathrm{SMC}} = 62.8\text{ kpc}$) and `gaiadr4.crowded_field_source` (`SIF`).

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

*Above (`diaObject 170446321154524441`, `Gaia DR4 6046159401149609728`):* Located at $(\alpha, \delta) = (249.86187^\circ, -26.71578^\circ)$ in the northern Scorpius bulge outskirts ($l = 353.23^\circ, b = +13.18^\circ$). Constant across Gaia DR4, zero parallax ($\varpi_{\mathrm{corr}} = -0.010 \pm 0.088\text{ mas}$), $L_{\mathrm{FLAME}} = 1,578\,L_\odot$ (`STAR_K_EARLY`), photospheric AllWISE colors ($W1 - W2 = -0.121\text{ mag}$), $-218\sigma$ monopolar negative Difference core (`p_clean_monopolar_fade = 0.906`), and a $28.7\%$ color-neutral fade ($\Delta m_i - \Delta m_z = +0.069\text{ mag}$) to a flat floor.

![Dust-Obscured Luminous M-Supergiant/AGB diaObject 170455190843950218](../figures/cand_170455190843950218.png)

*Above (`diaObject 170455190843950218`, `Gaia DR4 4126670965320326400`):* Luminous evolved oxygen-rich M star ($M_{G,0} = -3.99\text{ mag}$, $L_{\mathrm{FLAME}} = 2,956\,L_\odot$, XP $\mathrm{TiO}\;705\text{ nm} = 0.316$) fading by $44.6\%$ over $39.2\text{ d}$, cleanly separated from direct collapse by $+0.642\text{ mag}$ of selective optical reddening, `prob_lpv = 0.9993`, and a prominent AllWISE hot-dust excess ($G - W1 = 5.28\text{ mag}$, $W1 - W2 = +0.16\text{ mag}$).

## 4. Empirical Southern Rate Limits

With $N_{\mathrm{FccSN}} = 0$ confirmed complete ($\gtrsim 80\%$) direct-collapse disappearances among $\ge 10\,M_\odot$ progenitors in the active $1,615.09\text{ deg}^2$ Rubin footprint, Bayesian Poisson 99%-credibility upper bounds ($\mu_{99} = 4.6052$) are:

| Monitored Southern Cohort | Stars ($N_*$) | Baseline ($\Delta t$) | Exposure ($N_* \Delta t$) | 99% Rate Upper Limit ($r_{99}$) |
| :--- | ---: | ---: | ---: | :--- |
| Distant Luminous Stars ($G \le 15.5, \varpi < 0.35\text{ mas}$): Within Rubin Year-1 | 2,456 | 1.103 yr | 2,709.7 star-yr | $< 1.70 \times 10^{-3}\text{ star}^{-1}\text{ yr}^{-1}$ |
| Distant Luminous Stars ($G \le 15.5, \varpi < 0.35\text{ mas}$): Gaia DR4 to Rubin | 2,456 | 6.80 yr | 16,700.8 star-yr | $< 2.76 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$ |
| Distant Red Evolved Locus ($G \le 16.5, G_{\mathrm{BP}}-G_{\mathrm{RP}} \ge 1.2$): Gaia DR4 to Rubin | 14,484 | 6.80 yr | 98,491.2 star-yr | $< 4.68 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$ |

## 5. Caveats & Recommended Follow-Up

* **Partial Drop on `diaObject 170446321154524441`:** Because $71\%$ of baseline optical light remains present on the post-fade plateau and $L_{\mathrm{FLAME}} = 1,578\,L_\odot$ lies below the $\sim 5,000\,L_\odot$ luminosity of a $\ge 10\,M_\odot$ supergiant, this object is most likely a long-period giant eclipsing system (similar to $\varepsilon$ Aurigae or OGLE-BLG disk-eclipse binaries) unless an unresolved companion contributes the residual light. Two epochs of medium-resolution radial-velocity spectroscopy and continued Year-2 Rubin forced photometry will distinguish an eclipse egress from permanent disappearance.
* **Magellanic Cloud Template Activation:** Re-running `uv run failed-sne crossmatch-rubin` once Rubin commissions difference-image templates south of $\delta = -52^\circ$ will immediately evaluate all 6,267 Magellanic supergiants in `data/raw/gaia_dr4_magellanic_supergiants.parquet`.
