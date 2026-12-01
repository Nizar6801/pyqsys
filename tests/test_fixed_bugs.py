"""Regression tests for bugs from Analysis/1_analysis.md that have been fixed.

Each test started life as a strict-xfail test in test_known_bugs.py. A bug that has
its own dedicated test file is not repeated here (C1: test_rejection.py;
C15 and S1: test_parser.py).
"""
import pytest

from helpers import ExitSpy, make_generator, make_queue, summary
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


def test_c5_get_metrics_without_stats_gives_a_clear_error():
    from pyqsys.node.pqs_queue import queue
    from pyqsys.node.pqs_nt_section_edge import section_edge
    with pytest.raises(RuntimeError, match="stat_indicator=True"):
        queue("Q", distribution_param={"scale": 1.0}).get_metrics()
    with pytest.raises(RuntimeError, match="stat_indicator=True"):
        section_edge("S").get_metrics()


def test_c6_get_metrics_is_idempotent():
    from pyqsys.node.pqs_flow_splitter import flow_splitter
    from pyqsys.node.pqs_nt_section_edge import section_edge
    qs = queue_system()
    section = section_edge("SECTION", stat_indicator=True)
    q = make_queue(4)
    qs.add_generator(make_generator(2), section)
    qs.add_queue(q, section)
    qs.add_section_edge(section, [q, None])
    qs.run(200)
    for node in (q, section):
        for kind in ("Full", "Basic"):
            assert node.get_metrics(kind) == node.get_metrics(kind)
        full, basic = node.get_metrics("Full"), node.get_metrics("Basic")
        assert len(full[0][0]) == len(basic[0][0]) + (2 if node is q else 1)


def test_c17_ps_queue_with_limited_waiting_room_can_reject():
    """ps_queue called self.metrics.customer_rejected (no such attribute) on a rejection."""
    qs = queue_system()
    q = ps_queue("PS", waiting_room_capacity=1, quantum=0.01, stat_indicator=True,
                 distribution_param={"scale": 1.0, "seed": 1})
    qs.add_ps_queue(q)
    qs.add_generator(make_generator(5), q)
    spy = ExitSpy(q)
    qs.run(300)
    rejected = sum(1 for r in spy.records if r[2])
    assert rejected > 0
    assert summary(q)["rejected"] == rejected
