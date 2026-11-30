"""Experiment 5: figures for the written report.

Same data as analyze.py, but each bar also carries a whisker from the lowest
to the highest of the three runs, so readers can see how much a result
varied. Reads results/runs.csv (written by analyze.py) and writes:

    results/exp5_report_throughput.pdf / .png
    results/exp5_report_latency_p95.pdf / .png

Run it from the repository root after "analyze":
    docker compose run --rm --entrypoint python3 exp5 /opt/exp5/report_figures.py /results
"""
import csv
import statistics
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

SERVERS = ["mariadb", "mysql"]
SERVER_NAMES = {"mariadb": "MariaDB 12.3", "mysql": "MySQL 9.7"}
COLORS = {"mariadb": "#257de0", "mysql": "#f47230"}  # validated pair, colour-blind safe
WORKLOADS = ["oltp_read_only", "oltp_read_write", "oltp_update_non_index", "oltp_insert"]
WORKLOAD_NAMES = {
    "oltp_read_only": "Reads",
    "oltp_read_write": "Mixed reads and writes",
    "oltp_update_non_index": "Updates",
    "oltp_insert": "Inserts",
}
INK, QUIET, GRID, AXIS = "#1a1a1a", "#555555", "#e6e6e6", "#bbbbbb"


def load(path):
    groups = {}
    with path.open() as fh:
        for r in csv.DictReader(fh):
            key = (r["server"], r["workload"], int(r["clients"]))
            groups.setdefault(key, []).append(r)
    return groups


def stats(groups, key, col):
    vals = [float(r[col]) for r in groups.get(key, []) if r[col]]
    if not vals:
        return None
    return statistics.median(vals), min(vals), max(vals)


def figure(groups, col, ylabel, out_base, fmt):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.6))
    width = 0.38
    for ax, wl in zip(axes.flat, WORKLOADS):
        clients = sorted({k[2] for k in groups if k[1] == wl})
        for i, server in enumerate(SERVERS):
            xs = [c_i + (i - 0.5) * width for c_i in range(len(clients))]
            st = [stats(groups, (server, wl, c), col) for c in clients]
            med = [s[0] if s else 0 for s in st]
            ax.bar(xs, med, width, color=COLORS[server], label=SERVER_NAMES[server],
                   edgecolor="white", linewidth=1.5, zorder=3)
            for x, s in zip(xs, st):
                if not s:
                    continue
                m, lo, hi = s
                ax.plot([x, x], [lo, hi], color=INK, linewidth=1, zorder=4)
                ax.plot([x - 0.06, x + 0.06], [lo, lo], color=INK, linewidth=1, zorder=4)
                ax.plot([x - 0.06, x + 0.06], [hi, hi], color=INK, linewidth=1, zorder=4)
                ax.annotate(fmt(m), (x, hi), xytext=(0, 2), textcoords="offset points",
                            ha="center", va="bottom", fontsize=6.8, color="#3a3a3a")
        ax.set_title(WORKLOAD_NAMES[wl], fontsize=10, loc="left", color=INK)
        ax.set_xticks(range(len(clients)), [f"{c} client{'s' if c > 1 else ''}" for c in clients])
        ax.set_ylabel(ylabel, color=QUIET)
        ax.margins(y=0.16)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}" if v >= 10 else f"{v:g}"))
        ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(AXIS)
        ax.tick_params(colors=QUIET, length=0)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False,
               bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    for ext in ("pdf", "png"):
        fig.savefig(f"{out_base}.{ext}", dpi=200)
    plt.close(fig)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
    groups = load(out / "runs.csv")
    figure(groups, "tps", "transactions per second", out / "exp5_report_throughput",
           lambda v: f"{v:,.0f}")
    figure(groups, "latency_p95_ms", "95th-percentile latency (ms)",
           out / "exp5_report_latency_p95",
           lambda v: f"{v:.2f}" if v < 1 else f"{v:.1f}")
    print(f"Wrote exp5_report_throughput and exp5_report_latency_p95 (.pdf, .png) to {out}/")


if __name__ == "__main__":
    main()
