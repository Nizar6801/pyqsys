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


@pytest.mark.xfail(reason="C1: rejected customers are also sent to the normal destination")
def test_c1_rejected_customers_leave_the_system():
    qs = queue_system()
    q1 = make_queue(2, seed=2, name="Q1", waiting_room=1)
    q2 = make_queue(100, seed=3, name="Q2", servers=50)
    qs.add_queue(q2, None)
    qs.add_queue(q1, q2)
    qs.add_generator(make_generator(4), q1)
    qs.run(2000)
    s1, s2 = summary(q1), summary(q2)
    assert s1["rejected"] > 0
    assert s2["served"] <= s1["served"]


@pytest.mark.xfail(reason="C1: same fall-through when a rejection destination is set")
def test_c1_rejected_customers_go_only_to_rejection_destination():
    qs = queue_system()
    q1 = make_queue(2, seed=2, name="Q1", waiting_room=1)
    normal = make_queue(100, seed=3, name="NORMAL", servers=50)
    overflow = make_queue(100, seed=4, name="OVERFLOW", servers=50)
    qs.add_queue(normal, None)
    qs.add_queue(overflow, None)
    qs.add_queue(q1, normal, overflow)
    qs.add_generator(make_generator(4), q1)
    qs.run(2000)
    s1 = summary(q1)
    assert summary(normal)["served"] <= s1["served"]
    assert summary(overflow)["served"] == s1["rejected"]


@pytest.mark.xfail(reason="C2: 'FILO' is mapped to discipline.FIFO in the .pqs builder")
def test_c2_pqs_filo_means_filo():
    from pyqsys.lang.parse_pqs_2 import builder
    from pyqsys.pqs_discipline import discipline
    b = builder(None, None)  # only builds the name -> value map
    assert b.global_idmap["FILO"] == discipline.FILO


@pytest.mark.xfail(raises=AttributeError,
                   reason="C3: run_CQN calls event_delta_t, ps_queue defines event_quantum_t")
def test_c3_closed_network_with_ps_queue():
    from pyqsys.node.pqs_timeshare_queue import ps_queue
    qs = queue_system()
    q = ps_queue("PS", quantum=0.01, stat_indicator=True, distribution_param={"scale": 1.0, "seed": 1})
    qs.add_ps_queue(q, q)
    qs.run_CQN(2, 10.0)


@pytest.mark.xfail(raises=AttributeError, reason="C4: get_queue_uuid returns self.self.UUID")
def test_c4_get_queue_uuid():
    q = make_queue(1)
    assert q.get_queue_uuid() == q.UUID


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


@pytest.mark.xfail(reason="S1: .pqs property values are executed with eval()")
def test_s1_pqs_values_are_not_executed(tmp_path):
    marker = tmp_path / "executed"
    model = (
        "<My_generator@Generator>:\n"
        "    id: 1\n"
        "    name: \"source\"\n"
        "    generation_process: \"M\"\n"
        f"    distribution_param: {{ \"scale\": 1, \"x\": open(r'{marker}', 'w').close() }}\n"
    )
    qs = queue_system()
    try:
        qs.load_string(model)
    except Exception:
        pass
    assert not marker.exists(), "code inside the .pqs file was executed"
