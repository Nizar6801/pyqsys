"""Draw the charts of chapter 12 (MultiQueue) from simulations.

    python Documentation/Images/make_multi_queue_charts.py

writes mq_line_lengths.png, mq_routing_load.png, mq_server_rules.png and
mq_preemption.png next to this file. Every run is seeded: the charts are the same
each time. It takes a few minutes.
"""
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from pyqsys import Discipline, Generator, MultiQueue, QueueSystem

HERE = Path(__file__).resolve().parent

# categorical slots, in fixed order; text and grid in neutral inks
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK_2, GRID, THEORY = "#191919", "#666666", "#e6e6e6", "#8c8c8c"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
    "axes.edgecolor": INK_2, "axes.labelcolor": INK, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlepad": 12,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "xtick.color": INK_2, "ytick.color": INK_2, "legend.frameon": False,
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.dpi": 120,
})

SEPARATE = [{"lines": [0]}, {"lines": [1]}, {"lines": [2]}]


def w_mmc(lam, mu, c):
    """Mean time in an M/M/c queue."""
    a = lam / mu
    top = a ** c / math.factorial(c) / (1 - a / c)
    erlang_c = top / (sum(a ** k / math.factorial(k) for k in range(c)) + top)
    return erlang_c / (c * mu - lam) + 1 / mu


def save(fig, name):
    fig.savefig(HERE / name, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    print("wrote", name)


# --- 1. the three lines over time, without and with jockeying -------------------

class TracedMultiQueue(MultiQueue):
    """A MultiQueue that records the number of customers of each line after every event."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.trace = []

    def _record(self, time):
        counts = [len(line) for line in self.lines]
        for customer in self._in_service:
            if customer is not None:
                counts[customer._mq_line] += 1
        self.trace.append((time, counts))

    def event_enter(self, the_customer, time):
        super().event_enter(the_customer, time)
        self._record(time)

    def event_end(self, the_customer, time):
        super().event_end(the_customer, time)
        self._record(time)


def counters_trace(jockeying, until=400):
    qs = QueueSystem()
    node = TracedMultiQueue("counters", lines=3, servers=3, routing="random", seed=1,
                            server_rules=SEPARATE, distribution_param={"scale": 1, "seed": 2},
                            jockeying=jockeying, stat_indicator=True)
    qs.add_multi_queue(node)
    qs.add_generator(Generator("G", distribution_param={"scale": 1 / 2.4, "seed": 3}), node)
    qs.run(until=until)
    return node.trace


def chart_line_lengths():
    window = (200, 400)
    fig, axes = plt.subplots(2, 1, figsize=(8.5, 5.2), sharex=True, sharey=True)
    for ax, jockeying, title in zip(
            axes, (False, True),
            ("Random line, no jockeying", "Random line, with jockeying (threshold 1)")):
        trace = [(t, c) for t, c in counters_trace(jockeying) if window[0] <= t <= window[1]]
        times = [t for t, _ in trace]
        for i, color in enumerate((BLUE, ORANGE, AQUA)):
            ax.step(times, [c[i] for _, c in trace], where="post", color=color, linewidth=1.6,
                    label="line %d" % i)
        ax.set_title(title, fontsize=11)
        ax.set_ylabel("customers")
    axes[0].legend(loc="lower right", bbox_to_anchor=(1, 1.02), ncols=3, borderaxespad=0)
    axes[1].set_xlabel("time")
    axes[1].set_xlim(*window)
    fig.suptitle("Three counters with their own line, load 0.8: customers in each line",
                 x=0.02, ha="left", fontsize=12, fontweight="bold")
    fig.tight_layout()
    save(fig, "mq_line_lengths.png")


# --- 2. routing and jockeying against the load -----------------------------------

def counters_w(load, routing, jockeying=False, until=40000, **extra):
    qs = QueueSystem()
    node = MultiQueue("counters", lines=3, servers=3, routing=routing, seed=1,
                      server_rules=SEPARATE, distribution_param={"scale": 1, "seed": 2},
                      jockeying=jockeying, stat_indicator=True, **extra)
    qs.add_multi_queue(node)
    qs.add_generator(Generator("G", distribution_param={"scale": 1 / (3 * load), "seed": 3}), node)
    qs.run(until=until)
    return qs.summary(warmup=500)["counters"]["W"]


def chart_routing_load():
    loads = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9]
    fine = [0.5 + 0.005 * k for k in range(81)]
    series = [          # name, color, arguments, vertical shift of the end label (points)
        ("random line", BLUE, dict(routing="random"), 0),
        ("shortest of 2 lines (jsq_d)", ORANGE, dict(routing="jsq_d", d=2), 2),
        ("shortest line (jsq)", AQUA, dict(routing="jsq"), 2),
        ("random line + jockeying", YELLOW, dict(routing="random", jockeying=True), -5),
    ]
    fig, ax = plt.subplots(figsize=(8.5, 5))
    band = dict(color="#d0d0d0", linewidth=7, solid_capstyle="round", zorder=1)
    ax.plot(fine, [1 / (1 - r) for r in fine], **band)
    ax.plot(fine, [w_mmc(3 * r, 1, 3) for r in fine], label="formulas: M/M/1 (top), "
            "M/M/3 = one shared line (bottom)", **band)
    for name, color, kwargs, shift in series:
        w = [counters_w(load, **kwargs) for load in loads]
        ax.plot(loads, w, color=color, linewidth=2, marker="o", markersize=6.5,
                markeredgecolor="white", markeredgewidth=1.2, label=name, zorder=3)
        ax.annotate(f"{w[-1]:.2f}", (loads[-1], w[-1]), xytext=(8, shift), textcoords="offset points",
                    va="center", fontsize=9, color=INK)
        print("  ", name, [round(x, 2) for x in w])
    ax.set_xlabel("load of each counter")
    ax.set_ylabel("mean time in the system W (mean service = 1)")
    ax.set_xlim(0.48, 0.94)
    ax.set_xticks(loads)
    ax.set_ylim(0, 10.8)
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles[1:] + handles[:1], labels[1:] + labels[:1], loc="upper left")
    ax.set_title("Three counters, each with its own line: how customers choose a line")
    save(fig, "mq_routing_load.png")


# --- 3 and 4. grouped bars: two priorities, several set-ups --------------------------

def grouped_bars(groups, values, names, title, ylabel, name, reference=None, digits=2):
    """values: one (priority 0, priority 1) pair per group."""
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    width = 0.36
    for k, (label, color) in enumerate(zip(names, (BLUE, ORANGE))):
        xs = [g + (k - 0.5) * (width + 0.02) for g in range(len(groups))]
        heights = [v[k] for v in values]
        ax.bar(xs, heights, width=width, color=color, label=label, edgecolor="white", linewidth=0)
        for x, h in zip(xs, heights):
            ax.text(x, h + 0.03 * max(max(v) for v in values), f"{h:.{digits}f}",
                    ha="center", va="bottom", fontsize=9, color=INK)
    if reference:
        value, text = reference
        ax.axhline(value, color=THEORY, linewidth=1.2, linestyle="--", label=text, zorder=1)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel(ylabel)
    ax.set_ylim(0, 1.18 * max(max(v) for v in values))
    ax.legend(loc="upper left")
    ax.set_title(title)
    save(fig, name)


def bank_wq(server_rules=None, discipline=Discipline.FIFO, until=200000):
    qs = QueueSystem()
    node = MultiQueue("bank", servers=4, distribution_param={"scale": 1, "seed": 2},
                      service_discipline=discipline, server_rules=server_rules, stat_indicator=True)
    qs.add_multi_queue(node)
    qs.add_generator(Generator("business", priority=0,
                               distribution_param={"scale": 1 / 0.8, "seed": 3}), node)
    qs.add_generator(Generator("others", priority=1,
                               distribution_param={"scale": 1 / 2.2, "seed": 4}), node)
    qs.run(until=until)
    b = qs.summary(warmup=200)["bank"]["by_priority"]
    return b[0]["Wq"], b[1]["Wq"]


def chart_server_rules():
    business = {"priorities": [0], "mode": "exclusive"}
    setups = [
        ("all general\nFIFO", bank_wq()),
        ("all general\nPRIO", bank_wq(discipline=Discipline.PRIO)),
        ("1 exclusive teller\nFIFO", bank_wq([business, {}, {}, {}])),
        ("1 preferred teller\nFIFO", bank_wq([dict(business, mode="preferred"), {}, {}, {}])),
    ]
    for label, v in setups:
        print("  ", label.replace("\n", " "), [round(x, 3) for x in v])
    grouped_bars([s for s, _ in setups], [v for _, v in setups],
                 ("business customers (priority 0)", "others (priority 1)"),
                 "Four tellers: business customers (priority 0, rate 0.8) and others (rate 2.2)",
                 "mean wait in line Wq", "mq_server_rules.png")


def desk_w(discipline, until=200000):
    qs = QueueSystem()
    node = MultiQueue("desk", servers=2, distribution_param={"scale": 1, "seed": 2},
                      service_discipline=discipline, stat_indicator=True)
    qs.add_multi_queue(node)
    qs.add_generator(Generator("urgent", priority=0,
                               distribution_param={"scale": 1 / 0.5, "seed": 3}), node)
    qs.add_generator(Generator("normal", priority=1,
                               distribution_param={"scale": 1 / 1.1, "seed": 4}), node)
    qs.run(until=until)
    b = qs.summary(warmup=200)["desk"]["by_priority"]
    return b[0]["W"], b[1]["W"]


def chart_preemption():
    setups = [(str(d), desk_w(d))
              for d in (Discipline.FIFO, Discipline.PRIO, Discipline.PRIO_PREEMPTIVE)]
    for label, v in setups:
        print("  ", label, [round(x, 3) for x in v])
    grouped_bars([s for s, _ in setups], [v for _, v in setups],
                 ("urgent patients (priority 0)", "others (priority 1)"),
                 "Two doctors: urgent patients (priority 0, rate 0.5) and others (rate 1.1)",
                 "mean time in the system W", "mq_preemption.png",
                 reference=(w_mmc(0.5, 1, 2), "formula: urgent patients alone, M/M/2 (W = %.2f)"
                            % w_mmc(0.5, 1, 2)))


if __name__ == "__main__":
    chart_line_lengths()
    chart_routing_load()
    chart_server_rules()
    chart_preemption()
