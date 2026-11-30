"""Experiment 5 analysis: turns raw sysbench output into tables and charts.

Reads   results/raw/<server>/<workload>_t<clients>_r<run>.txt
Writes  results/runs.csv          one row per run
        results/summary.csv       median of the repeated runs, per server, workload, clients
        results/comparison.csv    MariaDB next to MySQL, with the difference in percent
        results/exp5_throughput.png / .pdf
        results/exp5_latency_p95.png / .pdf
"""
import csv
import re
import statistics
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

SERVERS = ["mariadb", "mysql"]
SERVER_NAMES = {"mariadb": "MariaDB", "mysql": "MySQL"}
COLORS = {"mariadb": "#257de0", "mysql": "#f47230"}  # validated pair, colour-blind safe
WORKLOADS = ["oltp_read_only", "oltp_read_write", "oltp_update_non_index", "oltp_insert"]
WORKLOAD_NAMES = {
    "oltp_read_only": "Reads",
    "oltp_read_write": "Mixed reads and writes",
    "oltp_update_non_index": "Updates",
    "oltp_insert": "Inserts",
}
FILE_RE = re.compile(r"^(?P<wl>[a-z_]+)_t(?P<t>\d+)_r(?P<r>\d+)\.txt$")
TPS_RE = re.compile(r"transactions:\s+\d+\s+\(([\d.]+) per sec\.\)")
QPS_RE = re.compile(r"queries:\s+\d+\s+\(([\d.]+) per sec\.\)")
ERR_RE = re.compile(r"ignored errors:\s+(\d+)")
AVG_RE = re.compile(r"avg:\s+([\d.]+)")
P95_RE = re.compile(r"95th percentile:\s+([\d.]+)")
HIST_RE = re.compile(r"^\s*([\d.]+)\s*\|\**\s*(\d+)\s*$")


def median_from_histogram(text):
    """sysbench prints only one percentile, so the median comes from its histogram."""
    buckets = [(float(m.group(1)), int(m.group(2)))
               for m in map(HIST_RE.match, text.splitlines()) if m]
    total = sum(c for _, c in buckets)
    if not total:
        return None
    seen = 0
    for value, count in buckets:
        seen += count
        if seen >= total / 2:
            return value
    return buckets[-1][0]


def grab(regex, text, cast=float):
    m = regex.search(text)
    return cast(m.group(1)) if m else None


def parse_runs(raw_dir):
    runs = []
    for server in SERVERS:
        folder = raw_dir / server
        if not folder.is_dir():
            continue
        version_file = folder / "version.txt"
        version = version_file.read_text().strip() if version_file.exists() else ""
        for f in sorted(folder.glob("*.txt")):
            m = FILE_RE.match(f.name)
            if not m:
                continue
            text = f.read_text(errors="replace")
            tps = grab(TPS_RE, text)
            if tps is None:
                print(f"  skipped {server}/{f.name}: no results in it (did the run fail?)")
                continue
            runs.append({
                "server": server,
                "version": version,
                "workload": m["wl"],
                "clients": int(m["t"]),
                "run": int(m["r"]),
                "tps": tps,
                "qps": grab(QPS_RE, text),
                "latency_avg_ms": grab(AVG_RE, text),
                "latency_p50_ms": median_from_histogram(text),
                "latency_p95_ms": grab(P95_RE, text),
                "errors": grab(ERR_RE, text, int),
            })
    return runs


def summarize(runs):
    groups = {}
    for r in runs:
        groups.setdefault((r["server"], r["workload"], r["clients"]), []).append(r)
    summary = []
    for (server, wl, clients), rs in sorted(groups.items(), key=lambda kv: (
            SERVERS.index(kv[0][0]), WORKLOADS.index(kv[0][1]) if kv[0][1] in WORKLOADS else 99, kv[0][2])):
        def med(key):
            vals = [r[key] for r in rs if r[key] is not None]
            return round(statistics.median(vals), 2) if vals else None
        tps_vals = [r["tps"] for r in rs]
        spread = (max(tps_vals) - min(tps_vals)) / statistics.median(tps_vals) * 100 if len(rs) > 1 else 0
        summary.append({
            "server": server, "version": rs[0]["version"], "workload": wl, "clients": clients,
            "runs": len(rs), "tps": med("tps"), "qps": med("qps"),
            "latency_p50_ms": med("latency_p50_ms"), "latency_p95_ms": med("latency_p95_ms"),
            "tps_spread_pct": round(spread, 1),
        })
    return summary


def compare(summary):
    idx = {(s["server"], s["workload"], s["clients"]): s for s in summary}
    rows = []
    for wl in WORKLOADS:
        for clients in sorted({s["clients"] for s in summary}):
            a, b = idx.get(("mariadb", wl, clients)), idx.get(("mysql", wl, clients))
            if not (a and b):
                continue
            rows.append({
                "workload": wl, "clients": clients,
                "mariadb_tps": a["tps"], "mysql_tps": b["tps"],
                "tps_difference_pct": round((a["tps"] - b["tps"]) / b["tps"] * 100, 1),
                "mariadb_p95_ms": a["latency_p95_ms"], "mysql_p95_ms": b["latency_p95_ms"],
            })
    return rows


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def chart(summary, key, ylabel, title, out_base, fmt):
    present = [wl for wl in WORKLOADS if any(s["workload"] == wl for s in summary)]
    servers = [s for s in SERVERS if any(r["server"] == s for r in summary)]
    if not present:
        return
    ncols = 2 if len(present) > 1 else 1
    nrows = (len(present) + 1) // 2
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
    fig, axes = plt.subplots(nrows, ncols, figsize=(7.2, 2.7 * nrows + 0.3), squeeze=False)
    width = 0.38
    for ax, wl in zip(axes.flat, present):
        clients = sorted({s["clients"] for s in summary if s["workload"] == wl})
        xs = range(len(clients))
        for i, server in enumerate(servers):
            vals = []
            for c in clients:
                hit = [s[key] for s in summary
                       if s["server"] == server and s["workload"] == wl and s["clients"] == c]
                vals.append(hit[0] if hit and hit[0] is not None else 0)
            offs = [x + (i - (len(servers) - 1) / 2) * width for x in xs]
            bars = ax.bar(offs, vals, width, color=COLORS[server], label=SERVER_NAMES[server],
                          edgecolor="white", linewidth=1.5, zorder=3)
            for bar, v in zip(bars, vals):
                ax.annotate(fmt(v), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            xytext=(0, 2), textcoords="offset points", ha="center",
                            va="bottom", fontsize=7, color="#3a3a3a")
        ax.set_title(WORKLOAD_NAMES.get(wl, wl), fontsize=10, loc="left", color="#1a1a1a")
        ax.set_xticks(list(xs), [f"{c} client{'s' if c > 1 else ''}" for c in clients])
        ax.set_ylabel(ylabel, color="#555555")
        ax.margins(y=0.15)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}" if v >= 10 else f"{v:g}"))
        ax.grid(axis="y", color="#e6e6e6", linewidth=0.8, zorder=0)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#bbbbbb")
        ax.tick_params(colors="#555555", length=0)
    for ax in list(axes.flat)[len(present):]:
        ax.set_visible(False)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=len(servers), frameon=False)
    fig.suptitle(title, x=0.01, ha="left", fontsize=11, color="#1a1a1a")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    for ext in ("png", "pdf"):
        fig.savefig(f"{out_base}.{ext}", dpi=200)
    plt.close(fig)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
    runs = parse_runs(out / "raw")
    if not runs:
        print(f"No results found in {out / 'raw'}. Run the benchmark first.")
        sys.exit(1)
    summary = summarize(runs)
    comparison = compare(summary)
    write_csv(out / "runs.csv", runs)
    write_csv(out / "summary.csv", summary)
    write_csv(out / "comparison.csv", comparison)
    chart(summary, "tps", "transactions per second",
          "Throughput (median of runs; higher is better)", out / "exp5_throughput",
          lambda v: f"{v:,.0f}")
    chart(summary, "latency_p95_ms", "95th-percentile latency (ms)",
          "Latency (median of runs; lower is better)", out / "exp5_latency_p95",
          lambda v: f"{v:.2f}" if v < 1 else f"{v:.1f}")

    versions = {r["server"]: r["version"] for r in runs}
    print("\nVersions: " + ", ".join(f"{SERVER_NAMES[s]} {v}" for s, v in versions.items()))
    print(f"Parsed {len(runs)} runs.\n")
    print(f"{'Workload':<24}{'Clients':>8}{'MariaDB tps':>14}{'MySQL tps':>12}{'Diff':>9}")
    for c in comparison:
        print(f"{WORKLOAD_NAMES[c['workload']]:<24}{c['clients']:>8}{c['mariadb_tps']:>14,.0f}"
              f"{c['mysql_tps']:>12,.0f}{c['tps_difference_pct']:>+8.1f}%")
    noisy = [s for s in summary if s["tps_spread_pct"] > 10]
    if noisy:
        print("\nThese results varied by more than 10% between runs; rerun them if you can:")
        for s in noisy:
            print(f"  {SERVER_NAMES[s['server']]} {WORKLOAD_NAMES[s['workload']]}, "
                  f"{s['clients']} client{'s' if s['clients'] > 1 else ''}: {s['tps_spread_pct']}%")
    print(f"\nWrote runs.csv, summary.csv, comparison.csv and the charts to {out}/")


if __name__ == "__main__":
    main()
