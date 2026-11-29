# Experiment 4: Analytical Processing

**Owner:** Kishore Piratheepan

## Overview

This experiment compares MariaDB InnoDB and ColumnStore on aggregation, point lookups and date-range predicates over 100,000, 1,000,000 and 3,000,000 synthetic sales records. It examines how storage architecture, dataset size and predicate selectivity affect query latency.

## Start the server

Use a disposable MariaDB ColumnStore instance with both engines enabled. The standalone Docker setup used for this benchmark is:

```bash
docker run -d -p 127.0.0.1:3307:3306 --shm-size=512m -e PM1=mcs1 --hostname=mcs1 --name mcs1 mariadb/columnstore
docker exec -it mcs1 provision mcs1
docker exec -it mcs1 mysql -uroot
```

If necessary on ARM64, specify `--platform linux/amd64` in the Docker run command. The image tag is not pinned; verify the server version and supported engines. If the container already exists, start it with `docker start mcs1` instead. The original benchmark recorded MariaDB 11.1.1.

In the SQL shell:

```sql
SELECT VERSION();
SHOW ENGINES;
CREATE DATABASE IF NOT EXISTS exp4_benchmark;
CREATE USER 'bench'@'%' IDENTIFIED BY 'replace-with-local-password';
GRANT ALL PRIVILEGES ON exp4_benchmark.* TO 'bench'@'%';
SET GLOBAL local_infile = ON;
exit;
```

## Generate data and run tests

From this directory, with Python 3.11 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=bench
export DB_PASSWORD='replace-with-local-password'
python experiment.py run --sizes 100000 --repeats 3
python experiment.py run --repeats 7
python experiment.py analyze
```

Use the same password in both steps. The `run` command generates datasets (seed 4411), recreates the two benchmark tables, loads identical records, validates query results, and measures eight queries. The full run records 336 timed executions. To generate data without connecting to the database, run `python experiment.py generate`.

**Warning:** Running the benchmark again overwrites timing files and recreates the two benchmark tables. `analyze` overwrites its generated summaries and plots. Preserve the committed results and figures before rerunning if needed. The included report figures were prepared from the recorded measurements; the original script generates seven plots with somewhat different formatting and selectivity presentation, and does not generate `scaling_avg.png`.

## Results and report files

| File | Purpose |
|---|---|
| `results/timings.csv` | Raw query latency measurements |
| `results/summary.csv` | Median, minimum, maximum and repeat count |
| `results/comparison.csv` | Median latency comparisons and speedup ratios |
| `results/plans.txt` | SQL EXPLAIN output |
| `results/environment.json` | Server version, engines and client platform |
| `results/expected_*.json` | Expected results, record counts and dataset SHA-256 checksums |
| `figures/` | Performance graphs prepared for the report |

The report uses `comparison.csv`, `summary.csv`, `plans.txt`, `environment.json`, and the figures `queries_3000000.png`, `scaling_sum.png`, and `selectivity.png`. Generated sales CSVs are excluded from Git because the script regenerates them.

## Machine and configuration

| Component | Recorded specification |
|---|---|
| Client OS | macOS |
| CPU architecture | ARM64 |
| Logical CPU count | 8 |
| Exact CPU model | Not recorded; confirm on original machine |
| RAM | Not recorded; confirm on original machine |
| Disk | Not recorded; confirm on original machine |
| Docker resource limits / image digest | Not recorded |
| Database | MariaDB 11.1.1 |
| Repetitions | 7 per configuration |
| Metric | Median client-observed query latency (ms) |

On the original Mac, obtain missing machine details using `sysctl -n machdep.cpu.brand_string`, `system_profiler SPHardwareDataType`, and `diskutil info disk0`. Docker allocations can be inspected with `docker info`. Current settings may not reflect historical settings.

## Findings

ColumnStore had lower median latency in 19 of 24 comparisons, with a maximum speedup of approximately 22.82x for the nominal 10% date filter at three million records. InnoDB consistently performed better for point lookups. These results apply to the tested configuration and do not isolate storage orientation from other engine-specific optimizations.
