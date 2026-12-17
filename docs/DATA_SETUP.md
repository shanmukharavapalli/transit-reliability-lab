# Reproducible data setup

The dashboard, historical analysis, and live collection need different inputs.

| Workflow | Inputs | Download needed? |
|---|---|---|
| Dashboard and saved-model demo | Committed `docs/` reports and `models/` model | No |
| Automated tests | Small fixtures created by tests; committed reports | No dataset download or live SEPTA requests |
| Historical analysis | Exact reviewed 2025 Parquet archive | Yes, if absent |
| Live evaluation | Locally collected TrainView snapshots for the requested date | Collect prospectively or restore your own backup |

## Fresh clone

Python 3.14 is the version used by development and CI. On a machine with that
Python version and Git installed, run:

```bash
git clone https://github.com/shanmukharavapalli/transit-reliability-lab.git
cd transit-reliability-lab
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-analysis.txt
.venv/bin/python -m unittest discover -s tests -q
```

For an existing checkout, use its existing `.venv`; do not clone over it or
recreate the environment unnecessarily. Top-level package versions are pinned
in `requirements-analysis.txt`; transitive dependencies are not fully locked,
so this does not promise a byte-identical environment across platforms.

To view the dashboard, no raw data setup is needed:

```bash
.venv/bin/python -m streamlit run dashboard.py
```

## Get the exact historical input

```bash
.venv/bin/python setup_data.py --download
```

This downloads only the 2025 partition (8,253,297 bytes, about 8.25 MB) from
an immutable Hugging Face revision. It requires no additional Python packages.
The destination is `data/raw/historical-review/2025.parquet`, relative to the
repository, even if the command is launched from another working directory.

The script checks the size and SHA-256 before publishing the completed file.
An existing valid archive is reused without a request. An existing mismatched
file is left untouched and produces a nonzero exit; inspect or move it yourself
before retrying. Incomplete or invalid downloads are removed. Concurrent setup
attempts cannot overwrite one another's destination. Publication uses a hard
link on the same filesystem; use a normal local filesystem supporting hard
links (such as APFS or ext4), not an unsupported cloud/virtual filesystem.

To verify your existing copy **offline**, without downloading:

```bash
.venv/bin/python setup_data.py
```

Expected SHA-256:

```text
24ff2d976b140357c47e1eb320ad2a1ecc9f3d161b4a35c5c6c8290f39dedb37
```

The [data manifest](HISTORICAL_DATA_MANIFEST.json) records the source URL,
revision, upstream path, size, checksum, license, and local path. The checksum
matches the one already enforced by the historical analysis code. A changed
upstream archive must be reviewed as new data, not silently accepted by
changing the expected checksum.

For an isolated download test, an alternate destination is supported:

```bash
.venv/bin/python setup_data.py --download --output /tmp/transit-2025.parquet
```

Analysis scripts still use the default project path; this option does not
reconfigure them. A timeout or DNS/TLS error should fail visibly. Restore
network/certificate access and rerun; do not disable TLS verification.

## Confirm ingestion without training or changing results

From the repository folder:

```bash
.venv/bin/python setup_data.py
.venv/bin/python - <<'PY'
import duckdb

with duckdb.connect() as connection:
    rows = connection.execute(
        "SELECT count(*) FROM read_parquet(?)",
        ["data/raw/historical-review/2025.parquet"],
    ).fetchone()[0]
print(f"Archive rows: {rows:,}")
assert rows == 3_505_561
PY
```

The row count confirms readable data; the checksum establishes exact bytes.
Neither check trains a model, creates evaluation labels, or rewrites results.

Historical experiment commands in the README are a separate, deliberate step.
They can train models and rewrite derived output; they are not part of data
setup. December 6–7, 2025 has already been scored. Reproducing those scores
does not create a new untouched test or justify tuning against them.

## Live data is separate

The historical archive cannot reconstruct the project's raw live snapshots.
Raw snapshots are ignored by Git and are not distributed in this repository.
A fresh clone can inspect the committed November 26 summary, but cannot
reproduce that date's raw-data evaluation without the original snapshots.
Do not claim that newly collected dates reproduce its 58-example result.

For new data, follow [macOS scheduling](MACOS_SCHEDULING.md), or manually run
the existing collection job on a machine without an overlapping collector:

```bash
.venv/bin/python run_collection_job.py --count 31 --interval 60
```

The job automatically evaluates affected Eastern dates and updates those
dates' local aggregate reports. Raw snapshots and per-job logs are preserved.
Snapshots remain local, so retain your own backup if later reproduction of
live results matters. Gaps, failed requests, and overlapping examples must
remain visible in evaluations.

## Attribution and limitations

Source: William Entriken, *SEPTA Regional Rail On-Time Performance Report*,
[Hugging Face dataset](https://huggingface.co/datasets/fulldecent/septa-regionalrail-otp),
licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The downloaded bytes are unmodified; only the local filename differs.
Project analyses filter and derive examples as described in
[the historical review](HISTORICAL_DATA_REVIEW.md) and
[experiment plan](EXPERIMENT_PLAN.md).

This archive stores changes in reported delay. It is regional-rail data,
not verified actual arrivals or a verified Paoli/Thorndale subset. Missing
rows cannot be assumed to mean unchanged delay. Reproducible input does not
remove those measurement and sampling limitations.
