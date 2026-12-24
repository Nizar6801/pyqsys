"""MultiQueue, phase 3: server rules (lines, exclusive / preferred priorities)
and the PRIO discipline."""
import pytest

import theory
from helpers import assert_close, make_generator
from pyqsys import Discipline, Distribution, Generator, MultiQueue, QueueSystem
from pyqsys.pqs_customer import Customer


# --- driving the node by hand ----------------------------------------------------------

def bare(**kwargs):
    """A MultiQueue outside any network: every service lasts 10, the events
    it schedules are kept in `scheduled` instead of being run."""
    kwargs.setdefault("service_process", Distribution.D)
    kwargs.setdefault("distribution_param", {"value": 10})
    mq = MultiQueue("MQ", **kwargs)
    mq.scheduled = []

    def schedule(*event):
        mq.scheduled.append(event)
        if event[0] == "EVENT_START_PROC":           # a start happens at once
            mq.event_start(event[2], event[3])

    mq.set_environment(schedule, lambda *a, **k: None)
    return mq


def arrive(mq, priority, time=0.0, number=[0]):
    number[0] += 1
    c = Customer(number[0], priority=priority)
    mq.event_enter(c, time)
    return c


def server_of(c):
    return getattr(c, "_mq_server", None)


def test_free_server_order_exclusive_preferred_general():
    """Servers: 0 general, 1 preferring priority 0, 2 exclusive to priority 0."""
    rules = [{}, {"priorities": [0], "mode": "preferred"}, {"priorities": [0], "mode": "exclusive"}]
    mq = bare(servers=3, server_rules=rules)
    assert server_of(arrive(mq, 0)) == 2              # exclusive first
    assert server_of(arrive(mq, 0)) == 1              # then preferred
    assert server_of(arrive(mq, 0)) == 0              # then general
    mq = bare(servers=3, server_rules=rules)
    assert server_of(arrive(mq, 1)) == 0              # general before a server preferring others
    assert server_of(arrive(mq, 1)) == 1              # the preferring server, not the exclusive one
    assert server_of(arrive(mq, 1)) is None           # server 2 never serves priority 1


def test_an_exclusive_server_looks_inside_the_line():
    """Priority-0 customer third in line: the exclusive server takes it."""
    mq = bare(servers=2, server_rules=[{}, {"priorities": [0], "mode": "exclusive"}])
    first = arrive(mq, 0)                             # exclusive server 1
    arrive(mq, 1)                                     # general server 0
    waiting = [arrive(mq, 1, 1.0), arrive(mq, 1, 2.0), arrive(mq, 0, 3.0)]
    assert server_of(first) == 1 and [server_of(c) for c in waiting] == [None] * 3
    mq.event_end(first, 10.0)
    assert server_of(waiting[2]) == 1                 # the third one
    assert mq.lines[0] == waiting[:2]


def test_a_preferred_server_serves_its_priority_first():
    mq = bare(servers=1, server_rules=[{"priorities": [0], "mode": "preferred"}])
    first = arrive(mq, 1)
    late_vip = [arrive(mq, 1, 1.0), arrive(mq, 0, 2.0)]
    mq.event_end(first, 10.0)
    assert server_of(late_vip[1]) == 0                # priority 0 although it came later
    mq.event_end(late_vip[1], 20.0)
    assert server_of(late_vip[0]) == 0                # then the others


def test_prio_discipline_takes_the_best_priority():
    mq = bare(servers=1, service_discipline=Discipline.PRIO)
    first = arrive(mq, 2)
    later = [arrive(mq, 2, 1.0), arrive(mq, 1, 2.0), arrive(mq, 0, 3.0), arrive(mq, 0, 4.0)]
    mq.event_end(first, 10.0)
    assert server_of(later[2]) == 0                   # priority 0, joined first among the 0s
    mq.event_end(later[2], 20.0)
    assert server_of(later[3]) == 0
    mq.event_end(later[3], 30.0)
    assert server_of(later[1]) == 0                   # then priority 1


def test_fifo_with_rules_keeps_line_time_order():
    """FIFO: a general server ignores priorities, earliest line time first."""
    mq = bare(lines=2, servers=1, routing="random", seed=1)
    first = arrive(mq, 0)
    later = [arrive(mq, 5, 1.0), arrive(mq, 0, 2.0)]
    mq.event_end(first, 10.0)
    assert server_of(later[0]) == 0


def test_servers_fixed_to_lines():
    """Servers 0-1 take line 0, server 2 line 1: a free server of the other
    line does not help."""
    mq = bare(lines=2, servers=3, routing="random", seed=4,
              server_rules=[{"lines": [0]}, {"lines": [0]}, {"lines": [1]}])
    placed = [arrive(mq, 0) for _ in range(12)]
    for c in placed:
        server = server_of(c)
        if server is not None:
            assert server in ({0, 1} if c._mq_line == 0 else {2})
    assert sum(1 for c in placed if server_of(c) is not None) == 3
    first_on_0 = next(c for c in placed if server_of(c) == 0)
    mq.event_end(first_on_0, 10.0)
    taken = next(c for c in placed if c is not first_on_0 and server_of(c) == 0)
    assert taken._mq_line == 0                        # server 0 only takes line 0


def test_routing_skips_lines_without_an_eligible_server():
    """Line 1 is served only by a server exclusive to priority 0."""
    mq = bare(lines=2, servers=2, routing="jsq", seed=1,
              server_rules=[{"lines": [0]}, {"lines": [1], "priorities": [0], "mode": "exclusive"}])
    assert mq.lines_for(0) == [0, 1] and mq.lines_for(1) == [0]
    for _ in range(5):
        assert arrive(mq, 1)._mq_line == 0


def test_a_priority_with_no_server_is_rejected():
    mq = bare(servers=1, server_rules=[{"priorities": [0], "mode": "exclusive"}])
    c = arrive(mq, 3)
    assert mq.scheduled[-1][0] == "EVENT_REJECT_ENTER" and c._mq_reject == "line_full"


def test_jiq_picks_the_line_whose_server_is_free():
    mq = bare(lines=3, servers=3, routing="jiq", seed=2,
              server_rules=[{"lines": [0]}, {"lines": [1]}, {"lines": [2]}])
    lines = [arrive(mq, 0)._mq_line for _ in range(3)]
    assert sorted(lines) == [0, 1, 2]                 # each new customer finds the idle line


def test_capacities_with_fixed_servers():
    """Line 0 has room for 1 waiting customer; when its server is busy and
    it is full, the customer goes elsewhere, never past the capacity."""
    mq = bare(lines=2, servers=2, routing="jsq", seed=3, waiting_room_capacity=[1, 0],
              server_rules=[{"lines": [0]}, {"lines": [1]}])
    customers = [arrive(mq, 0) for _ in range(4)]
    assert [c._mq_line if getattr(c, "_mq_reject", None) is None else "rejected"
            for c in customers].count("rejected") == 1
    assert len(mq.lines[0]) == 1 and len(mq.lines[1]) == 0


# --- validation ------------------------------------------------------------------------

@pytest.mark.parametrize("rules, error, message", [
    ([{}], ValueError, "server_rules has 1 entries, but there are 2 servers"),
    ({}, TypeError, "server_rules must be a list"),
    ([{}, "x"], TypeError, "a server rule must be a dict"),
    ([{}, {"line": [0]}], ValueError, "unknown key"),
    ([{}, {"priorities": [0]}], ValueError, "'priorities' and 'mode' go together"),
    ([{}, {"mode": "exclusive"}], ValueError, "'priorities' and 'mode' go together"),
    ([{}, {"priorities": [0], "mode": "only"}], ValueError, "unknown mode 'only'"),
    ([{}, {"priorities": [], "mode": "exclusive"}], ValueError, "non-empty list of whole numbers"),
    ([{}, {"priorities": 0, "mode": "exclusive"}], ValueError, "non-empty list of whole numbers"),
    ([{}, {"lines": [2]}], ValueError, "line numbers 0..1"),
    ([{"lines": [0]}, {"lines": [0]}], ValueError, r"no server takes customers from line\(s\) 1"),
])
def test_rule_validation(rules, error, message):
    with pytest.raises(error, match=message):
        MultiQueue("MQ", lines=2, servers=2, server_rules=rules, distribution_param={"scale": 1})


# --- against theory ----------------------------------------------------------------------

def priority_system(lams, until, **kwargs):
    """One generator per priority (0 first) -> MultiQueue -> exit."""
    kwargs.setdefault("distribution_param", {"scale": 1, "seed": 5})
    qs = QueueSystem()
    mq = MultiQueue("MQ", seed=3, stat_indicator=True, **kwargs)
    qs.add_multi_queue(mq)
    for p, lam in enumerate(lams):
        qs.add_generator(Generator("G%d" % p, distribution_param={"scale": 1 / lam, "seed": 10 + p},
                                   priority=p), mq)
    qs.run(until=until)
    return qs.summary(warmup=500)["MQ"]


@pytest.mark.slow
def test_fixed_servers_and_random_routing_give_independent_mm1():
    rules = [{"lines": [i]} for i in range(3)]
    s = priority_system([2.4], 40_000, lines=3, servers=3, routing="random", server_rules=rules,
                        distribution_param=[{"scale": 1, "seed": 5 + i} for i in range(3)])
    th = theory.mm1(0.8, 1)
    for line in s["lines"]:
        assert_close(line["W"], th["W"], 0.07, "line W")
    assert_close(s["W"], th["W"], 0.05, "W")


def two_lines_overflow(lam, mu, K):
    """Two lines, one server each, at most K customers per line; random routing
    among the lines that are not full (a full line is never chosen, so a
    customer only goes to the other one), rejection when both are full.
    Exact (L per line, blocking probability) from the Markov chain."""
    import numpy as np
    states = [(a, b) for a in range(K + 1) for b in range(K + 1)]
    index = {st: i for i, st in enumerate(states)}
    Q = np.zeros((len(states), len(states)))
    for (a, b), i in index.items():
        open_lines = [x for x, n in ((0, a), (1, b)) if n < K]
        for x in open_lines:
            target = (a + 1, b) if x == 0 else (a, b + 1)
            Q[i, index[target]] += lam / len(open_lines)
        if a:
            Q[i, index[(a - 1, b)]] += mu
        if b:
            Q[i, index[(a, b - 1)]] += mu
        Q[i, i] = -Q[i].sum()
    A = np.vstack([Q.T, np.ones(len(states))])
    pi = np.linalg.lstsq(A, np.r_[np.zeros(len(states)), 1.0], rcond=None)[0]
    L = sum(p * a for (a, b), p in zip(states, pi))
    return {"L": L, "P_block": pi[index[(K, K)]]}


@pytest.mark.slow
def test_fixed_servers_with_capacity_overflow_to_the_other_line():
    """Random routing never picks a full line: the lines are not independent
    M/M/1/K, the overflow goes to the other one."""
    rules = [{"lines": [i]} for i in range(2)]
    s = priority_system([1.8], 40_000, lines=2, servers=2, routing="random", server_rules=rules,
                        waiting_room_capacity=2)
    th = two_lines_overflow(1.8, 1, 3)
    for line in s["lines"]:
        assert_close(line["L"], th["L"], 0.04, "line L")
    assert_close(s["blocking_probability"], th["P_block"], 0.08, "P(block)")
    assert th["P_block"] < 0.7 * theory.mm1k(0.9, 1, 3)["P_block"]     # far less than independent lines


@pytest.mark.slow
def test_prio_on_one_server_gives_cobham():
    lams = [0.3, 0.5]
    s = priority_system(lams, 60_000, service_discipline=Discipline.PRIO)
    expected = theory.mm1_priority(lams, 1, preemptive=False)
    for p, w in enumerate(expected):
        assert_close(s["by_priority"][p]["W"], w, 0.05, "priority %d W" % p)
        assert_close(s["by_priority"][p]["throughput"], lams[p], 0.03, "priority %d throughput" % p)


@pytest.mark.slow
def test_exclusive_servers_split_into_independent_mmc():
    """Servers 0-1 only for priority 0, 2-3 only for priority 1, one shared
    line: each priority sees its own M/M/2."""
    rules = [{"priorities": [0], "mode": "exclusive"}] * 2 + \
        [{"priorities": [1], "mode": "exclusive"}] * 2
    s = priority_system([1.2, 1.6], 40_000, servers=4, server_rules=rules)
    for p, lam in enumerate([1.2, 1.6]):
        assert_close(s["by_priority"][p]["W"], theory.mmc(lam, 1, 2)["W"], 0.05, "priority %d" % p)
    used = s["server_utilization"]
    assert_close(sum(used[:2]), 1.2, 0.03, "priority-0 servers")
    assert_close(sum(used[2:]), 1.6, 0.03, "priority-1 servers")


@pytest.mark.slow
def test_preferred_servers_lie_between_general_and_exclusive():
    """4 servers, priority 0 (rate 1) and 1 (rate 1.2). Two servers reserved
    for priority 0: exclusive keeps them idle for it (best for 0, worst for 1),
    preferred lends them to 1 when no 0 waits. (With heavier priority-1
    traffic, exclusive can even hurt priority 0: the general servers it also
    uses are swamped.)"""
    def run(mode):
        rules = None if mode is None else \
            [{"priorities": [0], "mode": mode}] * 2 + [{}, {}]
        return priority_system([1.0, 1.2], 30_000, servers=4, server_rules=rules)["by_priority"]

    general, preferred, exclusive = run(None), run("preferred"), run("exclusive")
    assert exclusive[0]["Wq"] < preferred[0]["Wq"] < general[0]["Wq"]
    assert general[1]["Wq"] < preferred[1]["Wq"] < exclusive[1]["Wq"]


def test_by_priority_summary():
    s = priority_system([0.5, 0.5], 2000, servers=2, service_discipline=Discipline.PRIO,
                        waiting_room_capacity=1)
    assert set(s["by_priority"]) == {0, 1}
    for p in (0, 1):
        b = s["by_priority"][p]
        assert b["departures"] > 500 and b["customers_measured"] > 500
        assert 0 <= b["waiting_probability"] <= 1 and b["W"] > b["Wq"]
    assert sum(b["rejected"] for b in s["by_priority"].values()) == s["rejected"]
    assert s["by_priority"][0]["Wq"] < s["by_priority"][1]["Wq"]


def test_server_rules_in_a_pqs_file():
    text = ('<B@MultiQueue>:\n    id: 1\n    name: "bank"\n    lines: 2\n    servers: 3\n'
            '    service_discipline: "PRIO"\n'
            '    server_rules: [{"priorities": [0], "mode": "exclusive"}, {"lines": [0]}, {"lines": [1]}]\n'
            '    distribution_param: {"scale": 1, "seed": 1}\n    stat_indicator: True\n'
            '<V@Generator>:\n    id: "v"\n    name: "vip"\n    priority: 0\n'
            '    distribution_param: {"scale": 2, "seed": 4}\n'
            '<G@Generator>:\n    id: "g"\n    name: "gen"\n    priority: 1\n'
            '    distribution_param: {"scale": 1, "seed": 5}\n'
            '<Network>:\n    B:\n    V:\n        destination: 1\n    G:\n        destination: 1\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=1000)
    s = qs.summary()["bank"]
    assert s["by_priority"][0]["departures"] > 200 and s["by_priority"][1]["departures"] > 500
