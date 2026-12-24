"""Routing by customer class, Router policies (shortest queue, round robin, JIQ, JSQ(d)),
and blocking after service."""
import pytest

import theory
from helpers import ExitSpy, assert_close, make_generator, make_queue
from pyqsys import Discipline, Distribution, FlowSplitter, Generator, PSQueue, Queue, QueueSystem, Router, replicate
from pyqsys.node import pqs_router, routing


# --- routing by customer class --------------------------------------------------

def two_classes_into(node_factory, add, until=20_000):
    """Classes A (rate 1) and B (rate 2) -> splitter/router -> Q1, Q2 (fast queues)."""
    qs = QueueSystem()
    q1, q2 = make_queue(20, seed=2, name="Q1"), make_queue(20, seed=3, name="Q2")
    qs.add_queue(q1)
    qs.add_queue(q2)
    node = node_factory()
    getattr(qs, add)(node, [q1, q2])
    for cls, lam, seed in (("A", 1, 11), ("B", 2, 12)):
        qs.add_generator(Generator(cls, distribution_param={"scale": 1 / lam, "seed": seed},
                                   customer_class=cls), node)
    qs.run(until=until)
    return qs.summary(warmup=10)


@pytest.mark.slow
def test_class_probabilities():
    """A always to Q1; B 25 % to Q1, 75 % to Q2."""
    s = two_classes_into(lambda: FlowSplitter("S", seed=1, class_probabilities={
        "A": [1, 0], "B": [0.25, 0.75]}), "add_flow_splitter")
    assert_close(s["Q1"]["classes"]["A"]["throughput"], 1.0, 0.04, "A to Q1")
    assert "A" not in s["Q2"]["classes"]
    assert_close(s["Q1"]["classes"]["B"]["throughput"], 0.5, 0.05, "B to Q1")
    assert_close(s["Q2"]["classes"]["B"]["throughput"], 1.5, 0.03, "B to Q2")


def test_unlisted_classes_use_the_default_probabilities():
    s = two_classes_into(lambda: FlowSplitter("S", [0, 1], seed=1, class_probabilities={
        "A": [1, 0]}), "add_flow_splitter", until=500)
    assert set(s["Q1"]["classes"]) == {"A"} and set(s["Q2"]["classes"]) == {"B"}


def test_unlisted_class_without_default_is_an_error():
    with pytest.raises(ValueError, match="no probabilities for customer class 'B'"):
        two_classes_into(lambda: FlowSplitter("S", seed=1, class_probabilities={"A": [1, 0]}),
                         "add_flow_splitter", until=100)


@pytest.mark.parametrize("kwargs, message", [
    (dict(), "probability_list or class_probabilities"),
    (dict(class_probabilities={"A": [0.5, 0.4]}), "of class 'A' add up to 0.9"),
    (dict(probability_list=[0.5, 0.5], class_probabilities={"A": [1]}), "one entry per destination"),
    (dict(class_probabilities=[0.5, 0.5]), "must be a dict"),
])
def test_class_probability_validation(kwargs, message):
    with pytest.raises(ValueError, match=message):
        FlowSplitter("S", **kwargs)


# --- Router: round robin ---------------------------------------------------------

def test_round_robin_alternates():
    qs = QueueSystem()
    queues = [make_queue(50, seed=i, name="Q%d" % i) for i in range(3)]
    for q in queues:
        qs.add_queue(q)
    r = Router("R", "round_robin")
    qs.add_router(r, queues)
    qs.add_generator(make_generator(1), r)
    spies = [ExitSpy(q) for q in queues]
    qs.run(customer_number=300, drain=True)
    ids = [sorted(c.UUID for _, c, _, _ in spy.records) for spy in spies]
    for i in range(3):
        assert ids[i] == list(range(i, 300, 3))         # customers 0, 3, 6, ... to Q0, ...


@pytest.mark.slow
def test_round_robin_matches_e2m1():
    """Round robin to 2 queues: each sees every second Poisson arrival (Erlang-2),
    an E2/M/1 queue. 10 replications must contain the exact W."""
    lam, mu = 3, 2

    def model(seeds):
        qs = QueueSystem()
        q1 = Queue("Q1", distribution_param={"scale": 1 / mu, "seed": seeds.next()}, stat_indicator=True)
        q2 = Queue("Q2", distribution_param={"scale": 1 / mu, "seed": seeds.next()}, stat_indicator=True)
        qs.add_queue(q1)
        qs.add_queue(q2)
        r = Router("R", "round_robin")
        qs.add_router(r, [q1, q2])
        qs.add_generator(Generator("G", distribution_param={"scale": 1 / lam, "seed": seeds.next()}), r)
        return qs

    res = replicate(model, replications=10, seed=1, warmup=200, until=15_000)
    exact = theory.e2m1_round_robin(lam, mu)["W"]
    for q in ("Q1", "Q2"):
        assert res[q]["W"].low <= exact <= res[q]["W"].high, (q, res[q]["W"], exact)


# --- Router: join the shortest queue ----------------------------------------------

def test_shortest_queue_always_picks_a_shortest_queue():
    qs = QueueSystem()
    queues = [make_queue(1, seed=i, name="Q%d" % i) for i in range(3)]
    for q in queues:
        qs.add_queue(q)
    r = Router("R", "shortest_queue", seed=5)
    qs.add_router(r, queues)
    qs.add_generator(make_generator(2.5), r)
    choices = []
    original = r.choose

    def recording_choose():
        lengths = [len(q.list_waiting_customers) + len(q.list_customers_benning_served) for q in queues]
        index = original()
        choices.append(lengths[index] == min(lengths))
        return index

    r.choose = recording_choose
    qs.run(until=2000)
    assert len(choices) > 3000 and all(choices)


@pytest.mark.slow
def test_shortest_queue_lies_between_pooling_and_random_splitting():
    lam, mu = 3, 2

    def mean_w(node_factory, add):
        qs = QueueSystem()
        q1, q2 = make_queue(mu, seed=2, name="Q1"), make_queue(mu, seed=3, name="Q2")
        qs.add_queue(q1)
        qs.add_queue(q2)
        node = node_factory()
        getattr(qs, add)(node, [q1, q2])
        qs.add_generator(make_generator(lam), node)
        qs.run(until=30_000)
        s = qs.summary(warmup=100)
        return sum(s[q]["W"] * s[q]["throughput"] for q in ("Q1", "Q2")) / \
            sum(s[q]["throughput"] for q in ("Q1", "Q2"))

    jsq = mean_w(lambda: Router("R", "shortest_queue", seed=1), "add_router")
    assert theory.mmc(lam, mu, 2)["W"] < jsq                        # one shared queue is better
    assert jsq < 0.9 * theory.e2m1_round_robin(lam, mu)["W"]         # better than round robin
    assert jsq < 0.7 * theory.mm1(lam / 2, mu)["W"]                  # much better than random


# --- Router: join the idle queue (JIQ) ---------------------------------------------

def record_choices(router, queues, check):
    """Wrap router.choose: check(queues, index) is stored for every customer."""
    choices = []
    original = router.choose

    def recording_choose():
        before = [(len(q.list_waiting_customers), len(q.list_customers_benning_served)) for q in queues]
        index = original()
        choices.append(check(before, index))
        return index

    router.choose = recording_choose
    return choices


def jsq_network(policy, lam, until, n=3, mu=1, servers=1, **router_kwargs):
    qs = QueueSystem()
    queues = [make_queue(mu, seed=10 + i, name="Q%d" % i, servers=servers) for i in range(n)]
    for q in queues:
        qs.add_queue(q)
    r = Router("R", policy, seed=5, **router_kwargs)
    qs.add_router(r, queues)
    qs.add_generator(make_generator(lam), r)
    return qs, r, queues


@pytest.mark.parametrize("fallback", [None, "random"])
def test_jiq_joins_an_idle_queue_when_there_is_one(fallback):
    """Two servers per queue: a queue with one busy server and nobody waiting
    is still idle (a free server)."""
    qs, r, queues = jsq_network("jiq", 4.5, 1500, servers=2, jiq_fallback=fallback)

    def check(before, index):
        idle = [w == 0 and b < 2 for w, b in before]
        lengths = [w + b for w, b in before]
        if any(idle):
            return idle[index]
        if fallback is None:                                 # shortest_queue
            return lengths[index] == min(lengths)
        return True

    choices = record_choices(r, queues, check)
    qs.run(until=1500)
    assert len(choices) > 5000 and all(choices)


def test_jiq_random_fallback_does_not_always_join_the_shortest():
    qs, r, queues = jsq_network("jiq", 2.8, 1500, jiq_fallback="random")
    shortest = record_choices(r, queues, lambda before, i: sum(before[i]) ==
                              min(sum(x) for x in before) or None)
    qs.run(until=1500)
    assert shortest.count(None) > 100                       # it sometimes joins a longer queue


def test_jiq_sees_servers_that_are_down():
    """A queue whose only server is on vacation is not idle."""
    qs = QueueSystem()
    away = Queue("AWAY", distribution_param={"scale": 0.1, "seed": 1},
                 vacation_process=Distribution.D, vacation_param={"value": 1e9},
                 stat_indicator=True)
    here = make_queue(5, seed=2, name="HERE")
    qs.add_queue(away)
    qs.add_queue(here)
    r = Router("R", "jiq", seed=3)
    qs.add_router(r, [away, here])
    qs.add_generator(make_generator(0.5), r)
    qs.run(until=500)
    s = qs.summary()
    assert s["HERE"]["arrivals"] > 20 * max(1, s["AWAY"]["arrivals"])


def test_jiq_with_processor_sharing_queues():
    qs = QueueSystem()
    queues = [PSQueue("P%d" % i, distribution_param={"scale": 1, "seed": i}, stat_indicator=True)
              for i in range(2)]
    for q in queues:
        qs.add_ps_queue(q)
    r = Router("R", "jiq", seed=1)
    qs.add_router(r, queues)
    qs.add_generator(make_generator(1), r)
    qs.run(until=500)
    s = qs.summary()
    assert s["P0"]["departures"] > 100 and s["P1"]["departures"] > 100


@pytest.mark.slow
def test_jiq_lies_between_jsq_and_random():
    """JIQ with the random fallback, 3 queues at load 0.8: it avoids idle
    servers like JSQ but picks blindly once all are busy."""
    def mean_w(policy, **kw):
        qs, _, queues = jsq_network(policy, 2.4, 30_000, **kw)
        qs.run(until=30_000)
        s = qs.summary(warmup=100)
        return sum(s[q.get_queue_name()]["W"] * s[q.get_queue_name()]["throughput"] for q in queues) / \
            sum(s[q.get_queue_name()]["throughput"] for q in queues)

    jsq = mean_w("shortest_queue")
    jiq = mean_w("jiq", jiq_fallback="random")
    assert 1.1 * jsq < jiq < 0.8 * theory.mm1(0.8, 1)["W"]


# --- Router: power of d choices, JSQ(d) ----------------------------------------------

def test_jsq_d_joins_the_shortest_of_its_sample():
    qs, r, queues = jsq_network("jsq_d", 2.5, 1500, n=5, d=2)
    samples = []
    original = routing.sample_lines

    def recording_sample(n, d, rng):
        sample = original(n, d, rng)
        samples.append(sample)
        return sample

    pqs_router.sample_lines = recording_sample
    try:
        choices = record_choices(r, queues, lambda before, i: (i, [sum(x) for x in before]))
        qs.run(until=1500)
    finally:
        pqs_router.sample_lines = original
    assert len(choices) == len(samples) > 3000
    for sample, (index, lengths) in zip(samples, choices):
        assert len(sample) == len(set(sample)) == 2
        assert index in sample and lengths[index] == min(lengths[i] for i in sample)
    assert any(lengths[index] > min(lengths) for _, (index, lengths) in zip(samples, choices))


def test_jsq_d_with_d_equal_to_n_is_jsq():
    """d = n samples every queue and draws nothing: the very same run as JSQ."""
    results = []
    for policy, kw in (("shortest_queue", {}), ("jsq_d", {"d": 3})):
        qs, _, _ = jsq_network(policy, 2.5, 500, **kw)
        qs.run(until=500)
        s = qs.summary()
        results.append([(s["Q%d" % i]["arrivals"], s["Q%d" % i]["W"]) for i in range(3)])
    assert results[0] == results[1]


def test_jsq_d_default_d_is_2():
    assert Router("R", "jsq_d").d == 2


@pytest.mark.slow
def test_jsq_d_matches_the_mean_field_limit():
    """50 queues at load 0.8 with JSQ(2): the fraction of queues with at least
    k customers is close to rho^(2^k - 1) (Mitzenmacher; Vvedenskaya et al.),
    far below rho^k for random splitting. Finite n is slightly above the limit."""
    n, rho = 50, 0.8
    qs, _, queues = jsq_network("jsq_d", rho * n, 400, n=n, d=2)
    qs.run(until=400)
    tail = [sum(sum(q.number_distribution(50)[k:]) for q in queues) / n for k in range(5)]
    assert_close(tail[1], rho, 0.02, "P(N >= 1)")
    assert_close(tail[2], rho ** 3, 0.05, "P(N >= 2)")
    assert_close(tail[3], rho ** 7, 0.12, "P(N >= 3)")
    assert tail[4] < 0.15 * rho ** 4                         # random splitting: rho^4


def test_shared_routing_functions():
    import numpy as np
    rng = np.random.default_rng(0)
    assert routing.join_shortest([3, 1, 2], rng) == 1
    assert routing.join_shortest([3, 1, 2], rng, candidates=[0, 2]) == 2
    assert routing.join_idle([False, True, False], [1, 0, 2], rng) == 1
    assert routing.join_idle([False, False], [3, 1], rng) == 1
    assert {routing.join_idle([False, False], [3, 1], rng, "random") for _ in range(50)} == {0, 1}
    assert routing.sample_lines(4, 4, rng) == [0, 1, 2, 3]
    assert all(len(set(routing.sample_lines(10, 3, rng))) == 3 for _ in range(50))


def test_router_validation():
    with pytest.raises(ValueError, match="unknown policy"):
        Router("R", "fastest")
    qs = QueueSystem()
    q = make_queue(1)
    split = FlowSplitter("S", [1.0])
    qs.add_queue(q)
    qs.add_flow_splitter(split, [q])
    with pytest.raises(TypeError, match="must be a queue"):
        qs.add_router(Router("R", "shortest_queue"), [split])
    with pytest.raises(ValueError, match="must be added to the network"):
        qs.add_router(Router("R", "round_robin"), [make_queue(1, name="LATER")])
    with pytest.raises(TypeError, match="with the jsq_d policy every destination must be a queue"):
        qs.add_router(Router("R", "jsq_d", d=1), [split])
    with pytest.raises(ValueError, match="d = 3 but only 1 destinations"):
        qs.add_router(Router("R", "jsq_d", d=3), [q])


@pytest.mark.parametrize("kwargs, message", [
    (dict(policy="shortest_queue", d=2), "d is only used with the jsq_d policy"),
    (dict(policy="jsq_d", d=0), "d must be a whole number >= 1"),
    (dict(policy="jsq_d", d=1.5), "d must be a whole number >= 1"),
    (dict(policy="jsq_d", d=True), "d must be a whole number >= 1"),
    (dict(policy="jsq_d", jiq_fallback="random"), "jiq_fallback is only used with the jiq policy"),
    (dict(policy="jiq", jiq_fallback="jsq"), "unknown jiq_fallback 'jsq'"),
])
def test_router_parameter_validation(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Router("R", **kwargs)


def test_router_in_a_pqs_file():
    text = ('<Q1@Queue>:\n    id: 1\n    name: "q1"\n    distribution_param: {"scale": 0.5, "seed": 1}\n'
            '    stat_indicator: True\n'
            '<Q2@Queue>:\n    id: 2\n    name: "q2"\n    distribution_param: {"scale": 0.5, "seed": 2}\n'
            '    stat_indicator: True\n'
            '<R@Router>:\n    id: "r"\n    name: "router"\n    policy: "shortest_queue"\n    seed: 3\n'
            '<G@Generator>:\n    id: "g"\n    name: "gen"\n    distribution_param: {"scale": 0.5, "seed": 4}\n'
            '<Network>:\n    Q1:\n    Q2:\n    R:\n        destination: 1, 2\n'
            '    G:\n        destination: "r"\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=200)
    s = qs.summary()
    assert s["q1"]["departures"] > 0 and s["q2"]["departures"] > 0


@pytest.mark.parametrize("extra", ['    policy: "jsq_d"\n    d: 2\n',
                                   '    policy: "jiq"\n    jiq_fallback: "random"\n'])
def test_jiq_and_jsq_d_in_a_pqs_file(extra):
    queues = "".join('<Q%d@Queue>:\n    id: %d\n    name: "q%d"\n'
                     '    distribution_param: {"scale": 0.5, "seed": %d}\n    stat_indicator: True\n'
                     % (i, i, i, i) for i in (1, 2, 3))
    text = (queues + '<R@Router>:\n    id: "r"\n    name: "router"\n' + extra + '    seed: 3\n'
            '<G@Generator>:\n    id: "g"\n    name: "gen"\n    distribution_param: {"scale": 0.3, "seed": 4}\n'
            '<Network>:\n    Q1:\n    Q2:\n    Q3:\n    R:\n        destination: 1, 2, 3\n'
            '    G:\n        destination: "r"\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=300)
    s = qs.summary()
    assert all(s["q%d" % i]["departures"] > 50 for i in (1, 2, 3))


# --- blocking after service -------------------------------------------------------

def blocking_tandem(lam, mu1, mu2, waiting2, until):
    qs = QueueSystem()
    q2 = Queue("Q2", waiting_room_capacity=waiting2, block_senders=True,
               distribution_param={"scale": 1 / mu2, "seed": 3}, stat_indicator=True)
    q1 = Queue("Q1", distribution_param={"scale": 1 / mu1, "seed": 2}, stat_indicator=True)
    qs.add_queue(q2)
    qs.add_queue(q1, q2)
    qs.add_generator(make_generator(lam), q1)
    spy = ExitSpy(q1)
    qs.run(until=until)
    return qs, spy


@pytest.mark.slow
def test_blocking_tandem_matches_the_markov_chain():
    lam, mu1, mu2, waiting2 = 1, 2, 1.5, 1
    qs, spy = blocking_tandem(lam, mu1, mu2, waiting2, 50_000)
    s = qs.summary(warmup=100)
    th = theory.tandem_blocking(lam, mu1, mu2, waiting2)
    assert s["Q2"]["rejected"] == 0                   # Q1 waits instead of losing customers
    assert_close(s["Q1"]["L"], th["L1"], 0.05, "L1")
    assert_close(s["Q2"]["L"], th["L2"], 0.03, "L2")
    assert_close(s["Q2"]["throughput"], th["throughput"], 0.02, "throughput")
    # time Q1 spent blocked: from EVENT_BLOCKED to its EVENT_END_PROC (the release)
    blocked = 0.0
    for _, c, _, _ in spy.records:
        events = [e for e in c.events if e["queue"] is qs.get_queue_by_name("Q1")]
        types = [e["type"] for e in events]
        if "EVENT_BLOCKED" in types:
            start = events[types.index("EVENT_BLOCKED")]["time"]
            end = events[types.index("EVENT_END_PROC")]["time"]
            blocked += end - start
    assert_close(blocked / qs.end_time, th["P_blocked"], 0.06, "P(Q1 blocked)")


def test_blocking_loses_nobody_along_a_line():
    """Three queues in a line, each blocking the previous one: every customer
    that entered the line reaches the end."""
    qs = QueueSystem()
    q3 = Queue("Q3", waiting_room_capacity=0, block_senders=True,
               distribution_param={"scale": 0.5, "seed": 3}, stat_indicator=True)
    q2 = Queue("Q2", waiting_room_capacity=1, block_senders=True,
               distribution_param={"scale": 0.4, "seed": 2}, stat_indicator=True)
    q1 = Queue("Q1", distribution_param={"scale": 0.3, "seed": 1}, stat_indicator=True)
    qs.add_queue(q3)
    qs.add_queue(q2, q3)
    qs.add_queue(q1, q2)
    qs.add_generator(make_generator(1.5), q1)
    end = ExitSpy(q3)
    qs.run(customer_number=2000, drain=True)
    s = qs.summary()
    assert s["Q2"]["rejected"] == s["Q3"]["rejected"] == 0
    assert len(end.records) == 2000
    assert all(not q.list_customers_benning_served and not q.list_waiting_customers for q in (q1, q2, q3))


def test_a_blocked_customer_is_not_preempted():
    """A blocked customer has finished its service: a higher priority cannot
    interrupt it. Everybody gets through, nobody is lost."""
    qs = QueueSystem()
    q2 = Queue("Q2", waiting_room_capacity=0, block_senders=True,
               distribution_param={"scale": 1.0, "seed": 3}, stat_indicator=True)
    q1 = Queue("Q1", service_discipline=Discipline.PRIO_PREEMPTIVE,
               distribution_param={"scale": 0.3, "seed": 2}, stat_indicator=True)
    qs.add_queue(q2)
    qs.add_queue(q1, q2)
    qs.add_generator(Generator("lo", distribution_param={"scale": 1.5, "seed": 4}, priority=1), q1)
    qs.add_generator(Generator("hi", distribution_param={"scale": 1.5, "seed": 5}, priority=0), q1)
    end = ExitSpy(q2)
    qs.run(until=3000, drain=True)
    s = qs.summary()
    assert s["Q2"]["rejected"] == 0
    assert len(end.records) == s["Q1"]["arrivals"] > 1500


def test_customers_from_a_generator_are_still_rejected():
    qs = QueueSystem()
    q = Queue("Q", waiting_room_capacity=0, block_senders=True,
              distribution_param={"scale": 1, "seed": 1}, stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(make_generator(3), q)
    qs.run(until=200)
    assert qs.summary()["Q"]["rejected"] > 0          # a generator cannot be blocked


def test_block_senders_needs_a_finite_waiting_room():
    with pytest.raises(ValueError, match="finite waiting_room_capacity"):
        Queue("Q", block_senders=True, distribution_param={"scale": 1})


def test_blocking_in_a_pqs_file():
    text = ('<Q2@Queue>:\n    id: 2\n    name: "q2"\n    waiting_room_capacity: 0\n    block_senders: True\n'
            '    distribution_param: {"scale": 0.5, "seed": 2}\n    stat_indicator: True\n'
            '<Q1@Queue>:\n    id: 1\n    name: "q1"\n    distribution_param: {"scale": 0.4, "seed": 1}\n'
            '    stat_indicator: True\n'
            '<G@Generator>:\n    id: "g"\n    name: "gen"\n    distribution_param: {"scale": 0.6, "seed": 3}\n'
            '<Network>:\n    Q2:\n    Q1:\n        destination: 2\n    G:\n        destination: 1\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=500)
    assert qs.summary()["q2"]["rejected"] == 0


def test_class_probabilities_in_a_pqs_file():
    text = ('<Q1@Queue>:\n    id: 1\n    name: "q1"\n    distribution_param: {"scale": 0.1, "seed": 1}\n'
            '    stat_indicator: True\n'
            '<Q2@Queue>:\n    id: 2\n    name: "q2"\n    distribution_param: {"scale": 0.1, "seed": 2}\n'
            '    stat_indicator: True\n'
            '<S@FlowSplitter>:\n    id: "s"\n    name: "split"\n    seed: 3\n'
            '    class_probabilities: {"A": [1, 0], "B": [0, 1]}\n'
            '<A@Generator>:\n    id: "a"\n    name: "ga"\n    customer_class: "A"\n'
            '    distribution_param: {"scale": 1, "seed": 4}\n'
            '<B@Generator>:\n    id: "b"\n    name: "gb"\n    customer_class: "B"\n'
            '    distribution_param: {"scale": 1, "seed": 5}\n'
            '<Network>:\n    Q1:\n    Q2:\n    S:\n        destination: 1, 2\n'
            '    A:\n        destination: "s"\n    B:\n        destination: "s"\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=300)
    s = qs.summary()
    assert set(s["q1"]["classes"]) == {"A"} and set(s["q2"]["classes"]) == {"B"}
