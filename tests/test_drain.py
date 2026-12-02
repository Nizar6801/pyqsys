"""run(..., drain=True): stop creating customers, let those in the system finish."""
import pytest

from helpers import ExitSpy, make_generator, make_queue
from pyqsys import FlowSplitter, QueueSystem


def mm1(lam=3.5, mu=4):
    qs = QueueSystem()
    q = make_queue(mu)
    qs.add_queue(q)
    qs.add_generator(make_generator(lam), q)
    return qs, q


def in_system(q):
    return len(q.list_waiting_customers) + len(q.list_customers_benning_served)


def test_every_generated_customer_leaves():
    qs, q = mm1()
    spy = ExitSpy(q)
    qs.run(1000, drain=True)
    assert len(spy.records) == 1000
    assert in_system(q) == 0
    assert qs.scheduler.get_event_count() == 0        # no new customer was created
    assert qs.summary()["Q"]["departures"] == 1000


def test_without_drain_some_customers_are_left_inside():
    qs, q = mm1()
    spy = ExitSpy(q)
    qs.run(1000)
    assert len(spy.records) < 1000


def test_drain_after_a_time_limit():
    qs, q = mm1()
    qs.run(until=300, drain=True)
    arrivals = [t for t, kind in q.metrics_2.event_log if kind == "in"]
    assert max(arrivals) <= 300                       # nobody arrives after the limit
    assert in_system(q) == 0
    assert qs.end_time >= 300


def test_drain_only_adds_to_the_run():
    """Cut at the original end, a drained run gives exactly the same summary."""
    plain, _ = mm1()
    plain.run(until=300)
    drained, _ = mm1()
    drained.run(until=300, drain=True)
    q_plain, q_drained = plain.summary()["Q"], drained.summary()["Q"]
    cut = drained.queue_network.queue_network[0][1].summary(end_time=300)
    assert {k: v for k, v in cut.items()} == q_plain
    assert q_drained["departures"] > q_plain["departures"]


def test_drain_through_a_network():
    qs = QueueSystem()
    a, b, c = make_queue(6, seed=2, name="A"), make_queue(6, seed=3, name="B"), make_queue(9, seed=4, name="C")
    split = FlowSplitter("S", [0.5, 0.5], seed=5)
    qs.add_queue(c)
    qs.add_queue(a, c)
    qs.add_queue(b, c)
    qs.add_flow_splitter(split, [a, b])
    qs.add_generator(make_generator(5), split)
    spy = ExitSpy(c)
    qs.run(2000, drain=True)
    assert len(spy.records) == 2000                   # all of them went through to the end
    assert all(in_system(q) == 0 for q in (a, b, c))


def test_listeners_see_the_drain():
    qs, q = mm1()
    seen = []
    qs.add_listener(seen.append)
    qs.run(until=40, drain=True)
    after = [e for e in seen if e.time > 40]
    assert after                                       # the drain was reported ...
    assert all(e.type != "EVENT_GENERATE" for e in after)   # ... with no new customer
    assert after[-1].time == qs.end_time


def test_stop_ends_a_drain_early():
    qs, q = mm1(lam=3.9)                               # a long queue at the limit
    qs.add_listener(lambda e: qs.stop() if e.time > 40 else None,
                    event_types=["EVENT_END_PROC"])
    qs.run(until=40, drain=True)
    assert in_system(q) > 0                            # customers were still inside
    assert qs.end_time > 40
