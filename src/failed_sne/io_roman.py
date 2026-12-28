"""Bandwidth-smart Roman Space Telescope ingestion (MAST / stpubdata S3).

AWS Open Data sponsors egress on ``s3://stpubdata``, so downloading Roman
products directly over HTTPS or into Google Colab incurs no egress fees:
- Routine screening uses lightweight S3 listings, 50 KB ``_wcs.asdf`` files,
  ``L4/*_cat.parquet`` catalogs, or ``astroquery.mast`` queries for speed.
- Full WFI detector frames can be downloaded locally (``max_mb=None``) when needed
  for PSF/injection work, or processed on the Roman Research Nexus / Colab.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import astropy.units as u
import httpx
import pandas as pd
import roman_datamodels as rdm
from astropy.coordinates import SkyCoord
from astroquery.mast import Mast, Observations

S3_HTTP_BASE = "https://stpubdata.s3.amazonaws.com"
S3_NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}


@dataclass(frozen=True)
class RomanS3Product:
    key: str
    size_bytes: int

    @property
    def https_url(self) -> str:
        return f"{S3_HTTP_BASE}/{self.key}"

    @property
    def s3_uri(self) -> str:
        return f"s3://stpubdata/{self.key}"


def list_s3_prefixes(prefix: str, timeout: float = 15.0) -> list[str]:
    """List immediate sub-prefixes under ``s3://stpubdata/<prefix>``."""
    resp = httpx.get(
        S3_HTTP_BASE,
        params={"list-type": "2", "prefix": prefix, "delimiter": "/"},
        timeout=timeout,
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    return [el.text for el in root.findall(".//s3:CommonPrefixes/s3:Prefix", S3_NS) if el.text]


def list_s3_objects(
    prefix: str,
    max_keys: int = 50,
    suffix: str | None = None,
    timeout: float = 15.0,
) -> list[RomanS3Product]:
    """List objects under ``s3://stpubdata/<prefix>`` with S3 continuation pagination."""
    items: list[RomanS3Product] = []
    token: str | None = None
    while len(items) < max_keys:
        page_size = min(1000, max(max_keys * 4, 200) if suffix else max_keys)
        params: dict[str, str] = {"list-type": "2", "prefix": prefix, "max-keys": str(page_size)}
        if token:
            params["continuation-token"] = token
        resp = httpx.get(S3_HTTP_BASE, params=params, timeout=timeout)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        for node in root.findall(".//s3:Contents", S3_NS):
            key_el = node.find("s3:Key", S3_NS)
            size_el = node.find("s3:Size", S3_NS)
            if key_el is None or key_el.text is None or size_el is None or size_el.text is None:
                continue
            key = key_el.text
            size_bytes = int(size_el.text)
            if size_bytes == 0:
                continue
            if suffix and not key.endswith(suffix):
                continue
            items.append(RomanS3Product(key=key, size_bytes=size_bytes))
            if len(items) >= max_keys:
                break
        is_trunc = root.findtext(".//s3:IsTruncated", default="false", namespaces=S3_NS)
        next_tok = root.findtext(".//s3:NextContinuationToken", default="", namespaces=S3_NS)
        if is_trunc.lower() != "true" or not next_tok:
            break
        token = next_tok
    return items


def query_mast_roman_cone(
    ra_deg: float,
    dec_deg: float,
    radius_arcmin: float = 10.0,
    timeout_sec: int = 20,
) -> Any:
    """Query MAST CAOM for Roman observations around (ra_deg, dec_deg)."""
    Mast._portal_api_connection.TIMEOUT = timeout_sec
    coord = SkyCoord(ra=ra_deg * u.deg, dec=dec_deg * u.deg, frame="icrs")
    return Observations.query_criteria(
        coordinates=coord,
        radius=radius_arcmin * u.arcmin,
        obs_collection="ROMAN",
    )


def download_product(
    product: RomanS3Product,
    dest_dir: Path,
    max_mb: float | None = 50.0,
) -> Path:
    """Download a Roman S3 product (pass ``max_mb=None`` for full WFI frames)."""
    size_mb = product.size_bytes / 1e6
    if max_mb is not None and size_mb > max_mb:
        raise ValueError(
            f"Refusing to download {product.key} ({size_mb:.1f} MB > {max_mb:.1f} MB cap). "
            "Pass max_mb=None to download full WFI frames, or use astrocut / Nexus for multi-TB sweeps."
        )
    dest_dir.mkdir(parents=True, exist_ok=True)
    out_path = dest_dir / Path(product.key).name
    if out_path.exists() and out_path.stat().st_size == product.size_bytes:
        return out_path
    with httpx.stream("GET", product.https_url, timeout=120.0, follow_redirects=True) as resp:
        resp.raise_for_status()
        with out_path.open("wb") as fh:
            for chunk in resp.iter_bytes():
                fh.write(chunk)
    return out_path


def download_small_product(
    product: RomanS3Product,
    dest_dir: Path,
    max_mb: float | None = 50.0,
) -> Path:
    """Backward-compatible wrapper around ``download_product``."""
    return download_product(product, dest_dir, max_mb=max_mb)


def check_target_in_roman_wcs(wcs_asdf_path: Path, ra_deg: float, dec_deg: float) -> tuple[bool, float, float]:
    """Open a lightweight Roman ``_wcs.asdf`` or image model with ``roman_datamodels`` and check containment."""
    with rdm.open(wcs_asdf_path) as dm:
        if hasattr(dm, "wcs_l2"):
            wcs = dm.wcs_l2
        elif hasattr(dm.meta, "wcs"):
            wcs = dm.meta.wcs
        else:
            raise AttributeError(f"Could not locate WCS on Roman model {type(dm)}")
        x_pix, y_pix = wcs.world_to_pixel_values(ra_deg, dec_deg)
        nx, ny = 4088, 4088
        if hasattr(dm, "data"):
            ny, nx = dm.data.shape[-2:]
        inside = (0.0 <= float(x_pix) < nx) and (0.0 <= float(y_pix) < ny)
        return inside, float(x_pix), float(y_pix)


def cone_search_l4_parquet(
    parquet_path: Path,
    ra_deg: float,
    dec_deg: float,
    radius_arcsec: float = 5.0,
) -> pd.DataFrame:
    """Cone-search a Roman L4 ``_cat.parquet`` catalog around (ra_deg, dec_deg)."""
    df = pd.read_parquet(parquet_path)
    ra_col = next((c for c in ("ra", "RA", "ra_deg") if c in df.columns), None)
    dec_col = next((c for c in ("dec", "DEC", "dec_deg") if c in df.columns), None)
    if ra_col is None or dec_col is None:
        raise KeyError(f"Could not find RA/Dec columns in {parquet_path.name}: {list(df.columns)[:15]}")
    target = SkyCoord(ra=ra_deg * u.deg, dec=dec_deg * u.deg, frame="icrs")
    coords = SkyCoord(ra=df[ra_col].to_numpy() * u.deg, dec=df[dec_col].to_numpy() * u.deg, frame="icrs")
    sep = target.separation(coords).arcsec
    matched = df.loc[sep <= radius_arcsec].copy()
    matched["sep_arcsec"] = sep[sep <= radius_arcsec]
    return matched.sort_values("sep_arcsec")
