"""Known bugs from Analysis/1_analysis.md, written as the behaviour we WANT.

Each test is marked xfail(strict=True): it is expected to fail today. When a bug is
fixed, its test starts passing, pytest reports "XPASS(strict)" as a failure, and
the xfail marker must be removed. That way a fix can't go unnoticed, and a bug
can't silently come back.
"""
import pytest

from helpers import ExitSpy, make_generator, make_queue, summary
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.pqs_distribution import distribution, random_generator
from pyqsys.pqs_queue_system import queue_system


@pytest.mark.xfail(raises=TypeError, reason="C5: get_metrics crashes when stat_indicator=False")
def test_c5_get_metrics_without_stats_gives_a_clear_error():
    from pyqsys.node.pqs_queue import queue
    q = queue("Q", distribution_param={"scale": 1.0})
    with pytest.raises(RuntimeError):
        q.get_metrics()


@pytest.mark.xfail(reason="C6: get_metrics('Full') appends its computed columns again on each call")
def test_c6_get_metrics_is_idempotent():
    qs = queue_system()
    q = make_queue(4)
    qs.add_queue(q, None)
    qs.add_generator(make_generator(2), q)
    qs.run(200)
    first = [list(r) for r in q.get_metrics("Full")[0]]
    second = q.get_metrics("Full")[0]
    assert first == second


@pytest.mark.xfail(raises=ValueError, reason="C7: distribution.G is declared but not implemented")
def test_c7_general_distribution():
    g = random_generator(distribution.G, mean=1.0, variance=0.5, seed=1)
    assert g.get_random() > 0


@pytest.mark.xfail(raises=TypeError, reason="C7: a distribution given as a string ('M') is rejected")
def test_c7_distribution_accepts_string():
    random_generator("M", scale=1.0, seed=1)


@pytest.mark.xfail(reason="C8: rejections are logged as EVENT_END_PROC")
def test_c8_rejection_has_its_own_event_type():
    qs = queue_system()
    q = make_queue(1, waiting_room=1)
    qs.add_queue(q, None)
    qs.add_generator(make_generator(10), q)
    spy = ExitSpy(q)
    qs.run(200)
    rejected = [c for _, c, rej, _ in spy.records if rej]
    assert rejected
    last_event = rejected[0].events[-1]["type"]
    assert last_event != "EVENT_END_PROC"


@pytest.mark.xfail(reason="R2: flow_splitter draws from the global numpy RNG, so seeded runs differ")
def test_r2_seeded_network_runs_are_reproducible():
    def run():
        qs = queue_system()
        qa, qb = make_queue(10, seed=2, name="A"), make_queue(10, seed=3, name="B")
        split = flow_splitter("SPLIT", [0.5, 0.5])
        qs.add_queue(qa, None)
        qs.add_queue(qb, None)
        qs.add_flow_splitter(split, [qa, qb])
        qs.add_generator(make_generator(2, seed=1), split)
        qs.run(500)
        return summary(qa)["served"], summary(qb)["served"]

    assert run() == run()  # no reseeding of the global RNG in between
