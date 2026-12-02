"""pyqsys.plot: save_csv (numpy only) and the plots (matplotlib)."""
import sys

import numpy as np
import pytest

from helpers import make_generator, make_queue
from pyqsys import QueueSystem, SectionEdge
from pyqsys.plot import plot_compare, plot_running_averages, save_csv


def mm1():
    qs = QueueSystem()
    q = make_queue(4)
    qs.add_queue(q)
    qs.add_generator(make_generator(2), q)
    qs.run(300)
    return q


def with_section():
    qs = QueueSystem()
    section = SectionEdge("SECTION", stat_indicator=True)
    q = make_queue(4)
    qs.add_generator(make_generator(2), section)
    qs.add_queue(q, section)
    qs.add_section_edge(section, [q, None])
    qs.run(300)
    return section


def test_save_csv_writes_the_full_tables(tmp_path):
    q = mm1()
    save_csv(q, str(tmp_path / "mm1"))
    numbers, times = q.get_metrics("Full")
    a = np.loadtxt(tmp_path / "mm1_metrics.csv", delimiter=",")
    b = np.loadtxt(tmp_path / "mm1_metrics_time.csv", delimiter=",")
    assert a.shape == (len(numbers) - 1, len(numbers[0]))
    assert b.shape == (len(times) - 1, len(times[0]))
    assert a[-1, 0] == pytest.approx(numbers[-1][0], abs=1e-6)


@pytest.fixture
def pyplot():
    matplotlib = pytest.importorskip("matplotlib")
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    yield plt
    plt.close("all")


@pytest.mark.parametrize("make", [mm1, with_section])
def test_plot_running_averages_for_queues_and_sections(pyplot, make):
    node = make()
    fig = plot_running_averages(node, "title")
    top, bottom = fig.axes
    assert top.get_title() == "Average customer number in system"
    assert bottom.get_title() == "Mean time in system"
    numbers, times = node.get_metrics("Full")
    assert len(top.lines[0].get_xdata()) == len(numbers) - 1
    assert len(bottom.lines[0].get_xdata()) == len(times) - 1
    assert fig._suptitle.get_text() == "title"


def test_plot_compare(pyplot):
    a, b = mm1(), mm1()
    fig = plot_compare([a, b], "two queues", labels=["A", "B"])
    ax = fig.axes[0]
    assert [line.get_label() for line in ax.lines] == ["A", "B"]
    with pytest.raises(ValueError, match="one label per node"):
        plot_compare([a, b], labels=["only one"])


def test_clear_message_without_matplotlib(monkeypatch):
    monkeypatch.setitem(sys.modules, "matplotlib", None)
    monkeypatch.setitem(sys.modules, "matplotlib.pyplot", None)
    with pytest.raises(ImportError, match=r"pip install matplotlib"):
        plot_running_averages(mm1())


# --- distributions and the results table ----------------------------------------------

def run_mm1(until=3000):
    qs = QueueSystem()
    q = make_queue(1.0)
    qs.add_queue(q)
    qs.add_generator(make_generator(0.8), q)
    qs.run(until=until)
    return qs, q


@pytest.mark.parametrize("measure", ["W", "Wq"])
def test_plot_time_distribution_of_a_queue(pyplot, measure):
    from pyqsys.plot import plot_time_distribution
    qs, q = run_mm1()
    fig = plot_time_distribution(q, measure, warmup=100, target_wait=2)
    hist, cdf = fig.axes
    values = q.times(100, qs.end_time)[measure]
    assert cdf.lines[0].get_xdata()[-1] == pytest.approx(max(values))      # the CDF ends at the max
    marked = [line.get_xdata()[0] for line in hist.lines]
    assert marked == pytest.approx([np.percentile(values, p) for p in (50, 90, 95)])
    level = float(np.mean(np.asarray(values) <= 2))            # of the plotted time
    assert any("%.1f %%" % (100 * level) in t.get_text() for t in cdf.texts)
    if measure == "Wq":                                         # = the service level
        assert level == pytest.approx(qs.summary(100, target_wait=2)["Q"]["service_level"])


def test_plot_time_distribution_of_the_network_and_of_a_section(pyplot):
    from pyqsys.plot import plot_time_distribution
    qs, q = run_mm1()
    fig = plot_time_distribution(qs, "W", warmup=100)
    assert "whole network" in fig._suptitle.get_text()
    with pytest.raises(ValueError, match="measure must be one of W"):
        plot_time_distribution(qs, "Wq")
    plot_time_distribution(with_section(), "W")


def test_plot_number_distribution(pyplot):
    from pyqsys.plot import plot_number_distribution
    qs, q = run_mm1()
    theory = [0.2 * 0.8 ** n for n in range(40)]
    fig = plot_number_distribution(q, warmup=100, theory=theory)
    ax = fig.axes[0]
    heights = [bar.get_height() for bar in ax.patches]
    assert heights == pytest.approx(q.number_distribution(100))
    assert len(ax.lines[0].get_xdata()) == min(40, len(heights) + 5)


def test_save_summary_csv(tmp_path):
    import csv
    from pyqsys.plot import save_summary_csv
    qs, q = run_mm1()
    columns = save_summary_csv(qs, tmp_path / "results.csv", warmup=100, target_wait=1)
    with open(tmp_path / "results.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["node"] for r in rows] == ["Q", "(network)"]
    s = qs.summary(100, target_wait=1)["Q"]
    for key in ("L", "W_p90", "service_level", "N_max"):
        assert key in columns
        assert float(rows[0][key]) == pytest.approx(s[key])
    assert float(rows[1]["W"]) == pytest.approx(qs.network_summary(100)["W"])
    assert rows[1]["L"] == ""                       # not measured for the whole network
    assert "classes" not in columns


# --- servers and profiles -----------------------------------------------------------

def test_plot_server_utilization(pyplot):
    from pyqsys.plot import plot_server_utilization
    qs = QueueSystem()
    q = make_queue(1.0, servers=3)
    qs.add_queue(q)
    qs.add_generator(make_generator(1.5), q)
    qs.run(until=2000)
    fig = plot_server_utilization(q, warmup=100, end_time=qs.end_time)
    heights = [bar.get_height() for bar in fig.axes[0].patches]
    assert heights == pytest.approx(qs.summary(100)["Q"]["server_utilization"])


def test_plot_profile(pyplot):
    from pyqsys import Generator, profile
    from pyqsys.plot import plot_profile
    qs = QueueSystem()
    q = make_queue(10.0, servers=20)
    qs.add_queue(q)
    qs.add_generator(Generator("G", rate_schedule=[(0, 2), (8, 10)], schedule_period=24,
                               distribution_param={"seed": 1}), q)
    qs.run(until=24 * 5)
    slots = profile(qs, "Q", period=24, slots=[(0, 8), (8, 24)])
    fig = plot_profile(slots, "arrivals")
    ax = fig.axes[0]
    assert [line.get_ydata()[0] for line in ax.lines] == pytest.approx(
        [slots[0]["arrivals"].mean, slots[1]["arrivals"].mean])
    with pytest.raises(ValueError, match="no estimate"):
        plot_profile(slots, "NOPE")


def test_save_summary_csv_has_one_column_per_server(tmp_path):
    import csv
    from pyqsys.plot import save_summary_csv
    qs = QueueSystem()
    q = make_queue(1.0, servers=2)
    qs.add_queue(q)
    qs.add_generator(make_generator(1.0), q)
    qs.run(until=300)
    columns = save_summary_csv(qs, tmp_path / "r.csv")
    assert "server_utilization_1" in columns and "server_utilization_2" in columns
    with open(tmp_path / "r.csv", encoding="utf-8") as f:
        row = next(csv.DictReader(f))
    assert float(row["server_utilization_1"]) == pytest.approx(
        qs.summary()["Q"]["server_utilization"][0])
