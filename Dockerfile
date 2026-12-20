# One image with everything the project needs: Java 17 (for Spark), Python 3.12,
# PySpark, dbt + DuckDB, Dagster, Jupyter and Streamlit.
# Works the same on Windows (Docker Desktop + WSL 2), macOS and Linux.
FROM eclipse-temurin:17-jre-noble

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/workspace/src:/workspace \
    DAGSTER_HOME=/workspace/.dagster_home \
    SPARK_DRIVER_MEMORY=4g

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv make git curl unzip \
 && apt-get clean \
 && python3 -m venv $VIRTUAL_ENV

# Databricks CLI (for the optional Databricks Free Edition part)
RUN curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh

WORKDIR /workspace

# Install dependencies first (cached layer). The code itself is mounted at runtime,
# so edits on your machine show up in the container instantly.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --upgrade pip \
 && pip install ".[dbt,databricks,orchestration,analysis,dev]" \
 && pip uninstall -y mobility

CMD ["bash"]
