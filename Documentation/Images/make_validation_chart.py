"""Simulated values against exact queueing theory (the figure of the README and of the JOSS paper).

Protocol, fixed before looking at the results: each model has its own master
seed (2026 + its row number) and 20 independent replications
(pyqsys.replicate); the runs last 20,000 time units, or 50,000 for the models
at 80 % load, which converge more slowly; the first 500 are ignored. The
figure shows the ratio simulated / exact with its 95 % confidence interval;
about 1 interval in 20 is expected to miss the exact value.
Run from the repository root:  python Documentation/Images/make_validation_chart.py
"""
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "tests"))
import theory  # noqa: E402  (the exact formulas used by the test suite)

from pyqsys import (Discipline, Distribution, Generator, Queue, QueueSystem,  # noqa: E402
                    replicate)

REPLICATIONS, UNTIL, HEAVY, WARMUP, SEED = 20, 20_000, 50_000, 500, 2026


def single(lam, mu, **queue_kwargs):
    """Poisson(lam) arrivals to one queue with mean service 1/mu."""
    service = queue_kwargs.pop("service", None)

    def model(seeds):
        qs = QueueSystem()
        param = service or {"scale": 1 / mu}
        q = Queue("Q", distribution_param={**param, "seed": seeds.next()}, stat_indicator=True,
                  **queue_kwargs)
        qs.add_queue(q)
        qs.add_generator(Generator("G", distribution_param={"scale": 1 / lam,
                                                            "seed": seeds.next()}), q)
        return qs
    return model


def batches(lam, mu, probabilities):
    def model(seeds):
        qs = QueueSystem()
        q = Queue("Q", distribution_param={"scale": 1 / mu, "seed": seeds.next()},
                  stat_indicator=True)
        qs.add_queue(q)
        qs.add_generator(Generator("G", distribution_param={"scale": 1 / lam, "seed": seeds.next()},
                                   batch_size=probabilities), q)
        return qs
    return model


def priorities(lams, mu):
    def model(seeds):
        qs = QueueSystem()
        q = Queue("Q", service_discipline=Discipline.PRIO_PREEMPTIVE, stat_indicator=True,
                  distribution_param={"scale": 1 / mu, "seed": seeds.next()})
        qs.add_queue(q)
        for i, lam in enumerate(lams):
            qs.add_generator(Generator("G%d" % i, customer_class=str(i), priority=i,
                                       distribution_param={"scale": 1 / lam, "seed": seeds.next()}), q)
        return qs
    return model


def tandem(lam, mu1, mu2):
    def model(seeds):
        qs = QueueSystem()
        q2 = Queue("Q2", distribution_param={"scale": 1 / mu2, "seed": seeds.next()}, stat_indicator=True)
        q1 = Queue("Q1", distribution_param={"scale": 1 / mu1, "seed": seeds.next()}, stat_indicator=True)
        qs.add_queue(q2)
        qs.add_queue(q1, q2)
        qs.add_generator(Generator("G", distribution_param={"scale": 1 / lam, "seed": seeds.next()}), q1)
        return qs
    return model


# (label, model, node, measure, exact value[, run length])
mm1 = theory.mm1(0.8, 1.0)
CASES = [
    ("M/M/1: L", single(0.8, 1.0), "Q", "L", mm1["L"], HEAVY),
    ("M/M/1: 95th percentile of W", single(0.8, 1.0), "Q", "W_p95",
     theory.mm1_time_quantiles(0.8, 1.0, 0.95)["W"], HEAVY),
    ("M/M/4: P(wait) (Erlang C)", single(3.0, 1.0, server_capacity=4), "Q", "waiting_probability",
     theory.mmc(3.0, 1.0, 4)["P_wait"]),
    ("M/M/4/4: blocking (Erlang B)", single(3.0, 1.0, server_capacity=4, waiting_room_capacity=0),
     "Q", "blocking_probability", theory.erlang_b(3.0, 1.0, 4)["P_block"]),
    ("M/M/1/4: L", single(1.5, 1.0, waiting_room_capacity=3), "Q", "L", theory.mm1k(1.5, 1.0, 4)["L"]),
    ("M/D/1: Wq (Pollaczek-Khinchine)",
     single(0.8, 1.0, service_process=Distribution.D, service={"value": 1.0}),
     "Q", "Wq", theory.mg1(0.8, 1.0, 0.0)["Wq"], HEAVY),
    ("M/M/1+M: abandonment", single(4.0, 4.0, patience_param={"scale": 1.0}), "Q",
     "abandonment_probability", theory.mm1_impatient(4.0, 4.0, 1.0)["P_abandon"]),
    ("M^X/M/1: L (batches)", batches(1.0, 2.5, [0.5, 0.3, 0.2]), "Q", "L",
     theory.mx_m1(1.0, 2.5, [0.5, 0.3, 0.2])["L"]),
    ("M/M/1 with breakdowns: L",
     single(1.0, 2.0, breakdown_param={"scale": 10.0}, repair_param={"scale": 2.0}),
     "Q", "L", theory.mm1_breakdowns(1.0, 2.0, 0.1, 0.5)["L"]),
    ("Tandem (Burke): network W", tandem(1.0, 1.5, 2.0), "(network)", "W",
     theory.mm1(1.0, 1.5)["W"] + theory.mm1(1.0, 2.0)["W"]),
]


def main():
    rows = []
    for i, (label, model, node, measure, exact, *length) in enumerate(CASES):
        until = length[0] if length else UNTIL
        e = replicate(model, replications=REPLICATIONS, seed=SEED + i, warmup=WARMUP,
                      until=until)[node][measure]
        rows.append((label, e.mean / exact, e.half_width / exact, e.low <= exact <= e.high))
        print("%-34s simulated %.4f ± %.4f   exact %.4f   %s"
              % (label, e.mean, e.half_width, exact, "inside" if rows[-1][3] else "OUTSIDE"))
    print("%d of %d intervals contain the exact value" % (sum(r[3] for r in rows), len(rows)))
    fig, ax = plt.subplots(figsize=(7, 4.2))
    y = list(range(len(rows)))[::-1]
    ax.errorbar([r[1] for r in rows], y, xerr=[r[2] for r in rows], fmt="o", color="tab:blue",
                capsize=3)
    ax.axvline(1.0, color="black", linewidth=1)
    ax.set_yticks(y)
    ax.set_yticklabels([r[0] for r in rows], fontsize=8)
    ax.set_xlabel("simulated / exact  (mean of %d replications, 95 %% confidence interval)"
                  % REPLICATIONS, fontsize=8)
    ax.grid(True, axis="x", alpha=0.4)
    fig.tight_layout()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "validation.png")
    fig.savefig(out, dpi=200)
    print("saved", out)


if __name__ == "__main__":
    main()
