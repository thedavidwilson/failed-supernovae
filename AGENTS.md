# Agent Guidelines (`gaia-dr4-failed-sne`)

## Scientific Mission
Search for **failed core-collapse supernovae (FccSNe)** (massive evolved stars of $\ge 10\text{--}20\,M_\odot$ that collapse directly into stellar-mass black holes without a bright supernova explosion) across the Southern Sky, Galactic Disk/Bulge, and Magellanic Clouds by combining:
1. **ESA Gaia DR4** (`arXiv:2612.04025v1`): `gaia_source`, `lmc_smc_members` (DPAC Magellanic-prior GSP-Phot), `crowded_field_source` (`SIF` crowded-field deblending in LMC, SMC, Baade's Window, and Sagittarius I), `ap_xp`, `ap_hot`, `vari_classifier_result` (`prob_rcb`, `prob_ecl`, `prob_lpv`), `vari_long_period_variable` (`chemical_type`), and DataLink `XP_SAMPLED` low-resolution BP/RP spectra ($336\text{--}1020\text{ nm}$).
2. **Pitt-Google BigQuery Rubin LSST Alert Stream** (`pitt-alert-broker.lsst.alerts_v10_0..v11_2` + `lsst.xmatch`) & **Fink LSST REST API** (`https://api.lsst.fink-portal.org`): server-side SQL pre-filtering of persistent negative-flux ("fader", `psfFlux < 0`) difference-image detections (`< 200 MB` local data footprint), 12-month `ugrizy` forced photometry (`prvDiaForcedSources`), and 45x45 WCS-calibrated `Science`/`Template`/`Difference` FITS cutouts.
3. **Python Light-Curve & Dust Modeling**: Murakawa et al. (`arXiv:2610.30276v1`) piecewise linear plateau-to-floor fading vs. multi-band CCM89/O'Donnell chromatic dust obscuration ($\Delta\mathrm{BIC}_{\text{achrom-dust}}$), symmetric eclipse rejection, and Bayesian Poisson rate constraints.
4. **Gemini Multimodal Triage**: `gemini-decision-1` (`v1beta` `client.decisions.create`, 0 output tokens) calibrated stamp/artifact classification + `gemini-4-hydrogen` (`client.interactions.create`) scientific candidate synthesis.

## Non-Negotiable Rules
1. **Footprint Cap (`< 200 MB`)**: Push spatial, photometric, and negative-flux (`psfFlux < 0`) cuts server-side in Pitt-Google BigQuery SQL and ESA Gaia DR4 ADQL. Never exceed `200 MB` in `data/`.
2. **Credential Hygiene**: Load `GEMINI_API_KEY` and `GOOGLE_CLOUD_PROJECT` via `python-dotenv` without printing or logging secrets.
3. **Current Gemini SDK Only**: Use `from google import genai` with `client.decisions.create(model="gemini-decision-1", ...)` (`v1beta`) and `client.interactions.create(model="gemini-4-hydrogen", ...)`. Never use deprecated `generate_content` or legacy models.
4. **Calibration & Scientific Honesty**: Validate models on synthetic benchmarks and real control cohorts (known R Coronae Borealis stars, eclipsing binaries, and dusty AGBs). Report coverage boundaries, saturation/template-subtraction artifacts, and null/candidate outcomes transparently.
