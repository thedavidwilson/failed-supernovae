"""Configuration, directory management, footprint guards, and nested HEALPix utilities."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "pipeline.yaml"


class GaiaConfig(BaseModel):
    tap_sync_url: str = "https://gea.esac.esa.int/tap-server/tap/sync"
    datalink_url: str = "https://gea.esac.esa.int/data-server/data"
    lmc_center_deg: list[float] = Field(default_factory=lambda: [81.28, -69.78])
    lmc_distance_kpc: float = 49.6
    lmc_dm_mag: float = 18.48
    smc_center_deg: list[float] = Field(default_factory=lambda: [12.75, -73.12])
    smc_distance_kpc: float = 62.8
    smc_dm_mag: float = 18.99
    supergiant_absmag_g_max: float = -4.0
    disk_supergiant_absmag_g_max: float = -3.5
    max_pm_mas_yr: float = 20.0
    max_parallax_mas: float = 0.5


class RubinBigQueryConfig(BaseModel):
    dataset: str = "pitt-alert-broker.lsst"
    alert_tables: list[str] = Field(
        default_factory=lambda: ["alerts_v10_0", "alerts_v11_0", "alerts_v11_1", "alerts_v11_2"]
    )
    max_dry_run_gb: float = 15.0
    xmatch_max_sep_arcsec: float = 1.0
    min_negative_epochs: int = 5
    min_fractional_drop: float = 0.25
    min_drop_snr: float = 5.0
    saturation_g_mag_warn: float = 16.0
    watcher_query_limit: int = 100


class FinkConfig(BaseModel):
    base_url: str = "https://api.lsst.fink-portal.org"
    cutout_timeout_sec: float = 25.0


class ModelingConfig(BaseModel):
    min_r2_fader: float = 0.65
    min_epochs_total: int = 8
    rv_grid: list[float] = Field(default_factory=lambda: [2.1, 2.6, 3.1, 3.8, 4.5, 5.3])
    delta_bic_dust_threshold: float = 6.0


class RouteSpecConfig(BaseModel):
    model: str
    api_version: str = "v1"
    fallback_models: list[str] = Field(default_factory=list)
    thinking_level: str | None = "low"
    timeout_ms: int = 45_000
    max_attempts: int = 1


class ModelRouterConfig(BaseModel):
    stage_tiers: dict[str, str] = Field(
        default_factory=lambda: {
            "sql_prefilter_triage": "batch_triage",
            "tabular_contaminant_screen": "batch_triage",
            "stamp_vetting": "vet_decision",
            "stamp_similarity": "embed_multimodal",
            "candidate_dossier": "research_synth",
            "systematics_audit": "deep_audit",
        }
    )
    tiers: dict[str, RouteSpecConfig] = Field(
        default_factory=lambda: {
            "batch_triage": RouteSpecConfig(
                model="gemini-3.5-flash-lite", api_version="v1", thinking_level=None, timeout_ms=20_000, max_attempts=2
            ),
            "vet_decision": RouteSpecConfig(
                model="gemini-decision-1", api_version="v1beta", thinking_level=None, timeout_ms=30_000, max_attempts=2
            ),
            "embed_multimodal": RouteSpecConfig(
                model="gemini-embedding-2", api_version="v1", thinking_level=None, timeout_ms=25_000, max_attempts=2
            ),
            "research_synth": RouteSpecConfig(
                model="gemini-4-hydrogen",
                api_version="v1",
                fallback_models=["gemini-4-neon", "gemini-3.5-flash-lite"],
                thinking_level="low",
                timeout_ms=45_000,
                max_attempts=1,
            ),
            "deep_audit": RouteSpecConfig(
                model="gemini-4-carbon",
                api_version="v1",
                fallback_models=["gemini-4-neon"],
                thinking_level="medium",
                timeout_ms=60_000,
                max_attempts=1,
            ),
        }
    )


class GeminiConfig(BaseModel):
    decision_model: str = "gemini-decision-1"
    synthesis_model: str = "gemini-4-hydrogen"
    max_candidates_to_vet: int = 39


class ProjectSettings(BaseModel):
    name: str = "failed-supernovae"
    max_data_footprint_mb: float = 200.0
    random_seed: int = 42


class PipelineConfig(BaseModel):
    project: ProjectSettings = Field(default_factory=ProjectSettings)
    gaia_dr4: GaiaConfig = Field(default_factory=GaiaConfig)
    rubin_bigquery: RubinBigQueryConfig = Field(default_factory=RubinBigQueryConfig)
    fink_lsst: FinkConfig = Field(default_factory=FinkConfig)
    modeling: ModelingConfig = Field(default_factory=ModelingConfig)
    model_router: ModelRouterConfig = Field(default_factory=ModelRouterConfig)
    gemini: GeminiConfig = Field(default_factory=GeminiConfig)

    @property
    def data_dir(self) -> Path:
        p = PROJECT_ROOT / "data"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def raw_dir(self) -> Path:
        p = self.data_dir / "raw"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def processed_dir(self) -> Path:
        p = self.data_dir / "processed"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def outputs_dir(self) -> Path:
        p = PROJECT_ROOT / "outputs"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def figures_dir(self) -> Path:
        p = self.outputs_dir / "figures"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def stamps_dir(self) -> Path:
        p = self.outputs_dir / "stamps"
        p.mkdir(parents=True, exist_ok=True)
        return p


def load_config(config_path: Path | None = None) -> PipelineConfig:
    """Load pipeline YAML config and load .env variables without exposing secrets."""
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False)
    target = config_path or DEFAULT_CONFIG_PATH
    if target.exists():
        raw: dict[str, Any] = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        return PipelineConfig.model_validate(raw)
    return PipelineConfig()


def get_gcp_project() -> str:
    """Return configured GCP billing project ID without printing credentials."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    proj = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
    if not proj:
        raise RuntimeError("GOOGLE_CLOUD_PROJECT is not set in environment or .env")
    return proj


def check_footprint_mb(root: Path | None = None, limit_mb: float = 200.0) -> dict[str, Any]:
    """Compute disk usage of data/ directory and verify strict < 200 MB budget."""
    target = root or (PROJECT_ROOT / "data")
    if not target.exists():
        return {"total_mb": 0.0, "limit_mb": limit_mb, "within_budget": True, "files": []}
    files_info = []
    total_bytes = 0
    for f in sorted(target.rglob("*")):
        if f.is_file():
            sz = f.stat().st_size
            total_bytes += sz
            files_info.append({"path": str(f.relative_to(PROJECT_ROOT)), "mb": round(sz / (1024**2), 4)})
    total_mb = total_bytes / (1024**2)
    return {
        "total_mb": round(total_mb, 4),
        "limit_mb": limit_mb,
        "within_budget": total_mb < limit_mb,
        "files": files_info,
    }


def _interleave_bits_64(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Interleave up to 30 bits of integer arrays x (even bits) and y (odd bits)."""
    xb = x.astype(np.int64)
    yb = y.astype(np.int64)
    out = np.zeros_like(xb, dtype=np.int64)
    for b in range(30):
        out |= ((xb >> b) & 1) << (2 * b)
        out |= ((yb >> b) & 1) << (2 * b + 1)
    return out


def radec_to_healpix_nested(ra_deg: np.ndarray | float, dec_deg: np.ndarray | float, order: int = 9) -> np.ndarray:
    """Exact Górski et al. (2005) / chealpix ang2pix_nest ICRS -> nested HEALPix index."""
    ra = np.atleast_1d(np.asarray(ra_deg, dtype=np.float64)) % 360.0
    dec = np.atleast_1d(np.asarray(dec_deg, dtype=np.float64))
    nside = 1 << order

    phi = np.deg2rad(ra)
    dec_rad = np.deg2rad(dec)
    z = np.sin(dec_rad)
    za = np.abs(z)
    tt = (2.0 / np.pi) * phi  # in [0, 4)
    tt = np.clip(tt, 0.0, 4.0 - 1e-15)

    face_num = np.zeros(ra.shape, dtype=np.int64)
    ix = np.zeros(ra.shape, dtype=np.int64)
    iy = np.zeros(ra.shape, dtype=np.int64)

    eq = za <= (2.0 / 3.0)
    if np.any(eq):
        temp1 = nside * (0.5 + tt[eq])
        temp2 = nside * (0.75 * z[eq])
        jp = np.floor(temp1 - temp2).astype(np.int64)
        jm = np.floor(temp1 + temp2).astype(np.int64)
        ifp = jp // nside
        ifm = jm // nside
        f_eq = np.where(
            ifp == ifm,
            ifp | 4,
            np.where(ifp < ifm, ifp, ifm + 8),
        )
        face_num[eq] = f_eq
        ix[eq] = jm % nside
        iy[eq] = nside - (jp % nside) - 1

    pol = ~eq
    if np.any(pol):
        ntt = np.minimum(3, np.floor(tt[pol]).astype(np.int64))
        tp = tt[pol] - ntt
        # High-precision sin/cos form near poles: sqrt(3*(1-|z|)) = cos(dec)*sqrt(3/(1+|z|))
        tmp = nside * np.cos(dec_rad[pol]) * np.sqrt(3.0 / (1.0 + za[pol]))
        jp = np.minimum(nside - 1, np.maximum(0, np.floor(tp * tmp).astype(np.int64)))
        jm = np.minimum(nside - 1, np.maximum(0, np.floor((1.0 - tp) * tmp).astype(np.int64)))
        north = z[pol] > 0
        f_pol = np.where(north, ntt, ntt + 8)
        ix_pol = np.where(north, nside - jm - 1, jp)
        iy_pol = np.where(north, nside - jp - 1, jm)
        face_num[pol] = f_pol
        ix[pol] = ix_pol
        iy[pol] = iy_pol

    return (face_num << (2 * order)) + _interleave_bits_64(ix, iy)
