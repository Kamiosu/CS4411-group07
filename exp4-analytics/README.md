# Experiment 4: Analytical Processing

**Owner:** Kishore Piratheepan

## Overview

This experiment compares MariaDB's InnoDB and ColumnStore storage engines using synthetic sales datasets of 100,000, 1,000,000 and 3,000,000 records. It evaluates aggregation, point lookups, scalability and date-range predicate selectivity to determine how storage-engine architecture affects query latency.

## 1. Start the Database Server

Requirements: Docker Desktop or Docker Engine, Python 3.11 or newer, and access to Docker Hub.

Use the pinned ColumnStore image rather than the `latest` tag. For the AMD64 image, run:

```bash
docker pull --platform linux/amd64 mariadb/columnstore@sha256:376333191e8806dfaa5cb642999d9dc195d349c7ed030334d4c9c82107fca2c6

docker run -d --platform linux/amd64 \
  -p 127.0.0.1:3307:3306 \
  --shm-size=512m \
  -e PM1=mcs1 \
  --hostname=mcs1 \
  --name mcs1 \
  mariadb/columnstore@sha256:376333191e8806dfaa5cb642999d9dc195d349c7ed030334d4c9c82107fca2c6

docker exec -it mcs1 provision mcs1
docker exec -it mcs1 mysql -uroot
```

The digest must be a pullable repository digest. Apple Silicon hosts require AMD64 emulation for an AMD64-only image. If reusing an existing, already provisioned container created from the same pinned image, use `docker start mcs1` instead of creating and provisioning it again. Use a dedicated benchmark container; the script recreates its benchmark tables.

In the SQL shell, verify that both InnoDB and ColumnStore are enabled. The original benchmark used MariaDB 11.1.1.

```sql
SELECT VERSION();
SHOW ENGINES;

CREATE DATABASE IF NOT EXISTS exp4_benchmark;
CREATE USER IF NOT EXISTS 'bench'@'%' IDENTIFIED BY 'benchmark123';
GRANT ALL PRIVILEGES ON exp4_benchmark.* TO 'bench'@'%';
SET GLOBAL local_infile = ON;
exit;
```

The password is for this disposable local benchmark only. Use the same password in the Python connection configuration. Re-enable `local_infile` if needed after a restart.

## 2. Install Dependencies

From the Experiment 4 directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export DB_HOST=127.0.0.1
export DB_PORT=3307
export DB_USER=bench
export DB_PASSWORD=benchmark123
```

## 3. Grader Quick Check (100K Rows)

The recommended grader check runs all eight queries against both storage engines using 100,000 records and three repetitions, for a total of 48 timed query executions.

Run the following from the Experiment 4 directory after completing Sections 1 and 2. The temporary directory prevents overwriting the original report results and figures.

```bash
QUICK_DIR="$(mktemp -d)"
cp experiment.py "$QUICK_DIR/"

python "$QUICK_DIR/experiment.py" run --sizes 100000 --repeats 3
python "$QUICK_DIR/experiment.py" analyze

echo "Quick-check outputs: $QUICK_DIR"
```

The script automatically generates the dataset, creates and loads both tables, checks query correctness, collects execution plans and records latency. No separate data-loading command is required. A successful run prints `Validated and measured 100000`. The quick-check output is in `$QUICK_DIR/results/` and `$QUICK_DIR/figures/`; `timings.csv` should contain 48 measurement rows (plus its header). Exact latency values will vary with hardware and configuration.

## 4. Full Experiment (Optional)

To reproduce the full experiment presented in the report, run the following from the Experiment 4 directory in the configured environment:

```bash
FULL_DIR="$(mktemp -d)"
cp experiment.py "$FULL_DIR/"

python "$FULL_DIR/experiment.py" run --repeats 7
python "$FULL_DIR/experiment.py" analyze

echo "Full-run outputs: $FULL_DIR"
```

The complete benchmark evaluates 100K, 1M and 3M records, eight query variations and seven repetitions for each engine, producing 336 timed query executions. The generator uses a fixed random seed of 4411. To generate datasets without connecting to the database, use `python experiment.py generate` (or add `--sizes 100000` for only the smallest dataset).

Running `python experiment.py run` directly from the repository copy overwrites its recorded timing and plan files; `analyze` also overwrites its generated summaries and plots. The isolated commands above preserve the committed report artifacts. Both runs still recreate the database benchmark tables; do not run them concurrently.

## 5. Results and Report Files

The original report artifacts are included in the repository under `results/` and `figures/`. Reproduction runs create the same output directories beside their copy of `experiment.py`.

| File | Description |
| --- | --- |
| `results/timings.csv` | Raw query execution latency measurements |
| `results/summary.csv` | Median, minimum, maximum latency and repeat count |
| `results/comparison.csv` | Engine latency comparison and speedup ratios |
| `results/plans.txt` | SQL EXPLAIN execution plans |
| `results/environment.json` | Server version, available engines and client specifications |
| `results/expected_*.json` | Expected query results, row counts and dataset checksums |
| `figures/*.png` | Performance and scalability graphs |

The final report primarily uses `comparison.csv`, `summary.csv`, `plans.txt`, `environment.json` and the figures `queries_3000000.png`, `scaling_sum.png` and `selectivity.png`. The committed report figures were prepared from the recorded measurements; rerunning the original analysis script may produce different figure formatting and does not generate `scaling_avg.png`.

Generated `sales_*.csv` files are excluded from Git because the script can regenerate them reproducibly.

## 6. Experimental Environment

| Component | Specification |
| --- | --- |
| Client operating system | macOS |
| CPU architecture | ARM64 (Apple Silicon) |
| Logical CPU count | 8 |
| CPU model | Not recorded; confirm on original machine |
| RAM | Not recorded; confirm on original machine |
| Disk | Not recorded; confirm on original machine |
| Deployment | Docker |
| Docker CPU and memory limits | Not recorded |
| Database version | MariaDB 11.1.1 |
| Storage engines | InnoDB and ColumnStore |
| Dataset sizes | 100K, 1M and 3M records |
| Full-run repetitions | 7 per configuration |
| Performance metric | Median client-observed query latency (ms) |

## 7. Key Findings

ColumnStore achieved lower median latency in 19 of the 24 workload and dataset-size comparisons. Its largest measured advantage was approximately 22.82x for the nominal 10% date-range query on three million records. InnoDB consistently performed better for primary-key lookups, achieving approximately 22x lower latency on the largest dataset. These findings demonstrate that storage-engine suitability depends on query characteristics, dataset size, indexing and physical storage architecture.

## 8. Stop the Database Server

When finished, stop the local container:

```bash
docker stop mcs1
```

The grader can pull the pinned image and run the experiment independently; the original author's computer does not need to be running.
