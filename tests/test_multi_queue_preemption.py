"""MultiQueue, phase 5: preemption (PRIO_PREEMPTIVE)."""
import pytest

import theory
from helpers import assert_close
from pyqsys import Discipline, Distribution, Generator, MultiQueue, QueueSystem
from pyqsys.pqs_customer import Customer

PREEMPTIVE = Discipline.PRIO_PREEMPTIVE


# --- driving the node by hand ----------------------------------------------------------

def bare(**kwargs):
    """A MultiQueue outside any network, services of length 10. Starts happen
    at once; ends are kept in `ends` (customer -> planned end time)."""
    kwargs.setdefault("service_process", Distribution.D)
    kwargs.setdefault("distribution_param", {"value": 10})
    kwargs.setdefault("service_discipline", PREEMPTIVE)
    mq = MultiQueue("MQ", **kwargs)
    mq.ends = {}

    def schedule(event_type, node, customer, time, data=None):
        if event_type == "EVENT_START_PROC":
            mq.event_start(customer, time)
        elif event_type == "EVENT_END_PROC":
            mq.ends[customer] = time

    mq.set_environment(schedule, lambda *a, **k: None)
    return mq


def arrive(mq, priority, time, number=[0]):
    number[0] += 1
    c = Customer(number[0], priority=priority)
    mq.event_enter(c, time)
    return c


def types(c):
    return [e["type"] for e in c.events]


def test_a_higher_priority_interrupts_and_the_other_resumes():
    mq = bare()
    low = arrive(mq, 1, 0.0)
    assert mq.ends[low] == 10.0
    high = arrive(mq, 0, 4.0)
    assert high._mq_server == 0 and mq.ends[high] == 14.0
    assert low._mq_server is None and mq.lines[0] == [low] and "EVENT_PREEMPT" in types(low)
    mq.event_end(low, 10.0)                            # the old end: stale, ignored
    assert low in mq.lines[0]
    mq.event_end(high, 14.0)
    assert low._mq_server == 0 and mq.ends[low] == 20.0   # 6 left, resumed at 14
    mq.event_end(low, 20.0)
    assert not mq.lines[0] and not mq._in_service


def test_equal_or_higher_priority_is_not_interrupted():
    mq = bare()
    first = arrive(mq, 1, 0.0)
    same = arrive(mq, 1, 1.0)
    lower = arrive(mq, 2, 2.0)
    assert first._mq_server == 0 and mq.lines[0] == [same, lower]


def test_the_victim_is_the_lowest_priority_then_the_last_started():
    mq = bare(servers=3)
    a = arrive(mq, 1, 0.0)
    b = arrive(mq, 2, 1.0)
    c = arrive(mq, 2, 2.0)
    arrive(mq, 0, 3.0)
    assert c._mq_server is None and a._mq_server is not None and b._mq_server is not None


def test_the_victim_returns_to_the_head_of_its_own_line():
    """Shared pool, 2 lines: the victim from line 1 goes back to the head of
    line 1, ahead of the customers who joined after it."""
    mq = bare(lines=2, servers=1, routing="random", seed=4)
    victim = arrive(mq, 2, 0.0)
    others = [arrive(mq, 2, t) for t in (1.0, 2.0, 3.0)]
    arrive(mq, 0, 4.0)
    line = mq.lines[victim._mq_line]
    assert line[0] is victim
    assert sorted(len(l) for l in mq.lines) == sorted(
        [sum(1 for o in others if o._mq_line == i) + (i == victim._mq_line) for i in range(2)])


def test_only_eligible_servers_are_preempted():
    """Server 1 is exclusive to priority 2: a priority-0 customer cannot
    take it, so it interrupts the customer on server 0 or waits."""
    rules = [{"lines": [0]}, {"priorities": [2], "mode": "exclusive"}]
    mq = bare(servers=2, server_rules=rules)
    on_exclusive = arrive(mq, 2, 0.0)                 # server 1 (exclusive first)
    on_general = arrive(mq, 1, 1.0)                   # server 0
    arrive(mq, 0, 2.0)
    assert on_exclusive._mq_server == 1 and on_general._mq_server is None


def test_preemption_makes_room_in_a_full_line():
    """No waiting room: the high-priority customer still gets in, and the
    interrupted one goes back to the line (capacities limit admissions only)."""
    mq = bare(waiting_room_capacity=0)
    low = arrive(mq, 1, 0.0)
    high = arrive(mq, 0, 1.0)
    assert high._mq_server == 0 and mq.lines[0] == [low]


def test_an_interrupted_start_is_stale():
    """A customer interrupted at the time it starts (its EVENT_START_PROC not
    processed yet): the late start is ignored."""
    mq = MultiQueue("MQ", service_process=Distribution.D, distribution_param={"value": 10},
                    service_discipline=PREEMPTIVE)
    pending = []
    mq.set_environment(lambda *event: pending.append(event), lambda *a, **k: None)
    low = Customer(1, priority=1)
    mq.event_enter(low, 0.0)
    high = Customer(2, priority=0)
    mq.event_enter(high, 0.0)
    for event in [e for e in pending if e[0] == "EVENT_START_PROC"]:
        mq.event_start(event[2], event[3])
    assert "EVENT_START_PROC" not in types(low) and high._end_time == 10.0


# --- in a run ----------------------------------------------------------------------------

def priority_system(lams, until, warmup=500, **kwargs):
    kwargs.setdefault("distribution_param", {"scale": 1, "seed": 5})
    kwargs.setdefault("service_discipline", PREEMPTIVE)
    qs = QueueSystem()
    mq = MultiQueue("MQ", seed=3, stat_indicator=True, **kwargs)
    qs.add_multi_queue(mq)
    for p, lam in enumerate(lams):
        qs.add_generator(Generator("G%d" % p, distribution_param={"scale": 1 / lam, "seed": 10 + p},
                                   priority=p), mq)
    qs.run(until=until)
    return qs.summary(warmup=warmup)["MQ"]


@pytest.mark.slow
def test_one_server_matches_preemptive_priority_theory():
    lams = [0.3, 0.5]
    s = priority_system(lams, 60_000)
    expected = theory.mm1_priority(lams, 1, preemptive=True)
    for p, w in enumerate(expected):
        assert_close(s["by_priority"][p]["W"], w, 0.05, "priority %d W" % p)
    assert_close(s["W"], theory.mm1(0.8, 1)["W"], 0.05, "overall W (work-conserving)")
    assert s["preemptions"] > 1000


@pytest.mark.slow
def test_the_top_priority_ignores_the_others():
    """With preemption and general servers, priority 0 sees an M/M/c of its own."""
    s = priority_system([1.2, 1.4], 40_000, lines=2, servers=3)
    assert_close(s["by_priority"][0]["W"], theory.mmc(1.2, 1, 3)["W"], 0.03, "priority 0 W")


def test_resumed_work_is_counted_once():
    """Deterministic services of 1: every customer's service time in the
    statistics is exactly 1, interrupted or not, and W = Wq + 1."""
    s_run = QueueSystem()
    mq = MultiQueue("MQ", servers=2, service_process=Distribution.D, distribution_param={"value": 1},
                    service_discipline=PREEMPTIVE, stat_indicator=True)
    s_run.add_multi_queue(mq)
    for p, rate in enumerate((0.6, 1.0)):
        s_run.add_generator(Generator("G%d" % p, distribution_param={"scale": 1 / rate, "seed": 20 + p},
                                      priority=p), mq)
    s_run.run(until=3000)
    s = s_run.summary()["MQ"]
    rows = mq.get_metrics("Basic")[1][1:]
    assert s["preemptions"] > 100
    assert all(abs(row[2] - 1.0) < 1e-9 for row in rows)
    for b in s["by_priority"].values():
        assert b["W"] == pytest.approx(b["Wq"] + 1.0)


def test_the_next_node_measures_an_interrupted_customer_normally():
    from pyqsys import PSQueue
    qs = QueueSystem()
    # 50 places in the PS queue: everyone is admitted at once, so a correct
    # measurement gives a wait of exactly 0 there
    after = PSQueue("AFTER", server_capacity=50, distribution_param={"scale": 0.5, "seed": 9},
                    stat_indicator=True)
    qs.add_ps_queue(after)
    mq = MultiQueue("MQ", distribution_param={"scale": 1, "seed": 5}, service_discipline=PREEMPTIVE,
                    stat_indicator=True)
    qs.add_multi_queue(mq, after)
    for p, rate in enumerate((0.3, 0.5)):
        qs.add_generator(Generator("G%d" % p, distribution_param={"scale": 1 / rate, "seed": 30 + p},
                                   priority=p), mq)
    qs.run(until=2000)
    assert qs.summary()["MQ"]["preemptions"] > 50
    rows = after.get_metrics("Basic")[1][1:]
    assert len(rows) > 500 and all(row[1] == 0 for row in rows)


def test_preemption_with_jockeying_and_fixed_lines():
    rules = [{"lines": [0]}, {"lines": [1]}]
    s = priority_system([0.4, 1.0], 3000, warmup=0, lines=2, servers=2, routing="random",
                        server_rules=rules, jockeying=True)
    assert s["preemptions"] > 50 and s["jockeys"] > 50
    assert s["by_priority"][0]["Wq"] < s["by_priority"][1]["Wq"]


def test_preemption_in_a_pqs_file():
    text = ('<B@MultiQueue>:\n    id: 1\n    name: "bank"\n    servers: 2\n'
            '    service_discipline: "PRIO_PREEMPTIVE"\n'
            '    distribution_param: {"scale": 1, "seed": 1}\n    stat_indicator: True\n'
            '<V@Generator>:\n    id: "v"\n    name: "vip"\n    priority: 0\n'
            '    distribution_param: {"scale": 1.5, "seed": 4}\n'
            '<G@Generator>:\n    id: "g"\n    name: "gen"\n    priority: 1\n'
            '    distribution_param: {"scale": 1, "seed": 5}\n'
            '<Network>:\n    B:\n    V:\n        destination: 1\n    G:\n        destination: 1\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=1000)
    assert qs.summary()["bank"]["preemptions"] > 20


def test_the_summary_counts_the_interruptions():
    qs = QueueSystem()
    mq = MultiQueue("MQ", servers=2, distribution_param={"scale": 1, "seed": 5},
                    service_discipline=PREEMPTIVE, stat_indicator=True)
    qs.add_multi_queue(mq)
    for p, rate in enumerate((0.5, 1.0)):
        qs.add_generator(Generator("G%d" % p, distribution_param={"scale": 1 / rate, "seed": 40 + p},
                                   priority=p), mq)
    qs.run(until=5000)
    s = qs.summary()["MQ"]
    measured = s["customers_measured"]
    assert s["preemptions"] > 100
    # every interruption of a customer who left is counted once
    assert s["interruptions"] * measured == pytest.approx(s["preemptions"], rel=0.05)
    assert s["wasted_work"] == 0 and s["useful_utilization"] == pytest.approx(s["utilization"])
