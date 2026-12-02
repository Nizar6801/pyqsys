"""Beyond averages: how long do the unlucky customers wait?

An M/M/4 queue (4 servers, arrival rate 3, service rate 1 per server).
The script prints the mean, the percentiles and the service level next to the
exact values (Erlang C), saves the results table as CSV, and plots the
distribution of the waiting time and of the number of customers.
"""
import math
import os

from pyqsys import Generator, Queue, QueueSystem
from pyqsys.plot import plot_number_distribution, plot_time_distribution, save_summary_csv

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data")


def erlang_c(lam, mu, c):
    a = lam / mu
    top = a ** c / math.factorial(c) / (1 - a / c)
    return top / (sum(a ** k / math.factorial(k) for k in range(c)) + top)


if __name__ == "__main__":
    lam, mu, c, target = 3.0, 1.0, 4, 0.5

    qs = QueueSystem()
    q = Queue("Q", server_capacity=c, distribution_param={"scale": 1 / mu, "seed": 2},
              stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("G", distribution_param={"scale": 1 / lam, "seed": 1}), q)
    qs.run(until=50_000)

    s = qs.summary(warmup=500, target_wait=target)["Q"]
    C = erlang_c(lam, mu, c)
    rate = c * mu - lam                           # P(Wq > t) = C exp(-rate t)
    exact_quantile = lambda p: max(0.0, math.log(C / (1 - p)) / rate)
    print("                      simulated   exact")
    print("mean wait Wq          %9.3f %8.3f" % (s["Wq"], C / rate))
    print("P(wait)               %9.3f %8.3f" % (s["waiting_probability"], C))
    print("waited <= %.1f         %9.3f %8.3f" % (target, s["service_level"],
                                                  1 - C * math.exp(-rate * target)))
    for p in (50, 90, 95, 99):
        print("Wq %d %% percentile    %9.3f %8.3f" % (p, s["Wq_p%d" % p], exact_quantile(p / 100)))
    print("longest wait          %9.3f" % s["Wq_max"])
    print("(one run: a few percent off, more in the tail; replicate() gives intervals)")

    os.makedirs(DATA_DIR, exist_ok=True)
    save_summary_csv(qs, os.path.join(DATA_DIR, "13_results.csv"), warmup=500, target_wait=target)

    plot_number_distribution(q, warmup=500)
    plot_time_distribution(q, "Wq", warmup=500, target_wait=target, show=True)
