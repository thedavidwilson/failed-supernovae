# Six-Stage Pre-Submission Referee Report

**Manuscript:** *Searching for Failed Core-Collapse Supernovae in Gaia DR4 and Year-1 Rubin LSST Alerts: Pre-Template Blind-Spot Closure, Stroboscopic Pulsator False Positives, and Southern Rate Bounds*  
**Repository:** `thedavidwilson/failed-supernovae` (`v1.0.0`, commit `5b37dd1`)  
**Target Venue:** *The Astrophysical Journal* (`aastex631`) / arXiv (`astro-ph.SR`, `astro-ph.HE`)  
**Automated Auditor Output:** [peer_review_audit.json](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/reports/peer_review_audit.json) (`0` static code red flags; `25/25` BibTeX bijection; `0` AI-flagged words/phrases; `0` duplicate sentences)

> [!IMPORTANT]
> **Executive Referee Verdict: MINOR-TO-MAJOR REVISION BEFORE SUBMISSION (`0 CRITICAL`, `3 MAJOR`, `5 MINOR`)**
>
> The core science, server-side BigQuery SQL filtering, 12.5-year ZTF + NEOWISE-R resolution of all four Year-1 outliers (especially the dust-reddened stroboscopic RRab false-positive channel), bibliography (`25/25` Correct), and test suite (`16/16` passing) are solid. Resolving the three `MAJOR` items below—Channel A's alert-conditioning caveat, a WISE mid-IR threshold discrepancy between code and manuscript, and explicit framing of the Year-10 Local Volume forecast—will close the primary avenues an *ApJ* referee would challenge.

---

## Six-Pillar Referee Scorecard

| Pillar | Status | Summary |
| :--- | :--- | :--- |
| **1. Physical Correctness** | Pass (with 1 `MINOR`) | CCM89/O'Donnell extinction law, Murakawa Eq. (2) piecewise model, WCS neighbor projections, and AB nanoJansky conversions (`31.4 - 2.5 log10 F`) are physically sound. |
| **2. Statistical Integrity** | Needs Clarification (`2 MAJOR`) | Flat-prior Poisson upper limit ($\mu_{99} = 4.605$) and CRN injection-recovery are mathematically valid, but Channel A's alert-conditioning (`n_tmpl_visits >= 3`, `templateFlux > 50 nJy`) and Year-10 Local Volume extrapolation assumptions must be stated explicitly. |
| **3. Distance & Selection Bias** | Needs Clarification (`1 MINOR`) | Parallax bias correction (`tentative_parallax_bias`) and GSP-Phot distance priors are well handled; the non-supergiant RGB/AGB/HB composition of the color-selected Year-1 alert cohorts should be noted when interpreting per-star rate bounds. |
| **4. Honest Calibration** | Needs Fix (`1 MAJOR`, `1 MINOR`) | `xp_vetting.py` uses `G - W1 >= 5.0` or `W1 - W2 >= 0.45` while `main.tex` quotes `G - W1 > 3.5` or `W1 - W2 > 0.1`; missing values in `xp_vetting.py` and `tab3_vetted_fader_candidates.mrt` use `0.0` / `-1.0` / `99.999` sentinels instead of `NaN` / masked blanks. |
| **5. Catalog–Manuscript Sync** | Pass (with 2 `MINOR`) | Headline counts (`17,562,924` alerts, `807,750` Gaia matches, `39` targets, `4` outliers, `2,930` ZTF epochs, `827` NEOWISE exposures, `47,355` Channel A stars, `195/200` Channel B stars, `11.42 MB` footprint) match cached outputs; two `0.001` rounding diffs in Table 3 and `22,500` vs. `22,500 + 12,500` grid wording need alignment. |
| **6. Authentic Prose & Figures** | Pass (with 2 `MINOR`) | `scientific-prose-audit` reports `0` flagged words, `0` flagged phrases, `0` duplicate sentences, and `0` prose em-dashes; figures are currently rendered at `150 DPI` while `SUBMISSION_CHECKLIST.md` states `300 DPI`. |

---

## Severity Matrix & Detailed Findings

### `MAJOR` Findings (Resolve Before arXiv / *ApJ* Submission)

#### `F-01` — Channel A (`templateFlux` vs. *Gaia*) Alert-Conditioning Selection Bias
- **Severity:** `MAJOR` | **Category:** `Assumptions` / `Science & Astrophysics`
- **Affected Files:**
  - [pre_template_audit.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/src/failed_sne/pre_template_audit.py#L58-L74) & [L147-L148](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/src/failed_sne/pre_template_audit.py#L147-L148)
  - [main.tex](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/main.tex#L210-L221) (Table 4 & Section 5.2)
  - [build_pdf.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/build_pdf.py#L355-L366)
- **Verified Evidence:** `_build_per_obj_cte()` reads `diaSource.templateFlux` from `pitt-alert-broker.lsst.alerts_v10_0..v11_2` with `WHERE diaSource.templateFlux > 50.0` and `HAVING n_tmpl_visits >= 3`.
- **Scientific Impact:** A solitary progenitor that vanished completely ($f_{\mathrm{drop}} = 1.0$) before 2025 template construction has `templateFlux ~ 0` and `Science - Template ~ 0`, emitting zero `diaSource` alerts and failing both `n_tmpl_visits >= 3` and `templateFlux > 50.0`. Channel A therefore tests **partial, binary-diluted, or residual-flux pre-template fades** among Year-1 alert-emitting objects (`47,355` stars), whereas **Channel B** (`NEOWISE-R` across `200` luminous supergiants) is the truly alert-free bolometric test, and zero-alert optical completeness requires static Rubin DP1/DR1 `Object` forced photometry.
- **Remediation Steps:**
  1. Explicitly state in Section 5.2, Table 4 (footnote/label), Abstract, and `README.md` / `docs/results.md` that Channel A is conditioned on alert-emitting `diaObject` sources (`templateFlux > 50 nJy`, `>= 3` visits) and constrains partial/residual-flux pre-template fades, while Channel B provides the unconditioned zero-alert bolometric survival audit.
  2. Note that full zero-alert optical closure will follow once static Rubin DR1 `Object` catalogs are publicly released.
- **Verification Check:** Confirm Section 5.2 and Table 4 distinguish alert-conditioned static `templateFlux` bounds from unconditioned Channel B bolometric bounds.

#### `F-02` — WISE Mid-IR Dust Threshold Discrepancy Between Code and Manuscript
- **Severity:** `MAJOR` | **Category:** `Results & Consistency` / `Data Processing & Code`
- **Affected Files:**
  - [xp_vetting.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/src/failed_sne/xp_vetting.py#L191)
  - [main.tex](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/main.tex#L119)
  - [build_pdf.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/build_pdf.py#L278)
- **Verified Evidence:** `xp_vetting.py` line 191 defines:
  ```python
  has_ir_dust = bool((np.isfinite(w1_w2) and w1_w2 >= 0.45) or (np.isfinite(g_w1) and g_w1 >= 5.0))
  ```
  whereas `main.tex` line 119 states `G - W1 > 3.5 mag or W1 - W2 > 0.1 mag`.
- **Scientific Impact:** Reproducibility mismatch between the reported selection cut and the implemented code; a reader re-running the pipeline with `G - W1 > 3.5` would flag far more unreddened K/M giants than `xp_vetting.py` actually flags.
- **Remediation Steps:** Update `main.tex` L119 and `build_pdf.py` L278 (and check `docs/process.md`) to report the exact implemented threshold `G - W1 >= 5.0 mag or W1 - W2 >= 0.45 mag`.
- **Verification Check:** Grep `G - W1` and `W1 - W2` across `src/`, `paper/`, and `docs/` to verify exact agreement.

#### `F-03` — Year-10 Local Volume ($D \le 15\,\mathrm{Mpc}$) Forecast Conditioning
- **Severity:** `MAJOR` | **Category:** `Assumptions` / `Conclusions & Claims`
- **Affected Files:**
  - [completeness.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/src/failed_sne/completeness.py#L308-L322)
  - [main.tex](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/main.tex#L197) & [L212-L213](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/main.tex#L212-L213)
- **Verified Evidence:** `completeness.py` L318 adopts `1,500,000` resolved RSGs within $D \le 15\,\mathrm{Mpc}$ at `0.75` recovery efficiency and $\tau_{\mathrm{RSG}} = 0.7\,\mathrm{Myr}$ ($r_{\mathrm{CC}} = 1.43 \times 10^{-6}\,\mathrm{yr^{-1}}$), whereas the Year-1 Monte Carlo injection simulates uncrowded single-visit Milky Way alerts (`G <= 22.5`).
- **Scientific Impact:** Referees will ask how extragalactic crowding and single-visit depth ($m_i \sim 23.5$) vs. seasonal co-add difference imaging ($m_i \le 24.5$) affect the Year-10 projection.
- **Remediation Steps:** Explicitly qualify the Year-10 Local Volume row in Section 5.1 and Table 4 as an illustrative sensitivity projection assuming seasonal co-add difference imaging ($m_i \le 24.5$, $\bar{\epsilon} \approx 0.75$) and $\tau_{\mathrm{RSG}} = 0.7\,\mathrm{Myr}$, noting that crowding in distant spirals can reduce effective efficiency.
- **Verification Check:** Inspect Section 5.1 and Table 4 caption/text for explicit projection assumptions.

---

### `MINOR` Findings (Recommended Polish Before Submission)

#### `F-04` — Silent Sentinel Values (`0.0`, `-1.0`, `99.999`) for Missing Measurements
- **Severity:** `MINOR` | **Category:** `Data Processing & Code`
- **Affected Files:** [xp_vetting.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/src/failed_sne/xp_vetting.py#L60-L65), [L115-L117](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/src/failed_sne/xp_vetting.py#L115-L117), [build_arxiv_bundle.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/build_arxiv_bundle.py#L212-L245)
- **Verified Evidence:** Missing XP spectra return `0.0` indices in `xp_vetting.py`, and `build_arxiv_bundle.py` writes `-1.0` for missing `Lflame`, `99.999` for missing `W1mag`, and `0.0` for missing `C2/CN/TiO`.
- **Remediation Steps:** Return `np.nan` in `xp_vetting.py` when `has_xp_spectrum=False` and use `astropy.table.MaskedColumn` in `build_arxiv_bundle.py` so CDS `.mrt` writes standard blank entries for missing values; add a regression test in `tests/`.

#### `F-05` — Exact Injection-Recovery Trial Count & Timescale Grid Wording
- **Severity:** `MINOR` | **Category:** `Results & Consistency`
- **Affected Files:** [completeness.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/src/failed_sne/completeness.py#L134), [L219-L220](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/src/failed_sne/completeness.py#L219-L220); [main.tex](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/main.tex#L188)
- **Verified Evidence:** Primary 2D `(G_0, f_drop)` grid runs `45 x 500 = 22,500` CRN trials with $\Delta t \in [3, 120]\,\mathrm{d}$, plus a secondary `25 x 500 = 12,500` timescale grid over $\Delta t \in \{3, 15, 45, 120, 250\}\,\mathrm{d}$ (`35,000` trials total). `main.tex` L188 conflates the two grids as `22,500 ... and Delta t in [3, 250] d`.
- **Remediation Steps:** State `22,500` primary CRN trials ($\Delta t \in [3, 120]\,\mathrm{d}$) plus `12,500` secondary timescale-grid trials ($\Delta t \in [3, 250]\,\mathrm{d}$).

#### `F-06` — Non-Supergiant Population Fraction in Color-Selected Year-1 Alert Cohorts
- **Severity:** `MINOR` | **Category:** `Assumptions` / `Science & Astrophysics`
- **Affected Files:** [main.tex](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/main.tex#L197) (Section 5.1 & Table 4)
- **Verified Evidence:** The `55,634` distant stars ($G \le 17.0, \varpi < 0.35\,\mathrm{mas}$) and `14,484` red evolved stars ($G \le 16.5, G_{\mathrm{BP}}-G_{\mathrm{RP}} \ge 1.2$) include RGB/AGB giants in addition to $\ge 10\,M_\odot$ supergiants.
- **Remediation Steps:** Add one clarifying sentence in Section 5.1 noting that Year-1 alert bounds apply per monitored evolved/distant star in those color-parallax cohorts, whereas Channel B (`200` luminous supergiants) and the Magellanic watchlist (`6,267` stars) specifically isolate high-luminosity massive supergiants.

#### `F-07` — Two `0.001` Rounding Differences in Table 3
- **Severity:** `MINOR` | **Category:** `Results & Consistency`
- **Affected Files:** [main.tex](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/main.tex#L157), [L160](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/main.tex#L160); [build_pdf.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/build_pdf.py#L309), [L312](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/build_pdf.py#L312)
- **Verified Evidence:** In `vetted_fader_candidates.csv`, `170446321154524441` has `f_drop_achrom = 0.286` (Table 3 prints `0.287`) and `170648686113587486` has `p_clean_monopolar_fade = 0.910` (Table 3 prints `0.911`).
- **Remediation Steps:** Align both cells in `main.tex` and `build_pdf.py` to match `vetted_fader_candidates.csv` and `tab3_vetted_fader_candidates.mrt` (`0.286` and `0.910`).

#### `F-08` — Figure Resolution (`150 DPI` vs. `300 DPI` Claim in Checklist)
- **Severity:** `MINOR` | **Category:** `Prose & Presentation`
- **Affected Files:** [plotting.py](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/src/failed_sne/plotting.py), [SUBMISSION_CHECKLIST.md](file:///C:/Users/theda/.gemini/antigravity/scratch/failed-supernovae/paper/SUBMISSION_CHECKLIST.md#L18)
- **Verified Evidence:** All 7 PNG figures in `figures/` have embedded resolution `150 DPI`, while `SUBMISSION_CHECKLIST.md` line 18 states `Seven 300 DPI publication figures`.
- **Remediation Steps:** Either re-render all 7 figures at `dpi=300` (and rebuild `arxiv_submission.tar.gz`) or update `SUBMISSION_CHECKLIST.md` to state `150 DPI` accurately. Re-rendering at `300 DPI` is preferred for *ApJ* print quality.

---

## Recommended Closure Action
**Status: CLOSED (`v1.0.1`).** All eight findings (`F-01` through `F-08`) have been resolved in code, manuscript, documentation, 300 DPI figures, CDS `MaskedColumn` `.mrt` table, and offline regression tests (`19/19` passing in `pytest`, `0` static red flags in `peer_review_audit.json`, `25/25` bibliography entries verified `Correct`).
