# Hunting "Disappearing" Massive Stars (Failed Supernovae) in the Magellanic Clouds & Southern Sky

End-to-end Southern-hemisphere time-domain search for **failed core-collapse supernovae (FccSNe)**: massive evolved stars collapsing quietly into stellar-mass black holes without a luminous supernova explosion: bridging the Northern ZTF search of Murakawa et al. ([arXiv:2610.30276v1](https://arxiv.org/abs/2610.30276v1), Oct 2026) with **ESA Gaia DR4** ([arXiv:2612.04025v1](https://arxiv.org/abs/2612.04025v1), Dec 2026) and **Vera C. Rubin Observatory LSST** live alerts.

![Gaia DR4 Southern Supergiants vs. Rubin LSST Active Footprint](outputs/figures/fig1_sky_footprint_and_progenitors.png)

## Key Results Summary

- **17.56M Rubin Alerts Screened in `< 12 MB` Local Disk (`11.17 MB` / `50 MB` budget):** Server-side SQL pre-filtering in Pitt-Google BigQuery (`pitt-alert-broker.lsst.alerts_v10_0` through `alerts_v11_2` + `lsst.xmatch`) screened **17,562,924** alerts (**7,377,531** negative-flux alerts across $1,615.09\text{ deg}^2$, MJD 60973–61376) down to **31** deep, persistent, low-dipole stellar faders ($\ge 25\%$ flux loss) plus **8** bright/saturated/dipole controls (**39** total modeled targets, all with 45×45 FITS `Science | Template | Difference` cutouts from Fink LSST).
- **Year-1 Rubin Alert Boundary & Magellanic Watchlist:** Active Year-1 Rubin difference-image alerts span $\delta \in [-51.14^\circ, +10.17^\circ]$ (densely covering the Southern Galactic Bulge, Dusty Plane, and Southern DDFs), while $\delta < -51.14^\circ$ Magellanic difference templates have not yet entered alert production (`0` alerts in LMC/SMC cores). We built a clean baseline watchlist of **6,267** LMC/SMC supergiants ($M_{G,0} \le -4.5$ from `gaiadr4.lmc_smc_members`) and **5,000** crowded-bar `SIF` sources (`gaiadr4.crowded_field_source`) ready for southern template activation.
- **Contaminant Separation & Top Watchlist Candidate:** Combining Murakawa piecewise-fader vs. CCM89 chromatic dust modeling, Gaia DR4 bias-corrected parallaxes, 87-channel Gaia DR4 UCA XP spectra ($\mathrm{C}_2$ Swan + $\mathrm{CN}$ vs. $\mathrm{TiO}$ indices), AllWISE mid-IR photometry, and calibrated `gemini-decision-1` (`v1beta` `Decisions API`, 0 output tokens) stamp vetting across all 39 targets:
  - **31** rejected as eclipsing binaries (19), pulsating LPV/RR Lyrae stars (11), or foreground dwarfs (1).
  - **4** rejected as saturated-core or PSF-dipole subtraction artifacts (`p_artifact = 0.555–0.726`).
  - **2** classified as genuine chromatic dust-obscuration / mass-loss events, highlighted by **`diaObject 170455190843950218`** (`Gaia DR4 4126670965320326400`, $M_{G,0} = -3.99, L_{\mathrm{FLAME}} = 2,956\,L_\odot$, $44.6\%$ drop with $+0.64\text{ mag}$ optical reddening, XP $\mathrm{TiO} = 0.316$, and AllWISE $G - W1 = 5.28\text{ mag}$ dust shell).
  - **2** clean monopolar achromatic faders led by **`diaObject 170446321154524441`** (`Gaia DR4 6046159401149609728`, previously constant early-K bright giant at $M_{G,0} \approx -2.46, L_{\mathrm{FLAME}} = 1,578\,L_\odot$, $-218\sigma$ monopolar negative Difference residual, `p_clean_monopolar_fade = 0.906`, $28.7\%$ achromatic drop to a flat floor, no WISE IR excess): prioritized for spectroscopic follow-up to test a long-period giant binary eclipse vs. intrinsic fading.
- **Southern Rate Upper Limits (99% Credibility):** With zero complete ($\gtrsim 80\%$) $\ge 10\,M_\odot$ supergiant disappearances, $r < 1.70 \times 10^{-3}\text{ star}^{-1}\text{ yr}^{-1}$ within Rubin's $1.10\text{ yr}$ window ($2,709.7\text{ star-yr}$ across `2,456` distant $G \le 15.5$ stars) and $r < 4.68 \times 10^{-5}\text{ star}^{-1}\text{ yr}^{-1}$ across the $6.8\text{ yr}$ Gaia DR4 $\to$ Rubin baseline for `14,484` distant red evolved stars ($98,491.2\text{ star-yr}$).

![Chromatic Dust vs Achromatic BIC and Gemini Artifact Probability](outputs/figures/fig3_dust_vs_achromatic_and_gemini.png)

## Repository Layout & Documentation

- **[docs/RESULTS.md](docs/RESULTS.md)**: Full quantitative results, selection funnel, candidate case studies, and Bayesian rate bounds
- **[docs/RESEARCH_PLAN.md](docs/RESEARCH_PLAN.md)**: Survey design, physical models, and Gaia DR4 / Rubin schema architecture
- **`outputs/vetted_fader_candidates.csv` & `.json`**: Complete 39-object modeled and Gemini-vetted catalog
- **`outputs/stamps/`**: 4-panel WCS-aligned Rubin `Science | Template | Difference | Light-Curve` vetting cards
- **`outputs/figures/`**: Publication diagnostic figures (`fig1`–`fig4`)
- **`src/failed_sne/`**: Modular Python package (`io_gaia.py`, `io_rubin.py`, `lightcurve_models.py`, `xp_vetting.py`, `stamps.py`, `gemini_vetting.py`, `plotting.py`, `cli.py`)

## Quickstart

```powershell
uv sync --all-extras
uv run pytest
uv run failed-sne extract-gaia
uv run failed-sne crossmatch-rubin
uv run failed-sne model-candidates
uv run failed-sne vet-gemini
uv run failed-sne generate-figures
uv run failed-sne check-footprint
```

## Attribution & Terms of Use
- Murakawa et al. (2026), *Gone Without a Bang: A Search for Failed Core-Collapse Supernovae in ZTF and Predictions for Rubin and Roman*, [https://arxiv.org/abs/2610.30276v1](https://arxiv.org/abs/2610.30276v1)
- Gaia Collaboration et al. (2026), *Gaia Data Release 4: From the Magellanic Clouds to M31 and M33*, [https://arxiv.org/abs/2612.04025v1](https://arxiv.org/abs/2612.04025v1)
- Please review [arXiv's API Terms of Use](https://info.arxiv.org/help/api/index.html) and individual paper licenses (`.licenses/literature_search_arxiv_LICENSE.txt`).
