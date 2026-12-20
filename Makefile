# Shortcuts for use INSIDE the container (`docker compose run --rm app bash`) or on Linux/WSL.
.PHONY: sample ingest pipeline test lint clean

sample:      ## synthetic data -> full pipeline, no downloads (about 2 minutes)
	mobility clean
	mobility sample --months 2025-06
	mobility all --months 2025-06

ingest:      ## download the real data for the months in config/pipeline.yml
	mobility ingest

pipeline:    ## bronze -> silver -> gold for the months in config/pipeline.yml
	mobility all

test:
	pytest -q

lint:
	ruff check src tests orchestration analysis/dashboard

clean:
	mobility clean
