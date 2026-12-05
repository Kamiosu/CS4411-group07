"""Generate the skewed data set for Experiment 1 (query optimization).

Writes two CSV files:
  customers.csv  100,000 rows
  orders.csv     1,000,000 rows

Every column that the experiment filters on is deliberately skewed, so that
an optimizer that assumes uniform data will misestimate. A fixed seed makes
the data identical on every machine.

Usage:  python generate_data.py [--out DIR] [--orders N] [--customers N] [--seed S]
"""
import argparse
import csv
import os
from datetime import date, timedelta

import numpy as np


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="data")
    p.add_argument("--customers", type=int, default=100_000)
    p.add_argument("--orders", type=int, default=1_000_000)
    p.add_argument("--seed", type=int, default=4411)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rng = np.random.default_rng(a.seed)

    # ---- customers -------------------------------------------------------
    n_c = a.customers
    regions = np.array(["ON", "QC", "BC", "AB", "MB", "NS", "SK", "NB", "NL", "PE"])
    region_p = np.array([0.40, 0.22, 0.13, 0.11, 0.04, 0.03, 0.03, 0.02, 0.01, 0.01])
    tiers = np.array(["standard", "gold", "platinum"])
    tier_p = np.array([0.950, 0.045, 0.005])

    c_region = rng.choice(regions, size=n_c, p=region_p)
    c_tier = rng.choice(tiers, size=n_c, p=tier_p)
    # legacy_id: a unique but unindexed key, used only for the join-algorithm part
    legacy = rng.permutation(n_c) + 1_000_000

    with open(os.path.join(a.out, "customers.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")   # LOAD DATA expects \n line ends
        for i in range(n_c):
            w.writerow([i + 1, f"customer_{i + 1}", c_region[i], c_tier[i], legacy[i]])

    # ---- orders ----------------------------------------------------------
    n_o = a.orders
    # Zipf-like customer popularity: a few customers place most orders.
    ranks = np.arange(1, n_c + 1)
    w_zipf = 1.0 / ranks ** 1.1
    w_zipf /= w_zipf.sum()
    popularity_order = rng.permutation(n_c) + 1      # which customer gets which rank
    o_cust = popularity_order[rng.choice(n_c, size=n_o, p=w_zipf)]

    statuses = np.array(["delivered", "shipped", "pending", "returned", "cancelled"])
    status_p = np.array([0.900, 0.060, 0.030, 0.008, 0.002])
    channels = np.array(["web", "store", "phone"])
    channel_p = np.array([0.850, 0.149, 0.001])

    o_status = rng.choice(statuses, size=n_o, p=status_p)
    o_channel = rng.choice(channels, size=n_o, p=channel_p)
    # Log-normal amounts: median about $60, long right tail.
    o_amount = np.round(rng.lognormal(mean=4.1, sigma=1.0, size=n_o), 2)
    # Dates skewed toward the recent end of 2021-01-01 .. 2025-12-31.
    span = (date(2025, 12, 31) - date(2021, 1, 1)).days
    o_day = np.floor(span * rng.beta(5, 1.5, size=n_o)).astype(int)
    start = date(2021, 1, 1)

    with open(os.path.join(a.out, "orders.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")   # LOAD DATA expects \n line ends
        for i in range(n_o):
            w.writerow([i + 1, o_cust[i], o_status[i], o_channel[i], o_amount[i],
                        (start + timedelta(days=int(o_day[i]))).isoformat()])

    print(f"wrote {n_c} customers and {n_o} orders to {a.out}/")


if __name__ == "__main__":
    main()
