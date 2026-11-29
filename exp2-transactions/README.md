# Experiment 2: Transactions and locking

Owner: Sean Kenyon

## What This Experiment Tests

This experiment compares MariaDB 12.3's **InnoDB** (row-level locking, MVCC, ACID rollback, and deadlock detection) against **Aria** (`TRANSACTIONAL=1`, table-level locking, crash-safe only) under identical SQL workloads. Across four sub-tests, it measures multi-client throughput, tail latency, and lock waits on disjoint-row updates (2A), verifies transaction rollback after an intentional failure (2B), demonstrates all four InnoDB isolation levels (2C), and induces a deliberate deadlock to observe automatic detection and recovery (2D).

## Server Setup

Start the official [MariaDB 12.3 Docker image](https://hub.docker.com/_/mariadb) (`mariadb:12.3`, tested on `12.3.4-MariaDB-ubu2404`) from the `exp2_transactions_locking/` directory and wait for the healthcheck to pass:

```bash
docker compose up -d --wait mariadb
```

This exposes MariaDB on port `3306` with `innodb_buffer_pool_size=512M`, `aria_pagecache_buffer_size=256M`, `innodb_lock_wait_timeout=10`, `innodb_deadlock_detect=ON`, and `performance_schema=ON`.

## Loading Data and Running the Tests

`run_exp2.py` automatically loads `sql/schema.sql`, seeds 10,000 rows into both `accounts_innodb` and `accounts_aria`, and runs Tests 2A–2D.

### Option A: Run via Docker (No Local Python Required)

**Windows (Command Prompt):**

```cmd
docker run --rm --network container:group7-mariadb -v "%cd%":/work -w /work python:3.12-slim sh -c "pip install -q -r requirements.txt && python run_exp2.py && python plot_exp2.py"
```

**macOS / Linux:**

```bash
docker run --rm --network container:group7-mariadb -v "$(pwd)":/work -w /work python:3.12-slim sh -c "pip install -q -r requirements.txt && python run_exp2.py && python plot_exp2.py"
```

### Option B: Run with Local Python

```bash
pip install -r requirements.txt
python3 run_exp2.py
python3 plot_exp2.py
```

*(Optional)* Render the Quarto HTML summary after the scripts finish:

```bash
quarto render exp2_report.qmd
```

Stop the database container when finished:

```bash
docker compose down
```

## Results and Report Files

All outputs are written to `results/`.

| File | Contents | Used By Report / Slides |
|---|---|---|
| `results/concurrency_results.csv` | Test 2A throughput (`ops/s`), latency (`mean`, `p50`, `p95`, `p99`), and lock-wait counters across 1–16 clients | LaTeX Table 1 & Figure 1 (`pgfplots`), Slides |
| `results/rollback_results.csv` & `.json` | Test 2B before/after balances and MariaDB Warning `1196` on Aria | LaTeX Table 2, Slide 3 |
| `results/isolation_results.csv` | Test 2C dirty read, non-repeatable read, and lock-blocking matrix across all 4 InnoDB isolation levels | LaTeX Table 3, Slide 3 |
| `results/deadlock_results.json` | Test 2D victim/survivor timings (`1213` in `1.02 ms`, commit in `4.28 ms`) and `SHOW ENGINE INNODB STATUS` excerpt | LaTeX Section 6, Slide 3 |
| `results/env_metadata.json` | MariaDB version, buffer sizes, OS kernel, and CPU count | LaTeX Section 2 / Section 4 hardware block |
| `results/fig1_throughput_vs_clients.png` | Throughput scaling chart (InnoDB vs. Aria, 300 DPI) | Quarto report & Slide 2 |
| `results/fig2_latency_p95_vs_clients.png` | `p50` and `p95` latency chart (300 DPI) | Quarto report & Slide 2 |
| `results/fig3_lock_waits.png` | Aria table lock waits vs. InnoDB row lock waits (300 DPI) | Quarto report |

## Test Machine

- **OS / Runtime:** Windows 11 (`10.0.26300.10075`) with Docker Desktop on WSL2 (`Linux 6.6.87.2-microsoft-standard-WSL2-x86_64`)
- **Database:** MariaDB `12.3.4-MariaDB-ubu2404` (`mariadb:12.3` Docker image)
- **CPU:** `[Insert CPU model]` (12 logical CPUs detected)
- **RAM:** `[Insert total RAM]` (512 MiB InnoDB buffer pool, 256 MiB Aria pagecache)
- **Disk:** `[Insert SSD model / type, e.g., NVMe SSD]`

CPU: [Insert CPU model] (12 logical CPUs detected)

RAM: [Insert total RAM] (512 MiB InnoDB buffer pool, 256 MiB Aria pagecache)

Disk: [Insert SSD model / type, e.g., NVMe SSD]
