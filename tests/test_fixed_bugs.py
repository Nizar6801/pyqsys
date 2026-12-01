"""Regression tests for bugs from Analysis/1_analysis.md that have been fixed.

Each test started life as a strict-xfail test in test_known_bugs.py. A bug that has
its own dedicated test file is not repeated here (C1: test_rejection.py;
C15 and S1: test_parser.py).
"""
from helpers import ExitSpy, make_generator, make_queue
from pyqsys.node.pqs_sub_queue_network import sub_network
from pyqsys.node.pqs_timeshare_queue import ps_queue
from pyqsys.pqs_discipline import discipline
from pyqsys.pqs_queue_system import queue_system


def _ps(seed=1):
    return ps_queue("PS", quantum=0.01, stat_indicator=True,
                    distribution_param={"scale": 1.0, "seed": seed})


def test_c2_pqs_filo_means_filo():
    from pyqsys.lang.parse_pqs_2 import builder
    b = builder(None, None)  # only builds the name -> value map
    assert b.global_idmap["FILO"] == discipline.FILO


def test_c3_closed_network_with_ps_queue():
    """run_CQN used to call event_delta_t, which does not exist (it is event_quantum_t)."""
    qs = queue_system()
    q = _ps()
    qs.add_ps_queue(q, q)  # the customers loop on a single PS queue
    spy = ExitSpy(q)
    qs.run_CQN(2, 10.0)
    assert len(spy.served()) > 0


def test_c3_ps_queue_inside_a_sub_network():
    """The sub-network dispatcher had the same wrong method name."""
    qs = queue_system()
    q = _ps()
    station = sub_network("STATION")
    station.add_queue(q)
    qs.add_sub_network(station)
    qs.add_generator(make_generator(0.5), station)
    spy = ExitSpy(q)
    qs.run(200)
    assert len(spy.served()) > 0


def test_c4_get_queue_uuid():
    q = make_queue(1)
    assert q.get_queue_uuid() == q.UUID
