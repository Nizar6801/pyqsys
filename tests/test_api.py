"""The public API: PEP 8 names exported from the package, old names kept as aliases."""
from pathlib import Path

import pytest

import pyqsys
from helpers import summary

PQS_DIR = Path(__file__).resolve().parent.parent / "Test_pqs_files"

NEW_AND_OLD = [
    ("QueueSystem", "queue_system"), ("Queue", "queue"), ("PSQueue", "ps_queue"),
    ("Generator", "generator"), ("FlowSplitter", "flow_splitter"),
    ("SectionEdge", "section_edge"), ("SubNetwork", "sub_network"),
    ("Distribution", "distribution"), ("Discipline", "discipline"),
    ("Customer", "customer"), ("Scheduler", "scheduler"), ("Node", "qn_abstract_object"),
    ("QueueNetwork", "queue_network"), ("RandomGenerator", "random_generator"),
]


@pytest.mark.parametrize("new, old", NEW_AND_OLD)
def test_old_names_are_aliases_of_the_new_classes(new, old):
    assert getattr(pyqsys, new) is getattr(pyqsys, old)


def test_everything_in___all___is_importable():
    for name in pyqsys.__all__:
        assert hasattr(pyqsys, name), name


def test_old_module_paths_still_work():
    from pyqsys.node.pqs_queue import queue, Queue
    from pyqsys.pqs_queue_system import queue_system, QueueSystem
    assert queue is Queue and queue_system is QueueSystem


def test_quick_start_with_the_new_names():
    from pyqsys import Distribution, Generator, Queue, QueueSystem
    qs = QueueSystem()
    q1 = Queue("QUEUE1", distribution_param={"scale": 1 / 4, "seed": 1}, stat_indicator=True)
    qs.add_queue(q1)
    qs.add_generator(Generator("GEN1", Distribution.M, {"scale": 1 / 2, "seed": 2}), q1)
    qs.run(until=500)
    assert 0 < qs.summary()["QUEUE1"]["utilization"] < 1


def test_service_discipline_keyword():
    from pyqsys import Discipline, Queue
    spelled_right = Queue("A", service_discipline=Discipline.FILO, distribution_param={"scale": 1})
    old_spelling = Queue("B", service_dicipline=Discipline.FILO, distribution_param={"scale": 1})
    assert spelled_right.service_discipline == old_spelling.service_discipline == Discipline.FILO


def _run_pqs(text, customers=2000):
    qs = pyqsys.QueueSystem()
    qs.load_string(text)
    qs.run(customers)
    return {name: summary(qs.get_queue_by_name(name)) for name in ("queue1", "queue2")}


def test_pqs_files_accept_the_new_type_names():
    """Sample3 written with FlowSplitter / SectionEdge / Queue / Generator gives
    exactly the same results as with the old names."""
    old = (PQS_DIR / "Sample3- network with flow splitter.pqs").read_text(encoding="utf-8")
    # seed the splitter: without a seed its routing differs from run to run
    old = old.replace("probability_list: 0.5, 0.5", "probability_list: 0.5, 0.5\n    seed: 5")
    assert "seed: 5" in old
    new = (old.replace("@section_edge>", "@SectionEdge>")
              .replace("@flow_splitter>", "@FlowSplitter>"))
    assert new != old
    assert _run_pqs(new) == _run_pqs(old)


def test_pqs_subnetwork_class_with_the_new_name():
    old = (PQS_DIR / "Sample100_MM1_Queue subnetwork.pqs").read_text(encoding="utf-8")
    new = old.replace("@@Sub_network>", "@@SubNetwork>")
    assert new != old

    def run(text):
        qs = pyqsys.QueueSystem()
        qs.load_string(text)
        qs.run(1000)
        return [summary(node.get_queue_by_name("queue1"))
                for kind, node, *_ in qs.queue_network.queue_network if kind == "SUBNET"]

    assert run(new) == run(old)


def test_pqs_ps_queue_with_the_new_name():
    text = (
        "<G@Generator>:\n    id: 1\n    name: \"source\"\n"
        "    distribution_param: { \"scale\": 1/2, \"seed\": 1}\n"
        "<P@PSQueue>:\n    id: 2\n    name: \"queue1\"\n"
        "    distribution_param: { \"scale\": 1/4, \"seed\": 2}\n    stat_indicator: True\n"
        "<Network>:\n    G:\n        destination:2\n    P:\n        destination:None\n"
    )
    qs = pyqsys.QueueSystem()
    qs.load_string(text)
    assert isinstance(qs.get_queue_by_name("queue1"), pyqsys.PSQueue)
    qs.run(200)
