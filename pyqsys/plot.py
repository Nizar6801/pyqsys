"""Plots and CSV export of the metrics of a node.

    from pyqsys.plot import plot_running_averages, save_csv

    qs.run(50_000)
    save_csv(q1, "Data/mm1")                 # Data/mm1_metrics.csv, Data/mm1_metrics_time.csv
    plot_running_averages(q1, "M/M/1 queue", show=True)

The plots need matplotlib (pip install "pyqsys[plot]"); save_csv only needs numpy.
The node must have been created with stat_indicator=True. Works for Queue,
PSQueue and SectionEdge.
"""
import numpy as np

__all__ = ["plot_running_averages", "plot_compare", "save_csv"]

AVERAGE_NUMBER = "Average customer number in system"
MEAN_TIME = "Mean time in system"


def _pyplot():
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        raise ImportError('pyqsys.plot needs matplotlib: pip install "pyqsys[plot]"') from None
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
