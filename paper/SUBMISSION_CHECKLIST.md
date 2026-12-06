# arXiv and AAS Journal Submission Bundle

[← Back to Project Overview](../README.md) · [Compiled PDF (`main.pdf`)](main.pdf) · [LaTeX Source (`main.tex`)](main.tex)

> **Note on the Use of AI:** This work was conducted with the use of AI across pipeline development, archive query construction, multimodal vetting, citation verification, and submission packaging.

## Bundle Contents (`paper/arxiv_submission.tar.gz`)

The archive `paper/arxiv_submission.tar.gz` is built deterministically by `paper/build_arxiv_bundle.py` with Unix (`LF`) line endings and flat root-level paths for direct upload to **arXiv (`astro-ph.SR` / `astro-ph.HE`)** and **AAS Journals (*The Astrophysical Journal*, `aastex631`)**:

| Archive File | Purpose |
| :-- | :-- |
| `00README.XXX` | Declares `main.tex` as top-level TeX source and marks the `.mrt` catalog as ancillary |
| `main.tex` | AASTeX v6.3.1 two-column manuscript with Unified Astronomy Thesaurus concepts, `\facilities`, `\software`, and AI disclosure |
| `main.bbl` | Precompiled `aasjournal` `natbib` bibliography (25 verified references; required because arXiv AutoTeX does not run BibTeX) |
| `references.bib` | BibTeX database with verified DOIs, titles, and author lists for Overleaf or editorial builds |
| `tab3_vetted_fader_candidates.mrt` | CDS/AAS Machine-Readable Table covering all 39 modeled Rubin Year-1 fader targets (verified via `astropy.io.ascii` MRT round-trip) |
| `fig1_*.png` .. `fig7_*.png` | Seven 300 DPI publication figures placed at the archive root |

## Automated Pre-Flight Checks (`paper/arxiv_preflight_report.json`)

Running `uv run python paper/build_arxiv_bundle.py` verifies:

1. **AAS *ApJ* Length Gates:** Abstract length stays under the 250-word AAS limit and 1,920-character arXiv metadata limit; `\shorttitle` stays under 44 characters.
2. **Package & Macro Compatibility:** Uses `\documentclass[twocolumn,tighten,times]{aastex631}` without re-importing `hyperref`, `geometry`, `natbib`, or `graphicx` (avoiding TeXLive option clashes on arXiv).
3. **Citation & Figure Bijection:** All 25 cited keys in `main.tex` match `\bibitem` entries in `main.bbl` one-to-one, and all seven `\includegraphics` targets exist in the tarball root.
4. **CDS Machine-Readable Table Validation:** `tab3_vetted_fader_candidates.mrt` writes and parses back cleanly across all 39 rows with `astropy.table.Table.read(..., format="ascii.mrt")`.

## Rebuilding Locally

```powershell
uv run python paper/build_arxiv_bundle.py
uv run python paper/build_pdf.py
```
