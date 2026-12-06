"""Build and validate a turnkey arXiv + AAS Journals (AASTeX v6.3.1) submission bundle.

Generates:
  - paper/main.bbl                        (precompiled AAS Journal natbib bibliography)
  - paper/tab3_vetted_fader_candidates.mrt (AAS / CDS VizieR Machine-Readable Table)
  - paper/00README.XXX                    (arXiv AutoTeX top-level & ancillary manifest)
  - paper/arxiv_preflight_report.json     (machine-verifiable preflight checks)
  - paper/arxiv_submission.tar.gz         (flat POSIX-normalized root archive for arXiv/ApJ)
"""

from __future__ import annotations

import io
import json
import re
import tarfile
from collections import Counter
from pathlib import Path

import astropy.units as u
import pandas as pd
from astropy.table import MaskedColumn, Table
from PIL import Image

PAPER_DIR = Path(__file__).resolve().parent
REPO_ROOT = PAPER_DIR.parent
FIGURES_DIR = REPO_ROOT / "figures"
OUTPUTS_DIR = REPO_ROOT / "outputs"

JOURNAL_MACROS = {
    "Monthly Notices of the Royal Astronomical Society": r"\mnras",
    "The Astrophysical Journal": r"\apj",
    "The Astrophysical Journal Letters": r"\apjl",
    "Publications of the Astronomical Society of the Pacific": r"\pasp",
    "Astronomy \\& Astrophysics": r"\aap",
    "The Astronomical Journal": r"\aj",
    "Annual Review of Astronomy and Astrophysics": r"\araa",
    "Publications of the Astronomical Society of Australia": r"\pasa",
    "Astrophysics and Space Science": r"\apss",
    "Nature": r"\nat",
    "Science": "Science",
    "arXiv e-prints": "arXiv e-prints",
}


def parse_bibtex_entries(bib_text: str) -> list[dict[str, str]]:
    """Parse standard @article{Key, field = {val}, ...} blocks from references.bib."""
    entries: list[dict[str, str]] = []
    pattern = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", re.DOTALL)
    field_pat = re.compile(r"(\w+)\s*=\s*\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}")
    for m in pattern.finditer(bib_text):
        etype, key, body = m.group(1).lower(), m.group(2).strip(), m.group(3)
        fields = {"ENTRYTYPE": etype, "ID": key}
        for fm in field_pat.finditer(body):
            fields[fm.group(1).lower()] = " ".join(fm.group(2).split())
        entries.append(fields)
    return entries


def split_authors(author_field: str) -> tuple[list[tuple[str, str]], bool]:
    """Return list of (surname, initials_or_given) and whether 'others' is trailing."""
    parts = [p.strip() for p in re.split(r"\s+and\s+", author_field) if p.strip()]
    has_others = False
    parsed: list[tuple[str, str]] = []
    for p in parts:
        if p.lower() == "others":
            has_others = True
            continue
        if p.startswith("{") and p.endswith("}") and "," not in p:
            parsed.append((p, ""))
        elif "," in p:
            last, first = [x.strip() for x in p.split(",", 1)]
            # Abbreviate plain given names into initials if not already initials
            tokens = first.split()
            abbrev_tokens = []
            for tok in tokens:
                if "." in tok or tok.startswith("{"):
                    abbrev_tokens.append(tok)
                elif "-" in tok:
                    sub = [s[0] + "." for s in tok.split("-") if s]
                    abbrev_tokens.append("-".join(sub))
                else:
                    abbrev_tokens.append(tok[0] + ".")
            parsed.append((last, "~".join(abbrev_tokens)))
        else:
            parsed.append((p, ""))
    return parsed, has_others


def format_bbl_entry(entry: dict[str, str], year_suffix: str = "") -> tuple[tuple[str, str, str], str]:
    """Format a single BibTeX record into exact AAS Journal (aasjournal.bst) natbib .bbl syntax."""
    key = entry["ID"]
    authors, has_others = split_authors(entry["author"])
    year = entry["year"] + year_suffix
    n_auth = len(authors)

    def surname_tex(s: str) -> str:
        return s

    def full_author_tex(last: str, init: str) -> str:
        return f"{last}, {init}" if init else last

    if n_auth == 1 and not has_others:
        short_label = surname_tex(authors[0][0])
        long_label = short_label
        author_list_tex = full_author_tex(*authors[0])
    elif n_auth == 2 and not has_others:
        short_label = f"{surname_tex(authors[0][0])} \\& {surname_tex(authors[1][0])}"
        long_label = short_label
        author_list_tex = f"{full_author_tex(*authors[0])}, \\& {full_author_tex(*authors[1])}"
    elif n_auth == 3 and not has_others:
        short_label = f"{surname_tex(authors[0][0])} {{et~al.}}"
        long_label = f"{surname_tex(authors[0][0])}, {surname_tex(authors[1][0])}, \\& {surname_tex(authors[2][0])}"
        author_list_tex = (
            f"{full_author_tex(*authors[0])}, {full_author_tex(*authors[1])}, "
            f"\\& {full_author_tex(*authors[2])}"
        )
    else:
        short_label = f"{surname_tex(authors[0][0])} {{et~al.}}"
        shown = authors[:5]
        if n_auth > 5 or has_others:
            long_label = ", ".join(surname_tex(a[0]) for a in shown[:3]) + ", {et~al.}"
            author_list_tex = ", ".join(full_author_tex(*a) for a in shown) + ", {et~al.}"
        else:
            long_label = (
                ", ".join(surname_tex(a[0]) for a in authors[:-1])
                + f", \\& {surname_tex(authors[-1][0])}"
            )
            author_list_tex = (
                ", ".join(full_author_tex(*a) for a in authors[:-1])
                + f", \\& {full_author_tex(*authors[-1])}"
            )

    journal_raw = entry.get("journal", "")
    journal_tex = JOURNAL_MACROS.get(journal_raw, journal_raw)
    volume = entry.get("volume", "")
    pages = entry.get("pages", "")
    doi = entry.get("doi", "")
    eprint = entry.get("eprint", "")

    cite_parts = [f"{author_list_tex} {year}"]
    if journal_tex:
        cite_parts.append(journal_tex)
    if volume:
        cite_parts.append(volume)
    if pages:
        cite_parts.append(pages)
    elif eprint and journal_tex == "arXiv e-prints":
        cite_parts.append(f"arXiv:{eprint}")

    line = ", ".join(cite_parts)
    if doi:
        line += f", \\dodoi{{{doi}}}"
    elif eprint:
        line += f", \\doeprint{{{eprint}}}"
    line += "."

    bibitem = f"\\bibitem[{{{short_label}}}({year}){{{long_label}}}]{{{key}}}\n{line}\n"
    sort_key = (re.sub(r"[\\{}'\"`^~]", "", authors[0][0]).lower(), year, key.lower())
    return sort_key, bibitem


def build_main_bbl(bib_path: Path, out_bbl: Path) -> int:
    """Generate paper/main.bbl in AAS Journal style."""
    entries = parse_bibtex_entries(bib_path.read_text(encoding="utf-8"))
    # Detect duplicate (first_author, year) groups for 2026a/2026b suffixes
    ay_groups: dict[tuple[str, str], list[str]] = {}
    for e in entries:
        authors, _ = split_authors(e["author"])
        k = (authors[0][0], e["year"])
        ay_groups.setdefault(k, []).append(e["ID"])

    suffix_map: dict[str, str] = {}
    for _, ids in ay_groups.items():
        if len(ids) > 1:
            for idx, eid in enumerate(sorted(ids)):
                suffix_map[eid] = chr(ord("a") + idx)

    formatted = [format_bbl_entry(e, suffix_map.get(e["ID"], "")) for e in entries]
    formatted.sort(key=lambda pair: pair[0])

    header = (
        "\\begin{thebibliography}{" + str(len(formatted)) + "}\n"
        "\\expandafter\\ifx\\csname natexlab\\endcsname\\relax\\def\\natexlab#1{#1}\\fi\n"
        "\\providecommand{\\url}[1]{\\texttt{#1}}\n"
        "\\providecommand{\\dodoi}[1]{doi:~\\href{https://doi.org/#1}{\\nolinkurl{#1}}}\n"
        "\\providecommand{\\doeprint}[1]{\\href{https://arxiv.org/abs/#1}{\\nolinkurl{arXiv:#1}}}\n\n"
    )
    footer = "\n\\end{thebibliography}\n"
    out_bbl.write_text(header + "\n".join(b for _, b in formatted) + footer, encoding="utf-8")
    return len(formatted)


def _masked_float_col(series: pd.Series, decimals: int, unit: u.Unit | None = None) -> MaskedColumn:
    """Create a CDS-standard MaskedColumn where missing/NaN entries render as blanks."""
    import numpy as np

    vals = pd.to_numeric(series, errors="coerce").to_numpy(dtype=np.float64)
    mask = ~np.isfinite(vals)
    rounded = np.where(mask, 0.0, np.round(vals, decimals))
    return MaskedColumn(rounded, mask=mask, unit=unit)


def build_mrt_catalog(csv_path: Path, out_mrt: Path) -> int:
    """Generate AAS / CDS VizieR Machine-Readable Table (.mrt) for all 39 modeled Rubin targets."""
    import numpy as np

    df = pd.read_csv(csv_path)
    t = Table()
    t["diaObjectId"] = df["diaObjectId"].to_numpy(dtype=np.int64)
    t["diaObjectId"].description = "Rubin LSST difference-image object identifier"

    t["GaiaDR4"] = df["gaia_source_id"].to_numpy(dtype=np.int64)
    t["GaiaDR4"].description = "Matched ESA Gaia DR4 source_id"

    t["RAdeg"] = df["ra"].round(6).to_numpy(dtype=np.float64) * u.deg
    t["RAdeg"].description = "Right Ascension (ICRS) from Rubin diaObject"

    t["DEdeg"] = df["dec"].round(6).to_numpy(dtype=np.float64) * u.deg
    t["DEdeg"].description = "Declination (ICRS) from Rubin diaObject"

    t["Gmag"] = df["phot_g_mean_mag"].fillna(df["gaia_g_mag"]).round(3).to_numpy(dtype=np.float64) * u.mag
    t["Gmag"].description = "Gaia DR4 mean G-band magnitude"

    t["BP-RP"] = df["bp_rp"].fillna(df["gaia_bp_rp"]).round(3).to_numpy(dtype=np.float64) * u.mag
    t["BP-RP"].description = "Gaia DR4 GBP - GRP color index"

    t["plxCorr"] = _masked_float_col(df["parallax_corr_mas"], 4, u.mas)
    t["plxCorr"].description = "Zero-point-corrected Gaia DR4 parallax"

    t["Lflame"] = _masked_float_col(df["lum_flame"], 2, u.solLum)
    t["Lflame"].description = "Gaia FLAME luminosity"

    t["Nneg"] = df["n_neg_epochs"].to_numpy(dtype=np.int32)
    t["Nneg"].description = "Number of negative PSF difference-flux alert visits"

    t["fDrop"] = df["f_drop_achrom"].round(4).to_numpy(dtype=np.float64)
    t["fDrop"].description = "Best-fit Murakawa piecewise fractional flux drop"

    t["dBIC"] = df["delta_bic_achrom_minus_dust"].round(2).to_numpy(dtype=np.float64)
    t["dBIC"].description = "BIC(achromatic collapse) minus BIC(selective dust)"

    t["dColor"] = df["chromatic_color_excess_mag"].round(4).to_numpy(dtype=np.float64) * u.mag
    t["dColor"].description = "Observed blue-minus-red optical color change during fade"

    has_xp = df["has_xp_spectrum"].astype(bool)
    t["C2"] = _masked_float_col(df["c2_swan_index"].where(has_xp), 4)
    t["C2"].description = "Gaia XP C2 Swan 516.5 nm continuum-normalized depth"

    t["CN"] = _masked_float_col(df["cn_red_index"].where(has_xp), 4)
    t["CN"].description = "Gaia XP red CN 788-806 nm continuum-normalized depth"

    t["TiO"] = _masked_float_col(df["tio_705_index"].where(has_xp), 4)
    t["TiO"].description = "Gaia XP TiO 705.4 nm continuum-normalized depth"

    t["W1mag"] = _masked_float_col(df["w1mpro"], 3, u.mag)
    t["W1mag"].description = "AllWISE W1 (3.4 um) profile magnitude"

    t["Part"] = df["p_artifact"].round(4).to_numpy(dtype=np.float64)
    t["Part"].description = "Calibrated gemini-decision-1 subtraction-artifact probability"

    t["Pfade"] = df["p_clean_monopolar_fade"].round(4).to_numpy(dtype=np.float64)
    t["Pfade"].description = "Calibrated gemini-decision-1 clean-monopolar-fade probability"

    t["Disposition"] = np.asarray(df["final_disposition"].tolist(), dtype="U45")
    t["Disposition"].description = "Final multi-stage vetting disposition"

    t.write(out_mrt, format="ascii.mrt", overwrite=True)
    # Round-trip verification with Astropy's CDS/MRT parser
    verified = Table.read(out_mrt, format="ascii.mrt")
    if len(verified) != len(df):
        raise ValueError(f"MRT row mismatch: wrote {len(df)}, read back {len(verified)}")
    return len(verified)


def check_brace_and_env_balance(tex: str, label: str) -> dict[str, object]:
    """Check unescaped curly-brace balance and LaTeX environment nesting."""
    depth = 0
    for lineno, raw_line in enumerate(tex.splitlines(), start=1):
        line = re.sub(r"(?<!\\)%.*$", "", raw_line)
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "\\":
                i += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth < 0:
                    raise ValueError(f"{label}: negative brace depth on line {lineno}")
            i += 1
    if depth != 0:
        raise ValueError(f"{label}: unbalanced curly braces (final depth={depth})")

    begins = re.findall(r"\\begin\{([^}]+)\}", tex)
    ends = re.findall(r"\\end\{([^}]+)\}", tex)
    if Counter(begins) != Counter(ends):
        raise ValueError(f"{label}: mismatched environments begin={Counter(begins)} vs end={Counter(ends)}")
    return {"brace_depth_end": depth, "environments_matched": len(begins)}


def run_preflight_and_package() -> dict[str, object]:
    tex_path = PAPER_DIR / "main.tex"
    bib_path = PAPER_DIR / "references.bib"
    bbl_path = PAPER_DIR / "main.bbl"
    mrt_path = PAPER_DIR / "tab3_vetted_fader_candidates.mrt"
    readme_xxx = PAPER_DIR / "00README.XXX"
    tar_path = PAPER_DIR / "arxiv_submission.tar.gz"
    report_path = PAPER_DIR / "arxiv_preflight_report.json"

    n_bbl = build_main_bbl(bib_path, bbl_path)
    n_mrt = build_mrt_catalog(OUTPUTS_DIR / "vetted_fader_candidates.csv", mrt_path)
    readme_xxx.write_text(
        "main.tex toplevel\ntab3_vetted_fader_candidates.mrt ignore\n",
        encoding="utf-8",
    )

    tex = tex_path.read_text(encoding="utf-8")
    bbl = bbl_path.read_text(encoding="utf-8")

    tex_balance = check_brace_and_env_balance(tex, "main.tex")
    bbl_balance = check_brace_and_env_balance(bbl, "main.bbl")

    # Abstract word & character check (AAS <= 250 words, arXiv <= 1920 chars)
    abs_match = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex, flags=re.DOTALL)
    if not abs_match:
        raise ValueError("Missing abstract environment in main.tex")
    abs_raw = abs_match.group(1).strip()
    abs_plain = re.sub(r"\$[^$]+\$", " MATHEXPR ", abs_raw)
    abs_plain = re.sub(r"\\[a-zA-Z]+\*?\{([^}]*)\}", r"\1", abs_plain)
    abs_plain = re.sub(r"[\\{}~]", " ", abs_plain)
    abs_words = [w for w in abs_plain.split() if w]
    if len(abs_words) > 250:
        raise ValueError(f"Abstract exceeds AAS 250-word limit ({len(abs_words)} words)")
    if len(abs_raw) > 1920:
        raise ValueError(f"Abstract exceeds arXiv 1920-char limit ({len(abs_raw)} chars)")

    # Short title check (AAS <= 44 chars)
    st_match = re.search(r"\\shorttitle\{([^}]*)\}", tex)
    short_title = st_match.group(1) if st_match else ""
    if not short_title or len(short_title) > 44:
        raise ValueError(f"Invalid \\shorttitle length ({len(short_title)} chars; must be 1..44)")

    # Check no clashing packages with aastex631
    for forbidden_pkg in ("hyperref", "geometry", "natbib", "graphicx"):
        if re.search(rf"\\usepackage(?:\[[^\]]*\])?\{{{forbidden_pkg}\}}", tex):
            raise ValueError(f"Package '{forbidden_pkg}' clashes with aastex631.cls")

    # Citation <-> bibitem bijection check
    cited_keys: set[str] = set()
    for cm in re.finditer(r"\\cite(?:t|p|alt|alp|author|year)?\*?\{([^}]+)\}", tex):
        for k in cm.group(1).split(","):
            cited_keys.add(k.strip())
    bbl_keys = set(re.findall(r"\\bibitem\[[^\]]*\]\{([^}]+)\}", bbl))
    missing_in_bbl = sorted(cited_keys - bbl_keys)
    unused_in_bbl = sorted(bbl_keys - cited_keys)
    if missing_in_bbl or unused_in_bbl:
        raise ValueError(f"Citation mismatch: missing={missing_in_bbl}, unused={unused_in_bbl}")

    # Referenced figures check + 300 DPI print-quality verification
    fig_names = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex)
    missing_figs = [fn for fn in fig_names if not (FIGURES_DIR / fn).exists()]
    if missing_figs:
        raise ValueError(f"Missing figure files: {missing_figs}")
    min_fig_dpi = 9999.0
    for fn in dict.fromkeys(fig_names):
        with Image.open(FIGURES_DIR / fn) as im:
            dpi_pair = im.info.get("dpi", (0.0, 0.0))
            dpi_val = float(dpi_pair[0]) if isinstance(dpi_pair, tuple) else float(dpi_pair)
            min_fig_dpi = min(min_fig_dpi, dpi_val)
            if dpi_val < 299.0:
                raise ValueError(f"Figure {fn} DPI is {dpi_val:.1f} (< 300 DPI)")

    # Policy checks: zero 'laptop' mentions and AI disclosure present
    if "laptop" in tex.lower():
        raise ValueError("Forbidden 'laptop' reference detected in main.tex")
    if "Note on the Use of AI" not in tex:
        raise ValueError("Missing 'Note on the Use of AI' disclosure in main.tex")

    # Package flat root-level POSIX tar.gz archive
    staged_files: list[tuple[Path, str]] = [
        (readme_xxx, "00README.XXX"),
        (tex_path, "main.tex"),
        (bbl_path, "main.bbl"),
        (bib_path, "references.bib"),
        (mrt_path, "tab3_vetted_fader_candidates.mrt"),
    ]
    for fn in dict.fromkeys(fig_names):
        staged_files.append((FIGURES_DIR / fn, fn))

    with tarfile.open(tar_path, "w:gz", format=tarfile.PAX_FORMAT) as tf:
        for src_path, arcname in staged_files:
            raw_bytes = src_path.read_bytes()
            if arcname.endswith((".tex", ".bbl", ".bib", ".mrt", ".XXX")):
                # Normalize CRLF -> LF for Linux TeXLive AutoTeX servers
                raw_bytes = raw_bytes.replace(b"\r\n", b"\n")
            ti = tarfile.TarInfo(name=arcname)
            ti.size = len(raw_bytes)
            ti.mode = 0o644
            ti.uid = 0
            ti.gid = 0
            ti.uname = "root"
            ti.gname = "root"
            tf.addfile(ti, io.BytesIO(raw_bytes))

    # Verify archive integrity by reading back member list
    with tarfile.open(tar_path, "r:gz") as tf_check:
        members = tf_check.getnames()

    report = {
        "document_class": "aastex631 (twocolumn, tighten, times)",
        "short_title": short_title,
        "short_title_chars": len(short_title),
        "abstract_words": len(abs_words),
        "abstract_chars": len(abs_raw),
        "cited_references": len(cited_keys),
        "bbl_entries": n_bbl,
        "mrt_rows": n_mrt,
        "figures_bundled": len(dict.fromkeys(fig_names)),
        "min_figure_dpi": round(min_fig_dpi, 1),
        "tex_balance": tex_balance,
        "bbl_balance": bbl_balance,
        "archive_path": str(tar_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "archive_size_kb": round(tar_path.stat().st_size / 1024.0, 2),
        "archive_members": members,
        "lf_line_endings_normalized": True,
        "status": "READY_FOR_ARXIV_AND_AAS_SUBMISSION",
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    run_preflight_and_package()
