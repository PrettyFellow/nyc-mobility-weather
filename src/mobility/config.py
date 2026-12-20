"""Loads config/pipeline.yml and exposes the paths of every layer."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "config" / "pipeline.yml"


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def landing(self) -> Path:  # raw files exactly as downloaded
        return self.root / "landing"

    @property
    def bronze(self) -> Path:  # raw data as parquet + ingestion metadata
        return self.root / "bronze"

    @property
    def silver(self) -> Path:  # cleaned, typed, deduplicated
        return self.root / "silver"

    @property
    def quarantine(self) -> Path:  # rows that failed quality rules
        return self.root / "quarantine"

    @property
    def warehouse(self) -> Path:  # DuckDB file holding the dbt gold layer
        return self.root / "warehouse.duckdb"


@dataclass(frozen=True)
class Config:
    months: list[str]
    sources: dict
    quality: dict
    paths: Paths = field(repr=False)


def load_config(path: str | Path | None = None) -> Config:
    path = Path(path or os.environ.get("MOBILITY_CONFIG", DEFAULT_CONFIG))
    raw = yaml.safe_load(path.read_text())
    data_dir = Path(os.environ.get("MOBILITY_DATA_DIR", raw.get("data_dir", "data")))
    if not data_dir.is_absolute():
        data_dir = REPO_ROOT / data_dir
    return Config(
        months=[str(m) for m in raw["months"]],
        sources=raw["sources"],
        quality=raw["quality"],
        paths=Paths(data_dir),
    )
