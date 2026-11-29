#!/usr/bin/env python3
"""
CS 4411/9538 — Group 7 — Experiment 2: Transactions and Locking (MariaDB)
Engines tested: InnoDB vs. Aria

Sub-experiments:
  2A. Concurrent multi-client updates on disjoint rows (throughput, latency, lock waits)
  2B. Transaction rollback after intentional failure (InnoDB vs. Aria)
  2C. InnoDB isolation levels (READ UNCOMMITTED, READ COMMITTED, REPEATABLE READ, SERIALIZABLE)
  2D. Deliberate deadlock induction and automatic detection in InnoDB
"""

import argparse
import csv
import json
import os
import platform
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pymysql

RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)


def get_conn(args, autocommit=True):
    return pymysql.connect(
        host=args.host,
        port=args.port,
        user=args.user,
        password=args.password,
        database=args.database,
        autocommit=autocommit,
        cursorclass=pymysql.cursors.DictCursor,
    )


def get_status(conn, patterns):
    out = {}
    with conn.cursor() as cur:
        for pat in patterns:
            cur.execute("SHOW GLOBAL STATUS LIKE %s", (pat,))
            for row in cur.fetchall():
                try:
                    out[row["Variable_name"]] = int(row["Value"])
                except ValueError:
                    out[row["Variable_name"]] = row["Value"]
    return out


def init_schema(args, num_accounts):
    schema_path = Path(__file__).parent / "sql" / "schema.sql"
    sql_text = schema_path.read_text(encoding="utf-8")
    conn = pymysql.connect(
        host=args.host,
        port=args.port,
        user=args.user,
        password=args.password,
        autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            for stmt in sql_text.split(";"):
                stmt = stmt.strip()
                if stmt:
                    cur.execute(stmt)
        conn.select_db(args.database)
        rows = [(i, f"user_{i}", 1000.00, 0) for i in range(1, num_accounts + 1)]
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO accounts_innodb (account_id, owner_name, balance, update_count) VALUES (%s, %s, %s, %s)",
                rows,
            )
            cur.executemany(
                "INSERT INTO accounts_aria (account_id, owner_name, balance, update_count) VALUES (%s, %s, %s, %s)",
                rows,
            )
            cur.executemany(
                "INSERT INTO deadlock_test (id, val) VALUES (%s, %s)",
                [(1, 100), (2, 200)],
            )
    finally:
        conn.close()


def collect_env_metadata(args):
    conn = get_conn(args)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT VERSION() AS version")
            version = cur.fetchone()["version"]
            cur.execute("SHOW VARIABLES LIKE 'innodb_buffer_pool_size'")
            ibp = cur.fetchone()["Value"]
            cur.execute("SHOW VARIABLES LIKE 'aria_pagecache_buffer_size'")
            apb = cur.fetchone()["Value"]
    finally:
        conn.close()
    meta = {
        "mariadb_version": version,
        "innodb_buffer_pool_size": int(ibp),
        "aria_pagecache_buffer_size": int(apb),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "python_version": platform.python_version(),
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (RESULTS_DIR / "env_metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


# ---------------------------------------------------------------------------
# Test 2A: Concurrent multi-client updates on disjoint rows (InnoDB vs Aria)
# ---------------------------------------------------------------------------
def run_concurrency_benchmark(args, num_accounts, ops_per_client, client_counts):
    print("\n=== Test 2A: Concurrent Multi-Client Updates (InnoDB vs. Aria) ===")
    status_patterns = ["Table_locks_%", "Innodb_row_lock_%"]
    records = []

    for engine, table in [("InnoDB", "accounts_innodb"), ("Aria", "accounts_aria")]:
        for n_clients in client_counts:
            monitor = get_conn(args)
            before = get_status(monitor, status_patterns)
            start_barrier = threading.Barrier(n_clients)
            rows_per_client = max(1, num_accounts // n_clients)

            def worker(worker_id):
                conn = get_conn(args, autocommit=False if engine == "InnoDB" else True)
                latencies_ms = []
                errors = 0
                start_id = worker_id * rows_per_client + 1
                end_id = start_id + rows_per_client - 1
                try:
                    start_barrier.wait()
                    with conn.cursor() as cur:
                        for i in range(ops_per_client):
                            target_id = start_id + (i % rows_per_client)
                            t0 = time.perf_counter()
                            try:
                                cur.execute(
                                    f"UPDATE {table} SET balance = balance + 1.00, update_count = update_count + 1 WHERE account_id = %s",
                                    (target_id,),
                                )
                                if engine == "InnoDB":
                                    conn.commit()
                                latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                            except pymysql.MySQLError:
                                errors += 1
                                if engine == "InnoDB":
                                    conn.rollback()
                finally:
                    conn.close()
                return latencies_ms, errors

            t_start = time.perf_counter()
            all_latencies = []
            total_errors = 0
            with ThreadPoolExecutor(max_workers=n_clients) as pool:
                futures = [pool.submit(worker, w) for w in range(n_clients)]
                for fut in as_completed(futures):
                    lats, errs = fut.result()
                    all_latencies.extend(lats)
                    total_errors += errs
            elapsed = time.perf_counter() - t_start

            after = get_status(monitor, status_patterns)
            monitor.close()

            total_ops = len(all_latencies)
            throughput = total_ops / elapsed if elapsed > 0 else 0.0
            arr = np.array(all_latencies) if all_latencies else np.array([0.0])

            row = {
                "engine": engine,
                "clients": n_clients,
                "total_ops": total_ops,
                "errors": total_errors,
                "elapsed_sec": round(elapsed, 4),
                "throughput_ops_sec": round(throughput, 2),
                "latency_mean_ms": round(float(np.mean(arr)), 3),
                "latency_p50_ms": round(float(np.percentile(arr, 50)), 3),
                "latency_p95_ms": round(float(np.percentile(arr, 95)), 3),
                "latency_p99_ms": round(float(np.percentile(arr, 99)), 3),
                "table_locks_immediate_delta": after.get("Table_locks_immediate", 0) - before.get("Table_locks_immediate", 0),
                "table_locks_waited_delta": after.get("Table_locks_waited", 0) - before.get("Table_locks_waited", 0),
                "innodb_row_lock_waits_delta": after.get("Innodb_row_lock_waits", 0) - before.get("Innodb_row_lock_waits", 0),
                "innodb_row_lock_time_ms_delta": after.get("Innodb_row_lock_time", 0) - before.get("Innodb_row_lock_time", 0),
            }
            records.append(row)
            print(
                f"  [{engine:6s} | clients={n_clients:2d}] "
                f"{row['throughput_ops_sec']:8.1f} ops/s | "
                f"p50={row['latency_p50_ms']:6.2f} ms | p95={row['latency_p95_ms']:6.2f} ms | "
                f"table_lock_waits={row['table_locks_waited_delta']} | "
                f"row_lock_waits={row['innodb_row_lock_waits_delta']}"
            )

    out_csv = RESULTS_DIR / "concurrency_results.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)
    return records


# ---------------------------------------------------------------------------
# Test 2B: Transaction rollback after intentional failure (InnoDB vs Aria)
# ---------------------------------------------------------------------------
def run_rollback_test(args):
    print("\n=== Test 2B: Rollback After Intentional Failure (InnoDB vs. Aria) ===")
    results = []

    for engine, table in [("InnoDB", "accounts_innodb"), ("Aria", "accounts_aria")]:
        conn = get_conn(args, autocommit=False)
        try:
            with conn.cursor() as cur:
                # Reset accounts 1 and 2 to exact known balances
                cur.execute(f"UPDATE {table} SET balance = 1000.00 WHERE account_id IN (1, 2)")
                conn.commit()

                cur.execute(f"SELECT account_id, balance FROM {table} WHERE account_id IN (1, 2) ORDER BY account_id")
                before = {r["account_id"]: float(r["balance"]) for r in cur.fetchall()}

                # Begin transfer: deduct $250 from account 1, then simulate an intentional failure before crediting account 2
                cur.execute("START TRANSACTION")
                cur.execute(f"UPDATE {table} SET balance = balance - 250.00 WHERE account_id = 1")
                # Intentional failure -> trigger ROLLBACK
                cur.execute("ROLLBACK")
                cur.execute("SHOW WARNINGS")
                warnings = cur.fetchall()

                cur.execute(f"SELECT account_id, balance FROM {table} WHERE account_id IN (1, 2) ORDER BY account_id")
                after = {r["account_id"]: float(r["balance"]) for r in cur.fetchall()}

            rec = {
                "engine": engine,
                "acc1_before": before[1],
                "acc2_before": before[2],
                "sum_before": before[1] + before[2],
                "acc1_after_rollback": after[1],
                "acc2_after_rollback": after[2],
                "sum_after_rollback": after[1] + after[2],
                "rollback_preserved_invariant": (before == after),
                "mariadb_warnings": warnings,
            }
            results.append(rec)
            print(
                f"  [{engine:6s}] Before={before} | After ROLLBACK={after} | "
                f"Invariant preserved={rec['rollback_preserved_invariant']} | Warnings={warnings}"
            )
        finally:
            conn.close()

    (RESULTS_DIR / "rollback_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    with (RESULTS_DIR / "rollback_results.csv").open("w", newline="", encoding="utf-8") as f:
        fields = [
            "engine",
            "acc1_before",
            "acc2_before",
            "sum_before",
            "acc1_after_rollback",
            "acc2_after_rollback",
            "sum_after_rollback",
            "rollback_preserved_invariant",
        ]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for r in results:
            writer.writerow({k: r[k] for k in fields})
    return results


# ---------------------------------------------------------------------------
# Test 2C: InnoDB Isolation Levels (Dirty Read, Non-Repeatable Read, Locking)
# ---------------------------------------------------------------------------
def run_isolation_tests(args):
    print("\n=== Test 2C: InnoDB Isolation Levels Demonstration ===")
    levels = ["READ UNCOMMITTED", "READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE"]
    rows = []

    for level in levels:
        # Reset isolation_test
        setup = get_conn(args, autocommit=True)
        with setup.cursor() as cur:
            cur.execute("DELETE FROM isolation_test")
            cur.execute("INSERT INTO isolation_test (id, val) VALUES (1, 100)")
        setup.close()

        # 1) Dirty read test: T2 updates val=999 without committing; T1 reads under `level`
        t1 = get_conn(args, autocommit=False)
        t2 = get_conn(args, autocommit=False)
        dirty_read_observed = False
        dirty_read_note = ""
        try:
            with t1.cursor() as c1, t2.cursor() as c2:
                c1.execute(f"SET SESSION TRANSACTION ISOLATION LEVEL {level}")
                c1.execute("START TRANSACTION")
                c2.execute("START TRANSACTION")
                c2.execute("UPDATE isolation_test SET val = 999 WHERE id = 1")
                if level == "SERIALIZABLE":
                    c1.execute("SET SESSION innodb_lock_wait_timeout = 2")
                try:
                    c1.execute("SELECT val FROM isolation_test WHERE id = 1")
                    val = c1.fetchone()["val"]
                    dirty_read_observed = (val == 999)
                    dirty_read_note = f"read val={val}"
                except pymysql.MySQLError as e:
                    dirty_read_note = f"blocked by shared lock ({e.args[0]})"
                t2.rollback()
                t1.rollback()
        finally:
            t1.close()
            t2.close()

        # 2) Non-repeatable read test: T1 reads val, T2 updates+commits val=200, T1 reads again
        t1 = get_conn(args, autocommit=False)
        t2 = get_conn(args, autocommit=False)
        non_repeatable_observed = False
        non_repeatable_note = ""
        try:
            with t1.cursor() as c1, t2.cursor() as c2:
                c1.execute(f"SET SESSION TRANSACTION ISOLATION LEVEL {level}")
                c1.execute("START TRANSACTION")
                c1.execute("SELECT val FROM isolation_test WHERE id = 1")
                first_val = c1.fetchone()["val"]

                c2.execute("SET SESSION innodb_lock_wait_timeout = 2")
                c2.execute("START TRANSACTION")
                try:
                    c2.execute("UPDATE isolation_test SET val = 200 WHERE id = 1")
                    t2.commit()
                    c1.execute("SELECT val FROM isolation_test WHERE id = 1")
                    second_val = c1.fetchone()["val"]
                    non_repeatable_observed = (first_val != second_val)
                    non_repeatable_note = f"first={first_val}, second={second_val}"
                except pymysql.MySQLError as e:
                    t2.rollback()
                    non_repeatable_note = f"writer blocked by T1 lock ({e.args[0]})"
                t1.commit()
        finally:
            t1.close()
            t2.close()

        rec = {
            "isolation_level": level,
            "dirty_read_observed": dirty_read_observed,
            "dirty_read_detail": dirty_read_note,
            "non_repeatable_read_observed": non_repeatable_observed,
            "non_repeatable_read_detail": non_repeatable_note,
        }
        rows.append(rec)
        print(
            f"  [{level:16s}] DirtyRead={str(dirty_read_observed):5s} ({dirty_read_note}) | "
            f"NonRepeatable={str(non_repeatable_observed):5s} ({non_repeatable_note})"
        )

    out_csv = RESULTS_DIR / "isolation_results.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return rows


# ---------------------------------------------------------------------------
# Test 2D: Deliberate Deadlock Induction & Detection (InnoDB)
# ---------------------------------------------------------------------------
def run_deadlock_test(args):
    print("\n=== Test 2D: Deliberate Deadlock Induction (InnoDB) ===")
    barrier = threading.Barrier(2)
    outcomes = {}

    def tx_worker(name, first_id, second_id):
        conn = get_conn(args, autocommit=False)
        t0 = time.perf_counter()
        try:
            with conn.cursor() as cur:
                cur.execute("START TRANSACTION")
                cur.execute("SELECT val FROM deadlock_test WHERE id = %s FOR UPDATE", (first_id,))
                cur.fetchone()
                barrier.wait(timeout=5)
                cur.execute("UPDATE deadlock_test SET val = val + 10 WHERE id = %s", (second_id,))
                conn.commit()
                outcomes[name] = {
                    "status": "committed",
                    "error_code": None,
                    "error_msg": None,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                }
        except pymysql.MySQLError as e:
            conn.rollback()
            outcomes[name] = {
                "status": "rolled_back_deadlock_victim" if e.args[0] == 1213 else "error",
                "error_code": e.args[0],
                "error_msg": e.args[1] if len(e.args) > 1 else str(e),
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            }
        finally:
            conn.close()

    th1 = threading.Thread(target=tx_worker, args=("T1_lock_1_then_2", 1, 2))
    th2 = threading.Thread(target=tx_worker, args=("T2_lock_2_then_1", 2, 1))
    th1.start()
    th2.start()
    th1.join()
    th2.join()

    # Capture LATEST DETECTED DEADLOCK from SHOW ENGINE INNODB STATUS
    conn = get_conn(args)
    deadlock_excerpt = ""
    try:
        with conn.cursor() as cur:
            cur.execute("SHOW ENGINE INNODB STATUS")
            status_text = cur.fetchone()["Status"]
            marker = "LATEST DETECTED DEADLOCK"
            if marker in status_text:
                start = status_text.index(marker)
                end = status_text.find("------------\nTRANSACTIONS", start)
                deadlock_excerpt = status_text[start : end if end != -1 else start + 2500].strip()
    finally:
        conn.close()

    report = {
        "transactions": outcomes,
        "deadlock_detected": any(v["error_code"] == 1213 for v in outcomes.values()),
        "innodb_status_excerpt": deadlock_excerpt,
    }
    (RESULTS_DIR / "deadlock_results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for k, v in outcomes.items():
        print(f"  [{k}] status={v['status']} | error_code={v['error_code']} | elapsed={v['elapsed_ms']} ms")
    return report


def main():
    parser = argparse.ArgumentParser(description="Run Group 7 Experiment 2 (Transactions & Locking) on MariaDB")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default="rootpassword")
    parser.add_argument("--database", default="exp2_lab")
    parser.add_argument("--accounts", type=int, default=10000, help="Number of seeded account rows per table")
    parser.add_argument("--ops-per-client", type=int, default=500, help="Updates per client per concurrency level")
    parser.add_argument("--clients", default="1,2,4,8,16", help="Comma-separated concurrency levels")
    args = parser.parse_args()

    client_counts = [int(x.strip()) for x in args.clients.split(",") if x.strip()]
    print("Initializing schema and seeding tables...")
    init_schema(args, args.accounts)
    meta = collect_env_metadata(args)
    print(f"Connected to MariaDB {meta['mariadb_version']} on {meta['platform']} ({meta['cpu_count']} CPUs)")

    run_concurrency_benchmark(args, args.accounts, args.ops_per_client, client_counts)
    run_rollback_test(args)
    run_isolation_tests(args)
    run_deadlock_test(args)

    print(f"\nDone! All results written to: {RESULTS_DIR.resolve()}")


if __name__ == "__main__":
    main()
