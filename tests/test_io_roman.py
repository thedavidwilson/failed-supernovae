"""Offline unit tests for failed_sne.io_roman."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from failed_sne.io_roman import (
    RomanS3Product,
    cone_search_l4_parquet,
    download_product,
    list_s3_objects,
)


def test_list_s3_objects_paginates_continuation_token(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = [
        """<?xml version="1.0" encoding="UTF-8"?>
        <ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
          <IsTruncated>true</IsTruncated>
          <NextContinuationToken>tok-2</NextContinuationToken>
          <Contents><Key>roman/public/1006/L4/a_f184_cat.parquet</Key><Size>1200</Size></Contents>
          <Contents><Key>roman/public/1006/L4/a_f213_cat.parquet</Key><Size>2400</Size></Contents>
        </ListBucketResult>""",
        """<?xml version="1.0" encoding="UTF-8"?>
        <ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
          <IsTruncated>false</IsTruncated>
          <Contents><Key>roman/public/1006/L4/b_f213_cat.parquet</Key><Size>3600</Size></Contents>
        </ListBucketResult>""",
    ]
    calls: list[dict[str, str]] = []

    class _FakeResp:
        def __init__(self, text: str) -> None:
            self.text = text

        def raise_for_status(self) -> None:
            return None

    def _fake_get(url: str, params: dict[str, str], timeout: float) -> _FakeResp:
        calls.append(dict(params))
        idx = 1 if params.get("continuation-token") == "tok-2" else 0
        return _FakeResp(pages[idx])

    monkeypatch.setattr("failed_sne.io_roman.httpx.get", _fake_get)
    objs = list_s3_objects("roman/public/1006/L4/", max_keys=5, suffix="_f213_cat.parquet")
    assert len(calls) == 2
    assert [o.key for o in objs] == [
        "roman/public/1006/L4/a_f213_cat.parquet",
        "roman/public/1006/L4/b_f213_cat.parquet",
    ]
    assert [o.size_bytes for o in objs] == [2400, 3600]


def test_cone_search_l4_parquet(tmp_path: Path) -> None:
    cat_path = tmp_path / "sample_cat.parquet"
    df = pd.DataFrame(
        {
            "label": [1, 2, 3],
            "ra": [80.5130, 80.5132, 81.0000],
            "dec": [-69.3209, -69.3209, -69.5000],
            "f213_psf_flux": [10.0, 5.0, 2.0],
        }
    )
    df.to_parquet(cat_path)

    hits = cone_search_l4_parquet(cat_path, ra_deg=80.5130, dec_deg=-69.3209, radius_arcsec=2.0)
    assert len(hits) == 2
    assert list(hits["label"]) == [1, 2]
    assert hits.iloc[0]["sep_arcsec"] < hits.iloc[1]["sep_arcsec"]


def test_download_product_size_cap_and_unbounded_cache_hit(tmp_path: Path) -> None:
    payload = b"roman-wfi-test"
    large_product = RomanS3Product(key="roman/test/frame_cal.asdf", size_bytes=250_000_000)
    with pytest.raises(ValueError, match="max_mb=None"):
        download_product(large_product, tmp_path, max_mb=50.0)

    cached_file = tmp_path / "cached_cal.asdf"
    cached_file.write_bytes(payload)
    cached_product = RomanS3Product(key="roman/test/cached_cal.asdf", size_bytes=len(payload))
    assert download_product(cached_product, tmp_path, max_mb=None) == cached_file
