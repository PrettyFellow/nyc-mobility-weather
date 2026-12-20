"""One function per source. Each lands raw files under data/landing/<source>/."""
from __future__ import annotations

import logging
import zipfile
from pathlib import Path

from mobility.config import Config
from mobility.ingest.common import append_manifest, download, month_bounds, sha256_of

log = logging.getLogger(__name__)


def _record(cfg: Config, source: str, month: str | None, url: str, path: Path) -> None:
    append_manifest(cfg.paths.landing, {
        "source": source, "month": month, "url": url, "file": str(path.name),
        "bytes": path.stat().st_size, "sha256": sha256_of(path),
    })


def ingest_taxi(cfg: Config, month: str, force: bool = False) -> Path:
    url = cfg.sources["taxi_url"].format(month=month)
    dest = cfg.paths.landing / "taxi" / f"yellow_tripdata_{month}.parquet"
    existed = dest.exists()
    download(url, dest, force=force)
    if force or not existed:
        _record(cfg, "taxi", month, url, dest)
    return dest


def ingest_zones(cfg: Config, force: bool = False) -> Path:
    url = cfg.sources["zones_url"]
    dest = cfg.paths.landing / "zones" / "taxi_zone_lookup.csv"
    existed = dest.exists()
    download(url, dest, force=force)
    if force or not existed:
        _record(cfg, "zones", None, url, dest)
    return dest


def ingest_bike(cfg: Config, month: str, force: bool = False) -> Path:
    """Downloads the monthly Citi Bike zip and extracts its CSV files (flattened)."""
    yyyymm = month.replace("-", "")
    url = cfg.sources["bike_url"].format(yyyymm=yyyymm)
    out_dir = cfg.paths.landing / "bike" / month
    if out_dir.exists() and any(out_dir.glob("*.csv")) and not force:
        log.info("skip (already extracted): bike %s", month)
        return out_dir
    zip_path = cfg.paths.landing / "bike" / "_zips" / f"{yyyymm}-citibike-tripdata.zip"
    download(url, zip_path, force=force, timeout=300)
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = Path(info.filename).name
            # Older archives nest folders and ship macOS metadata; keep only real CSVs.
            if info.is_dir() or not name.endswith(".csv") or "__MACOSX" in info.filename:
                continue
            with zf.open(info) as src, (out_dir / name).open("wb") as dst:
                while chunk := src.read(1 << 20):
                    dst.write(chunk)
    _record(cfg, "bike", month, url, zip_path)
    zip_path.unlink()  # the extracted CSVs are the landing copy; save disk space
    return out_dir


def ingest_weather(cfg: Config, month: str, force: bool = False) -> Path:
    w = cfg.sources["weather"]
    start, end = month_bounds(month)
    params = {
        "latitude": w["latitude"], "longitude": w["longitude"],
        "start_date": start, "end_date": end,
        "hourly": ",".join(w["hourly"]), "timezone": w["timezone"],
    }
    url = cfg.sources["weather_url"]
    dest = cfg.paths.landing / "weather" / f"weather_{month}.json"
    existed = dest.exists()
    download(url, dest, params=params, force=force)
    if force or not existed:
        _record(cfg, "weather", month, url, dest)
    return dest


def ingest_all(cfg: Config, force: bool = False) -> None:
    ingest_zones(cfg, force=force)
    for month in cfg.months:
        log.info("=== ingesting %s ===", month)
        ingest_weather(cfg, month, force=force)
        ingest_taxi(cfg, month, force=force)
        ingest_bike(cfg, month, force=force)
