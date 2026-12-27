"""Interruption policies and the resumption cost in a MultiQueue (phase 3 of
Documentation/design/design_interruptions.md): the same rules as a Queue, with laws per
server: repeat_new draws from the law of the server that takes the customer back,
and the set-up from that server's cost law."""
import pytest

from helpers import ExitSpy
from pyqsys import Discipline, Distribution, Generator, MultiQueue, Queue, QueueSystem

PREEMPTIVE = Discipline.PRIO_PREEMPTIVE


def scenario(kind, policy, cost=None, extra_high=None, until=20):
    """One server, fixed services of 2; a low-priority customer at 10, an urgent one
    at 11 (and at extra_high): the same run in a Queue and in a MultiQueue."""
    options = dict(service_process=Distribution.D, distribution_param={"value": 2},
                   service_discipline=PREEMPTIVE, interrupted=policy, stat_indicator=True)
    if cost is not None:
        options.update(resume_cost_process=Distribution.D, resume_cost_param={"value": cost})
    qs = QueueSystem()
    if kind == "queue":
        node = Queue("N", **options)
        qs.add_queue(node)
    else:
        node = MultiQueue("N", **options)
        qs.add_multi_queue(node)
    qs.add_generator(Generator("low", Distribution.D, distribution_param={"value": 10}, priority=1), node)
    qs.add_generator(Generator("high", Distribution.D, distribution_param={"value": 11}, priority=0), node)
    if extra_high is not None:
        qs.add_generator(Generator("high2", Distribution.D, distribution_param={"value": extra_high},
                                   priority=0), node)
    spy = ExitSpy(node)
    qs.run(until=until)
    return node, spy


def low_exit(node, spy):
    t, _, _, w = [r for r in spy.records if r[1].priority == 1][-1]
    i = [r[0] for r in node.metrics_2.schape_times[1:]].index(t)
    return t, node.metrics_2.schape_times[1 + i], node.metrics_2.interruption_rows[i]


@pytest.mark.parametrize("policy, cost, extra, end, lost", [
    ("resume", None, None, 14.0, (0.0, 0.0, 1)),
    ("repeat", None, None, 15.0, (1.0, 0.0, 1)),
    ("repeat_new", None, None, 15.0, (1.0, 0.0, 1)),
    ("resume", 0.5, None, 14.5, (0.0, 0.5, 1)),
    ("repeat", 0.5, None, 15.5, (1.0, 0.5, 1)),
    ("resume", 0.5, 13.2, 16.7, (0.0, 0.7, 2)),     # a set-up interrupted, lost
])
def test_a_multi_queue_gives_the_same_times_as_a_queue(policy, cost, extra, end, lost):
    for kind in ("queue", "multi"):
        node, spy = scenario(kind, policy, cost, extra)
        t, row, interruption = low_exit(node, spy)
        assert t == pytest.approx(end), kind
        assert interruption == pytest.approx(lost), kind
        assert row[2] == pytest.approx(2.0)                         # S: the useful work
        assert row[1] == pytest.approx(row[3] - 2.0 - lost[0] - lost[1])


def test_the_by_priority_wait_excludes_the_lost_work():
    node, _ = scenario("multi", "repeat", cost=0.5)
    rows = [r for r in node._departures if r[3] == 1]
    t, arrival, start, _ = rows[-1]
    assert (t, arrival, start) == pytest.approx((15.5, 10.0, 12.0))   # waited 2: 11 -> 13


def servers_of(mq):
    """Record the server each customer is taken by, in order."""
    taken = {}
    start = mq._start

    def recording(customer, server, time):
        taken.setdefault(id(customer), []).append(server)
        start(customer, server, time)
    mq._start = recording
    return taken


@pytest.mark.parametrize("policy", ["repeat", "repeat_new"])
def test_repeat_new_draws_from_the_new_server(policy):
    """Two servers with different fixed laws (2 and 3): repeat keeps the demand drawn
    by the first server; repeat_new takes the law of the server of its last attempt."""
    laws = (2.0, 3.0)
    qs = QueueSystem()
    mq = MultiQueue("MQ", servers=2, service_process=Distribution.D,
                    distribution_param=[{"value": v} for v in laws],
                    service_discipline=PREEMPTIVE, interrupted=policy, stat_indicator=True)
    qs.add_multi_queue(mq)
    taken = servers_of(mq)
    qs.add_generator(Generator("low", distribution_param={"scale": 3, "seed": 21}, priority=1), mq)
    qs.add_generator(Generator("high", distribution_param={"scale": 4, "seed": 22}, priority=0), mq)
    spy = ExitSpy(mq)
    qs.run(until=5000)
    changed = 0
    interrupted = [c for _, c, _, _ in spy.records if len(taken[id(c)]) > 1]
    assert len(interrupted) > 100
    for c in interrupted:
        first, last = laws[taken[id(c)][0]], laws[taken[id(c)][-1]]
        assert c.processing_time == (last if policy == "repeat_new" else first)
        changed += first != last
    assert changed > 20                      # some came back to the other server


def test_a_set_up_per_server():
    qs = QueueSystem()
    mq = MultiQueue("MQ", servers=2, distribution_param={"scale": 1, "seed": 5},
                    service_discipline=PREEMPTIVE, stat_indicator=True,
                    resume_cost_process=Distribution.D,
                    resume_cost_param=[{"value": 0.25}, {"value": 0.5}])
    qs.add_multi_queue(mq)
    taken = servers_of(mq)
    qs.add_generator(Generator("low", distribution_param={"scale": 1, "seed": 31}, priority=1), mq)
    qs.add_generator(Generator("high", distribution_param={"scale": 2, "seed": 32}, priority=0), mq)
    spy = ExitSpy(mq)
    qs.run(until=3000)
    rows = mq.metrics_2.interruption_rows
    by_time = {r[0]: lost for r, lost in zip(mq.metrics_2.schape_times[1:], rows)}
    checked = 0
    for t, c, _, _ in spy.records:
        servers = taken[id(c)]
        wasted, setup, n = by_time[t]
        assert n == len(servers) - 1
        if n:
            # the set-ups of every resumption (all completed when no set-up was cut)
            full = sum((0.25, 0.5)[k] for k in servers[1:])
            assert setup <= full + 1e-9
            checked += setup == pytest.approx(full)
    assert checked > 100


@pytest.mark.parametrize("policy", ["resume", "repeat", "repeat_new"])
def test_every_customer_adds_up_in_a_multi_queue(policy):
    qs = QueueSystem()
    mq = MultiQueue("MQ", lines=2, servers=3, distribution_param={"scale": 1, "seed": 5},
                    service_discipline=PREEMPTIVE, interrupted=policy, stat_indicator=True,
                    resume_cost_param={"scale": 0.2, "seed": 6}, jockeying=True)
    qs.add_multi_queue(mq)
    for p, rate in enumerate((1.0, 1.5)):
        qs.add_generator(Generator("G%d" % p, distribution_param={"scale": 1 / rate, "seed": 40 + p},
                                   priority=p), mq)
    qs.run(until=5000)
    for (t, wq, s, w), (wasted, setup, n) in zip(mq.metrics_2.schape_times[1:],
                                                 mq.metrics_2.interruption_rows):
        assert wq >= -1e-9 and w == pytest.approx(wq + s + wasted + setup)
    for t, arrival, start, _ in mq._departures:
        assert arrival - 1e-9 <= start <= t + 1e-9
    s = qs.summary()["MQ"]
    assert s["interruptions"] > 0.05 and s["resume_cost_time"] > 0
    assert (s["wasted_work"] > 0) == (policy != "resume")
    assert s["useful_utilization"] < s["utilization"]


@pytest.mark.parametrize("bad, message", [
    (dict(interrupted="again"), "must be one of"),
    (dict(interrupted={"breakdown": "repeat"}), "no cause 'breakdown'"),
    (dict(resume_cost_param={"scale": 1}, service_discipline=Discipline.PRIO), "needs interruptions"),
    (dict(resume_cost_param=[{"scale": 1}], servers=2, service_discipline=PREEMPTIVE), "has 1 entries"),
])
def test_wrong_options_are_refused(bad, message):
    with pytest.raises(ValueError, match=message):
        MultiQueue("MQ", distribution_param={"scale": 1}, **bad)


def test_the_options_in_a_pqs_file():
    qs = QueueSystem()
    qs.load_string('<B@MultiQueue>:\n    id: 1\n    name: "mq"\n    servers: 2\n'
                   '    service_discipline: "PRIO_PREEMPTIVE"\n    interrupted: "restart"\n'
                   '    resume_cost_process: "D"\n    resume_cost_param: {"value": 0.25}\n'
                   '    distribution_param: {"scale": 1}\n<Network>:\n    B:\n')
    mq = qs.get_queue_by_name("mq")
    assert mq._policy == {"preemption": "repeat"}
    assert [g.get_random() for g in mq.cost_generators] == [0.25, 0.25]


@pytest.mark.slow
@pytest.mark.parametrize("policy", ["repeat", "repeat_new"])
def test_one_line_is_a_queue_with_servers(policy):
    """A MultiQueue with one line and two servers sharing one law is a Queue with two
    servers: the same mean times per priority, with lost work and set-ups. Urgent
    customers come at 0.3: with exponential services, "repeat" needs an interruption
    rate below half the service rate, or its times have no finite variance."""
    def run(kind, seed):
        options = dict(distribution_param={"scale": 1, "seed": seed}, service_discipline=PREEMPTIVE,
                       interrupted=policy, resume_cost_param={"scale": 0.2, "seed": seed + 1},
                       stat_indicator=True)
        qs = QueueSystem()
        if kind == "queue":
            node = Queue("N", server_capacity=2, **options)
            qs.add_queue(node)
        else:
            node = MultiQueue("N", servers=2, **options)
            qs.add_multi_queue(node)
        for p, rate in enumerate((0.3, 1.0)):
            qs.add_generator(Generator("G%d" % p, priority=p,
                                       distribution_param={"scale": 1 / rate, "seed": seed + 10 + p}),
                             node)
        spy = ExitSpy(node)
        qs.run(until=60000)
        out = {0: [], 1: []}
        for t, c, _, w in spy.records:
            if t > 1000:
                out[c.priority].append(w)
        s = qs.summary()["N"]
        return {p: sum(v) / len(v) for p, v in out.items()}, s

    q, sq = run("queue", 100)
    m, sm = run("multi", 200)
    assert m[0] == pytest.approx(q[0], rel=0.04)
    assert m[1] == pytest.approx(q[1], rel=0.08)
    for key in ("wasted_work", "resume_cost_time", "interruptions"):
        assert sm[key] == pytest.approx(sq[key], rel=0.1), key
