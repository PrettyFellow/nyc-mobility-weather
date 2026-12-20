"""Shared download helpers: streaming, retries, idempotency and a manifest."""
from __future__ import annotations

import calendar
import hashlib
import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path

import requests

log = logging.getLogger(__name__)
USER_AGENT = "nyc-mobility-weather-portfolio/0.1"


def month_bounds(month: str) -> tuple[str, str]:
    """'2025-06' -> ('2025-06-01', '2025-06-30')."""
    year, mon = (int(p) for p in month.split("-"))
    last = calendar.monthrange(year, mon)[1]
    return f"{year:04d}-{mon:02d}-01", f"{year:04d}-{mon:02d}-{last:02d}"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def append_manifest(landing: Path, record: dict) -> None:
    landing.mkdir(parents=True, exist_ok=True)
    record = {"logged_at": datetime.now(UTC).isoformat(), **record}
    with (landing / "_manifest.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def download(
    url: str,
    dest: Path,
    *,
    params: dict | None = None,
    retries: int = 4,
    force: bool = False,
    timeout: int = 60,
) -> Path:
    """Stream `url` to `dest`. Skips the download when `dest` already exists (idempotent).

    Writes to a temporary `.part` file first so a crash never leaves a half file behind.
    """
    if dest.exists() and not force:
        log.info("skip (already downloaded): %s", dest.name)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            with requests.get(
                url, params=params, stream=True, timeout=timeout,
                headers={"User-Agent": USER_AGENT},
            ) as resp:
                resp.raise_for_status()
                with tmp.open("wb") as fh:
                    for chunk in resp.iter_content(chunk_size=1 << 20):
                        fh.write(chunk)
            tmp.replace(dest)
            log.info("downloaded %s (%.1f MB)", dest.name, dest.stat().st_size / 1e6)
            return dest
        except requests.RequestException as exc:
            wait = 2**attempt
            log.warning("attempt %s/%s failed for %s: %s (retry in %ss)",
                        attempt, retries, url, exc, wait)
            if attempt == retries:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(wait)
    raise RuntimeError("unreachable")
