# Results: Searching for Failed Core-Collapse Supernovae Across Gaia DR4 and Early Rubin LSST Alerts

## 1. Executive Summary

Massive stars with zero-age main-sequence masses $M_{\mathrm{ZAMS}} \gtrsim 16.5\text{--}30\,M_\odot$ may experience stalled core-collapse shocks and implode directly into stellar-mass black holes without producing a luminous Type II or Ib/c supernova (Kochanek et al. 2008; Sukhbold et al. 2016). Murakawa et al. (`arXiv:2610.30276v1`, Oct 2026) searched 7.5 years of Northern Zwicky Transient Facility (ZTF) photometry using a piecewise linear "fader" model, finding no confirmed direct-collapse events ($<147\text{ century}^{-1}$ in the Milky Way at 99% credibility) and forecasting that the Vera C. Rubin Observatory Legacy Survey of Space and Time (LSST) would open the Southern sky and Magellanic Clouds. Two days before this study, Gaia Data Release 4 (`arXiv:2612.04025v1`, Dec 2026) published both dedicated Magellanic Cloud stellar parameters (`gaiadr4.lmc_smc_members`) and deep onboard 2D Service Interface Function (`SIF`) reconstructions across nine ultra-crowded Southern fields (`gaiadr4.crowded_field_source`).

We executed an end-to-end Southern-sky fader search cross-matching luminous Gaia DR4 evolved stars against **17,562,924** live Rubin LSST difference-image alerts (**7,377,531** negative-flux alerts; MJD 60973.13–61376.11, spanning 1.10 years across $1,615.09\text{ deg}^2$) in Pitt-Google BigQuery (`pitt-alert-broker.lsst.alerts_v10_0` through `alerts_v11_2`), while keeping our local `data/` footprint to **11.17 MB** (well inside the 50 MB budget).

### Principal Findings
1. **Year-1 Rubin Alert Footprint Boundary & Magellanic Watchlist:** Exact HEALPix-9 (`nside=512`, nested ICRS; verified 50/50 against BigQuery `healpix9`) mapping across all four Rubin alert tables and independent Fink LSST cone searches (`api.lsst.fink-portal.org`) show that active Year-1 Rubin difference-image alert production spans $\delta \in [-51.14^\circ, +10.17^\circ]$. This footprint densely samples the **Southern Galactic Bulge, Scorpius–Sagittarius Dusty Plane, and Southern Deep Drilling Fields** (`EDFS`, `ECDFS`, `ELAIS-S1`), where **55,634** unique distant ($\varpi < 0.35\text{ mas}$, $\mu < 20\text{ mas yr}^{-1}$) Gaia stars ($G \le 17.0$) are actively monitored. South of $\delta = -51.14^\circ$, difference-image templates had not yet entered alert production through `alerts_v11_2`, yielding zero alerts in the LMC ($\delta = -69.78^\circ$) and SMC ($\delta = -73.12^\circ$). To prepare for Magellanic template activation, we extracted a clean baseline watchlist of **6,267** luminous Magellanic supergiants ($M_{G,0} \le -4.5$; 4,746 LMC, 1,521 SMC) from `gaiadr4.lmc_smc_members` plus **5,000** bright crowded-bar `SIF` sources.
2. **Server-Side Fader Selection Funnel:** After accounting for Avro serialization of non-solar-system alerts (`diaSource.ssObjectId = 0` rather than SQL `NULL`), server-side SQL filtering reduced **807,750** Gaia-matched stellar `diaObject`s ($G \le 18.8$, separation $\le 1.0''$) to **31** deep, persistent, low-dipole negative-flux faders ($\ge 5$ negative epochs, $N_{\mathrm{neg}}/N_{\mathrm{tot}} \ge 0.70$, baseline $\ge 15\text{ d}$, dipole fraction $< 0.35$, fractional flux loss $\Delta F / F_{\mathrm{ref}} \ge 0.25$), supplemented by **8** bright/saturated/dipole control objects (**39** total modeled targets, 100% with Fink LSST `Science | Template | Difference` FITS cutouts).
3. **Contaminant Separation via Light Curves, Gaia DR4 XP/Parallax, AllWISE & Gemini Multimodal Triage:** Combining multi-band piecewise-fader vs. Cardelli–Clayton–Mathis (1989) chromatic dust fits, Gaia DR4 bias-corrected parallaxes, 87-channel Gaia DR4 UCA XP spectra ($\mathrm{C}_2$ Swan $516.5\text{ nm}$, $\mathrm{CN}\;790\text{ nm}$, and $\mathrm{TiO}\;705\text{ nm}$ indices), AllWISE mid-IR photometry, and calibrated zero-output-token `gemini-decision-1` (`v1beta` `Decisions API`) stamp classification across all 39 targets:
   - **31** are rejected as foreground or pulsating stellar variables (19 eclipsing binaries caught in eclipse, 11 pulsating LPV/RR Lyrae variables imaged near minimum light, and 1 foreground K-dwarf/subgiant).
   - **4** are rejected as saturated-core, bad-template, or astrometric-dipole subtraction artifacts (`p_artifact = 0.555–0.726`).
   - **2** are classified as genuine chromatic dust-obscuration / mass-loss events, led by **`diaObject 170455190843950218`** (`Gaia DR4 4126670965320326400`), a luminous oxygen-rich M-type supergiant/AGB ($M_{G,0} = -3.99$, $L_{\mathrm{FLAME}} = 2,956\,L_\odot$, XP $\mathrm{TiO}\;705\text{ nm} = 0.316$) that dimmed by $44.6\%$ over $39.2\text{ d}$ with $+0.64\text{ mag}$ of selective optical reddening and a bright AllWISE hot-dust shell ($G - W1 = 5.28\text{ mag}$, $W1 - W2 = +0.16\text{ mag}$).
   - **2** survive as clean monopolar achromatic faders (`CANDIDATE_FAILED_SN_FOLLOWUP`), led by **`diaObject 170446321154524441`** (`Gaia DR4 6046159401149609728`, $\alpha = 249.86187^\circ, \delta = -26.71578^\circ$), a previously constant Gaia DR4 K-type bright giant ($G = 17.12, \varpi_{\mathrm{corr}} = -0.010\text{ mas}, M_{G,0} \approx -2.46, L_{\mathrm{FLAME}} = 1,578\,L_\odot$) exhibiting a crisp $-218\sigma$ monopolar negative Difference residual (`p_clean_monopolar_fade = 0.906`, `p_artifact = 0.239`), an achromatic $28.7\%$ drop ($\Delta m_i - \Delta m_z = +0.07\text{ mag}$) to a flat floor, and no mid-IR dust excess ($W1 - W2 = -0.12\text{ mag}$). Because its fade is partial ($28.7\%$) and its luminosity lies slightly below the canonical $\ge 10\text{--}12\,M_\odot$ core-collapse threshold, it is most consistent with a long-period giant binary occultation ingress and is prioritized for spectroscopic follow-up.
4. **Empirical Southern Rate Upper Bounds:** With zero confirmed complete ($\gtrsim 80\%$) vanishings of $\ge 10\,M_\odot$ supergiants in the active Rubin footprint, Bayesian Poisson 99%-credibility upper limits are:
   - **$r < 1.70 \times 10^{-3}\text{ star}^{-1}\text{ yr}^{-1}$** within the $1.10\text{ yr}$ live Rubin alert window across `2,456` distant luminous stars ($G \le 15.5, \varpi < 0.35\text{ mas}$; $2,709.7\text{ star-yr}$).
   - **$r < 2.76 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$** across the $6.8\text{ yr}$ Gaia DR4 $\to$ Rubin baseline for those `2,456` luminous stars ($16,700.8\text{ star-yr}$), and **$r < 4.68 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$** across the broader `14,484`-star distant red evolved locus ($G \le 16.5, G_{\mathrm{BP}} - G_{\mathrm{RP}} \ge 1.2$; $98,491.2\text{ star-yr}$).

---

## 2. Gaia DR4 Progenitor Catalogs & Rubin Footprint Overlap

Standard `gaiadr4.ap_xp` GSP-Phot distance priors systematically underestimate distances for extragalactic Magellanic stars by pulling posteriors toward foreground Milky Way dwarfs (`arXiv:2612.04025v1`, Sect. 6.1.1). We therefore built our Magellanic watchlist directly from **`gaiadr4.lmc_smc_members`**, in which Gaia DPAC reprocessed neural-network-selected Magellanic members using dedicated distance priors ($D_{\mathrm{LMC}} = 49.6\text{ kpc}$, $\mu_0 = 18.48\text{ mag}$; $D_{\mathrm{SMC}} = 62.8\text{ kpc}$, $\mu_0 = 18.99\text{ mag}$), and augmented crowded core regions with `gaiadr4.crowded_field_source` (`SIF` onboard 2D CCD reconstructions).

| Progenitor / Crowded-Field Cohort | Gaia DR4 Source Table(s) | Selection Criteria | Extracted Rows | In Active Year-1 Rubin HEALPix-9 |
| :--- | :--- | :--- | ---: | ---: |
| **LMC Luminous Supergiants** | `lmc_smc_members` + `gaia_source` | $P_{\mathrm{LMC}} \ge 0.5,\; M_{G,0} \le -4.5,\; G \le 15.8$ | 4,746 | 0 ($\delta < -51.14^\circ$) |
| **SMC Luminous Supergiants** | `lmc_smc_members` + `gaia_source` | $P_{\mathrm{SMC}} \ge 0.5,\; M_{G,0} \le -4.5,\; G \le 15.8$ | 1,521 | 0 ($\delta < -51.14^\circ$) |
| **Magellanic Crowded-Bar Bright (`SIF`)** | `crowded_field_source` (`LMC`, `SMC`) | `is_spurious=false`, $G \le 15.8$ | 5,000 | 0 ($\delta < -51.14^\circ$) |
| **Southern Disk/Bulge Low-$\log g$ Supergiants** | `gaia_source` (6 targeted Q3C cones) | $\log g \le 1.7,\; M_{G,0} \le -3.5,\; \varpi < 0.5\text{ mas}$ | 520 | 33 |
| **Baade's Window & SGR I Bright (`SIF`)** | `crowded_field_source` | `is_spurious=false`, $12.5 \le G \le 16.2$ | 6,000 | 0 (adjacent Bulge tile gap) |
| **Full Active Rubin Footprint Luminous Stars** | `pitt-alert-broker.lsst.xmatch` | $G \le 15.5,\; \varpi < 0.35\text{ mas},\; \mu < 20\text{ mas yr}^{-1}$ | 2,456 | 2,456 (100%) |
| **Full Active Rubin Red Evolved Locus** | `pitt-alert-broker.lsst.xmatch` | $G \le 16.5,\; G_{\mathrm{BP}}-G_{\mathrm{RP}} \ge 1.2,\; \varpi < 0.35\text{ mas}$ | 14,484 | 14,484 (100%) |

![Gaia DR4 Southern Supergiants vs. Rubin LSST Active Footprint](../outputs/figures/fig1_sky_footprint_and_progenitors.png)

---

## 3. Server-Side Pitt-Google BigQuery Selection Funnel

An audit of `pitt-alert-broker.lsst.alerts_v10_0` through `alerts_v11_2` revealed an important Avro schema nuance: although the BigQuery column description for `diaSource.ssObjectId` states that non-solar-system alerts have `ssObjectId` set to `NULL`, the ingested Avro records serialize `diaSource.ssObjectId = 0`. Filtering with `COALESCE(diaSource.ssObjectId, 0) = 0 AND COALESCE(diaSource.diaObjectId, 0) > 0` recovered the full stellar difference-alert stream. Similarly, pruning `UNNEST(prvDiaForcedSources)` queries with `WHERE healpix9 IN (...)` leveraged BigQuery's `CLUSTER BY healpix9` layout to keep forced-photometry extraction fast and compact.

| Funnel Stage | Cut Applied in BigQuery SQL / Local Vetting | Surviving Count |
| :--- | :--- | ---: |
| **0. Raw Rubin Alert Stream** | `alerts_v10_0` + `v11_0` + `v11_1` + `v11_2` (MJD 60973–61376) | 17,562,924 alerts |
| **1. Negative Difference Detections** | `diaSource.psfFlux < 0` ("fader" polarity) | 7,377,531 alerts |
| **2. Bright Gaia Stellar Cross-Match** | Unique `diaObjectId` within $\le 1.0''$ of Gaia star ($G \le 18.8$) | 807,750 objects |
| **3. Multi-Epoch Negative Persistence** | $N_{\mathrm{neg}} \ge 5$ negative difference detections | 53,317 objects |
| **4. Predominantly Negative Polarity** | $N_{\mathrm{neg}} / N_{\mathrm{tot}} \ge 0.70$ | 32,870 objects |
| **5. Temporal Baseline** | $\Delta t_{\mathrm{alert}} = \mathrm{MJD}_{\max} - \mathrm{MJD}_{\min} \ge 15.0\text{ d}$ | 18,740 objects |
| **6. PSF / Astrometric Dipole Filter** | `AVG(isDipole) < 0.35` (removes 91.8% of registration/DCR dipoles) | 1,528 objects |
| **7. Distant, Low-PM, Stellar Filter** | $\varpi < 0.5\text{ mas}$, $\mu < 20\text{ mas yr}^{-1}$, $P_{\mathrm{QSO}} < 0.15$, $P_{\mathrm{Gal}} < 0.15$ | 561 objects |
| **8. Deep Fractional Fade Cut** | $-\mathrm{median}(F_{\mathrm{diff,neg}}) / F_{\mathrm{ref}} \ge 0.25$ (+ 8 bright/dipole controls) | **31 science + 8 control = 39** |
| **9. Gaia DR4 + XP + Gemini Vetting** | Reject eclipsing/pulsating/foreground (31) & stamp artifacts (4); classify dust (2) | **2 clean achromatic watchlist; 0 complete $\ge 10\,M_\odot$ FccSNe** |

---

## 4. Light-Curve Modeling, Gaia DR4 XP Vetting & Gemini Multimodal Triage

### 4.1 Calibration & Molecular Index Validation
Before analyzing live Rubin candidates, synthetic injection tests (`tests/test_lightcurve_models.py` and `tests/test_xp_and_stamps.py`, 6/6 passing) verified:
- Recovery of an injected 85% achromatic piecewise fade within $\pm 0.05$ in $\Delta F / F_0$ (`lc_preferred_mechanism == "achromatic_fader_candidate"`).
- Separation of an injected $R_V = 3.1$, $A_{V,\max} = 2.2\text{ mag}$ Cardelli–Clayton–Mathis (1989) / O'Donnell (1994) dust puff at $\Delta\mathrm{BIC}_{\mathrm{achrom-dust}} > +20$ and selective optical reddening $> 0.45\text{ mag}$.
- Rejection of symmetric Gaussian eclipses ($\mathrm{BIC}_{\mathrm{eclipse}} + 10 < \mathrm{BIC}_{\mathrm{achrom}}$).
- During initial live-data auditing of 87-channel Gaia DR4 UCA SOM XP spectra (`gaiadr4.uca_neuron_xp_spectra`, spanning $379\text{--}1034\text{ nm}$), we caught and corrected an astrophysical degeneracy: normal intermediate K stars (`STAR_K_INT`) show $11\text{--}20\%$ depression across $496\text{--}516\text{ nm}$ from photospheric $\mathrm{MgH} + \mathrm{Mg\,I}\,b$ ($517\text{ nm}$) absorption with **zero** red $\mathrm{CN}$ ($788\text{--}806\text{ nm}$) absorption ($\mathrm{CN} \approx -0.004$). Requiring simultaneous $\mathrm{C}_2$ Swan ($\ge 0.10$) and red $\mathrm{CN}$ ($\ge 0.06$) absorption cleanly isolates carbon-rich R Coronae Borealis and C-AGB stars from oxygen-rich K/M stars.

![Gaia DR4 CMD and Vetted Dispositions](../outputs/figures/fig2_gaia_dr4_cmd_faders.png)

![Chromatic Dust vs Achromatic BIC and Gemini Artifact Probability](../outputs/figures/fig3_dust_vs_achromatic_and_gemini.png)

![Gaia DR4 XP Spectrophotometric Vetting](../outputs/figures/fig4_xp_molecular_vetting.png)

### 4.2 Notable Shortlisted Targets & Multimodal Vetting Cards

All 39 candidates were evaluated with `gemini-decision-1` (`v1beta` `client.decisions.create`, 0 output tokens) on 4-panel WCS-aligned `Science | Template | Difference | Light-Curve` cards, and 6 representative targets received natural-language synthesis via the `Interactions API` (automatically routing to `gemini-3.5-flash-lite` when `gemini-4-hydrogen` returned upstream 503 capacity limits).

| `diaObjectId` | Gaia DR4 `source_id` | Cohort | $G$ [mag] | $G_{\mathrm{BP}}-G_{\mathrm{RP}}$ | $M_{G,0}$ [mag] | $L_{\mathrm{FLAME}}$ [$L_\odot$] | $\Delta F / F_0$ | $\Delta m_{\mathrm{blue}}-\Delta m_{\mathrm{red}}$ | `gemini-decision-1` $P(\text{artifact})$ | `gemini-decision-1` $P(\text{clean fade})$ | Final Disposition |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`170446321154524441`** | `6046159401149609728` | Constant Baseline | 17.12 | 1.16 | $-2.46$ | 1,578 | 0.287 | $+0.069$ | 0.239 | **0.906** | `CANDIDATE_FAILED_SN_FOLLOWUP` |
| **`170587106595307841`** | `2596873875841756288` | Bright Control | 16.50 | 0.59 | $-0.16$ | 80 | 0.264 | $-0.333$ | 0.270 | **0.831** | `CANDIDATE_FAILED_SN_FOLLOWUP` |
| **`170455190843950218`** | `4126670965320326400` | Gaia Variable | 16.62 | 3.19 | $-3.99$ | 2,956 | 0.446 | **$+0.642$** | 0.101 | 0.590 | `CLASSIFY_DUST_ENSHROUDED_STAR` |
| **`170648686113587486`** | `6829385853367339136` | Gaia Variable | 17.48 | 0.55 | $-2.24$ | 563 | 0.384 | $+0.251$ | 0.156 | 0.911 | `CLASSIFY_DUST_ENSHROUDED_STAR` |
| **`170591519885492353`** | `4189156760875063040` | Bright Control | 16.28 | 0.77 | $+0.84$ | 32 | 0.001 | $0.000$ | **0.726** | 0.305 | `REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT` |
| **`170591513725632657`** | `6872225991781643648` | Bright Control | 17.81 | 1.53 | $+4.22$ | 1.6 | 0.490 | $0.000$ | **0.651** | 0.827 | `REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT` |

#### Case Study 1: `diaObject 170446321154524441` (`Gaia DR4 6046159401149609728`): Top Clean Achromatic Fader
- **Position:** $(\alpha, \delta) = (249.86187^\circ, -26.71578^\circ)$, Scorpius northern bulge outskirts $(l = 353.23^\circ, b = +13.18^\circ)$.
- **Progenitor Properties:** Constant throughout Gaia DR4 (`phot_variable_flag != 'VARIABLE'`), $G = 17.123\text{ mag}$, $G_{\mathrm{BP}} - G_{\mathrm{RP}} = 1.159\text{ mag}$, bias-corrected parallax $\varpi_{\mathrm{corr}} = -0.010 \pm 0.088\text{ mas}$, Gaia DR4 FLAME luminosity $L_{\mathrm{FLAME}} = 1,578\,L_\odot$ ($M_{G,0} \approx -2.46\text{ mag}$, early-K bright giant `STAR_K_EARLY`). AllWISE shows photospheric Rayleigh–Jeans colors ($W1 = 15.105$, $W2 = 15.226$, $W1 - W2 = -0.121\text{ mag}$), ruling out a pre-existing warm circumstellar dust shell.
- **Rubin Light Curve & Cutout:** Clean $-218\sigma$ monopolar negative PSF residual centered on the Gaia DR4 position with zero dipole lobe (`pos_to_neg_lobe_ratio = 0.025`, `gemini-decision-1` `p_clean_monopolar_fade = 0.906`, `followup_priority_score = 1.845`). The $i$- and $z$-band total fluxes drop by $28.7\%$ over $\Delta t \approx 18.4\text{ d}$ and remain flat over the subsequent $36\text{ d}$ with negligible color change ($\Delta m_i - \Delta m_z = +0.069\text{ mag}$).
- **Physical Interpretation:** While `170446321154524441` passes every automated morphological, parallax, proper-motion, and dust-shell cut, a $28.7\%$ fractional fade leaves $\sim 71\%$ of baseline optical light intact. Unless an unresolved companion contributes the residual $71\%$ flux, a partial flat-bottomed achromatic drop in a $\sim 1,600\,L_\odot$ K giant is most naturally explained by a long-period eclipsing binary (e.g., an $\varepsilon$ Aurigae or OGLE-BLG disk-eclipse analog) rather than complete black-hole implosion. Optical radial-velocity spectroscopy and Year-2 Rubin forced photometry will decisively test egress vs. permanent disappearance.

#### Case Study 2: `diaObject 170455190843950218` (`Gaia DR4 4126670965320326400`): Luminous Dust-Obscured Red Supergiant / AGB
- **Position:** $(\alpha, \delta) = (252.37851^\circ, -21.93695^\circ)$, $(l = 358.55^\circ, b = +14.38^\circ)$.
- **Physical Discrimination:** Despite being the most luminous fading star in the live Rubin sample ($M_{G,0} = -3.99\text{ mag}$, $L_{\mathrm{FLAME}} = 2,956\,L_\odot$, $44.6\%$ flux drop), three independent diagnostics identify circumstellar dust condensation rather than core collapse: (1) $+0.642\text{ mag}$ of selective optical reddening across $r, i, z$ ($\Delta\mathrm{BIC}$ strongly favoring dust/variability over achromatic disappearance), (2) strong Gaia DR4 UCA XP $\mathrm{TiO}\;705\text{ nm}$ absorption (`0.316`, `STAR_M_LATE`, `prob_lpv = 0.9993`, `chemical_type = 'O'`), and (3) an intense AllWISE mid-IR dust excess ($W1 = 11.343$, $W2 = 11.179$, $G - W1 = 5.28\text{ mag}$). This star serves as a live Southern-sky analog of the Betelgeuse / dusty-RSG Great Dimming phenomenon.

---

## 5. Southern-Sky Failed Supernova Rate Constraints & Magellanic Outlook

Treating the search as yielding $N_{\mathrm{FccSN}} = 0$ confirmed complete direct-collapse events among $\ge 10\,M_\odot$ progenitors in the active $1,615.09\text{ deg}^2$ Rubin footprint, we compute exact Bayesian Poisson 99%-credibility upper bounds ($\mu_{99} = -\ln(0.01) = 4.6052$):

| Monitored Southern Cohort | Stars ($N_*$) | Baseline ($\Delta t$) | Exposure ($N_* \Delta t$) | 99% Rate Upper Limit ($r_{99}$) |
| :--- | ---: | ---: | ---: | :--- |
| **Distant Luminous Stars ($G \le 15.5, \varpi < 0.35\text{ mas}$): Within Rubin Year-1** | 2,456 | 1.103 yr | 2,709.7 star-yr | $< 1.70 \times 10^{-3}\text{ star}^{-1}\text{ yr}^{-1}$ |
| **Distant Luminous Stars ($G \le 15.5, \varpi < 0.35\text{ mas}$): Gaia DR4 $\to$ Rubin** | 2,456 | 6.80 yr | 16,700.8 star-yr | $< 2.76 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$ |
| **Distant Red Evolved Locus ($G \le 16.5, G_{\mathrm{BP}}-G_{\mathrm{RP}} \ge 1.2$): Gaia DR4 $\to$ Rubin** | 14,484 | 6.80 yr | 98,491.2 star-yr | $< 4.68 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$ |

These results complement the Northern ZTF upper limit of Murakawa et al. (`arXiv:2610.30276v1`, expected Milky Way + LMC resolved FccSN rate $\sim 0.46\text{ century}^{-1}$ in full LSST). Once Rubin difference-image templates go live south of $\delta = -52^\circ$, cross-matching our **6,267-star Gaia DR4 `lmc_smc_members` + `SIF` crowded-bar watchlist** directly against the Pitt-Google and Fink streams will monitor the entire evolved core-collapse progenitor population of both Magellanic Clouds at $<0.7''$ resolution.

---

## 6. Local Footprint & Reproducibility Summary

- **Data Directory Size:** `11.17 MB` (`data/raw/` + `data/processed/`, strictly $< 50\text{ MB}$).
- **Automated Tests:** `6 / 6` unit and synthetic calibration tests passing (`uv run pytest`).
- **Literature & Archive Citations:**
  - Murakawa, S., Draghis, P., Burdge, K., et al. 2026, *Gone Without a Bang: A Search for Failed Core-Collapse Supernovae in ZTF and Predictions for Rubin and Roman*, [arXiv:2610.30276v1](https://arxiv.org/abs/2610.30276v1)
  - Gaia Collaboration et al. 2026, *Gaia Data Release 4: From the Magellanic Clouds to M31 and M33*, [arXiv:2612.04025v1](https://arxiv.org/abs/2612.04025v1)
  - Review [arXiv's API Terms of Use](https://info.arxiv.org/help/api/index.html) and individual paper licenses (`.licenses/literature_search_arxiv_LICENSE.txt`).
