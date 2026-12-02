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
    with pytest.raises(ImportError, match=r'pip install "pyqsys\[plot\]"'):
        plot_running_averages(mm1())
