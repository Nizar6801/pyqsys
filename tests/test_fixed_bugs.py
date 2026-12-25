"""Regression tests for bugs found in the code review that have been fixed.

Each test started life as a strict-xfail test in test_known_bugs.py. A bug that has
its own dedicated test file is not repeated here (C1: test_rejection.py;
C15 and S1: test_parser.py).
"""
import pytest

from helpers import ExitSpy, make_generator, make_queue, summary
from pyqsys.node.pqs_sub_queue_network import SubNetwork
from pyqsys.node.pqs_timeshare_queue import PSQueue
from pyqsys.pqs_discipline import Discipline
from pyqsys.pqs_distribution import Distribution, RandomGenerator
from pyqsys.pqs_queue_system import QueueSystem


def _ps(seed=1):
    return PSQueue("PS", quantum=0.01, stat_indicator=True,
                    distribution_param={"scale": 1.0, "seed": seed})


def test_c2_pqs_filo_means_filo():
    qs = QueueSystem()
    qs.load_string('<Q@Queue>:\n    name: "q"\n    service_discipline: "FILO"\n'
                   '    distribution_param: {"scale": 1}\n<Network>:\n    Q:\n')
    assert qs.get_queue_by_name("q").service_discipline == Discipline.FILO


def test_c3_closed_network_with_ps_queue():
    """run_CQN used to call event_delta_t, which does not exist (it is event_quantum_t)."""
    qs = QueueSystem()
    q = _ps()
    qs.add_ps_queue(q, q)  # the customers loop on a single PS queue
    spy = ExitSpy(q)
    qs.run_CQN(2, 10.0)
    assert len(spy.served()) > 0


def test_c3_ps_queue_inside_a_sub_network():
    """The sub-network dispatcher had the same wrong method name."""
    qs = QueueSystem()
    q = _ps()
    station = SubNetwork("STATION")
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
    from pyqsys.node.pqs_queue import Queue
    from pyqsys.node.pqs_nt_section_edge import SectionEdge
    with pytest.raises(RuntimeError, match="stat_indicator=True"):
        Queue("Q", distribution_param={"scale": 1.0}).get_metrics()
    with pytest.raises(RuntimeError, match="stat_indicator=True"):
        SectionEdge("S").get_metrics()


def test_c6_get_metrics_is_idempotent():
    from pyqsys.node.pqs_flow_splitter import FlowSplitter
    from pyqsys.node.pqs_nt_section_edge import SectionEdge
    qs = QueueSystem()
    section = SectionEdge("SECTION", stat_indicator=True)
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
    """PSQueue called self.metrics.customer_rejected (no such attribute) on a rejection."""
    qs = QueueSystem()
    q = PSQueue("PS", waiting_room_capacity=1, quantum=0.01, stat_indicator=True,
                 distribution_param={"scale": 1.0, "seed": 1})
    qs.add_ps_queue(q)
    qs.add_generator(make_generator(5), q)
    spy = ExitSpy(q)
    qs.run(300)
    rejected = sum(1 for r in spy.records if r[2])
    assert rejected > 0
    assert summary(q)["rejected"] == rejected


def test_c7_general_distribution_has_the_requested_moments():
    import numpy as np
    g = RandomGenerator(Distribution.G, mean=0.25, variance=0.125, seed=1)
    x = np.array([g.get_random() for _ in range(100_000)])
    assert abs(x.mean() - 0.25) < 0.005
    assert abs(x.var() - 0.125) < 0.006


@pytest.mark.parametrize("kwargs", [dict(mean=1.0), dict(mean=0.0, variance=1.0), dict(mean=1.0, variance=-1.0)])
def test_c7_general_distribution_validates_parameters(kwargs):
    with pytest.raises(ValueError):
        RandomGenerator(Distribution.G, **kwargs)


def test_c7_distribution_accepts_its_name():
    assert RandomGenerator("M", scale=1.0, seed=1).distribution == Distribution.M
    assert RandomGenerator("G", mean=1.0, variance=1.0, seed=1).distribution == Distribution.G
    with pytest.raises(ValueError, match="Unknown distribution"):
        RandomGenerator("X", scale=1.0)
    with pytest.raises(TypeError):
        RandomGenerator(3, scale=1.0)


def test_c8_rejection_has_its_own_event_type():
    for make in (lambda: make_queue(1, waiting_room=1),
                 lambda: PSQueue("PS", waiting_room_capacity=1, quantum=0.01,
                                  distribution_param={"scale": 1.0, "seed": 1})):
        q = make()
        qs = QueueSystem()
        if isinstance(q, PSQueue):
            qs.add_ps_queue(q, None)
        else:
            qs.add_queue(q, None)
        qs.add_generator(make_generator(10), q)
        spy = ExitSpy(q)
        qs.run(200)
        rejected = [c for _, c, rej, _ in spy.records if rej]
        assert rejected
        assert rejected[0].events[-1]["type"] == "EVENT_REJECT"


def test_c18_customer_can_pass_through_a_section_twice():
    from pyqsys.node.pqs_nt_section_edge import SectionEdge
    from pyqsys.pqs_customer import Customer
    section = SectionEdge("SECTION", stat_indicator=True)
    routed = []  # destination index chosen at each pass: 0 = inside, 1 = after the section
    section.set_environment(lambda *a, **k: None,
                            lambda time, node, cust, index=0, **k: routed.append(index))
    c = Customer(1)
    for t in (1.0, 3.0, 10.0, 14.0):  # enter, exit, enter again, exit again
        section.event_enter(c, t)
    assert routed == [0, 1, 0, 1]
    _, times = section.get_metrics("Basic")
    assert [row[1] for row in times[1:]] == [2.0, 4.0]  # time spent in each pass


# --- R1-R3: every random draw comes from a seeded generator --------------------
# (conftest.py also checks, around every test, that the global generators of
# Python and numpy are never used.)

def _siro_run(seed):
    qs = QueueSystem()
    q = make_queue(4, seed=seed, disc=Discipline.SIRO)
    qs.add_queue(q, None)
    qs.add_generator(make_generator(3, seed=1), q)
    spy = ExitSpy(q)
    qs.run(500)
    return [c.UUID for _, c, _, _ in spy.records]  # order in which customers left


def test_r1_siro_is_reproducible_with_a_seed():
    assert _siro_run(5) == _siro_run(5)
    assert _siro_run(5) != _siro_run(6)


def test_r1_siro_does_not_change_the_service_times():
    """The selection has its own stream: service times depend only on the seed."""
    def service_times(disc):
        qs = QueueSystem()
        q = make_queue(4, seed=5, disc=disc)
        qs.add_queue(q, None)
        qs.add_generator(make_generator(3, seed=1), q)
        spy = ExitSpy(q)
        qs.run(300)
        return {c.UUID: c.processing_time for _, c, _, _ in spy.records}
    siro, fifo = service_times(Discipline.SIRO), service_times(Discipline.FIFO)
    common = siro.keys() & fifo.keys()  # customers that left in both runs
    assert len(common) > 250
    assert all(siro[k] == fifo[k] for k in common)


def _split_run(seed):
    from pyqsys.node.pqs_flow_splitter import FlowSplitter
    qs = QueueSystem()
    qa, qb = make_queue(10, seed=2, name="A"), make_queue(10, seed=3, name="B")
    split = FlowSplitter("SPLIT", [0.5, 0.5], seed=seed)
    qs.add_queue(qa, None)
    qs.add_queue(qb, None)
    qs.add_flow_splitter(split, [qa, qb])
    qs.add_generator(make_generator(2, seed=1), split)
    qs.run(500)
    return summary(qa)["served"], summary(qb)["served"]


def test_r2_seeded_splitter_is_reproducible():
    assert _split_run(7) == _split_run(7)
    assert _split_run(7) != _split_run(8)


def _closed_run(seed):
    from pyqsys.node.pqs_flow_splitter import FlowSplitter
    qs = QueueSystem(seed=seed)
    qa, qb = make_queue(5, seed=2, name="A"), make_queue(5, seed=3, name="B")
    sa = FlowSplitter("SA", [0.5, 0.5], seed=4)
    qs.add_queue(qa, sa)
    qs.add_queue(qb, qa)
    qs.add_flow_splitter(sa, [qa, qb])
    spy_a, spy_b = ExitSpy(qa), ExitSpy(qb)
    qs.run_CQN(6, 20.0)
    return [c.UUID for _, c, _, _ in spy_a.records + spy_b.records]


def test_r3_closed_network_start_is_reproducible():
    assert _closed_run(1) == _closed_run(1)
    assert _closed_run(1) != _closed_run(2)


# --- C9: waiting_room_capacity: None = unlimited, 0 = no waiting room ----------

def _arrivals_to_one_server_queue(waiting_room, arrival_times, service=10.0):
    """Feed customers at the given times to a 1-server queue whose service always
    takes much longer than the test; return how many were rejected."""
    from pyqsys.pqs_customer import Customer
    from pyqsys.node.pqs_queue import Queue
    q = Queue("Q", waiting_room_capacity=waiting_room, stat_indicator=True,
              service_process=Distribution.Ek,
              distribution_param={"scale": service / 1000, "shape": 1000, "seed": 1})
    rejected, scheduled = [], []
    q.set_environment(lambda ev, node, c, t, *a: scheduled.append((ev, c, t)),
                      lambda *a, **k: None)
    for i, t in enumerate(arrival_times):
        c = Customer(i)
        q.event_enter(c, t)
        for ev, cust, t2 in list(scheduled):  # run the immediate START events
            if ev == "EVENT_START_PROC":
                q.event_start(cust, t2)
            elif ev == "EVENT_REJECT_ENTER":
                rejected.append(cust.UUID)
        scheduled.clear()
    return rejected


def test_c9_none_means_unlimited():
    assert _arrivals_to_one_server_queue(None, [0.0, 0.1, 0.2, 0.3, 0.4]) == []
    assert make_queue(1).waiting_room_capacity is None  # the default


def test_c9_zero_means_no_waiting_room():
    # customer 0 is served; everyone arriving while it is in service is rejected
    assert _arrivals_to_one_server_queue(0, [0.0, 0.1, 0.2]) == [1, 2]


def test_c9_zero_still_accepts_when_a_server_is_free():
    assert _arrivals_to_one_server_queue(0, [0.0]) == []


def test_c9_positive_capacity_limits_the_waiting_customers():
    # 1 in service + 2 waiting, then rejections
    assert _arrivals_to_one_server_queue(2, [0.0, 0.1, 0.2, 0.3, 0.4]) == [3, 4]


@pytest.mark.parametrize("value, exc", [(-1, ValueError), (1.5, TypeError), ("3", TypeError), (True, TypeError)])
def test_c9_invalid_capacity(value, exc):
    from pyqsys.node.pqs_queue import Queue
    with pytest.raises(exc):
        Queue("Q", waiting_room_capacity=value, distribution_param={"scale": 1.0})
    with pytest.raises(exc):
        PSQueue("PS", waiting_room_capacity=value, distribution_param={"scale": 1.0})


# --- E1-E4: no more silent failures ----------------------------------------------

def test_e2_load_file_reports_a_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        QueueSystem().load_file(str(tmp_path / "missing.pqs"))


def test_e4_unknown_event_type_is_an_error():
    qs = QueueSystem()
    q = make_queue(1)
    qs.add_queue(q)
    qs.add_generator(make_generator(1), q)
    qs.scheduler.schedule("EVENT_TYPO", q, None, 0.0)
    with pytest.raises(ValueError, match="Unknown event type 'EVENT_TYPO'"):
        qs.run(5)


def test_queue_rejects_a_discipline_it_cannot_serve():
    """A queue with discipline.PS used to lose every customer that had to wait."""
    from pyqsys.node.pqs_queue import Queue
    with pytest.raises(ValueError, match="Use PSQueue"):
        Queue("Q", service_discipline=Discipline.PS, distribution_param={"scale": 1.0})


def test_e3_errors_explain_what_is_wrong():
    from pyqsys.node.pqs_flow_splitter import FlowSplitter
    qs = QueueSystem()
    not_added = make_queue(1, name="LATER")
    with pytest.raises(ValueError, match="'LATER' must be added to the network"):
        qs.add_flow_splitter(FlowSplitter("S", [1.0]), [not_added])
    with pytest.raises(TypeError, match="expected a queue node, got str"):
        qs.add_queue("Q1")
    with pytest.raises(ValueError, match="add up to"):
        FlowSplitter("S", [0.7, 0.6])
    with pytest.raises(TypeError, match="customer_number must be an int"):
        qs.run(10.0)


def test_run_cqn_accepts_an_integer_horizon():
    qs = QueueSystem(seed=1)
    q = make_queue(1)
    qs.add_queue(q, q)
    qs.run_CQN(2, 10)  # used to require 10.0


# --- the "interrupted" flag must not follow a customer to the next node ------------

@pytest.mark.parametrize("interruption", ["preemption", "breakdown"])
def test_an_interrupted_customer_is_measured_normally_at_the_next_node(interruption):
    """A Queue marks a customer it interrupts (preemption, or a breakdown of its
    server) so that its own statistics count the whole demand as service. The
    mark used to stay on the customer: a PSQueue further on then took the
    customer's service there as the demand and the rest as waiting. With 50
    places, the PSQueue admits everyone at once: every wait there must be 0."""
    from pyqsys import Generator, Queue
    qs = QueueSystem()
    after = PSQueue("AFTER", server_capacity=50, stat_indicator=True,
                    distribution_param={"scale": 0.5, "seed": 9})
    qs.add_ps_queue(after)
    if interruption == "preemption":
        first = Queue("FIRST", service_discipline=Discipline.PRIO_PREEMPTIVE, stat_indicator=True,
                      distribution_param={"scale": 1, "seed": 5})
    else:
        first = Queue("FIRST", stat_indicator=True, distribution_param={"scale": 1, "seed": 5},
                      breakdown_param={"scale": 5, "seed": 6}, repair_param={"scale": 0.5, "seed": 7})
    qs.add_queue(first, after)
    for priority, rate in enumerate((0.3, 0.4)):
        qs.add_generator(Generator("G%d" % priority, priority=priority,
                                   distribution_param={"scale": 1 / rate, "seed": 30 + priority}), first)
    spy = ExitSpy(after)
    qs.run(until=2000)
    kinds = {"preemption": "EVENT_PREEMPT", "breakdown": "EVENT_INTERRUPTED"}
    hit = [c for _, c, _, _ in spy.records if any(e["type"] == kinds[interruption] for e in c.events)]
    assert len(hit) > 20                                   # interruptions did happen
    rows = after.get_metrics("Basic")[1][1:]
    assert len(rows) > 500 and all(row[1] == 0 for row in rows)


def test_a_discipline_without_a_picking_rule_is_an_error_not_a_lost_customer():
    """A finished service used to end event_end early when no next customer was
    chosen: the finished customer was never sent on, silently. A discipline that
    the picker does not know is now an explicit error."""
    q = make_queue(1)
    qs = QueueSystem()
    qs.add_queue(q, None)
    qs.add_generator(make_generator(3), q)          # overloaded: someone is waiting
    q.service_discipline = "NO_SUCH_RULE"            # as if a discipline had no rule
    with pytest.raises(RuntimeError, match="no rule to choose the next customer"):
        qs.run(50)
