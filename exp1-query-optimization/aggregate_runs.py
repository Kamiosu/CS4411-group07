"""Combine several runs of run_experiment.py into one results folder.

Plans, costs and row estimates are deterministic, so they are taken from the
first run (the script checks that every run chose the same plans). Runtimes
are the median, over runs, of each run's median time.

Usage:  python aggregate_runs.py results_run1 results_run2 results_run3 --out results
"""
import argparse
import json
import os
import statistics

from run_experiment import write_outputs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("runs", nargs="+")
    p.add_argument("--out", default="results")
    a = p.parse_args()
    data = [json.load(open(os.path.join(r, "exp1_results.json"))) for r in a.runs]
    base = data[0]

    part_a = []
    for i, r in enumerate(base["part_a"]):
        others = [d["part_a"][i] for d in data]
        plans = {(">".join(o["join_order"]), "/".join(t["access_type"] or "-" for t in o["tables"]))
                 for o in others}
        if len(plans) > 1:
            print(f"WARNING {r['phase']} {r['query']}: plans differ across runs: {plans}")
        r = dict(r)
        r["run_medians_ms"] = [o["median_ms"] for o in others]
        r["median_ms"] = statistics.median(r["run_medians_ms"])
        part_a.append(r)

    part_b = []
    for i, r in enumerate(base["part_b"]):
        others = [d["part_b"][i] for d in data]
        meds = [o["median_ms"] for o in others if o["median_ms"] is not None]
        r = dict(r)
        r["run_medians_ms"] = [o["median_ms"] for o in others]
        if meds:
            r["median_ms"] = statistics.median(meds)
            r["note"] = "single run" if len(meds) == 1 and others[0]["note"] == "single run" else ""
        part_b.append(r)

    os.makedirs(a.out, exist_ok=True)
    env = dict(base["environment"], runs=a.runs)
    analyze = [d["analyze_seconds"] for d in data]
    write_outputs(a.out, env, part_a, part_b, analyze, base["drift_rows_changed"])
    print(f"combined {len(data)} runs into {a.out}/")


if __name__ == "__main__":
    main()
