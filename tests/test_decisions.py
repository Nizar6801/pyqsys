"""Comparing designs, running to
a precision, the utilization of each server, and time-of-day profiles."""
import math

import pytest

import theory
from helpers import make_generator, make_queue
from pyqsys import (Distribution, Generator, Queue, QueueSystem, compare, profile, replicate,
                    replicate_to_precision)


def mm1_model(mu, lam=0.8):
    def model(seeds):
        qs = QueueSystem()
        g = Generator("G", distribution_param={"scale": 1 / lam, "seed": seeds.next()})
        q = Queue("Q", distribution_param={"scale": 1 / mu, "seed": seeds.next()},
                  stat_indicator=True)
        qs.add_queue(q)
        qs.add_generator(g, q)
        return qs
    return model


# --- S7: comparing two designs ----------------------------------------------------

@pytest.mark.slow
def test_compare_finds_the_exact_difference_with_a_narrow_interval():
    """Two close designs: M/M/1 with mu = 1 against mu = 1.05 (lambda = 0.8).
    W goes from 5 to 4. The same customers in both runs make the runs very
    correlated, and the difference much more precise than the two intervals."""
    res = compare(mm1_model(1.0), mm1_model(1.05), replications=10, seed=4,
                  warmup=500, until=20_000)
    d = res["difference"]["Q"]["W"]
    exact = theory.mm1(0.8, 1.05)["W"] - theory.mm1(0.8, 1.0)["W"]
    assert d.low <= exact <= d.high
    a, b = res["A"]["Q"]["W"], res["B"]["Q"]["W"]
    unpaired = math.sqrt(a.half_width ** 2 + b.half_width ** 2)
    assert d.half_width < 0.5 * unpaired
    assert d.high < 0                            # B is better, without doubt
    assert res["difference"]["(network)"]["W"].mean == pytest.approx(d.mean, rel=0.01)


def test_compare_uses_the_same_seeds_for_both_designs():
    """The same model on both sides: every difference is exactly 0."""
    res = compare(mm1_model(1.0), mm1_model(1.0), replications=3, seed=1, until=500)
    for key in ("W", "L", "Wq_p90", "throughput"):
        assert res["difference"]["Q"][key].mean == 0
        assert res["difference"]["Q"][key].half_width == 0


def test_compare_results_match_replicate():
    res = compare(mm1_model(1.0), mm1_model(2.0), replications=3, seed=7, until=300)
    alone = replicate(mm1_model(2.0), replications=3, seed=7, until=300)
    assert res["B"]["Q"]["W"].values == alone["Q"]["W"].values


# --- S8: run until precise enough ----------------------------------------------------

def test_replicate_to_precision_stops_at_the_target():
    res = replicate_to_precision(mm1_model(1.25), "Q", "W", relative=0.05,
                                 seed=2, warmup=100, until=2000)
    e = res["Q"]["W"]
    assert res["precision_reached"] and e.half_width <= 0.05 * e.mean
    n = res["replications"]
    assert n >= 10
    if n > 10:                                   # one replication fewer was not enough
        fewer = replicate(mm1_model(1.25), replications=n - 1, seed=2, warmup=100, until=2000)
        assert fewer["Q"]["W"].half_width > 0.05 * fewer["Q"]["W"].mean
    same = replicate(mm1_model(1.25), replications=n, seed=2, warmup=100, until=2000)
    assert same["Q"]["W"].values == e.values     # the same runs as replicate()


def test_replicate_to_precision_reports_when_it_gives_up():
    res = replicate_to_precision(mm1_model(1.0), "Q", "W", relative=0.0001,
                                 min_replications=3, max_replications=4, seed=1, until=300)
    assert res["replications"] == 4 and res["precision_reached"] is False


def test_replicate_to_precision_absolute_and_network():
    res = replicate_to_precision(mm1_model(1.25), "(network)", "W", absolute=0.3,
                                 seed=3, warmup=100, until=2000)
    assert res["(network)"]["W"].half_width <= 0.3


@pytest.mark.parametrize("kwargs, message", [
    (dict(relative=None), "relative > 0 or absolute"),
    (dict(absolute=-1), "absolute must be > 0"),
    (dict(min_replications=1), "min_replications"),
    (dict(min_replications=20, max_replications=10), "max_replications must be"),
])
def test_replicate_to_precision_validation(kwargs, message):
    with pytest.raises(ValueError, match=message):
        replicate_to_precision(mm1_model(1.0), "Q", until=10, **kwargs)


def test_replicate_to_precision_unknown_node():
    with pytest.raises(ValueError, match="no results for node 'NOPE'"):
        replicate_to_precision(mm1_model(1.0), "NOPE", min_replications=2, until=50)


# --- S9: utilization of each server ---------------------------------------------------

@pytest.mark.slow
def test_ordered_entry_matches_erlang_b():
    """M/M/4/4: server k carries a (B(k-1) - B(k))."""
    lam, mu, c = 3.0, 1.0, 4
    qs = QueueSystem()
    q = make_queue(mu, servers=c, waiting_room=0)
    qs.add_queue(q)
    qs.add_generator(make_generator(lam), q)
    qs.run(until=30_000)
    s = qs.summary(warmup=200)["Q"]
    exact = theory.ordered_entry_utilization(lam, mu, c)
    for k in range(c):
        assert s["server_utilization"][k] == pytest.approx(exact[k], rel=0.03), k
    assert sum(s["server_utilization"]) / c == pytest.approx(s["utilization"], rel=1e-9)


def test_server_utilization_with_preemption_breakdowns_and_blocking():
    """Every server period is closed or counted to the end; the mean of the
    servers is the utilization, whatever happened."""
    qs = QueueSystem()
    q2 = Queue("Q2", server_capacity=2, waiting_room_capacity=1, block_senders=True,
               distribution_param={"scale": 1.5, "seed": 9}, stat_indicator=True,
               breakdown_param={"scale": 20, "seed": 3}, repair_param={"scale": 2, "seed": 4})
    from pyqsys import Discipline
    q1 = Queue("Q1", server_capacity=3, service_discipline=Discipline.PRIO_PREEMPTIVE,
               distribution_param={"scale": 1, "seed": 2}, stat_indicator=True)
    qs.add_queue(q2)
    qs.add_queue(q1, q2)
    for i, lam in enumerate((0.7, 0.7)):
        qs.add_generator(Generator("G%d" % i, distribution_param={"scale": 1 / lam, "seed": 5 + i},
                                   priority=i), q1)
    qs.run(until=3000)
    for name in ("Q1", "Q2"):
        s = qs.summary(warmup=100)[name]
        assert sum(s["server_utilization"]) / len(s["server_utilization"]) == \
            pytest.approx(s["utilization"], rel=1e-9), name
        assert s["server_utilization"] == sorted(s["server_utilization"], reverse=True)


def test_replicate_gives_one_interval_per_server():
    def model(seeds):
        qs = QueueSystem()
        q = Queue("Q", server_capacity=3, distribution_param={"scale": 1, "seed": seeds.next()},
                  stat_indicator=True)
        qs.add_queue(q)
        qs.add_generator(Generator("G", distribution_param={"scale": 0.5, "seed": seeds.next()}), q)
        return qs
    res = replicate(model, replications=3, seed=1, until=500)
    per_server = res["Q"]["server_utilization"]
    assert len(per_server) == 3 and per_server[0].mean > per_server[2].mean


# --- S10: time-of-day profiles -------------------------------------------------------

def busy_day(days, servers=60):
    """Arrivals 2 per hour at night, 10 by day, 4 in the evening; services of
    0.1 hour on plenty of servers (almost M/M/infinity): L follows the rate."""
    qs = QueueSystem()
    q = Queue("Q", server_capacity=servers, distribution_param={"scale": 0.1, "seed": 2},
              stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("G", rate_schedule=[(0, 2), (8, 10), (17, 4)], schedule_period=24,
                               distribution_param={"seed": 1}), q)
    qs.run(until=24 * days)
    return qs


@pytest.mark.slow
def test_profile_follows_the_daily_schedule():
    qs = busy_day(60)
    slots = profile(qs, "Q", period=24, slots=[(0, 8), (8, 17), (17, 24)], skip_periods=1,
                    target_wait=0.01)
    for slot, rate in zip(slots, (2, 10, 4)):
        hours = slot["end"] - slot["start"]
        assert slot["periods"] == 59
        assert slot["arrivals"].low <= rate * hours <= slot["arrivals"].high, slot
        assert slot["L"].mean == pytest.approx(rate * 0.1, rel=0.1)        # L = lambda / mu
        assert slot["W"].mean == pytest.approx(0.1, rel=0.05)             # nobody waits
        assert slot["service_level"].mean == pytest.approx(1.0)


def test_profile_slots_as_a_number_and_validation():
    qs = busy_day(3)
    slots = profile(qs, "Q", period=24, slots=4)
    assert [(s["start"], s["end"]) for s in slots] == [(0, 6), (6, 12), (12, 18), (18, 24)]
    assert slots[0]["periods"] == 3
    with pytest.raises(ValueError, match="at least 2 complete periods"):
        profile(qs, "Q", period=24, slots=4, skip_periods=2)
    with pytest.raises(ValueError, match="0 <= start < end <= period"):
        profile(qs, "Q", period=24, slots=[(20, 26)])
    with pytest.raises(ValueError, match="no node named"):
        profile(qs, "NOPE", period=24, slots=2)


def test_profile_counts_waits_by_arrival_slot():
    """A customer who arrives at the end of a slot and is served in the next one
    counts in the slot where it arrived."""
    qs = QueueSystem()
    q = Queue("Q", service_process=Distribution.D, distribution_param={"value": 3},
              stat_indicator=True)
    qs.add_queue(q)
    # arrivals at 0, 5, 10, ...: each served 3, no wait; slots [0, 5) and [5, 10)
    qs.add_generator(Generator("G", Distribution.D, {"value": 5}), q)
    qs.run(until=100)
    slots = profile(qs, q, period=10, slots=2)
    assert slots[0]["W"].mean == pytest.approx(3) and slots[1]["W"].mean == pytest.approx(3)
    assert slots[0]["arrivals"].mean == 1 and slots[1]["arrivals"].mean == 1


# --- no default run length -----------------------------------------------------------

@pytest.mark.parametrize("call", [
    lambda: replicate(mm1_model(1.0), replications=3),
    lambda: compare(mm1_model(1.0), mm1_model(1.05), replications=3),
    lambda: replicate_to_precision(mm1_model(1.0), "Q"),
])
def test_statistics_need_a_stopping_rule(call):
    # without customer_number or until, every replication would have used the old
    # default of 10 customers, and the intervals would have looked valid
    with pytest.raises(ValueError, match="say when the run stops"):
        call()
