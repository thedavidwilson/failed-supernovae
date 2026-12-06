# Hunting "Disappearing" Massive Stars (Failed Supernovae) in Gaia DR4 × Rubin LSST

A laptop-scale Southern-sky astronomy project cross-matching **ESA Gaia DR4** luminous supergiants against **Vera C. Rubin Observatory LSST** difference-imaging alerts to search for massive stars that quietly collapsed into black holes without exploding.

![Gaia DR4 Southern Supergiants vs. Rubin LSST Active Footprint](figures/fig1_sky_footprint_and_progenitors.png)

## Why This Matters (Plain-English Summary)

When a massive star (more than about 8 to 10 times the mass of our Sun) runs out of nuclear fuel, its iron core collapses. Usually, that collapse rebounds into a brilliant supernova explosion that briefly outshines an entire galaxy and leaves behind a neutron star. However, core-collapse simulations and a famous puzzle called the **Red Supergiant Problem** (the absence of supernova explosions from stars between roughly 17 and 30 solar masses) suggest that 15% to 30% of massive stars fail to explode. Instead, the shockwave stalls and the entire star implodes directly into a black hole, simply **vanishing** from optical view.

Catching a star in the act of disappearing is hard because you are looking for a light that turned *off* rather than a bright new flash, and imposter events (especially dusty stars coughing out clouds of soot, such as R Coronae Borealis stars, or long eclipsing binaries) can mimic a vanishing star. In October 2026, Murakawa et al. ([arXiv:2610.30276v1](https://arxiv.org/abs/2610.30276v1)) searched Northern ZTF light curves for fading stars and predicted that Rubin LSST would open up Southern Milky Way and Magellanic Cloud searches. Days ago, **Gaia Data Release 4** ([arXiv:2612.04025v1](https://arxiv.org/abs/2612.04025v1)) published dedicated catalogs of evolved supergiants and ultra-crowded star fields across the Southern sky. By filtering negative-flux ("fader") alerts directly inside **Pitt-Google BigQuery** (`< 12 MB` downloaded locally), modeling whether a fade reddens like dust or drops evenly across colors, checking Gaia DR4 spectra and distances, and routing cutout stamps through **Gemini** multimodal triage via `src/model_router.py`, we test whether any monitored Southern supergiant vanished between Gaia DR4 and Rubin Year-1.

## Current Results

* **Alerts & Sky Screened (`11.37 MB` local data footprint):** Screened **17,562,924** Rubin LSST difference-image alerts (**7,377,531** negative-flux alerts across $1,615.09\text{ deg}^2$, MJD 60973–61376) and **807,750** Gaia-matched stellar alert objects down to **31** deep, persistent, low-dipole faders ($\ge 25\%$ flux loss) plus **8** bright/dipole calibration controls.
* **Magellanic Cloud Coverage & Baseline Watchlist:** Mapped active Year-1 Rubin difference-alert production to $\delta \in [-51.14^\circ, +10.17^\circ]$ (densely covering the Southern Galactic Bulge, Dusty Plane, and Deep Drilling Fields, while $\delta < -51.14^\circ$ Magellanic templates had not yet entered alert production) and prepared a baseline watchlist of **6,267** LMC/SMC supergiants (`gaiadr4.lmc_smc_members`) and **5,000** crowded-bar `SIF` sources.
* **Vetted Candidates & Contaminants:** Out of all **39** modeled targets with Fink LSST `Science | Template | Difference` cutouts and `gemini-decision-1` multimodal vetting:
  * **31** rejected as eclipsing binaries (19), pulsating LPV/RR Lyrae variables (11), or foreground dwarfs (1).
  * **4** rejected as saturated-core or astrometric-dipole subtraction artifacts (`p_artifact = 0.555–0.726`).
  * **2** circumstellar dust / chromatic candidates and **2** clean monopolar achromatic faders resolved via **12.5-year ZTF DR (`2018–2025`, 2,930 epochs) + NEOWISE-R (`2014–2024`, 827 single exposures) archival baselines**:
    * **`diaObject 170455190843950218`** (`Gaia DR4 4126670965320326400`) confirmed as a $2,956\,L_\odot$ oxygen-rich ($\mathrm{TiO} = 0.316$) semi-regular supergiant/AGB ($P = 144.4\text{ d}$ / $288.8\text{ d}$ double-wave, $R^2 = 0.895$) undergoing recurrent selective dust-dimming episodes ($\Delta z_g = 2.23\text{ mag}$, $\Delta z_r = 1.97\text{ mag}$, Rubin reddening $+0.64\text{ mag}$) with a bright 10-year NEOWISE dust shell ($W1 = 11.44\text{ mag}$, $\Delta W1 = 0.36\text{ mag}$).
    * **`diaObject 170446321154524441`** ($P = 0.642418\text{ d}$, 4-harmonic $R^2 = 0.972$), **`170587106595307841`** ($P = 0.643875\text{ d}$, $R^2 = 0.982$), and **`170648686113587486`** ($P = 0.477512\text{ d}$ Blazhko-modulated, $R^2 = 0.760$) unmasked without needing 8m spectroscopy as **Gaia-DR4-uncataloged RRab pulsators** whose stroboscopically sampled minimum-light Rubin visits mimicked persistent negative-flux plateaus. Dust-reddened bulge-outskirts RRab stars (`170446321154524441`, $G_{\mathrm{BP}}-G_{\mathrm{RP}} = 1.16$, mis-mapped by single-star FLAME to $1,578\,L_\odot$) constitute a key newly characterized false-positive channel for early Rubin supergiant fader searches.
* **Southern Failed-SN Rate Upper Bound:** With **0** complete ($\gtrsim 80\%$) vanishings among $\ge 10\,M_\odot$ progenitors, the 99%-credibility Bayesian Poisson rate upper limit is **$r < 1.70 \times 10^{-3}\text{ star}^{-1}\text{ yr}^{-1}$** within Rubin's $1.10\text{ yr}$ live window (`2,456` distant $G \le 15.5$ stars) and **$r < 4.68 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$** across the $6.8\text{ yr}$ Gaia DR4 to Rubin baseline (`14,484` distant red evolved stars).

## Explore the Project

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
uv run failed-sne generate-figures
uv run failed-sne check-footprint
```

## Attribution & Terms of Use

* Murakawa et al. (2026), *Gone Without a Bang: A Search for Failed Core-Collapse Supernovae in ZTF and Predictions for Rubin and Roman*, [https://arxiv.org/abs/2610.30276v1](https://arxiv.org/abs/2610.30276v1)
* Gaia Collaboration et al. (2026), *Gaia Data Release 4: From the Magellanic Clouds to M31 and M33*, [https://arxiv.org/abs/2612.04025v1](https://arxiv.org/abs/2612.04025v1)
* Please review [arXiv's API Terms of Use](https://info.arxiv.org/help/api/index.html) and individual paper licenses (`.licenses/literature_search_arxiv_LICENSE.txt`).
