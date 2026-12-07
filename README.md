# Hunting "Disappearing" Massive Stars (Failed Supernovae) in Gaia DR4 × Rubin LSST

A Southern-sky astronomy project cross-matching **ESA Gaia DR4** luminous supergiants against **Vera C. Rubin Observatory LSST** difference-imaging alerts to search for massive stars that quietly collapsed into black holes without exploding.

> **Note on the Use of AI:** This work was conducted with the use of AI across software pipeline development, server-side SQL and ADQL query design, multimodal cutout vetting (`src/model_router.py`), archival analysis, and documentation/manuscript drafting. All queries, numerical results, and figures are reproducibly generated from public astronomical survey archives.

![Gaia DR4 Southern Supergiants vs. Rubin LSST Active Footprint](figures/fig1_sky_footprint_and_progenitors.png)

## Why This Matters (Plain-English Summary)

When a massive star (more than about 8 to 10 times the mass of our Sun) runs out of nuclear fuel, its iron core collapses. Usually, that collapse rebounds into a supernova explosion that briefly outshines an entire galaxy and leaves behind a neutron star. However, core-collapse simulations and a long-standing observational puzzle called the **Red Supergiant Problem** (the absence of supernova explosions from stars between roughly 17 and 30 solar masses) indicate that 15% to 30% of massive stars fail to explode. Instead, the shockwave stalls, the entire star implodes directly into a black hole, and the star **vanishes** from optical view.

Catching a star in the act of disappearing is hard because you are looking for a light that turned *off* rather than a bright new flash. Imposter events, especially dusty stars coughing out clouds of soot (such as R Coronae Borealis stars) or long eclipsing binaries, can mimic a vanishing star. In October 2026, Murakawa et al. ([arXiv:2610.30276v1](https://arxiv.org/abs/2610.30276v1)) searched Northern ZTF light curves for fading stars and predicted that Rubin LSST would open up Southern Milky Way and Magellanic Cloud searches. In December 2026, **Gaia Data Release 4** ([arXiv:2612.04025v1](https://arxiv.org/abs/2612.04025v1)) published dedicated catalogs of evolved supergiants and ultra-crowded star fields across the Southern sky. We filter negative-flux ("fader") alerts directly inside **Pitt-Google BigQuery** (`< 12 MB` downloaded locally), fit competing models for selective dust reddening versus achromatic collapse, check Gaia DR4 spectra and distances, and score cutout stamps through **Gemini** multimodal triage via `src/model_router.py`. Together with 12.5-year ZTF and NEOWISE-R archival baselines, these checks test whether any monitored Southern supergiant vanished between Gaia DR4 and Rubin Year-1.

## Current Results

* **Alerts & Sky Screened (`11.88 MB` local data footprint):** Screened **17,562,924** Rubin LSST difference-image alerts (**7,377,531** negative-flux alerts across $1,615.09\text{ deg}^2$, MJD 60973–61376) and **807,750** Gaia-matched stellar alert objects down to **31** deep, persistent, low-dipole faders ($\ge 25\%$ flux loss) plus **8** bright/dipole calibration controls.
* **Magellanic Cloud Coverage & Baseline Watchlist:** Mapped active Year-1 Rubin difference-alert production to $\delta \in [-51.14^\circ, +10.17^\circ]$, covering the Southern Galactic Bulge, Dusty Plane, and Deep Drilling Fields. South of $\delta = -51.14^\circ$, Magellanic templates had not yet entered alert production; we prepared a baseline watchlist of **6,267** LMC/SMC supergiants (`gaiadr4.lmc_smc_members`) and **5,000** crowded-bar `SIF` sources for immediate monitoring.
* **Vetted Candidates & Contaminants:** Out of all **39** modeled targets with Fink LSST `Science | Template | Difference` cutouts and `gemini-decision-1` multimodal vetting:
  * **31** rejected as eclipsing binaries (19), pulsating LPV/RR Lyrae variables (11), or foreground dwarfs (1).
  * **4** rejected as saturated-core or astrometric-dipole subtraction artifacts (`p_artifact = 0.555–0.726`).
  * **2** circumstellar dust / chromatic candidates and **2** clean monopolar achromatic faders resolved via **12.5-year ZTF DR (`2018–2025`, 2,930 epochs) + NEOWISE-R (`2014–2024`, 827 single exposures) archival baselines**:
    * **`diaObject 170455190843950218`** (`Gaia DR4 4126670965320326400`): confirmed as a $2,956\,L_\odot$ oxygen-rich ($\mathrm{TiO} = 0.316$) semi-regular supergiant/AGB ($P = 144.4\text{ d}$ / $288.8\text{ d}$ double-wave, $R^2 = 0.895$). It undergoes recurrent selective dust-dimming episodes ($\Delta z_g = 2.23\text{ mag}$, $\Delta z_r = 1.97\text{ mag}$, Rubin reddening $+0.64\text{ mag}$) with a bright 10-year NEOWISE dust shell ($W1 = 11.44\text{ mag}$, $\Delta W1 = 0.36\text{ mag}$).
    * **`diaObject 170446321154524441`** ($P = 0.642418\text{ d}$, 4-harmonic $R^2 = 0.972$), **`170587106595307841`** ($P = 0.643875\text{ d}$, $R^2 = 0.982$), and **`170648686113587486`** ($P = 0.477512\text{ d}$ Blazhko-modulated, $R^2 = 0.760$): resolved without 8m spectroscopy as **Gaia-DR4-uncataloged RRab pulsators** whose stroboscopically sampled minimum-light Rubin visits mimicked persistent negative-flux plateaus. Dust-reddened bulge-outskirts RRab stars (`170446321154524441`, $G_{\mathrm{BP}}-G_{\mathrm{RP}} = 1.16$, assigned $1,578\,L_\odot$ by single-star FLAME) represent a primary false-positive channel for early Rubin supergiant fader searches.
* **Pre-Template Blind-Spot Closure (`2017–2025`, `failed-sne audit-pretemplate`):** Closed the pre-2025 difference-imaging blind spot across two channels. Channel A scanned `diaSource.templateFlux` against calibrated Gaia DR4 AB predictions (`0.038–0.047 mag` RMS) across **47,355** unsaturated, alert-emitting distant Southern stars (`>= 3` visits, `templateFlux > 50 nJy`; `90%` locus `[-0.20, +0.03] mag`); the only 2 consistent $\ge 1.0\text{ mag}$ deficits are known `2.6–3.0 mag` Gaia variables caught near minimum, setting an alert-conditioned 7.8-year bound on partial/residual-flux pre-template fades of **$r_{99} < 1.25 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$** (`369,369 star-yr`). Channel B audited unconditioned zero-alert 10-year `2014–2024` NEOWISE-R bolometric survival across **200** massive LMC, SMC, and Southern Disk supergiants ($M_{G,0}$ down to $-8.55$, $13\text{--}35\,M_\odot$) and confirmed **195 / 200** survived (`median Delta W1 = +0.011 +- 0.033 mag`, 2 IR dust-brightening episodes, **0** bolometric vanishings).
* **Completeness-Corrected Southern Rate Bounds & 10-Year Projection (`failed-sne inject-recover`):** Monte Carlo injection of 22,500 primary CRN collapses ($\Delta t \in [3, 120]\text{ d}$) plus 12,500 secondary timescale-grid trials ($\Delta t \in \{3, 15, 45, 120, 250\}\text{ d}$; 35,000 trials total) into empirical Year-1 Rubin cadences defines a single-visit sensitivity window of **$15.9 \le G \le 21.8\text{ mag}$** (`59.4%` solitary recovery, `58.4%` binary-companion `f_drop = 0.82` recovery, and `32.0%` cohort completeness for $G \le 16.5$ red evolved stars due to the $G \lesssim 15.85$ saturation cliff). With **0** confirmed $\ge 10\,M_\odot$ disappearances, Year-1 completeness-corrected 99% Bayesian rate upper bounds are **$r_{99,\mathrm{corr}} < 1.80 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$** (`55,634` distant $G \le 17.0$ stars; `25,636.5` effective star-yr) and **$r_{99,\mathrm{corr}} < 9.01 \times 10^{-4}\text{ star}^{-1}\text{ yr}^{-1}$** (`14,484` red evolved $G \le 16.5$ stars; `5,113.6` effective star-yr). An illustrative Year-10 projection conditional on seasonal co-add difference imaging ($m_i \le 24.5$, $\bar{\epsilon} \approx 0.75$) across LMC/SMC watchlists and $\sim 1.5 \times 10^6$ resolved supergiants within $D \le 15\text{ Mpc}$ reaches **$r_{99} < 3.86 \times 10^{-7}\text{ star}^{-1}\text{ yr}^{-1}$** ($f_{\mathrm{FccSN}} < 0.27$ for $\tau_{\mathrm{RSG}} = 0.7\text{ Myr}$), testing the Neustadt et al. (2021) LBT failed-supernova fraction ($f_{\mathrm{FccSN}} = 0.16^{+0.23}_{-0.12}$).
* **Northern Local Group Extension: M31 & M33 `unWISE` Co-Add Difference Audit (`failed-sne audit-m31-m33`, Paper 2 Backbone):** Extracted **2,384** *Gaia* DR4 luminous supergiant candidates across M31 (`1,500`, $D = 785\text{ kpc}$) and M33 (`884`, $D = 840\text{ kpc}$) and reconstructed 14-year incremental `unWISE` (`AllWISE` through `NEO11`, `2010–2024`) forced difference photometry across four disk tiles (`0098p408`, `0118p408`, `0226p302`, `0243p302`). Across **1,945** audited supergiants (`1,080` M31 + `865` M33; `19,061.0 star-yr`), **1,943** remained bolometrically stable ($\mathrm{median}\,\Delta W1 = -0.001\text{ mag}$, $\mathrm{MAD} = 0.036\text{ mag}$, $\mathrm{median}\,\Delta\mathrm{SNR} = +0.01\sigma$), **1** brightened in the mid-IR (`Gaia DR4 369120145234465024`, $\Delta W1 = -0.66\text{ mag}$), and the **single, unique** `COADD_FADE_CANDIDATE` recovered blindly (`0` false positives) is **`Gaia DR4 369287369785313152` = M31-2014-DS1** ($0.05''$ separation, $-88.0\sigma$ 10-year drop). Its full 14-year `unWISE` difference light curve recovers the 2017 `NEO4` peak brightening at **$96.6\sigma$** (`W1 = 13.73 mag`) and **$53.1\sigma$** (`W2 = 13.37 mag`), fading by **$+3.48\text{ mag}$** by 2021 and vanishing below $3\sigma$ in 2022–2024.

## Explore the Project

* **[Paper 1: Southern Sky & Rubin LSST (`paper/main.pdf`, `v1.0.1`)](paper/main.pdf)** ([AASTeX `main.tex`](paper/main.tex) · [Precompiled `main.bbl`](paper/main.bbl) · [BibTeX](paper/references.bib) · [CDS MRT Catalog](paper/tab3_vetted_fader_candidates.mrt) · **[arXiv Submission Tarball (`paper/arxiv_submission.tar.gz`)](paper/arxiv_submission.tar.gz)** · [Submission Checklist](paper/SUBMISSION_CHECKLIST.md)): Full two-column Southern-sky paper, machine-readable candidate table, and turnkey arXiv/AAS upload archive.
* **[Paper 2: M31 & M33 `unWISE` + Gaia DR4 Census (`paper_m31_m33/main.pdf`)](paper_m31_m33/main.pdf)** ([AASTeX `main.tex`](paper_m31_m33/main.tex) · [Precompiled `main.bbl`](paper_m31_m33/main.bbl) · [BibTeX](paper_m31_m33/references.bib) · **[arXiv Tarball (`paper_m31_m33/arxiv_submission_paper2.tar.gz`)](paper_m31_m33/arxiv_submission_paper2.tar.gz)**): Companion Northern Local Group manuscript presenting the 1,945-star 10-year `unWISE` co-add difference audit and blind recovery of M31-2014-DS1.
* **[Detailed Results & Candidate Catalog](docs/results.md)**: Selection funnel, candidate tables, diagnostic plots, and follow-up priorities.
* **[Process, Queries & Model Router](docs/process.md)**: Server-side Gaia ADQL & BigQuery SQL filters, light-curve/XP modeling, and how [`src/model_router.py`](src/model_router.py) routes each stage to the right Gemini tier without burning frontier quota on routine steps.
* **[The Science](docs/science.md)**: Core-collapse black hole formation, piecewise fading vs. selective dust extinction, Gaia DR4 crowded-field (`SIF`) deblending, and selection biases.

## Quickstart

```powershell
uv sync --all-extras
uv run pytest
uv run failed-sne show-routes
uv run failed-sne extract-gaia
uv run failed-sne crossmatch-rubin
uv run failed-sne model-candidates
uv run failed-sne vet-gemini
uv run failed-sne archival-lightcurves
uv run failed-sne inject-recover
uv run failed-sne audit-pretemplate
uv run failed-sne audit-m31-m33
uv run failed-sne watch-delta
uv run failed-sne generate-figures
uv run failed-sne check-footprint
```

## Attribution & Terms of Use

* Murakawa et al. (2026), *Gone Without a Bang: A Search for Failed Core-Collapse Supernovae in ZTF and Predictions for Rubin and Roman*, [https://arxiv.org/abs/2610.30276v1](https://arxiv.org/abs/2610.30276v1)
* Gaia Collaboration et al. (2026), *Gaia Data Release 4: From the Magellanic Clouds to M31 and M33*, [https://arxiv.org/abs/2612.04025v1](https://arxiv.org/abs/2612.04025v1)
* Please review [arXiv's API Terms of Use](https://info.arxiv.org/help/api/index.html) and individual paper licenses (`.licenses/literature_search_arxiv_LICENSE.txt`).
