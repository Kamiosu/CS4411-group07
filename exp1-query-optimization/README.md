# Experiment 1: Query optimization (InnoDB)

Part of the Group 7 MariaDB project (CS 4411/9538). This folder reproduces
Experiment 1: how MariaDB's plans, row estimates and runtimes change with
statistics, and how the join algorithm settings change a join with no index.

## Files

| File | Purpose |
|---|---|
| `generate_data.py` | Builds the skewed data set (100K customers, 1M orders, fixed seed) |
| `schema.sql` | InnoDB tables and indexes |
| `queries.sql` | The six workload queries (Q1 to Q5) |
| `run_experiment.py` | Loads the data, runs all phases, writes results |
| `docker-compose.yml` | MariaDB 12.3 LTS container |

## Run it

```bash
pip install pymysql numpy matplotlib
docker compose up -d                  # wait about 20 s for MariaDB to start
python generate_data.py               # writes data/customers.csv, data/orders.csv
python run_experiment.py --user root --password root
```

The run takes about 10 to 15 minutes. Most of that is Part B, where the plain
nested loop (stopped after 5 minutes) and block nested loop joins are run
once each because they are very slow.

The script needs the root account (or another account allowed to delete from
`mysql.table_stats`, `mysql.column_stats` and `mysql.index_stats`), because
phase P0 removes any engine-independent statistics.

Part A phase P2 changes about 10% of the rows, so always rerun from a fresh
load (the default). `--skip-load` is only for debugging.

## What it measures

Part A runs every query in four phases:

- **P0** InnoDB's own statistics only (no histograms)
- **P1** after `ANALYZE TABLE ... PERSISTENT FOR ALL` with `JSON_HB` histograms
- **P2** after about 10% of orders switch to `channel = 'phone'`, statistics not re-collected
- **P3** after re-collecting statistics

For each query and phase it records the plan (`EXPLAIN FORMAT=JSON`), the plan
cost, the estimated and actual result rows (`ANALYZE FORMAT=JSON`), and the
median of 3 timed runs. Optimizer traces are saved for the two join queries.

Part B joins a 20,000-row sample of orders to customers on an unindexed column
under `join_cache_level` 0, 2 and 4 (nested loop, block nested loop, hash join),
with 256 KB and 4 MB join buffers, and with an index added.

## Outputs (`results/`)

- `exp1_results.json`: everything, including server settings
- `exp1_summary.csv`: one row per query and phase
- `tab_estimates.tex`, `tab_plans.tex`, `tab_joins.tex`: tables for the report
- `fig_qerror.pdf`, `fig_runtime.pdf`: charts for the report
- `trace_<phase>_<query>.json`: optimizer traces

To repeat the experiment three times, run it three times with
`--out results_run1`, `--out results_run2` and so on.

To combine the three runs into the `results/` folder the report reads
(plans from run 1, runtimes as the median over runs):

```bash
python aggregate_runs.py results_run1 results_run2 results_run3 --out results
```
