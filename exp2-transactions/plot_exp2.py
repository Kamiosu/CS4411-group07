#!/usr/bin/env python3
"""Generate publication-ready Matplotlib figures from Experiment 2 CSV results."""

from pathlib import Path
import matplotlib.pyplot as plt
import pandas as pd

RESULTS_DIR = Path(__file__).parent / "results"
CSV_PATH = RESULTS_DIR / "concurrency_results.csv"

PALETTE = {"InnoDB": "#1B4F72", "Aria": "#C0392B"}


def main():
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"{CSV_PATH} not found. Run `python3 run_exp2.py` first.")

    df = pd.read_csv(CSV_PATH)
    plt.rcParams.update({"font.size": 11, "axes.grid": True, "grid.alpha": 0.25})

    # Figure 1: Throughput vs. Concurrent Clients
    fig, ax = plt.subplots(figsize=(7.5, 4.5), dpi=300)
    for engine, grp in df.groupby("engine"):
        ax.plot(
            grp["clients"],
            grp["throughput_ops_sec"],
            marker="o",
            linewidth=2.2,
            label=engine,
            color=PALETTE.get(engine),
        )
    ax.set_title("Experiment 2A: Concurrent Disjoint-Row Update Throughput", fontweight="bold")
    ax.set_xlabel("Concurrent Clients")
    ax.set_ylabel("Throughput (updates / sec)")
    ax.set_xticks(sorted(df["clients"].unique()))
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "fig1_throughput_vs_clients.png")
    plt.close(fig)

    # Figure 2: p95 Latency vs. Concurrent Clients
    fig, ax = plt.subplots(figsize=(7.5, 4.5), dpi=300)
    for engine, grp in df.groupby("engine"):
        ax.plot(
            grp["clients"],
            grp["latency_p95_ms"],
            marker="s",
            linewidth=2.2,
            label=f"{engine} (p95)",
            color=PALETTE.get(engine),
        )
        ax.plot(
            grp["clients"],
            grp["latency_p50_ms"],
            marker="o",
            linestyle="--",
            linewidth=1.5,
            alpha=0.7,
            label=f"{engine} (p50)",
            color=PALETTE.get(engine),
        )
    ax.set_title("Experiment 2A: Update Latency (p50 & p95) by Concurrency", fontweight="bold")
    ax.set_xlabel("Concurrent Clients")
    ax.set_ylabel("Latency (ms)")
    ax.set_xticks(sorted(df["clients"].unique()))
    ax.legend(frameon=False, ncol=2)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "fig2_latency_p95_vs_clients.png")
    plt.close(fig)

    # Figure 3: Lock Waits (Aria Table Locks vs. InnoDB Row Locks)
    fig, ax = plt.subplots(figsize=(7.5, 4.5), dpi=300)
    clients = sorted(df["clients"].unique())
    x = range(len(clients))
    width = 0.36
    aria_waits = [
        int(df[(df["engine"] == "Aria") & (df["clients"] == c)]["table_locks_waited_delta"].iloc[0])
        for c in clients
    ]
    innodb_waits = [
        int(df[(df["engine"] == "InnoDB") & (df["clients"] == c)]["innodb_row_lock_waits_delta"].iloc[0])
        for c in clients
    ]
    ax.bar([i - width / 2 for i in x], innodb_waits, width=width, label="InnoDB Row Lock Waits", color=PALETTE["InnoDB"])
    ax.bar([i + width / 2 for i in x], aria_waits, width=width, label="Aria Table Lock Waits", color=PALETTE["Aria"])
    ax.set_title("Experiment 2A: Lock Waits Under Disjoint-Row Updates", fontweight="bold")
    ax.set_xlabel("Concurrent Clients")
    ax.set_ylabel("Lock Waits (count)")
    ax.set_xticks(list(x))
    ax.set_xticklabels([str(c) for c in clients])
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "fig3_lock_waits.png")
    plt.close(fig)

    print(f"Saved 3 charts to {RESULTS_DIR.resolve()}")


if __name__ == "__main__":
    main()
