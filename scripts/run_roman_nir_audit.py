"""CLI runner for Roman F184/F213 vs. archival NIR supergiant disappearance audit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from failed_sne.roman_nir_audit import audit_archival_vs_roman_nir, summarize_nir_audit


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit archival NIR supergiants against a Roman L4 Parquet catalog."
    )
    parser.add_argument("--archival-csv", type=Path, required=True)
    parser.add_argument("--roman-parquet", type=Path, required=True)
    parser.add_argument("--baseline-yr", type=float, default=12.0)
    parser.add_argument("--match-radius-arcsec", type=float, default=0.35)
    parser.add_argument("--fade-threshold-mag", type=float, default=1.5)
    parser.add_argument("--out-csv", type=Path, default=None)
    args = parser.parse_args()

    arch_df = pd.read_csv(args.archival_csv)
    roman_df = pd.read_parquet(args.roman_parquet)
    audited = audit_archival_vs_roman_nir(
        arch_df,
        roman_df,
        match_radius_arcsec=args.match_radius_arcsec,
        fade_threshold_mag=args.fade_threshold_mag,
    )
    if args.out_csv is not None:
        args.out_csv.parent.mkdir(parents=True, exist_ok=True)
        audited.to_csv(args.out_csv, index=False)

    summary = summarize_nir_audit(audited, baseline_yr=args.baseline_yr)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
