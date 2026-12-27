"""Interruption policies of a Queue (version 0.7.0, Documentation/design/design_interruptions.md).

An interrupted customer (preempted by a higher priority, or stopped by a breakdown)
either resumes the work it had left ("resume"), does all its work again ("repeat"),
or does a new amount of work, drawn again ("repeat_new"). The work lost is reported
as wasted_work: W = Wq + S + wasted work.

The completion time C of a service (from its first start to its end) has, with
interruptions at rate r while in service, a time A away after each one, and
phi = E[exp(-r S)]:
    resume      E[C] = E[S] (1 + r E[A])
    repeat_new  E[C] = (1 - phi) / phi * (1/r + E[A])
    repeat      E[C] = (E[exp(r S)] - 1) * (1/r + E[A])
"""
import math

import pytest

from helpers import ExitSpy
from pyqsys import Discipline, Distribution, Generator, Queue, QueueSystem


# --- hand-driven: one interruption at a known time ------------------------------------

def preemption_scenario(policy, until=16):
    """Fixed services of 2. A low-priority customer arrives at 10, a high-priority
    one at 11: it interrupts the first, who has done 1 of its 2 and gets the server
    back at 13."""
    qs = QueueSystem()
    q = Queue("Q", service_process=Distribution.D, distribution_param={"value": 2},
              service_discipline=Discipline.PRIO_PREEMPTIVE, interrupted=policy,
              stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("low", Distribution.D, distribution_param={"value": 10}, priority=1), q)
    qs.add_generator(Generator("high", Distribution.D, distribution_param={"value": 11}, priority=0), q)
    spy = ExitSpy(q)
    qs.run(until=until)
    return q, spy


@pytest.mark.parametrize("policy, end, wasted", [
    ("resume", 14.0, 0.0),             # 13 + the 1 left
    ("repeat", 15.0, 1.0),             # 13 + all 2 again; the 1 done is lost
    ("restart", 15.0, 1.0),            # another name for repeat
    ("repeat_new", 15.0, 1.0),         # a new draw of a fixed law: 2 again
    ({"preemption": "repeat"}, 15.0, 1.0),
    ({"breakdown": "repeat"}, 14.0, 0.0),    # preemption resumes
])
def test_the_end_of_an_interrupted_service(policy, end, wasted):
    q, spy = preemption_scenario(policy)
    t, customer, _, w = spy.records[-1]
    assert customer.priority == 1 and t == pytest.approx(end) and w == pytest.approx(end - 10)
    row = q.metrics_2.schape_times[-1]                       # [time, Wq, S, W]
    assert row[2] == pytest.approx(2.0)                      # S: the useful work
    assert q.metrics_2.interruption_rows[-1] == pytest.approx((wasted, 0.0, 1))
    assert row[1] == pytest.approx(row[3] - row[2] - wasted)  # waiting: all the rest
    assert row[1] == pytest.approx(2.0)                      # it waited 11 -> 13


def test_the_summary_reports_the_interruptions():
    q, _ = preemption_scenario("repeat", until=16)
    s = q.summary()
    assert s["end_time"] == 15.0                             # the last event
    assert s["interruptions"] == pytest.approx(1 / 4)        # 1 of the 4 customers
    assert s["wasted_work"] == pytest.approx(1 / 4)
    assert s["interruption_rate"] == pytest.approx(1 / 15)
    # busy 2 + 2 + 1 (lost) + 2 + 2 of 15; useful 8 of 15
    assert s["utilization"] == pytest.approx(9 / 15)
    assert s["useful_utilization"] == pytest.approx(8 / 15)
    assert s["classes"] == {}                                # no classes in this model


def test_repeat_does_the_same_work_again_repeat_new_draws_a_new_one():
    def attempts(policy):
        qs = QueueSystem()
        q = Queue("Q", distribution_param={"scale": 1, "seed": 7}, interrupted=policy,
                  service_discipline=Discipline.PRIO_PREEMPTIVE, stat_indicator=True)
        qs.add_queue(q)
        qs.add_generator(Generator("low", distribution_param={"scale": 2, "seed": 8}, priority=1), q)
        qs.add_generator(Generator("high", distribution_param={"scale": 3, "seed": 9}, priority=0), q)
        spy = ExitSpy(q)
        qs.run(until=3000)
        out = []
        for _, c, _, _ in spy.records:
            if any(e["type"] == "EVENT_PREEMPT" for e in c.events):
                starts = [e["time"] for e in c.events if e["type"] == "EVENT_START_PROC"]
                stops = [e["time"] for e in c.events if e["type"] in ("EVENT_PREEMPT", "EVENT_END_PROC")]
                out.append((c, [b - a for a, b in zip(starts, stops)]))
        return out

    repeat, new = attempts("repeat"), attempts("repeat_new")
    assert len(repeat) > 100 and len(new) > 100
    for c, segments in repeat:                 # the last attempt is the whole demand
        assert segments[-1] == pytest.approx(c.processing_time)
        assert all(s <= c.processing_time + 1e-9 for s in segments)
    # with repeat_new the demand changes: some earlier attempt lasted longer than it
    assert any(max(segments[:-1]) > c.processing_time + 1e-9 for c, segments in new)
    for c, segments in new:
        assert segments[-1] == pytest.approx(c.processing_time)


def test_resume_is_unchanged():
    """The default gives the same run as before the policies existed: the whole
    demand as service, no wasted work."""
    q, spy = preemption_scenario("resume")
    assert all(row == (0.0, 0.0, 0) for row in q.metrics_2.interruption_rows[:-1])
    assert q.summary()["wasted_work"] == 0.0


@pytest.mark.parametrize("bad, message", [
    ("again", "must be one of"),
    ({"preemption": "again"}, "must be one of"),
    ({"failure": "repeat"}, "no cause 'failure'"),
])
def test_wrong_policies_are_refused(bad, message):
    with pytest.raises(ValueError, match=message):
        Queue("Q", distribution_param={"scale": 1}, interrupted=bad)


def test_the_policy_in_a_pqs_file():
    qs = QueueSystem()
    qs.load_string('<Q@Queue>:\n    name: "q"\n    service_discipline: "PRIO_PREEMPTIVE"\n'
                   '    interrupted: {"preemption": "repeat_new", "breakdown": "restart"}\n'
                   '    distribution_param: {"scale": 1}\n<Network>:\n    Q:\n')
    q = qs.get_queue_by_name("q")
    assert q._policy == {"preemption": "repeat_new", "breakdown": "repeat"}


# --- accounting --------------------------------------------------------------------

@pytest.mark.parametrize("policy", ["resume", "repeat", "repeat_new"])
def test_every_customer_adds_up(policy):
    """W = Wq + S + wasted for every customer, Wq >= 0, and the server's busy time
    is the useful work plus the wasted work."""
    qs = QueueSystem()
    q = Queue("Q", distribution_param={"scale": 0.5, "seed": 3}, interrupted=policy,
              breakdown_param={"scale": 4, "seed": 4}, repair_param={"scale": 0.5, "seed": 5},
              service_discipline=Discipline.PRIO_PREEMPTIVE, stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("low", distribution_param={"scale": 2, "seed": 6}, priority=1), q)
    qs.add_generator(Generator("high", distribution_param={"scale": 4, "seed": 7}, priority=0), q)
    qs.run(until=20000)
    rows = q.metrics_2.schape_times[1:]
    lost = q.metrics_2.interruption_rows
    assert len(rows) == len(lost) > 5000
    for (t, wq, s, w), (wasted, setup, n) in zip(rows, lost):
        assert wq >= -1e-9 and w == pytest.approx(wq + s + wasted + setup)
        assert (n == 0) <= (wasted == 0)                     # no interruption, no waste
    summary = qs.summary()["Q"]
    if policy == "resume":
        assert summary["wasted_work"] == 0
        assert summary["useful_utilization"] == pytest.approx(summary["utilization"])
    else:
        assert summary["wasted_work"] > 0.01
        assert summary["useful_utilization"] < summary["utilization"]
    # useful work = throughput x mean service, within edge effects
    useful = sum(row[2] for row in rows) / summary["end_time"]
    assert summary["useful_utilization"] == pytest.approx(useful, rel=0.01)


# --- theory ------------------------------------------------------------------------

def completion_times(policy, service_process, service_param, until):
    """Breakdowns at rate 1/2 (time to failure exponential, mean 2), repairs
    exponential of mean 0.8, rare customers (rate 0.05): the completion time of
    each service, from its first start to its end."""
    qs = QueueSystem()
    q = Queue("Q", service_process=service_process, distribution_param=service_param,
              breakdown_param={"scale": 2, "seed": 11}, repair_param={"scale": 0.8, "seed": 12},
              interrupted=policy, stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("G", distribution_param={"scale": 20, "seed": 13}), q)
    spy = ExitSpy(q)
    qs.run(until=until)
    out = []
    for _, c, _, _ in spy.records:
        starts = [e["time"] for e in c.events if e["type"] == "EVENT_START_PROC"]
        end = [e["time"] for e in c.events if e["type"] == "EVENT_END_PROC"][-1]
        out.append(end - starts[0])
    return out, q


R, EA = 0.5, 0.8


@pytest.mark.slow
@pytest.mark.parametrize("policy, process, param, expected", [
    ("resume", Distribution.D, {"value": 1}, 1 * (1 + R * EA)),
    ("repeat", Distribution.D, {"value": 1}, (math.exp(R) - 1) * (1 / R + EA)),
    ("repeat_new", Distribution.D, {"value": 1}, (math.exp(R) - 1) * (1 / R + EA)),
    # exponential services have no memory: repeat_new is resume
    ("resume", Distribution.M, {"scale": 1, "seed": 14}, 1 + R * EA),
    ("repeat_new", Distribution.M, {"scale": 1, "seed": 14}, 1 + R * EA),
])
def test_completion_time_against_the_formulas(policy, process, param, expected):
    times, q = completion_times(policy, process, param, until=400000)
    n = len(times)
    mean = sum(times) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in times) / (n - 1))
    assert n > 15000
    assert abs(mean - expected) < 4 * sd / math.sqrt(n), (mean, expected)


@pytest.mark.slow
@pytest.mark.parametrize("policy", ["resume", "repeat_new"])
def test_exponential_priorities_repeat_new_is_resume(policy):
    """M/M/1 with two priorities: with exponential services, repeat_new gives the
    preemptive-resume formulas, for both priorities."""
    lam0, lam1, mu = 0.3, 0.4, 1.0
    s0, s1 = lam0 / mu, (lam0 + lam1) / mu
    w0 = 1 / (mu - lam0)
    w1 = (1 / mu) / (1 - s0) + ((lam0 + lam1) / mu ** 2) / ((1 - s0) * (1 - s1))
    results = {0: [], 1: []}
    for rep in range(6):
        qs = QueueSystem()
        q = Queue("Q", distribution_param={"scale": 1 / mu, "seed": 100 + rep}, interrupted=policy,
                  service_discipline=Discipline.PRIO_PREEMPTIVE, stat_indicator=True)
        qs.add_queue(q)
        spy = ExitSpy(q)
        for p, lam in ((0, lam0), (1, lam1)):
            qs.add_generator(Generator("G%d" % p, priority=p,
                                       distribution_param={"scale": 1 / lam, "seed": 200 + 10 * rep + p}), q)
        qs.run(until=40000)
        for t, c, _, w in spy.records:
            if t > 500:
                results[c.priority].append(w)
    got0 = sum(results[0]) / len(results[0])
    got1 = sum(results[1]) / len(results[1])
    assert got0 == pytest.approx(w0, rel=0.03)
    assert got1 == pytest.approx(w1, rel=0.04)


# --- the resumption cost (phase 2) -------------------------------------------------------

def cost_scenario(policy, extra_high=None, until=20):
    """As preemption_scenario, with a fixed set-up of 0.5 before each resumption.
    extra_high: the period of a second high-priority generator (its arrival at
    that time interrupts the low customer again)."""
    qs = QueueSystem()
    q = Queue("Q", service_process=Distribution.D, distribution_param={"value": 2},
              service_discipline=Discipline.PRIO_PREEMPTIVE, interrupted=policy,
              resume_cost_process=Distribution.D, resume_cost_param={"value": 0.5},
              stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("low", Distribution.D, distribution_param={"value": 10}, priority=1), q)
    qs.add_generator(Generator("high", Distribution.D, distribution_param={"value": 11}, priority=0), q)
    if extra_high is not None:
        qs.add_generator(Generator("high2", Distribution.D, distribution_param={"value": extra_high},
                                   priority=0), q)
    spy = ExitSpy(q)
    qs.run(until=until)
    return q, spy


@pytest.mark.parametrize("policy, end, wasted", [
    ("resume", 14.5, 0.0),             # 13 + 0.5 set-up + the 1 left
    ("repeat", 15.5, 1.0),             # 13 + 0.5 + all 2 again
])
def test_a_set_up_before_the_resumption(policy, end, wasted):
    q, spy = cost_scenario(policy)
    lows = [(t, w) for t, c, _, w in spy.records if c.priority == 1]
    t, w = lows[-1]
    assert t == pytest.approx(end) and w == pytest.approx(end - 10)
    i = [r[0] for r in q.metrics_2.schape_times[1:]].index(t)
    row = q.metrics_2.schape_times[1 + i]
    assert q.metrics_2.interruption_rows[i] == pytest.approx((wasted, 0.5, 1))
    assert row[1] == pytest.approx(2.0) and row[2] == pytest.approx(2.0)   # Wq, S


def test_a_set_up_that_is_interrupted_is_lost():
    """A second urgent customer arrives at 13.2, during the set-up (13 to 13.5):
    the 0.2 of set-up is lost. The low customer gets the server back at 15.2,
    sets up again (0.5) and does the 1 it had left: it leaves at 16.7."""
    q, spy = cost_scenario("resume", extra_high=13.2)
    t, c, _, w = [r for r in spy.records if r[1].priority == 1][-1]
    assert t == pytest.approx(16.7) and c._interruptions == 0          # reset on leaving
    i = [r[0] for r in q.metrics_2.schape_times[1:]].index(t)
    row, lost = q.metrics_2.schape_times[1 + i], q.metrics_2.interruption_rows[i]
    assert lost == pytest.approx((0.0, 0.7, 2))                         # 0.2 lost + 0.5
    assert row[2] == pytest.approx(2.0)                                 # S
    assert row[1] == pytest.approx(4.0)                                 # waited 11-13, 13.2-15.2


def test_no_set_up_on_a_first_start():
    q, spy = cost_scenario("resume")
    for (t, wq, s, w), lost in zip(q.metrics_2.schape_times[1:], q.metrics_2.interruption_rows):
        if lost[2] == 0:
            assert lost == (0.0, 0.0, 0) and s == pytest.approx(2.0)
    summary = q.summary()
    assert summary["resume_cost_time"] > 0
    assert summary["classes"] == {}


def test_a_resumption_cost_needs_interruptions():
    with pytest.raises(ValueError, match="needs interruptions"):
        Queue("Q", distribution_param={"scale": 1}, resume_cost_param={"scale": 0.1})
    Queue("Q", distribution_param={"scale": 1}, resume_cost_param={"scale": 0.1},   # breakdowns: ok
          breakdown_param={"scale": 5}, repair_param={"scale": 1})


def test_the_resumption_cost_in_a_pqs_file():
    qs = QueueSystem()
    qs.load_string('<Q@Queue>:\n    name: "q"\n    service_discipline: "PRIO_PREEMPTIVE"\n'
                   '    resume_cost_process: "D"\n    resume_cost_param: {"value": 0.25}\n'
                   '    distribution_param: {"scale": 1}\n<Network>:\n    Q:\n')
    assert qs.get_queue_by_name("q").resume_cost.get_random() == 0.25


@pytest.mark.parametrize("policy", ["resume", "repeat", "repeat_new"])
def test_every_customer_adds_up_with_a_set_up(policy):
    qs = QueueSystem()
    q = Queue("Q", distribution_param={"scale": 0.5, "seed": 3}, interrupted=policy,
              breakdown_param={"scale": 4, "seed": 4}, repair_param={"scale": 0.5, "seed": 5},
              resume_cost_param={"scale": 0.2, "seed": 15},
              service_discipline=Discipline.PRIO_PREEMPTIVE, stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("low", distribution_param={"scale": 2, "seed": 6}, priority=1), q)
    qs.add_generator(Generator("high", distribution_param={"scale": 4, "seed": 7}, priority=0), q)
    qs.run(until=20000)
    for (t, wq, s, w), (wasted, setup, n) in zip(q.metrics_2.schape_times[1:],
                                                 q.metrics_2.interruption_rows):
        assert wq >= -1e-9 and w == pytest.approx(wq + s + wasted + setup)
        assert (n == 0) <= (setup == 0)
    summary = qs.summary()["Q"]
    assert summary["resume_cost_time"] > 0.005
    useful = sum(row[2] for row in q.metrics_2.schape_times[1:]) / summary["end_time"]
    assert summary["useful_utilization"] == pytest.approx(useful, rel=0.01)


@pytest.mark.slow
def test_resume_with_a_set_up_against_the_formula():
    """Resume with a fixed set-up K: each interruption of the work costs the time
    away, then set-ups until one is not interrupted (each lost one followed by a
    time away): E[C] = s + r s (E[A] + (e^(rK) - 1)(1/r + E[A])), and the set-up
    time per customer is s (e^(rK) - 1)."""
    K, s = 0.3, 1.0
    qs = QueueSystem()
    q = Queue("Q", service_process=Distribution.D, distribution_param={"value": s},
              breakdown_param={"scale": 1 / R, "seed": 11}, repair_param={"scale": EA, "seed": 12},
              resume_cost_process=Distribution.D, resume_cost_param={"value": K}, stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("G", distribution_param={"scale": 20, "seed": 13}), q)
    spy = ExitSpy(q)
    qs.run(until=400000)
    times = []
    for _, c, _, _ in spy.records:
        starts = [e["time"] for e in c.events if e["type"] == "EVENT_START_PROC"]
        end = [e["time"] for e in c.events if e["type"] == "EVENT_END_PROC"][-1]
        times.append(end - starts[0])
    n = len(times)
    mean = sum(times) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in times) / (n - 1))
    expected = s + R * s * (EA + (math.exp(R * K) - 1) * (1 / R + EA))
    assert n > 15000 and abs(mean - expected) < 4 * sd / math.sqrt(n), (mean, expected)
    setups = [k for _, k, _ in q.metrics_2.interruption_rows]
    assert sum(setups) / len(setups) == pytest.approx(s * (math.exp(R * K) - 1), rel=0.04)


# --- a start pending at the same instant ---------------------------------------------
# A customer who takes a free server starts at the same instant, but as a separate
# event. Before 0.7.1, a Queue could not interrupt it in between: an urgent customer
# arriving at that instant waited for the whole service.

def same_instant(kind, discipline=Discipline.PRIO_PREEMPTIVE, **options):
    """A low-priority and an urgent customer both arrive at 0 (the low one first);
    fixed services of 2."""
    from pyqsys import MultiQueue
    options = dict(service_process=Distribution.D, distribution_param={"value": 2},
                   service_discipline=discipline, stat_indicator=True, **options)
    qs = QueueSystem()
    if kind == "queue":
        node = Queue("N", **options)
        qs.add_queue(node)
    else:
        node = MultiQueue("N", **options)
        qs.add_multi_queue(node)
    qs.add_generator(Generator("low", Distribution.D, distribution_param={"value": 100}, priority=1), node)
    qs.add_generator(Generator("high", Distribution.D, distribution_param={"value": 100}, priority=0), node)
    spy = ExitSpy(node)
    qs.run(until=10)
    return node, spy


@pytest.mark.parametrize("kind", ["queue", "multi"])
@pytest.mark.parametrize("options", [{}, {"interrupted": "repeat", "resume_cost_process": Distribution.D,
                                          "resume_cost_param": {"value": 0.5}}])
def test_an_urgent_customer_takes_a_server_whose_start_is_pending(kind, options):
    """The urgent customer is served first. The other had not begun: it is not
    interrupted (no EVENT_PREEMPT, no lost work, no set-up) and simply waits."""
    node, spy = same_instant(kind, **options)
    assert [(t, c.priority, w) for t, c, _, w in spy.records] == [(2.0, 0, 2.0), (4.0, 1, 4.0)]
    low = spy.records[1][1]
    assert [e["type"] for e in low.events if e["queue"] is node] == \
        ["EVENT_ENTER_QUEUE", "EVENT_START_PROC", "EVENT_END_PROC"]
    assert node.metrics_2.interruption_rows == [(0.0, 0.0, 0), (0.0, 0.0, 0)]
    assert [row[1] for row in node.metrics_2.schape_times[1:]] == [0.0, 2.0]    # Wq
    s = node.summary()
    assert s["interruptions"] == 0 and s.get("preemptions", 0) == 0


@pytest.mark.parametrize("kind", ["queue", "multi"])
def test_without_preemption_the_first_keeps_the_server(kind):
    node, spy = same_instant(kind, discipline=Discipline.PRIO)
    assert [(t, c.priority) for t, c, _, _ in spy.records] == [(2.0, 1), (4.0, 0)]


def test_a_customer_taken_back_gets_its_patience():
    """It found a free server, so it had no patience yet; waiting again, it may
    leave: here after 1, while the urgent customer is served."""
    node, spy = same_instant("queue", patience_process=Distribution.D, patience_param={"value": 1})
    assert [(t, c.priority) for t, c, _, _ in spy.records] == [(1.0, 1), (2.0, 0)]
    assert node.summary()["abandoned"] == 1


def test_a_breakdown_takes_back_a_start_that_is_pending():
    """A server breaks at the instant a customer was about to start on it: the
    customer had not begun, it waits; its start event is ignored."""
    from pyqsys.pqs_customer import Customer
    qs = QueueSystem()
    q = Queue("Q", service_process=Distribution.D, distribution_param={"value": 2},
              breakdown_param={"scale": 100}, repair_param={"scale": 1}, stat_indicator=True)
    qs.add_queue(q)
    customer = Customer(1)
    q._now = 5.0
    q.event_enter(customer, 5.0)                  # a free server: its start is pending
    assert q._busy() == 1
    q.event_server("EVENT_BREAKDOWN", 5.0)
    assert q.list_waiting_customers == [customer] and q._busy() == 0
    assert q._free_servers == [0]                 # the server it had is free again
    q.event_start(customer, 5.0)                  # stale
    assert q.list_customers_benning_served == []
    assert [e["type"] for e in customer.events] == ["EVENT_ENTER_QUEUE"]


def test_a_multi_queue_draws_again_for_a_start_taken_back():
    """In a MultiQueue the service time depends on the server: a customer whose
    start was taken back is served with the law of the server that serves it."""
    from pyqsys import MultiQueue
    laws = (1.5, 0.5)        # the start taken back is on server 0; server 1 frees first
    qs = QueueSystem()
    mq = MultiQueue("MQ", servers=2, service_process=Distribution.D,
                    distribution_param=[{"value": v} for v in laws],
                    service_discipline=Discipline.PRIO_PREEMPTIVE, stat_indicator=True)
    qs.add_multi_queue(mq)
    taken = {}
    start = mq._start

    def recording(customer, server, time):
        taken.setdefault(id(customer), []).append(server)
        start(customer, server, time)
    mq._start = recording
    # every 2: two low-priority customers take both servers, then an urgent one
    # arrives at the same instant and takes back one of the starts
    for name in ("lowA", "lowB"):
        qs.add_generator(Generator(name, Distribution.D, distribution_param={"value": 2}, priority=1), mq)
    qs.add_generator(Generator("high", Distribution.D, distribution_param={"value": 2}, priority=0), mq)
    spy = ExitSpy(mq)
    qs.run(until=300)
    taken_back = 0
    for _, c, _, _ in spy.records:
        if not any(e["type"] == "EVENT_PREEMPT" for e in c.events):
            assert c.processing_time == laws[taken[id(c)][-1]]
            taken_back += laws[taken[id(c)][0]] != laws[taken[id(c)][-1]]
    assert taken_back > 20                        # served by another server than the first
