# Experiment 5: MariaDB 12.3 vs. MySQL 9.7

Owner: William Du

Both servers use the InnoDB engine, the same data, the same settings (see
`../config/`) and the same machine. The benchmark is sysbench: reads, mixed
reads and writes, updates and inserts, at 1, 8 and 16 concurrent clients,
three runs each. Results are the median of the three runs.

## Run it

Run every command from the **repository root** (the folder with `docker-compose.yml`).

**1. Build the benchmark client (once):**

    docker compose build exp5

**2. Quick test (about 5 minutes in total).** Checks that everything works before the long run.

    docker compose up -d --wait mariadb
    docker compose run --rm -e QUICK=1 exp5 mariadb
    docker compose stop mariadb

    docker compose up -d --wait mysql
    docker compose run --rm -e QUICK=1 exp5 mysql
    docker compose stop mysql

    docker compose run --rm exp5 analyze

If the last command prints a table, everything works. Quick-run numbers are not
real results.

**3. Full run (about 45 minutes per server).** The same commands without `-e QUICK=1`:

    docker compose up -d --wait mariadb
    docker compose run --rm exp5 mariadb
    docker compose stop mariadb

    docker compose up -d --wait mysql
    docker compose run --rm exp5 mysql
    docker compose stop mysql

    docker compose run --rm exp5 analyze

Only one server runs at a time, so they never compete for the machine. Plug in
the laptop and close other apps during the full run.

## What comes out (in `results/`)

| File | What it holds |
|---|---|
| `comparison.csv` | MariaDB next to MySQL for every workload and client count, with the difference in percent |
| `summary.csv` | Median throughput and latency per server, workload and client count |
| `runs.csv` | Every single run |
| `exp5_throughput.png` / `.pdf` | Transactions per second (higher is better) |
| `exp5_latency_p95.png` / `.pdf` | 95th-percentile latency (lower is better) |
| `raw/<server>/` | Raw sysbench output, plus `version.txt` and `settings.txt` for each server |

## Check before you trust the numbers

- `raw/mariadb/version.txt` and `raw/mysql/version.txt` show the versions you expect.
- In `raw/*/settings.txt`, `innodb_io_capacity` is 2000 and `log_bin` is OFF on
  both. If not, the config file was not loaded.
- `innodb_buffer_pool_size` is 1073741824 (1 GB) on MariaDB. MySQL may show a
  little more, such as 1207959552 (1.125 GB), because it rounds the buffer pool
  up to fit its pool instances, which depends on the CPU count. The test data
  (about 0.5 GB) fits in either, so this doesn't affect the results; mention it
  in the report.
- `analyze` lists any result that varied more than 10% between runs. Rerun that server if there are many.

## Settings that differ by design

| | MariaDB | MySQL | Why |
|---|---|---|---|
| Redo log setting name | `innodb_log_file_size = 1G` | `innodb_redo_log_capacity = 1G` | Same size; the two servers name it differently |
| Binary log | off (its default) | turned off with `skip-log-bin` | MySQL turns it on by default; off on both so each commit does the same work |

## Machine used for the reported results

CPU: Apple M4 Max, 14-core (14-inch MacBook Pro, 2024) · RAM: 36 GB · Disk: internal SSD · OS: macOS Golden Gate 27.0, with the Docker Desktop VM limited to 14 CPUs and 8 GB of memory
