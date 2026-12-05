"""Experiment 1: how statistics and join settings change MariaDB's plans.

Part A (statistics)
  Runs every query in queries.sql in four phases:
    P0  engine statistics only (InnoDB persistent stats, no histograms)
    P1  engine-independent statistics with JSON_HB histograms collected
    P2  stale statistics: about 10% of rows changed after P1, nothing re-collected
    P3  statistics re-collected after the change
  For each query and phase it records the plan (EXPLAIN FORMAT=JSON), the
  actual row counts (ANALYZE FORMAT=JSON) and the median of 3 timed runs.

Part B (join algorithms)
  Joins a 20,000-row order sample to customers on a column with no index,
  under join_cache_level 0 (nested loop), 2 (block nested loop) and
  4 (block nested-loop hash join), with two join buffer sizes, and with an
  index added (index nested loop).

Outputs go to results/: raw JSON, a CSV summary, LaTeX tables that can be
\\input into the report, two charts, and optimizer traces for the joins.

Usage:
  python generate_data.py
  python run_experiment.py --host 127.0.0.1 --port 3306 --user bench --password bench
"""
import argparse
import csv
import json
import os
import re
import statistics
import time

import pymysql

HERE = os.path.dirname(os.path.abspath(__file__))
PHASES = [
    ("P0", "Engine stats only"),
    ("P1", "Histograms collected"),
    ("P2", "Stale after 10% change"),
    ("P3", "Histograms re-collected"),
]


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def connect(a, db=None):
    return pymysql.connect(host=a.host, port=a.port, user=a.user, password=a.password,
                           database=db, local_infile=True, autocommit=True)


def run(cur, sql):
    cur.execute(sql)
    try:
        return cur.fetchall()
    except pymysql.err.Error:
        return None


def load_queries():
    text = open(os.path.join(HERE, "queries.sql")).read()
    out = []
    for block in re.split(r"^-- name:\s*", text, flags=re.M)[1:]:
        header, _, body = block.partition("\n")
        qid, _, label = header.strip().partition(" ")
        sql = "\n".join(l for l in body.splitlines() if not l.strip().startswith("--")).strip()
        out.append({"id": qid, "label": label.strip(), "sql": sql.rstrip(";")})
    return out


def walk_tables(node, acc):
    """Collect every table node of a MariaDB JSON plan, in plan order."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "table" and isinstance(v, dict) and "table_name" in v:
                acc.append(v)
            walk_tables(v, acc)
    elif isinstance(node, list):
        for v in node:
            walk_tables(v, acc)
    return acc


def find_key(node, key):
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for v in node.values():
            r = find_key(v, key)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = find_key(v, key)
            if r is not None:
                return r
    return None


def plan_summary(explain_json, analyze_json):
    est = walk_tables(explain_json, [])
    act = walk_tables(analyze_json, [])
    tables = []
    for i, e in enumerate(est):
        a = act[i] if i < len(act) else {}
        rows = float(e.get("rows", 0) or 0)
        filt = float(e.get("filtered", 100) or 100)
        r_rows = a.get("r_rows")
        r_filt = a.get("r_filtered")
        r_loops = a.get("r_loops")
        est_out = rows * filt / 100.0
        act_out = (float(r_rows) * float(r_filt if r_filt is not None else 100) / 100.0
                   if r_rows is not None else None)
        tables.append({
            "table": e.get("table_name"),
            "access_type": e.get("access_type"),
            "key": e.get("key"),
            "rows": rows, "filtered": filt,
            "r_loops": r_loops, "r_rows": r_rows, "r_filtered": r_filt,
            "est_out": est_out, "act_out": act_out,
            "q_error": q_error(est_out, act_out),
        })
    # Result cardinality of the whole plan. The optimizer's estimate is the
    # product of rows x filtered over the tables; the actual value is what the
    # last table produced over all of its loops.
    est_result = 1.0
    for t in tables:
        est_result *= t["est_out"]
    last = tables[-1] if tables else {}
    act_result = None
    if last.get("act_out") is not None:
        act_result = last["act_out"] * float(last.get("r_loops") or 1)
    return {
        "join_order": [t["table"] for t in tables],
        "tables": tables,
        "est_result": est_result,
        "act_result": act_result,
        "q_error": q_error(est_result, act_result),
        "cost": find_key(explain_json, "cost"),
        "r_total_time_ms": find_key(analyze_json, "r_total_time_ms"),
        "join_type": find_key(explain_json, "join_type"),
    }


def q_error(est, act):
    """max(est/act, act/est); 1.0 is a perfect estimate. Rows < 1 are clamped to 1."""
    if act is None:
        return None
    e, a = max(est, 1.0), max(act, 1.0)
    return max(e / a, a / e)


def timed(cur, sql, repeats):
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        cur.execute(sql)
        cur.fetchall()
        times.append((time.perf_counter() - t0) * 1000.0)
    return times


# --------------------------------------------------------------------------
# setup and phase transitions
# --------------------------------------------------------------------------
def setup(a, cur):
    print("loading schema and data ...")
    text = "\n".join(l for l in open(os.path.join(HERE, "schema.sql")).read().splitlines()
                     if not l.strip().startswith("--"))
    for stmt in text.split(";"):
        if stmt.strip():
            run(cur, stmt)
    # Forward slashes: inside a SQL string literal a Windows backslash is an
    # escape character (C:\Users\... would lose its separators). Windows and
    # the MySQL/MariaDB client both accept '/' as a path separator.
    data = os.path.abspath(a.data).replace("\\", "/").replace("'", "''")
    run(cur, f"LOAD DATA LOCAL INFILE '{data}/customers.csv' INTO TABLE customers "
             "FIELDS TERMINATED BY ',' (id, name, region, tier, legacy_id)")
    run(cur, f"LOAD DATA LOCAL INFILE '{data}/orders.csv' INTO TABLE orders "
             "FIELDS TERMINATED BY ',' (id, customer_id, status, channel, amount, order_date)")
    # Bring InnoDB's own persistent statistics up to date without collecting
    # engine-independent statistics (use_stat_tables=never for this statement).
    run(cur, "SET SESSION use_stat_tables='NEVER'")
    run(cur, "ANALYZE TABLE customers, orders")
    run(cur, "SET SESSION use_stat_tables=DEFAULT")


def clear_eits(cur, db):
    for t in ("table_stats", "column_stats", "index_stats"):
        run(cur, f"DELETE FROM mysql.{t} WHERE db_name = '{db}'")
    run(cur, "FLUSH TABLES")


def collect_eits(cur):
    run(cur, "SET SESSION histogram_type = 'JSON_HB'")
    t0 = time.perf_counter()
    run(cur, "ANALYZE TABLE customers, orders PERSISTENT FOR ALL")
    secs = time.perf_counter() - t0
    run(cur, "FLUSH TABLES")
    return secs


def apply_drift(cur):
    # About 10% of orders switch to the 'phone' channel; histograms are now stale.
    run(cur, "UPDATE orders SET channel = 'phone' WHERE id % 10 = 3 AND channel <> 'phone'")
    return cur.rowcount


# --------------------------------------------------------------------------
# part A
# --------------------------------------------------------------------------
def run_phase(cur, phase, queries, repeats, outdir):
    rows = []
    for q in queries:
        exp = json.loads(run(cur, "EXPLAIN FORMAT=JSON " + q["sql"])[0][0])
        last_cost = float(run(cur, "SHOW SESSION STATUS LIKE 'Last_query_cost'")[0][1])
        ana = json.loads(run(cur, "ANALYZE FORMAT=JSON " + q["sql"])[0][0])
        times = timed(cur, q["sql"], repeats)
        s = plan_summary(exp, ana)
        if not isinstance(s["cost"], (int, float)):
            s["cost"] = last_cost
        s.update({"phase": phase, "query": q["id"], "times_ms": times,
                  "median_ms": statistics.median(times)})
        rows.append(s)
        if len(s["join_order"]) > 1:      # save optimizer traces for joins
            run(cur, "SET SESSION optimizer_trace = 'enabled=on'")
            run(cur, "EXPLAIN " + q["sql"])
            trace = run(cur, "SELECT trace FROM information_schema.optimizer_trace")
            run(cur, "SET SESSION optimizer_trace = 'enabled=off'")
            with open(os.path.join(outdir, f"trace_{phase}_{q['id']}.json"), "w") as f:
                f.write(trace[0][0] if trace else "")
        act = s["act_result"] if s["act_result"] is not None else float("nan")
        print(f"  {phase} {q['id']:4s} order={'>'.join(s['join_order']):10s} "
              f"access={'/'.join(t['access_type'] or '-' for t in s['tables']):12s} "
              f"est={s['est_result']:>10.0f} act={act:>10.0f} q={s['q_error'] or 0:8.2f} "
              f"cost={s['cost']:.1f}  median={s['median_ms']:.1f} ms")
    return rows


# --------------------------------------------------------------------------
# part B
# --------------------------------------------------------------------------
JOIN_SQL = ("SELECT COUNT(*), SUM(s.amount) FROM orders_sample s "
            "JOIN customers c ON c.legacy_id = s.cust_legacy")


def part_b(cur, repeats, sample, nl_timeout):
    run(cur, "DROP TABLE IF EXISTS orders_sample")
    run(cur, f"CREATE TABLE orders_sample ENGINE=InnoDB AS "
             f"SELECT o.id, o.amount, c.legacy_id AS cust_legacy "
             f"FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id <= {sample}")
    run(cur, "ANALYZE TABLE orders_sample")
    configs = [
        ("Nested loop (no buffer)", 0, 262144, False),
        ("BNL, 256 KB buffer", 2, 262144, False),
        ("BNL, 4 MB buffer", 2, 4194304, False),
        ("BNLH (hash), 256 KB buffer", 4, 262144, False),
        ("BNLH (hash), 4 MB buffer", 4, 4194304, False),
        ("Index nested loop", 2, 262144, True),
    ]
    out = []
    for label, level, buf, with_index in configs:
        if with_index:
            run(cur, "CREATE INDEX idx_legacy ON customers (legacy_id)")
        run(cur, f"SET SESSION join_cache_level = {level}")
        run(cur, f"SET SESSION join_buffer_size = {buf}")
        exp = json.loads(run(cur, "EXPLAIN FORMAT=JSON " + JOIN_SQL)[0][0])
        cost = float(run(cur, "SHOW SESSION STATUS LIKE 'Last_query_cost'")[0][1])
        tables = walk_tables(exp, [])
        # First run under a time limit. Configurations slower than 10 s are
        # reported from that single run; faster ones get the usual repeats.
        run(cur, f"SET SESSION max_statement_time = {nl_timeout}")
        try:
            times = timed(cur, JOIN_SQL, 1)
            if times[0] < 10_000:
                times = timed(cur, JOIN_SQL, repeats)
            med, note = statistics.median(times), ("single run" if len(times) == 1 else "")
        except pymysql.err.OperationalError:
            times, med, note = [], None, f"stopped after {nl_timeout} s"
        run(cur, "SET SESSION max_statement_time = 0")
        out.append({"config": label, "join_cache_level": level, "join_buffer_size": buf,
                    "join_order": [t["table_name"] for t in tables],
                    "access": [t.get("access_type") for t in tables],
                    "join_type": find_key(exp, "join_type"),
                    "cost": cost,
                    "times_ms": times, "median_ms": med, "note": note})
        print(f"  B {label:28s} type={out[-1]['join_type']} "
              f"median={'%.1f ms' % med if med is not None else note}")
        if with_index:
            run(cur, "DROP INDEX idx_legacy ON customers")
    run(cur, "SET SESSION join_cache_level = DEFAULT")
    run(cur, "SET SESSION join_buffer_size = DEFAULT")
    return out


# --------------------------------------------------------------------------
# outputs
# --------------------------------------------------------------------------
def fmt(x, nd=0):
    if x is None:
        return "--"
    return f"{x:,.{nd}f}"


def write_outputs(outdir, env, part_a, part_b_rows, analyze_secs, drift_rows):
    with open(os.path.join(outdir, "exp1_results.json"), "w") as f:
        json.dump({"environment": env, "analyze_seconds": analyze_secs,
                   "drift_rows_changed": drift_rows, "part_a": part_a,
                   "part_b": part_b_rows}, f, indent=2, default=str)

    with open(os.path.join(outdir, "exp1_summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["phase", "query", "join_order", "access", "est_rows",
                    "actual_rows", "q_error", "plan_cost", "median_ms"])
        for r in part_a:
            w.writerow([r["phase"], r["query"], ">".join(r["join_order"]),
                        "/".join(t["access_type"] or "-" for t in r["tables"]),
                        round(r["est_result"]),
                        None if r["act_result"] is None else round(r["act_result"]),
                        None if r["q_error"] is None else round(r["q_error"], 2),
                        r["cost"], round(r["median_ms"], 2)])

    by = {(r["phase"], r["query"]): r for r in part_a}
    queries = list(dict.fromkeys(r["query"] for r in part_a))

    # Table: estimated vs actual result rows per phase
    lines = [r"\begin{tabular}{l rr rr rr rr}", r"\toprule",
             r"& \multicolumn{2}{c}{P0} & \multicolumn{2}{c}{P1} "
             r"& \multicolumn{2}{c}{P2} & \multicolumn{2}{c}{P3} \\",
             r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(lr){6-7}\cmidrule(lr){8-9}",
             r"Query & Est. & Act. & Est. & Act. & Est. & Act. & Est. & Act. \\",
             r"\midrule"]
    for q in queries:
        cells = []
        for p, _ in PHASES:
            r = by[(p, q)]
            cells += [fmt(r["est_result"]), fmt(r["act_result"])]
        lines.append(f"{q} & " + " & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    open(os.path.join(outdir, "tab_estimates.tex"), "w").write("\n".join(lines) + "\n")

    # Table: plans and runtimes per phase
    lines = [r"\begin{tabular}{l l l r r}", r"\toprule",
             r"Query & Phase & Join order / access & Plan cost & Median time (ms) \\", r"\midrule"]
    for q in queries:
        for p, _ in PHASES:
            r = by[(p, q)]
            path = r" $\rightarrow$ ".join(f"{t['table']} ({t['access_type']})".replace("_", r"\_")
                                           for t in r["tables"])
            cost = r["cost"]
            lines.append(f"{q} & {p} & {path} & {fmt(cost, 1) if isinstance(cost, (int, float)) else '--'} "
                         f"& {fmt(r['median_ms'], 1)} \\\\")
        lines.append(r"\addlinespace")
    lines += [r"\bottomrule", r"\end{tabular}"]
    open(os.path.join(outdir, "tab_plans.tex"), "w").write("\n".join(lines) + "\n")

    # Table: part B
    lines = [r"\begin{tabular}{l l r r}", r"\toprule",
             r"Configuration & Plan & Plan cost & Median time (ms) \\", r"\midrule"]
    for r in part_b_rows:
        plan = r" $\rightarrow$ ".join(f"{t} ({a})".replace("_", r"\_")
                                       for t, a in zip(r["join_order"], r["access"]))
        if r["join_type"]:
            plan += f", {r['join_type']}"
        t = fmt(r["median_ms"], 1) if r["median_ms"] is not None else r["note"]
        if r["note"] == "single run":
            t += r"\textsuperscript{*}"
        lines.append(f"{r['config']} & {plan} & {fmt(r['cost'], 1)} & {t} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    open(os.path.join(outdir, "tab_joins.tex"), "w").write("\n".join(lines) + "\n")

    # Charts
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    colors = ["#2a6f97", "#61a5c2", "#e07a5f", "#81b29a"]
    x = np.arange(len(queries))
    wdt = 0.2
    for name, key, ylabel, log in [("fig_qerror.pdf", "q", "q-error (log scale, 1 = exact)", True),
                                   ("fig_runtime.pdf", "t", "Median runtime (ms)", False)]:
        fig, ax = plt.subplots(figsize=(6.5, 3.0))
        for i, (p, lab) in enumerate(PHASES):
            vals = []
            for q in queries:
                r = by[(p, q)]
                vals.append((r["q_error"] or 1) if key == "q" else r["median_ms"])
            ax.bar(x + (i - 1.5) * wdt, vals, wdt, label=f"{p}: {lab}", color=colors[i])
        ax.set_xticks(x, queries)
        ax.set_ylabel(ylabel)
        if log:
            ax.set_yscale("log")
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(fontsize=7, frameon=False, ncol=4, loc="lower center",
                  bbox_to_anchor=(0.5, 1.0))
        fig.tight_layout()
        fig.savefig(os.path.join(outdir, name), bbox_inches="tight")
        plt.close(fig)


# --------------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=3306)
    p.add_argument("--user", default="bench")
    p.add_argument("--password", default="bench")
    p.add_argument("--db", default="exp1")
    p.add_argument("--data", default=os.path.join(HERE, "data"))
    p.add_argument("--out", default=os.path.join(HERE, "results"))
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--sample", type=int, default=20000)
    p.add_argument("--nl-timeout", type=int, default=300)
    p.add_argument("--skip-load", action="store_true")
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)

    root = connect(a)
    run(root.cursor(), f"CREATE DATABASE IF NOT EXISTS {a.db}")
    conn = connect(a, a.db)
    cur = conn.cursor()

    env = {k: run(cur, f"SELECT @@{k}")[0][0] for k in [
        "version", "version_comment", "innodb_buffer_pool_size", "use_stat_tables",
        "optimizer_use_condition_selectivity", "histogram_size", "join_cache_level",
        "join_buffer_size", "innodb_stats_persistent", "innodb_stats_persistent_sample_pages"]}
    print("server:", env["version"])

    if not a.skip_load:
        setup(a, cur)
    queries = load_queries()

    part_a = []
    clear_eits(cur, a.db)
    print("P0: engine statistics only")
    part_a += run_phase(cur, "P0", queries, a.repeats, a.out)

    secs1 = collect_eits(cur)
    print(f"P1: histograms collected ({secs1:.1f} s)")
    part_a += run_phase(cur, "P1", queries, a.repeats, a.out)

    changed = apply_drift(cur)
    print(f"P2: {changed} rows changed, statistics not re-collected")
    part_a += run_phase(cur, "P2", queries, a.repeats, a.out)

    secs2 = collect_eits(cur)
    print(f"P3: histograms re-collected ({secs2:.1f} s)")
    part_a += run_phase(cur, "P3", queries, a.repeats, a.out)

    print("Part B: join algorithms")
    part_b_rows = part_b(cur, a.repeats, a.sample, a.nl_timeout)

    write_outputs(a.out, env, part_a, part_b_rows, [secs1, secs2], changed)
    print(f"results written to {a.out}/")
    print("note: the drift in P2 changed the data; reload (omit --skip-load) before re-running.")


if __name__ == "__main__":
    main()
