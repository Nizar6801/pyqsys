"""Declarative mode: .pqs model files."""
from pathlib import Path

import pytest

from helpers import make_generator, make_queue, summary
from pyqsys.pqs_queue_system import queue_system

PQS_DIR = Path(__file__).resolve().parent.parent / "Test_pqs_files"

LOADS_TODAY = [
    "Sample_MM1_Queue.pqs",
    "Sample5_MM1_Queue with limited waiting room copy.pqs",
    "Sample7_MM1 PS queue.pqs",
    "Sample100_MM1_Queue subnetwork.pqs",
    "Sample100_MM1_Queue subnetwork copy.pqs",
]
MULTI_DESTINATION = [
    "Sample2 - network with 1 queue.pqs",
    "Sample3- network with flow splitter.pqs",
    "Sample6- jackson network.pqs",
    "Sample11- Closed queue network.pqs",
]


def test_every_pqs_file_is_covered():
    assert sorted(LOADS_TODAY + MULTI_DESTINATION) == sorted(p.name for p in PQS_DIR.glob("*.pqs"))


def _load_and_run(name):
    qs = queue_system()
    qs.load_file(str(PQS_DIR / name))
    kinds = [entry[0] for entry in qs.queue_network.queue_network]
    assert kinds, "nothing was built"
    if "GENERATOR" in kinds:
        qs.run(500)
    else:
        qs.run_CQN(3, 50.0)
    return qs


@pytest.mark.parametrize("name", LOADS_TODAY)
def test_pqs_file_loads_and_runs(name):
    _load_and_run(name)


@pytest.mark.parametrize("name", MULTI_DESTINATION)
@pytest.mark.xfail(raises=TypeError, reason="C15: a destination list ('destination: 2, None') is "
                   "stored as its last element instead of the list (parse_pqs_2.py build_network)")
def test_pqs_file_with_multiple_destinations(name):
    _load_and_run(name)


def test_declarative_model_equals_programmatic_model():
    """Same model, same seeds: the .pqs file and the Python API must give identical results."""
    dsl = queue_system()
    dsl.load_file(str(PQS_DIR / "Sample_MM1_Queue.pqs"))
    dsl.run(2000)
    from_file = summary(dsl.get_queue_by_name("queue1"))

    api = queue_system()
    gen = make_generator(2, seed=12347)
    q = make_queue(4, seed=23456, name="queue1")
    api.add_queue(q, None)
    api.add_generator(gen, q)
    api.run(2000)

    assert from_file == summary(q)


def test_load_string_builds_a_model():
    text = (PQS_DIR / "Sample_MM1_Queue.pqs").read_text()
    qs = queue_system()
    qs.load_string(text)
    assert qs.get_queue_by_name("queue1") is not None
