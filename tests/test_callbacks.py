"""Live callbacks: QueueSystem.add_listener(), remove_listener(), stop()."""
from collections import Counter

import pytest

from helpers import ExitSpy, make_generator, make_queue, summary
from pyqsys import Discipline, Generator, Queue, QueueSystem, SimulationEvent, SubNetwork


def mm1(**queue_kwargs):
    qs = QueueSystem()
    q = make_queue(4, **queue_kwargs)
    qs.add_queue(q)
    qs.add_generator(make_generator(2), q)
    return qs, q


def test_listener_sees_every_event_in_time_order():
    qs, q = mm1()
    seen = []
    qs.add_listener(seen.append)
    qs.run(500)
    assert all(isinstance(e, SimulationEvent) for e in seen)
    assert [e.time for e in seen] == sorted(e.time for e in seen)
    counts = Counter(e.type for e in seen)
    s = summary(q)
    assert counts["EVENT_GENERATE"] == 500
    assert counts["EVENT_END_PROC"] == s["served"]
    assert counts["EVENT_START_PROC"] >= s["served"]
    ends = [e for e in seen if e.type == "EVENT_END_PROC"]
    assert all(e.node is q and e.customer is not None for e in ends)


def test_event_type_filter_and_remove_listener():
    qs, q = mm1()
    ends, everything = [], []
    qs.add_listener(ends.append, event_types=["EVENT_END_PROC"])
    listener = qs.add_listener(everything.append)   # keep it to remove it later
    qs.run(100)
    assert {e.type for e in ends} == {"EVENT_END_PROC"}
    n = len(everything)
    qs.remove_listener(listener)
    qs.run(50)
    assert len(everything) == n          # no longer called
    assert len(ends) > 0


def test_stop_from_a_callback():
    """Stop the first time the queue holds 5 customers."""
    qs, q = mm1(servers=1)

    def watch(event):
        if len(q.list_waiting_customers) + len(q.list_customers_benning_served) >= 5:
            qs.stop()

    qs.add_listener(watch, event_types=["EVENT_ENTER_QUEUE"])
    qs.run(until=100_000)
    assert len(q.list_waiting_customers) + len(q.list_customers_benning_served) >= 5
    assert qs.end_time < 100_000
    assert qs.end_time == qs.scheduler.get_current_time()


def test_interrupted_services_are_not_reported():
    qs = QueueSystem()
    q = Queue("Q", service_discipline=Discipline.PRIO_PREEMPTIVE, stat_indicator=True,
              distribution_param={"scale": 0.25, "seed": 1})
    qs.add_queue(q)
    for prio, seed in ((0, 2), (1, 3)):
        qs.add_generator(Generator("G%d" % prio, distribution_param={"scale": 0.6, "seed": seed},
                                   priority=prio), q)
    spy = ExitSpy(q)
    ends = []
    qs.add_listener(ends.append, event_types=["EVENT_END_PROC"])
    qs.run(until=500)
    preempted = [c for _, c, _, _ in spy.records if any(e["type"] == "EVENT_PREEMPT" for e in c.events)]
    assert preempted                                  # preemptions did happen
    assert len(ends) == len(spy.records)              # one end per departure, no stale ones


def test_sub_network_events_name_the_inner_node():
    qs = QueueSystem()
    inner = make_queue(4, name="INNER")
    station = SubNetwork("STATION")
    station.add_queue(inner)
    qs.add_sub_network(station)
    qs.add_generator(make_generator(2), station)
    nodes = set()
    qs.add_listener(lambda e: nodes.add(e.node.get_queue_name()),
                    event_types=["EVENT_START_PROC", "EVENT_END_PROC"])
    qs.run(200)
    assert nodes == {"INNER"}


def test_errors_in_a_callback_are_not_hidden():
    qs, q = mm1()

    def broken(event):
        raise RuntimeError("bug in my callback")

    qs.add_listener(broken)
    with pytest.raises(RuntimeError, match="bug in my callback"):
        qs.run(10)


def test_listeners_do_not_change_the_results():
    plain, q1 = mm1()
    plain.run(2000)
    watched, q2 = mm1()
    watched.add_listener(lambda e: None)
    watched.run(2000)
    assert summary(q1) == summary(q2)
