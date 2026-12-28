# Process & Pipeline

[← Back to Project Overview](../README.md) · [Results & Candidate Catalog](results.md) · [The Science](science.md) · [Acronyms](acronyms.md)

> **Note on the Use of AI:** This work was conducted with the use of AI across pipeline engineering, server-side query construction, `ModelRouter` multimodal vetting, and documentation.

## 1. Data Sources & Server-Side Queries (`< 200 MB` Budget)

To keep local disk usage at **24.68 MB** (`data/`, strictly below the `200 MB` budget), all heavy filtering runs server-side or via ephemeral stream-and-discard downloads before compact summary tables are saved:

* **ESA Gaia DR4 TAP (`src/failed_sne/io_gaia.py`):**
  * Extracts Magellanic Cloud supergiants ($M_{G,0} \le -4.5$) from `gaiadr4.lmc_smc_members` (`probability_lmc >= 0.5 OR probability_smc >= 0.5`) and Q3C-indexed crowded-bar sources from `gaiadr4.crowded_field_source` (`SIF`).
  * Extracts Southern Galactic Disk and Bulge low-$\log g$ supergiants via targeted $3.5^\circ$ Q3C cones over Rubin's active Bulge, Dusty Plane, EDFS, and Carina regions. Two-stage primary-key `WHERE source_id IN (...)` B-tree lookups join 11 Gaia DR4 tables (`gaia_source`, `all_source_flags`, `ap_class`, `synthetic_photometry_gspc`, `ap_xp`, `ap_hot`, `lmc_smc_members`, `vari_summary`, `vari_classifier_result`, `vari_long_period_variable`, `vari_eclipsing_binary`, and 87-channel `uca_neuron_xp_spectra`) without multi-billion-row `ORDER BY` table sorts.
* **Pitt-Google BigQuery Rubin Alert Stream (`src/failed_sne/io_rubin.py`):**
  * Queries `pitt-alert-broker.lsst.alerts_v10_0`, `alerts_v11_0`, `alerts_v11_1`, and `alerts_v11_2` joined with `lsst.xmatch` after dry-run byte verification (`QueryJobConfig(dry_run=True)`).
  * Handles Rubin Avro serialization of stellar alerts via `COALESCE(diaSource.ssObjectId, 0) = 0 AND COALESCE(diaSource.diaObjectId, 0) > 0`, and prunes `UNNEST(prvDiaForcedSources)` queries with `WHERE healpix9 IN (...)` to exploit BigQuery's `CLUSTER BY healpix9` storage layout.
* **Fink LSST & IRSA AllWISE:**
  * Downloads 45×45 FITS `Science`, `Template`, and `Difference` cutouts via Fink's `/api/v1/cutouts` endpoint and cross-matches $W1, W2, W3, J, K_s$ photometry via NASA/IPAC IRSA TAP (`allwise_p3as_psd`).
* **Roman Space Telescope Public AWS S3 (`src/failed_sne/io_roman.py`):**
  * Paginates `s3://stpubdata/roman/public/` (`IsTruncated` / `NextContinuationToken`) over HTTPS with zero egress cost, downloads lightweight `~50 KB` Level-2 `_f213_wcs.asdf` WCS models (`roman_datamodels`) for exact detector-interior containment checks, and streams covering Level-4 `_f213_cat.parquet` source catalogs through an ephemeral temporary directory (`0 MB` retained raw S3 data).

## 2. Light-Curve, Spectrophotometric & WCS Stamp Pipeline

1. **Positive-Baseline Multi-Band Light-Curve Reconstruction (`src/failed_sne/cli.py`):** Combines visit `scienceFlux`, `templateFlux + psfFlux`, and pre-2020 Gaia DR4 `synthetic_photometry_gspc` `ugriz` baselines into positive nanoJansky light curves across `ugrizy`.
2. **Competing Physical Light-Curve Models (`src/failed_sne/lightcurve_models.py`):** Fits (a) the Murakawa et al. (`2610.30276v1`) piecewise linear plateau-drop-floor disappearance model, (b) a Cardelli–Clayton–Mathis (1989) / O'Donnell (1994) chromatic dust-puff model over $R_V \in [2.1, 5.3]$ backed by `dust-extinction` (`O94`), (c) a symmetric Gaussian eclipse model, and (d) sinusoidal pulsations, and ranks models via $\Delta\mathrm{BIC}$.
3. **Gaia DR4 Parallax & XP Molecular Vetting (`src/failed_sne/xp_vetting.py`):** Applies `tentative_parallax_bias` zero-point corrections and measures continuum-normalized $\mathrm{C}_2$ Swan ($516.5\text{ nm}$), red $\mathrm{CN}$ ($788\text{--}806\text{ nm}$), and $\mathrm{TiO}$ ($705\text{ nm}$) absorption depths from 87-channel Gaia DR4 UCA XP spectra. Simultaneous $\mathrm{C}_2$ and $\mathrm{CN}$ absorption is required so normal K-star $\mathrm{MgH}/\mathrm{Mg\,I}\,b$ ($517\text{ nm}$) blends are never misclassified as carbon/RCB stars.
4. **WCS Stamp Diagnostics (`src/failed_sne/stamps.py`):** Projects Gaia DR4 nominal and `SIF` (`crowded_field_source`) neighbor positions onto each FITS cutout via `astropy.wcs.WCS`, measures positive-to-negative dipole lobe ratios and central saturation masks, and renders 4-panel vetting cards.
5. **12.5-Year Archival Multi-Survey Resolution (`src/failed_sne/archival_baseline.py`):** Queries IRSA Gator (`allwise_p3as_mep` + `neowiser_p1bs_psd`), IRSA ZTF DR (`nph_light_curves`), and NOIRLab `nsc_dr2.meas` on surviving candidates using `astropy.io.ascii` (IPAC) and `astropy.coordinates.SkyCoord` (`astroquery` pinned in `pyproject.toml`), groups NEOWISE visits into 6-month visibility seasons, and breaks 1-day sidereal aliases across $P \in [0.20, 1000]\text{ d}$ via 4-harmonic Fourier fitting to separate stroboscopically sampled pulsators from multi-year dust events and direct collapses.
6. **Monte Carlo Injection-Recovery & Rate Completeness (`src/failed_sne/completeness.py`):** Injects synthetic Murakawa piecewise collapses using Common Random Numbers across $(G_0, f_{\mathrm{drop}}, \Delta t)$ into empirical Rubin Year-1 `(mjd, band, psfFluxErr)` cadences. Each trial propagates bright-star saturation survival, SQL dipole/persistence gates, and multi-band achromaticity before routing the summary through `systematics_audit` (`deep_audit`).
7. **Incremental Magellanic & Southern Fader Watcher (`src/failed_sne/watcher.py`):** Auto-discovers newly added `pitt-alert-broker.lsst.alerts_v*` tables and runs a `healpix9`-pruned delta query (`watch-delta`, `limit=100`) tracking Magellanic template activation across 2,389 LMC/SMC pixels, bright unsaturated ($9.5 \le G < 15.6$) faders, and newly arrived (`midpointMjdTai > watermark_mjd`) deep Southern stellar faders, deduplicating previously vetted variables via `outputs/watchlist_vetted_ledger.json`, refreshing multi-epoch light curves for tracked watchlist stars (`outputs/watchlist_tracked_targets.json`), and auto-vetting new candidates against Gaia DR4.
8. **Pre-Template Blind-Spot Audit (`src/failed_sne/pre_template_audit.py`):** Compares Rubin `templateFlux` against calibrated Gaia DR4 AB magnitudes across 49,337 alert-emitting distant Southern stars in BigQuery (including 1,255 newly activated Magellanic $\delta \le -51.14^\circ$ reference templates; `>= 3` visits, `templateFlux > 50 nJy`, constraining partial/residual-flux pre-template fades) and audits unconditioned 2014–2024 NEOWISE-R bolometric survival across 200 massive LMC/SMC and Southern Disk supergiants with zero alert-selection bias (`audit-pretemplate`).
9. **4-Galaxy Local Group 14-Year `unWISE` Co-Add Difference Extension (`src/failed_sne/m31_m33.py`, `src/failed_sne/unwise_coadd.py`):** Queries per-galaxy ESA `gaiadr4.m31_m33_members` (with automatic failover to ARI Heidelberg's live `gaiadr4.gaia_source` TAP mirror) for 10,821 M31 and M33 supergiant candidates ($G \le 20.3$) plus 6,267 Magellanic supergiants, streams NERSC `unWISE` cumulative co-add FITS tiles (`AllWISE` through `NEO11`, `2010–2024`) into a temporary cache outside `data/`, reconstructs exact incremental annual co-add images $I_{\mathrm{inc},k} = (N_k I_k - N_{k-1} I_{k-1})/(N_k - N_{k-1})$, and performs `photutils.aperture` WCS-aligned dual-baseline (`10-yr` and `14-yr`) forced difference photometry across 27 tiles (`16,356` unsaturated supergiants; `audit-m31-m33`, `audit-magellanic-unwise`).
10. **Roman WFI `F213` ($2.13\,\mu\mathrm{m}$, $0.11''/\mathrm{pix}$) Crowded-Bar Survival Audit (`src/failed_sne/roman_nir_audit.py`):** Maps `96` detector WCS footprints from calibrated Roman commissioning Program `1006`, greedily selects `52` covering Level-4 `_f213_cat.parquet` files (`3,633,132` sources), calibrates archival 2MASS $K_s$ (`fp_psc`) and Gaia DR4 baselines to `F213` AB magnitudes, and verifies survival of all 841 interior Gaia DR4 `SIF` crowded LMC Bar stars while accounting for $F213_{\mathrm{AB}} \lesssim 13.7\text{ mag}$ detector core saturation and $2.5'' \to 0.11''/\mathrm{pix}$ 2MASS deblending (`audit-roman-nir`).

## 3. Automated AI Model Routing (`src/model_router.py` & `configs/pipeline.yaml`)

Every AI call in the repository passes through [`ModelRouter`](../src/failed_sne/model_router.py) (re-exported at [`src/model_router.py`](../src/model_router.py) and configured in [`configs/pipeline.yaml`](../configs/pipeline.yaml) under `model_router:`). Routine high-volume screening and stamp scoring run on fast, zero- or low-token tiers, and higher-tier synthesis and reasoning models run strictly on shortlisted candidates and final systematics audits:

| Pipeline Stage (`stage_tiers`) | Router Tier | Primary Model (`api_version`) | Ordered Fallbacks | Quota Role |
| :--- | :--- | :--- | :--- | :--- |
| `sql_prefilter_triage` | `batch_triage` | `gemini-3.5-flash-lite` (`v1`) | None | Fast low-cost screening of bulk alert metadata |
| `tabular_contaminant_screen` | `batch_triage` | `gemini-3.5-flash-lite` (`v1`) | None | Routine variable/parallax/dipole tabular checks |
| `stamp_vetting` | `vet_decision` | `gemini-decision-1` (`v1beta`) | None | **0-output-token** calibrated `noul`/`choice`/`score` on all 39 stamp cards |
| `stamp_similarity` | `embed_multimodal` | `gemini-embedding-2` (`v1`) | None | Multimodal cutout & light-curve embedding similarity |
| `candidate_dossier` | `research_synth` | `gemini-4-hydrogen` (`v1`) | `gemini-4-neon`, `gemini-3.5-flash-lite` | 3-sentence scientific synthesis **only** on the 6 shortlisted exemplars |
| `systematics_audit` | `deep_audit` | `gemini-4-carbon` (`v1`) | `gemini-4-neon`, `gemini-4-hydrogen`, `gemini-3.5-flash-lite` | Reserved strictly for final math, bias, and rate-limit verification |

Inspect the active routing table at any time with:

```powershell
uv run failed-sne show-routes
```

## 4. Reproducibility

```powershell
uv sync --all-extras
uv run pytest
uv run failed-sne extract-gaia
uv run failed-sne crossmatch-rubin
uv run failed-sne model-candidates
uv run failed-sne vet-gemini
uv run failed-sne archival-lightcurves
uv run failed-sne inject-recover
uv run failed-sne audit-pretemplate
uv run failed-sne audit-m31-m33
uv run failed-sne audit-magellanic-unwise
uv run failed-sne audit-roman-nir
uv run failed-sne watch-delta
uv run failed-sne generate-figures
uv run failed-sne check-footprint
```
