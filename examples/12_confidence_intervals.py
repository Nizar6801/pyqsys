"""Steady-state results with confidence intervals for an M/M/1 queue.

One run gives one number. Here the model is run 30 times with independent random
streams, the start of each run is ignored (warm-up), and each measure is
reported as mean ± half-width of its 95 % confidence interval, next to the
theoretical value.
"""
import numpy as np

from pyqsys.node.pqs_generator import generator
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_distribution import distribution
from pyqsys.pqs_queue_system import queue_system
from pyqsys.statistics import Seeds, replicate

LAMBDA, MU = 2, 4          # arrival and service rates: utilisation 0.5


def model(seeds):
    """Build one replication. Every random element takes its own seed."""
    qs = queue_system()
    q1 = queue("QUEUE1",
               service_process=distribution.M,
               distribution_param={"scale": 1 / MU, "seed": seeds.next()},
               stat_indicator=True)
    source = generator("GEN1", distribution.M,
                       distribution_param={"scale": 1 / LAMBDA, "seed": seeds.next()})
    qs.add_queue(q1)
    qs.add_generator(source, q1)
    return qs


if __name__ == "__main__":
    # A single run first: one number per measure, with no idea of its precision.
    qs = model(Seeds(np.random.SeedSequence(1)))
    qs.run(until=2000)
    single = qs.summary(warmup=100)["QUEUE1"]
    print("One run (2000 time units, warm-up 100):")
    print("  L = %.3f   W = %.3f" % (single["L"], single["W"]))

    # 30 independent replications.
    results = replicate(model, replications=30, seed=1, warmup=100, until=2000)["QUEUE1"]

    rho = LAMBDA / MU
    theory = {
        "L": rho / (1 - rho),
        "Lq": rho * rho / (1 - rho),
        "W": 1 / (MU - LAMBDA),
        "Wq": rho / (MU - LAMBDA),
        "utilization": rho,
        "throughput": LAMBDA,
    }
    print("\n30 replications, 95 % confidence intervals:")
    print("  %-12s %-20s %s" % ("measure", "simulation", "theory"))
    for name, value in theory.items():
        e = results[name]
        print("  %-12s %.4f ± %.4f      %.4f" % (name, e.mean, e.half_width, value))
