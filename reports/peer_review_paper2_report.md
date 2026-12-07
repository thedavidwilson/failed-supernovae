# Six-Stage Pre-Submission Referee Review Report — Paper 2 (M31 & M33)

**Manuscript:** *A 10-Year Time-Resolved unWISE and Gaia DR4 Census of Disappearing Massive Stars in M31 and M33: Blind Recovery of M31-2014-DS1* (`paper_m31_m33/main.tex`)  
**Audit Date:** 2026-12-06  
**Overall Disposition (Post-Remediation):** **ACCEPT (Ready for arXiv / AAS Submission & `v1.1.0` Release)**

## Stage-by-Stage Audit Summary

| Stage | Scope | Status | Findings |
| :--- | :--- | :--- | :--- |
| 1. Scientific & Astrophysical Rigor | Local Group distances ($785 / 840\,\mathrm{kpc}$), crowded-field difference imaging, M31-2014-DS1 physics | **PASS** | `F2-01` (Major — fixed) |
| 2. Mathematical & Statistical Verification | Incremental co-add equation, Poisson two-sided 99% interval, denominator consistency | **PASS** | `F2-02` (Major — fixed) |
| 3. Selection Bias & Outlier Audit | Dual trigger (`delta_snr <= -5` AND `Delta W1 >= +0.75`), 127 low-amplitude variables, 1,817 finite `Delta W1` | **PASS** | `F2-03` (Minor — fixed) |
| 4. Bibliography & CrossRef Audit | All 20 references verified against CrossRef DOIs/titles/volumes/pages | **PASS** | `F2-04` (Minor — fixed) |
| 5. Figures, Tables & Reproducibility | 300 DPI `fig1` (`4710x1440`) & `fig2` (`4547x2130`), `data/` footprint `11.88 MB`, 24/24 unit tests | **PASS** | 0 open issues |
| 6. Prose & AI Disclosure Audit | `scientific-prose-audit` (`0` flagged words/phrases/em-dashes), explicit Note on the Use of AI | **PASS** | 0 open issues |

## Findings & Remediations

1. **`F2-01` (MAJOR — Fixed):** Table 2 and Section 3.2 reported $r_{\mathrm{ap}} = 2.0\,\mathrm{px}$ ($5.5''$) aperture Vega magnitudes without noting the finite-aperture offset ($\approx 0.25$--$0.35\,\mathrm{mag}$ for the $6.1''/6.4''$ WISE PSF). **Fix:** Explicitly documented in Section 3.2 and Table 2 caption that Table 2 lists uncorrected $5.5''$ aperture magnitudes while flux ratios, $\Delta W1$, $\Delta\mathrm{SNR}$, and relative $W1 - W2$ trends remain invariant.
2. **`F2-02` (MAJOR — Fixed):** `src/failed_sne/m31_m33.py` passed `n_stable = 1,944` (`19,051.2 star-yr`) rather than total monitored stars `n_stable + n_faders = 1,945` (`19,061.0 star-yr`) to `compute_poisson_rate_limits`. **Fix:** Updated `m31_m33.py`, `outputs/m31_m33_supergiant_audit.json`, `paper_m31_m33/main.tex`, `README.md`, and `docs/results.md` to use the exact `19,061.0 star-yr` denominator ($r_{99} \in [2.63 \times 10^{-7},\; 3.90 \times 10^{-4}]\,\mathrm{star^{-1}\,yr^{-1}}$).
3. **`F2-03` (MINOR — Fixed):** Clarified in Section 4.1 that `127` bright supergiants show low-amplitude ($\Delta W1 < 0.25\,\mathrm{mag}$) variability at $\Delta\mathrm{SNR} \le -5$ and `1,817 / 1,945` stars have $> 10\,\mathrm{nmgy}$ early/late aperture flux for finite $\Delta W1$, isolating M31-2014-DS1 uniquely via the joint $\ge 50\%$ flux-loss trigger.
4. **`F2-04` (MINOR — Fixed):** CrossRef DOI check (`10.3847/1538-3881/aa894e`) identified an imprecise title on `Meisner2017` in `paper_m31_m33/references.bib`. **Fix:** Replaced with the exact published CrossRef title (*Deep Full-sky Coadds from Three Years of WISE and NEOWISE Observations*) and recompiled `paper_m31_m33/main.bbl`.
