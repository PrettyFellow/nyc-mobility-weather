"""Command line entry point: `mobility <command>`.

  mobility sample    write synthetic landing data (no downloads, ~1 min)
  mobility ingest    download the real source files for the configured months
  mobility bronze    landing -> bronze (Spark)
  mobility silver    bronze -> silver + quarantine (Spark)
  mobility gold      silver -> gold star schema + tests (dbt on DuckDB)
  mobility all       bronze + silver + gold (run `ingest` or `sample` first)
  mobility export-bi gold tables -> powerbi/data/*.parquet for Power BI Desktop
  mobility clean     delete the data folder
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys

from mobility.config import REPO_ROOT, load_config
from mobility.sample_data import is_sample, write_sample

log = logging.getLogger("mobility")


def _spark():
    from mobility.spark.session import get_spark  # imported lazily: Spark start is slow
    return get_spark()


def cmd_sample(cfg, args) -> None:
    months = args.months or cfg.months[:1]
    write_sample(cfg.paths.landing, months, scale=args.scale)
    log.info("synthetic sample written for %s. Run with --months %s for the next steps.",
             months, " ".join(months))


def cmd_ingest(cfg, args) -> None:
    from mobility.ingest.sources import ingest_all
    if is_sample(cfg.paths.landing):
        sys.exit("data/landing holds synthetic sample data. Run `mobility clean` first.")
    ingest_all(cfg, force=args.force)


def cmd_bronze(cfg, args) -> None:
    from mobility.spark.jobs import run_bronze
    run_bronze(_spark(), cfg)


def cmd_silver(cfg, args) -> None:
    from mobility.spark.jobs import run_silver
    stats = run_silver(_spark(), cfg)
    print(json.dumps(stats, indent=2))


def cmd_gold(cfg, args) -> None:
    env = {**os.environ, "MOBILITY_DATA_DIR": str(cfg.paths.root)}
    dbt_dir = REPO_ROOT / "dbt"
    for step in (["seed"], ["build", "--exclude", "resource_type:seed"], ["docs", "generate"]):
        cmd = ["dbt", *step, "--project-dir", str(dbt_dir), "--profiles-dir", str(dbt_dir)]
        log.info("running: %s", " ".join(cmd))
        subprocess.run(cmd, check=True, env=env, cwd=dbt_dir)


def cmd_all(cfg, args) -> None:
    cmd_bronze(cfg, args)
    cmd_silver(cfg, args)
    cmd_gold(cfg, args)


def cmd_export_bi(cfg, args) -> None:
    from mobility.bi_export import export_for_powerbi
    counts = export_for_powerbi(cfg.paths.warehouse)
    print(json.dumps(counts, indent=2))


def cmd_clean(cfg, args) -> None:
    root = cfg.paths.root
    if root.exists():
        for child in root.iterdir():
            if child.name == ".gitkeep":
                continue
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    log.info("cleaned %s", root)


COMMANDS = {
    "sample": cmd_sample, "ingest": cmd_ingest, "bronze": cmd_bronze, "silver": cmd_silver,
    "gold": cmd_gold, "all": cmd_all, "export-bi": cmd_export_bi, "clean": cmd_clean,
}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="mobility", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("--config", help="path to pipeline.yml")
    parser.add_argument("--months", nargs="+", help="override the months in the config")
    parser.add_argument("--force", action="store_true", help="re-download existing files")
    parser.add_argument("--scale", type=float, default=1.0, help="sample size multiplier")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config(args.config)
    if args.months:
        cfg = type(cfg)(months=args.months, sources=cfg.sources, quality=cfg.quality,
                        paths=cfg.paths)
    COMMANDS[args.command](cfg, args)


if __name__ == "__main__":
    main()
