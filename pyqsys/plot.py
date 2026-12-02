"""Plots and CSV export of the metrics of a node.

    from pyqsys.plot import plot_running_averages, save_csv

    qs.run(50_000)
    save_csv(q1, "Data/mm1")                 # Data/mm1_metrics.csv, Data/mm1_metrics_time.csv
    plot_running_averages(q1, "M/M/1 queue", show=True)

    plot_time_distribution(q1, "Wq", warmup=500, target_wait=2)   # percentiles, service level
    plot_number_distribution(q1, warmup=500)                      # P(N = n)
    save_summary_csv(qs, "Data/results.csv", warmup=500)          # one row per node

The plots need matplotlib (pip install matplotlib); the CSV files only need
numpy. The node must have been created with stat_indicator=True. Works for
Queue, PSQueue and SectionEdge.
"""
import csv

import numpy as np

__all__ = ["plot_running_averages", "plot_compare", "plot_time_distribution",
           "plot_number_distribution", "plot_server_utilization", "plot_profile",
           "save_csv", "save_summary_csv"]

AVERAGE_NUMBER = "Average customer number in system"
MEAN_TIME = "Mean time in system"


def _pyplot():
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        raise ImportError('pyqsys.plot needs matplotlib: pip install matplotlib') from None
    return plt


def _column(table, header):
    """(times, values) of the column called `header` in a metrics table."""
    index = table[0].index(header)
    rows = np.array([[row[0], row[index]] for row in table[1:]], dtype=float).reshape(-1, 2)
    return rows[:, 0], rows[:, 1]


def plot_running_averages(node, title=None, show=False):
    """Two charts against simulated time: the running average number of customers
    in the node, and the running mean time spent in it. They show the averages
    converging, and how long the warm-up is.

    Returns the matplotlib Figure. show=True also opens the window.
    """
    plt = _pyplot()
    numbers, times = node.get_metrics("Full")
    fig, (top, bottom) = plt.subplots(2, 1)
    fig.suptitle(title if title is not None else node.get_queue_name())
    for ax, table, header, color, ylabel in (
            (top, numbers, AVERAGE_NUMBER, "tab:blue", "Number of customers"),
            (bottom, times, MEAN_TIME, "tab:red", "Time (in unit of time)")):
        x, y = _column(table, header)
        ax.plot(x, y, color=color)
        ax.set_xlim(0, None)
        ax.set_title(header, color=color)
        ax.set_ylabel(ylabel)
        ax.set_xlabel("Time (in unit of time)")
        ax.grid(True)
    fig.subplots_adjust(top=0.9, bottom=0.08, left=0.10, right=0.95, hspace=0.40)
    if show:
        plt.show()
    return fig


def plot_compare(nodes, title=None, labels=None, show=False):
    """The running average number of customers of several nodes on one chart.

    labels: one label per node (default: the node names).
    Returns the matplotlib Figure. show=True also opens the window.
    """
    plt = _pyplot()
    labels = labels or [node.get_queue_name() for node in nodes]
    if len(labels) != len(nodes):
        raise ValueError("give one label per node")
    fig, ax = plt.subplots()
    if title is not None:
        fig.suptitle(title)
    for node, label in zip(nodes, labels):
        x, y = _column(node.get_metrics("Full")[0], AVERAGE_NUMBER)
        ax.plot(x, y, label=label)
    ax.set_xlim(0, None)
    ax.set_ylabel("Average number of customers")
    ax.set_xlabel("Time (in unit of time)")
    ax.grid(True)
    ax.legend()
    if show:
        plt.show()
    return fig


def save_csv(node, path_prefix):
    """Write the node's metrics tables, without their header row:

    <path_prefix>_metrics.csv       one row per event (number of customers)
    <path_prefix>_metrics_time.csv  one row per departure (times)

    The columns are those of node.get_metrics("Full"); see Data/README.md.
    """
    numbers, times = node.get_metrics("Full")
    np.savetxt(path_prefix + "_metrics.csv", numbers[1:], fmt="%f", delimiter=",")
    np.savetxt(path_prefix + "_metrics_time.csv", times[1:], fmt="%f", delimiter=",")


# --- distributions ---------------------------------------------------------------

def plot_time_distribution(source, measure="W", warmup=0.0, end_time=None,
                           target_wait=None, title=None, show=False):
    """The distribution of a time over the customers measured by summary():
    a histogram, and the cumulative distribution with the 50, 90 and 95 %
    percentiles marked.

    source: a Queue, PSQueue or SectionEdge, or a QueueSystem for the time
        through the whole network (network_summary()).
    measure: "W" (time in the system) or "Wq" (waiting time, queues only).
    target_wait: also marks this time, with the fraction of customers at or
        below it (the service level).
    Returns the matplotlib Figure. show=True also opens the window.
    """
    plt = _pyplot()
    if hasattr(source, "network_times"):
        times = source.network_times(warmup, end_time)
        name = "whole network"
    else:
        times = source.times(warmup, end_time)
        name = source.get_queue_name()
    if measure not in times:
        raise ValueError("measure must be one of %s for %s" % (", ".join(times), name))
    values = np.sort(np.asarray(times[measure], dtype=float))
    if len(values) == 0:
        raise ValueError("no customer was measured in this window")

    fig, (hist, cdf) = plt.subplots(2, 1, sharex=True)
    label = {"W": "Time in the system", "Wq": "Waiting time"}[measure]
    # many customers do not wait at all: a bar at 0 would flatten the rest of
    # the histogram, so it shows the customers who waited, and the title says
    # how many did not
    waited = values[values > 1e-12] if measure == "Wq" else values
    no_wait = 1 - len(waited) / len(values)
    if title is None:
        title = "%s: %s (%d customers%s)" % (
            name, label.lower(), len(values),
            ", %.0f %% did not wait" % (100 * no_wait) if measure == "Wq" else "")
    fig.suptitle(title)
    if len(waited):
        hist.hist(waited, bins=min(60, max(10, len(waited) // 50)), density=True,
                  color="tab:blue", alpha=0.8)
    hist.set_ylabel("Density" if measure == "W" else "Density\n(those who waited)")
    hist.grid(True)

    fraction = np.arange(1, len(values) + 1) / len(values)
    cdf.step(values, fraction, where="post", color="tab:blue")
    for p, color in ((50, "tab:green"), (90, "tab:orange"), (95, "tab:red")):
        x = float(np.percentile(values, p))
        for ax in (hist, cdf):
            ax.axvline(x, color=color, linestyle="--", linewidth=1)
        cdf.annotate("%d %%: %.3g" % (p, x), (x, p / 100), xytext=(4, -12),
                     textcoords="offset points", color=color, fontsize=8)
    if target_wait is not None:
        level = float(np.mean(values <= target_wait))
        cdf.axvline(target_wait, color="black", linewidth=1.5)
        cdf.axhline(level, color="black", linewidth=0.8, linestyle=":")
        cdf.annotate("%.1f %% at most %.3g" % (100 * level, target_wait),
                     (target_wait, level), xytext=(4, 4), textcoords="offset points",
                     fontsize=8)
    cdf.set_ylim(0, 1.02)
    cdf.set_ylabel("Fraction of customers")
    cdf.set_xlabel(label + " (in unit of time)")
    cdf.grid(True)
    hist.set_xlim(0, None)
    if show:
        plt.show()
    return fig


def plot_number_distribution(node, warmup=0.0, end_time=None, theory=None,
                             title=None, show=False):
    """P(N = n), the fraction of the time with n customers present, as bars.

    theory: optional exact probabilities [p0, p1, ...] drawn as points, to
        compare with a model (e.g. (1 - rho) rho**n for M/M/1).
    Returns the matplotlib Figure. show=True also opens the window.
    """
    plt = _pyplot()
    p = node.number_distribution(warmup, end_time)
    fig, ax = plt.subplots()
    fig.suptitle(title if title is not None else
                 "%s: number of customers present" % node.get_queue_name())
    ax.bar(range(len(p)), p, color="tab:blue", alpha=0.8, label="simulation")
    if theory is not None:
        n = min(len(theory), max(len(p), 1) + 5)
        ax.plot(range(n), list(theory)[:n], "o", color="tab:red", label="theory")
        ax.legend()
    ax.set_xlabel("Number of customers n (waiting or in service)")
    ax.set_ylabel("Fraction of the time")
    ax.grid(True, axis="y")
    if show:
        plt.show()
    return fig


# --- results table ---------------------------------------------------------------

def save_summary_csv(system, path, warmup=0.0, target_wait=None):
    """Write the results of every node, one row per node, to a CSV file:
    the name, then every number given by summary() (in the order of the first
    node). An open network gets a last row "(network)" with network_summary().
    Per-class results are not included (see summary()["node"]["classes"]).
    Returns the list of columns.
    """
    rows = dict(system.summary(warmup, target_wait=target_wait))
    network = system.network_summary(warmup)
    if network is not None:
        rows["(network)"] = network
    # a list (server_utilization) becomes one column per server
    for name, measures in rows.items():
        flat = {}
        for key, value in measures.items():
            if isinstance(value, list):
                for i, v in enumerate(value, 1):
                    flat["%s_%d" % (key, i)] = v
            else:
                flat[key] = value
        rows[name] = flat
    columns = []
    for measures in rows.values():
        for key, value in measures.items():
            if key not in columns and (value is None or (isinstance(value, (int, float))
                                                         and not isinstance(value, bool))):
                columns.append(key)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["node"] + columns)
        for name, measures in rows.items():
            writer.writerow([name] + ["" if measures.get(k) is None else measures.get(k)
                                      for k in columns])
    return columns


# --- servers and profiles ------------------------------------------------------------

def plot_server_utilization(node, warmup=0.0, end_time=None, title=None, show=False):
    """The fraction of the time each server is busy, as bars. A customer takes
    the free server with the lowest number, so the first servers are the
    busiest; the dashed line is the mean (summary()["utilization"]).
    Returns the matplotlib Figure. show=True also opens the window.
    """
    plt = _pyplot()
    s = node.summary(warmup, end_time)
    per_server = s.get("server_utilization")
    if not per_server:
        raise ValueError("%s has no numbered servers (a processor-sharing queue?)"
                         % node.get_queue_name())
    fig, ax = plt.subplots()
    fig.suptitle(title if title is not None else "%s: utilization of each server"
                 % node.get_queue_name())
    numbers = range(1, len(per_server) + 1)
    ax.bar(numbers, per_server, color="tab:blue", alpha=0.8)
    ax.axhline(s["utilization"], color="tab:red", linestyle="--",
               label="mean %.1f %%" % (100 * s["utilization"]))
    ax.set_xticks(list(numbers))
    ax.set_ylim(0, 1)
    ax.set_xlabel("Server")
    ax.set_ylabel("Fraction of the time busy")
    ax.grid(True, axis="y")
    ax.legend()
    if show:
        plt.show()
    return fig


def plot_profile(slots, measure, title=None, ylabel=None, show=False):
    """One measure of a profile (pyqsys.profile()) for each slot of the period,
    with its confidence interval as an error bar.
    Returns the matplotlib Figure. show=True also opens the window.
    """
    plt = _pyplot()
    points = [(s["start"], s["end"], s.get(measure)) for s in slots]
    if all(e is None for _, _, e in points):
        raise ValueError("no estimate of %r in this profile" % measure)
    fig, ax = plt.subplots()
    fig.suptitle(title if title is not None else "%s over the period" % measure)
    for a, b, e in points:
        if e is None:
            continue
        ax.fill_between([a, b], e.low, e.high, color="tab:blue", alpha=0.2, linewidth=0)
        ax.plot([a, b], [e.mean, e.mean], color="tab:blue", linewidth=2)
    ax.set_xlim(min(a for a, _, _ in points), max(b for _, b, _ in points))
    ax.set_xlabel("Time in the period")
    ax.set_ylabel(ylabel or measure)
    ax.grid(True)
    ax.set_title("mean of %d periods, with its %d %% confidence interval"
                 % (slots[0]["periods"],
                    100 * next(e for _, _, e in points if e is not None).confidence),
                 fontsize=9)
    if show:
        plt.show()
    return fig
