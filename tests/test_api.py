"""The public API: the PEP 8 names exported from the package. The old
lower-case names and spellings were removed in 0.5.0."""
from pathlib import Path

import pytest

import pyqsys

PQS_DIR = Path(__file__).resolve().parent.parent / "Test_pqs_files"

REMOVED_NAMES = ["queue_system", "queue", "ps_queue", "generator", "flow_splitter",
                 "section_edge", "sub_network", "distribution", "discipline", "customer",
                 "scheduler", "qn_abstract_object", "queue_network", "random_generator",
                 "router"]


@pytest.mark.parametrize("old", REMOVED_NAMES)
def test_old_lower_case_names_are_gone(old):
    assert not hasattr(pyqsys, old)


def test_everything_in___all___is_importable():
    for name in pyqsys.__all__:
        assert hasattr(pyqsys, name), name


def test_module_paths_give_the_same_classes():
    from pyqsys.node.pqs_queue import Queue
    from pyqsys.pqs_queue_system import QueueSystem
    assert Queue is pyqsys.Queue and QueueSystem is pyqsys.QueueSystem


def test_quick_start():
    from pyqsys import Distribution, Generator, Queue, QueueSystem
    qs = QueueSystem()
    q1 = Queue("QUEUE1", distribution_param={"scale": 1 / 4, "seed": 1}, stat_indicator=True)
    qs.add_queue(q1)
    qs.add_generator(Generator("GEN1", Distribution.M, {"scale": 1 / 2, "seed": 2}), q1)
    qs.run(until=500)
    assert 0 < qs.summary()["QUEUE1"]["utilization"] < 1


def test_service_discipline_keyword_and_position():
    from pyqsys import Discipline, Queue
    by_keyword = Queue("A", service_discipline=Discipline.FILO, distribution_param={"scale": 1})
    by_position = Queue("B", None, 1, Discipline.FILO, distribution_param={"scale": 1})
    assert by_keyword.service_discipline == by_position.service_discipline == Discipline.FILO


def test_old_service_dicipline_spelling_is_refused():
    from pyqsys import Discipline, Queue
    with pytest.raises(TypeError):
        Queue("A", service_dicipline=Discipline.FILO, distribution_param={"scale": 1})


@pytest.mark.parametrize("old, new", [("section_edge", "SectionEdge"),
                                      ("flow_splitter", "FlowSplitter"),
                                      ("Ps_queue", "PSQueue"), ("queue", "Queue")])
def test_pqs_old_type_spellings_are_refused_with_the_right_name(old, new):
    text = "<Q@%s>:\n    name: \"q\"\n<Network>:\n    Q:\n" % old
    with pytest.raises(pyqsys.ParserException, match="write it '%s'" % new):
        pyqsys.QueueSystem().load_string(text)


def test_pqs_subnetwork_class_needs_the_exact_name():
    text = (PQS_DIR / "Sample100_MM1_Queue subnetwork.pqs").read_text(encoding="utf-8")
    assert "@@SubNetwork>" in text
    pyqsys.QueueSystem().load_string(text)
    with pytest.raises(pyqsys.ParserException, match="write it 'SubNetwork'"):
        pyqsys.QueueSystem().load_string(text.replace("@@SubNetwork>", "@@Sub_network>"))


def test_pqs_old_service_dicipline_spelling_is_refused():
    text = '<Q@Queue>:\n    name: "q"\n    service_dicipline: "FIFO"\n<Network>:\n    Q:\n'
    with pytest.raises(pyqsys.ParserException):
        pyqsys.QueueSystem().load_string(text)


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
