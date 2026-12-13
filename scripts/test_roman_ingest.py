"""Smoke test for cloud-native Roman ingestion (commissioning LMC + OpenUniverse Nexus)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from failed_sne.io_roman import (  # noqa: E402
    check_target_in_roman_wcs,
    cone_search_l4_parquet,
    download_small_product,
    list_s3_objects,
    list_s3_prefixes,
)


def main() -> int:
    cache_dir = ROOT / "data" / "roman_test"

    print("1. Listing public Roman commissioning programs on s3://stpubdata/roman/public/ ...")
    public_progs = list_s3_prefixes("roman/public/")
    print(f"   Found {len(public_progs)} public programs (first 5: {public_progs[:5]})")

    print("2. Listing Nexus simulated datasets on s3://stpubdata/roman/nexus/ ...")
    nexus_dirs = list_s3_prefixes("roman/nexus/")
    print(f"   Found Nexus collections: {nexus_dirs}")

    print("3. Downloading one 50 KB _wcs.asdf from LMC program 1006 & opening with roman_datamodels ...")
    wcs_items = list_s3_objects("roman/public/1006/L2/", max_keys=20, suffix="_wcs.asdf")
    assert wcs_items, "No _wcs.asdf found in roman/public/1006/L2/"
    wcs_path = download_small_product(wcs_items[0], cache_dir, max_mb=5.0)
    print(f"   Downloaded {wcs_path.name} ({wcs_path.stat().st_size / 1e3:.1f} KB)")

    inside, x_pix, y_pix = check_target_in_roman_wcs(wcs_path, ra_deg=82.0, dec_deg=-68.0)
    print(f"   WCS check at (RA=82.0, Dec=-68.0): inside={inside}, pixel=({x_pix:.1f}, {y_pix:.1f})")

    print("4. Checking L4 Parquet catalog schema in roman/public/1006/L4/ ...")
    cat_items = list_s3_objects("roman/public/1006/L4/", max_keys=10, suffix="_cat.parquet")
    assert cat_items, "No _cat.parquet found in roman/public/1006/L4/"
    cat_path = download_small_product(cat_items[0], cache_dir, max_mb=40.0)
    import pandas as pd
    df = pd.read_parquet(cat_path)
    print(f"   Loaded {cat_path.name}: {len(df)} sources, {len(df.columns)} columns")
    print(f"   Sample columns: {list(df.columns)[:12]}")

    ra_col = next((c for c in ("ra", "RA", "ra_deg") if c in df.columns), None)
    dec_col = next((c for c in ("dec", "DEC", "dec_deg") if c in df.columns), None)
    if ra_col and dec_col and len(df) > 0:
        ra0, dec0 = float(df[ra_col].iloc[0]), float(df[dec_col].iloc[0])
        hits = cone_search_l4_parquet(cat_path, ra0, dec0, radius_arcsec=2.0)
        print(f"   Cone search around ({ra0:.5f}, {dec0:.5f}) within 2\": {len(hits)} match(es)")

    print("5. Checking astrocut import ...")
    import astrocut
    print(f"   astrocut version: {astrocut.__version__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
