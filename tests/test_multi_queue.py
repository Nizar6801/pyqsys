"""MultiQueue (n lines, m servers), phase 2: the core, with general servers
that serve every line in FIFO order (earliest line time first). The server
rules and priorities (phase 3) are in test_multi_queue_rules.py."""
import pytest

import theory
from helpers import ExitSpy, assert_close, make_generator, make_queue
from pyqsys import Distribution, Discipline, MultiQueue, QueueSystem, Router, SubNetwork, replicate


def system(lam, until, warmup=0.0, gen_seed=1, **kwargs):
    """Generator (rate lam) -> MultiQueue "MQ" -> exit. Returns (system, node, summary)."""
    kwargs.setdefault("distribution_param", {"scale": 1, "seed": 5})
    kwargs.setdefault("seed", 3)
    qs = QueueSystem()
    mq = MultiQueue("MQ", stat_indicator=True, **kwargs)
    qs.add_multi_queue(mq)
    qs.add_generator(make_generator(lam, seed=gen_seed), mq)
    qs.run(until=until)
    return qs, mq, qs.summary(warmup=warmup)["MQ"]


def mmck(lam, mu, c, K):
    """M/M/c/K (K = customers in the system at most): L, W, blocking probability."""
    p = theory.birth_death(lambda n: lam if n < K else 0.0, lambda n: min(n, c) * mu, nmax=K)
    L = sum(n * pn for n, pn in enumerate(p))
    accepted = lam * (1 - p[K])
    return {"L": L, "W": L / accepted, "P_block": p[K]}


# --- the same as the standard queues ------------------------------------------------

def test_one_line_one_server_is_exactly_a_queue():
    """Same seeds: the service times are drawn in the same order (FIFO), so the
    run is the same, event for event."""
    results = []
    for kind in ("Queue", "MultiQueue"):
        qs = QueueSystem()
        if kind == "Queue":
            node = make_queue(1, seed=2, name="X")
            qs.add_queue(node)
        else:
            node = MultiQueue("X", distribution_param={"scale": 1, "seed": 2}, stat_indicator=True)
            qs.add_multi_queue(node)
        qs.add_generator(make_generator(0.8), node)
        qs.run(until=2000)
        s = qs.summary(warmup=50)["X"]
        results.append({k: s[k] for k in ("L", "Lq", "W", "Wq", "departures", "N_max")})
    assert results[0] == results[1]


@pytest.mark.slow
@pytest.mark.parametrize("lines", [1, 3])
def test_shared_servers_give_mmc(lines):
    """With a shared pool and FIFO by line time, the lines do not change the
    service order: 1 or 3 lines on 4 servers are both M/M/4."""
    _, _, s = system(3.2, 40_000, warmup=500, lines=lines, servers=4)
    th = theory.mmc(3.2, 1, 4)
    assert_close(s["W"], th["W"], 0.03, "W")
    assert_close(s["Wq"], th["Wq"], 0.06, "Wq")
    assert_close(s["utilization"], 0.8, 0.02, "utilization")
    assert len(s["lines"]) == lines
    assert_close(sum(line["throughput"] for line in s["lines"]), s["throughput"], 1e-9, "lines")


@pytest.mark.slow
def test_waiting_capacity_gives_mmck():
    """One line, 3 servers, 2 waiting places: M/M/3/5."""
    _, _, s = system(3.0, 40_000, warmup=500, servers=3, waiting_room_capacity=2)
    th = mmck(3.0, 1, 3, 5)
    assert_close(s["L"], th["L"], 0.03, "L")
    assert_close(s["W"], th["W"], 0.03, "W")
    assert_close(s["blocking_probability"], th["P_block"], 0.06, "P(block)")
    assert_close(s["rejection_line_full"], 3.0 * th["P_block"], 0.07, "rejections per time unit")
    assert s["rejection_node_full"] == 0


@pytest.mark.slow
def test_total_capacity_gives_mmck_over_several_lines():
    """3 lines without limit, 2 servers, at most 4 waiting in the whole node: M/M/2/6."""
    _, _, s = system(2.0, 40_000, warmup=500, lines=3, servers=2, total_capacity=4)
    th = mmck(2.0, 1, 2, 6)
    assert_close(s["L"], th["L"], 0.03, "L")
    assert_close(s["blocking_probability"], th["P_block"], 0.08, "P(block)")
    assert s["rejection_line_full"] == 0 and s["rejection_node_full"] > 0


@pytest.mark.slow
def test_mm1k():
    _, _, s = system(0.9, 40_000, warmup=500, waiting_room_capacity=3)
    th = theory.mm1k(0.9, 1, 4)
    assert_close(s["L"], th["L"], 0.03, "L")


@pytest.mark.slow
def test_ordered_entry_loss_system():
    """No waiting at all (M/M/3/3): server k carries what servers 1..k-1 lose."""
    _, _, s = system(2.0, 40_000, warmup=500, servers=3, waiting_room_capacity=0)
    expected = theory.ordered_entry_utilization(2.0, 1, 3)
    for k, (u, e) in enumerate(zip(s["server_utilization"], expected)):
        assert_close(u, e, 0.04, "server %d" % k)


def test_replicate_works_on_a_multi_queue():
    def model(seeds):
        qs = QueueSystem()
        mq = MultiQueue("MQ", lines=2, servers=2, seed=seeds.next(),
                        distribution_param={"scale": 1, "seed": seeds.next()}, stat_indicator=True)
        qs.add_multi_queue(mq)
        qs.add_generator(make_generator(1.2, seed=seeds.next()), mq)
        return qs

    res = replicate(model, replications=4, seed=1, until=300)
    assert res["MQ"]["W"].n == 4 and len(res["MQ"]["server_utilization"]) == 2


# --- routing and service order -------------------------------------------------------

def run_recording(lam, until, **kwargs):
    """Run, and record for each arrival who joined which line (and the lines'
    lengths just before)."""
    kwargs.setdefault("distribution_param", {"scale": 1, "seed": 5})
    qs = QueueSystem()
    mq = MultiQueue("MQ", seed=3, stat_indicator=True, **kwargs)
    qs.add_multi_queue(mq)
    qs.add_generator(make_generator(lam), mq)
    choices = []
    original = mq._choose_line

    def recording(candidates, idle):
        lengths = [mq.line_length(i) for i in range(mq.n)]
        line = original(candidates, idle)
        choices.append((line, lengths, list(candidates), any(idle)))
        return line

    mq._choose_line = recording
    qs.run(until=until)
    return qs, mq, choices


def test_jsq_joins_a_shortest_line():
    _, _, choices = run_recording(3.5, 1000, lines=3, servers=4)
    assert len(choices) > 3000
    assert all(lengths[line] == min(lengths) for line, lengths, _, _ in choices)
    assert len({line for line, _, _, _ in choices}) == 3


def test_jsq_d_joins_the_shortest_of_its_sample():
    _, _, choices = run_recording(3.5, 1000, lines=5, servers=4, routing="jsq_d", d=2)
    longer = 0
    for line, lengths, _, _ in choices:
        smaller = sum(1 for n in lengths if n < lengths[line])
        assert smaller <= 3                    # at least one other sampled line is not shorter
        longer += smaller > 0
    assert longer > 100                        # sometimes not a shortest line overall


def test_jsq_d_with_d_equal_to_n_is_jsq():
    a = system(3.5, 500, lines=3, servers=4)[2]
    b = system(3.5, 500, lines=3, servers=4, routing="jsq_d", d=3)[2]
    assert [(l["arrivals"], l["W"]) for l in a["lines"]] == [(l["arrivals"], l["W"]) for l in b["lines"]]


def test_random_routing_spreads_the_customers():
    _, _, s = system(3.5, 2000, lines=4, servers=4, routing="random")
    arrivals = [line["arrivals"] for line in s["lines"]]
    assert min(arrivals) > 0.9 * sum(arrivals) / 4


def test_jiq_with_a_free_server_picks_any_line_otherwise_jsq():
    """Shared pool: when a server is free nobody waits, so every line is idle
    and JIQ picks one at random (not always a shortest). When every server
    is busy, the jsq fallback joins a shortest line."""
    _, _, choices = run_recording(3.0, 1000, lines=3, servers=4, routing="jiq")
    free = [(line, lengths) for line, lengths, _, f in choices if f]
    busy = [(line, lengths) for line, lengths, _, f in choices if not f]
    assert len(free) > 500 and len(busy) > 500
    assert any(lengths[line] > min(lengths) for line, lengths in free)
    assert all(lengths[line] == min(lengths) for line, lengths in busy)


@pytest.fixture
def departed(monkeypatch):
    """Every customer leaving a MultiQueue, in order."""
    left = []
    original = MultiQueue.event_end

    def event_end(self, customer, time):
        original(self, customer, time)
        left.append(customer)

    monkeypatch.setattr(MultiQueue, "event_end", event_end)
    return left


def test_a_free_server_takes_the_earliest_line_time(departed):
    """FIFO across the lines: services start in the order of arrival, even
    with random routing that leaves the lines of different lengths."""
    run_recording(3.8, 500, lines=3, servers=4, routing="random")

    def first(customer, kind):
        return next(e["time"] for e in customer.events if e["type"] == kind)

    pairs = sorted((first(c, "EVENT_ENTER_QUEUE"), first(c, "EVENT_START_PROC")) for c in departed)
    assert len(pairs) > 1500
    starts = [start for _, start in pairs]
    assert starts == sorted(starts)
    assert any(enter < start for enter, start in pairs)        # some did wait


def test_per_server_service_laws():
    """Server 0 always takes 1 time unit, server 1 always 3; server 0 is used first."""
    _, mq, s = system(0.4, 3000, servers=2,
                      service_process=[Distribution.D, Distribution.D],
                      distribution_param=[{"value": 1}, {"value": 3}])
    services = {round(row[2], 9) for row in mq.get_metrics("Basic")[1][1:]}
    assert services == {1.0, 3.0}
    u0, u1 = s["server_utilization"]
    assert u0 > u1 > 0


def test_shared_law_gives_each_server_its_own_stream():
    mq = MultiQueue("MQ", servers=3, distribution_param={"scale": 1, "seed": 7})
    draws = [g.get_random() for g in mq.server_generators]
    assert len(set(draws)) == 3
    again = MultiQueue("MQ", servers=3, distribution_param={"scale": 1, "seed": 7})
    assert draws == [g.get_random() for g in again.server_generators]


# --- capacities and rejection ---------------------------------------------------------

def test_rejection_causes_and_destination():
    qs = QueueSystem()
    overflow = make_queue(50, seed=9, name="OVERFLOW")
    qs.add_queue(overflow)
    mq = MultiQueue("MQ", lines=2, servers=1, waiting_room_capacity=[1, 2],
                    distribution_param={"scale": 1, "seed": 5}, seed=3, stat_indicator=True)
    qs.add_multi_queue(mq, None, overflow)
    qs.add_generator(make_generator(3), mq)
    qs.run(until=500)
    s = qs.summary()
    assert s["MQ"]["rejected"] > 100
    assert s["OVERFLOW"]["arrivals"] == s["MQ"]["rejected"]
    assert s["MQ"]["rejection_node_full"] == 0
    assert_close(s["MQ"]["rejection_line_full"], s["MQ"]["rejected"] / s["MQ"]["end_time"], 1e-9)
    assert max(line["N_max"] for line in s["MQ"]["lines"]) <= 3        # 2 waiting + 1 served


def test_jsq_d_when_sampled_full():
    """Lines of capacity 1: a sample of full lines rejects, unless any_line."""
    common = dict(lines=4, servers=1, routing="jsq_d", d=1, waiting_room_capacity=1)
    rejecting = system(0.8, 2000, **common)[2]
    flexible = system(0.8, 2000, when_sampled_full="any_line", **common)[2]
    assert rejecting["blocking_probability"] > 1.5 * flexible["blocking_probability"]
    assert max(line["N_max"] for line in flexible["lines"]) <= 2


def test_zero_total_capacity_means_no_waiting():
    _, mq, s = system(5, 300, lines=2, servers=2, total_capacity=0)
    assert s["Lq"] == 0 and s["rejected"] > 0 and s["rejection_node_full"] > 0


# --- in a network ----------------------------------------------------------------------

def test_drain_and_listeners():
    qs = QueueSystem()
    mq = MultiQueue("MQ", lines=2, servers=3, distribution_param={"scale": 1, "seed": 5},
                    stat_indicator=True)
    after = make_queue(5, seed=8, name="AFTER")
    qs.add_queue(after)
    qs.add_multi_queue(mq, after)
    qs.add_generator(make_generator(2.5), mq)
    ends = []
    qs.add_listener(lambda e: ends.append(e), {"EVENT_END_PROC"})
    spy = ExitSpy(after)
    qs.run(customer_number=500, drain=True)
    assert len(spy.records) == 500
    assert not mq.list_waiting_customers and not mq.list_customers_benning_served
    assert sum(1 for e in ends if e.node is mq) == 500


def test_router_in_front_of_multi_queues():
    qs = QueueSystem()
    nodes = [MultiQueue("MQ%d" % i, lines=2, servers=2, distribution_param={"scale": 1, "seed": i},
                        stat_indicator=True) for i in range(2)]
    for node in nodes:
        qs.add_multi_queue(node)
    r = Router("R", "jiq", seed=1)
    qs.add_router(r, nodes)
    qs.add_generator(make_generator(3), r)
    qs.run(until=500)
    s = qs.summary()
    assert s["MQ0"]["departures"] > 300 and s["MQ1"]["departures"] > 300


def test_multi_queue_inside_a_sub_network():
    station = SubNetwork("S")
    mq = MultiQueue("MQ", lines=2, servers=2, distribution_param={"scale": 1, "seed": 5},
                    waiting_room_capacity=1, stat_indicator=True)
    station.add_multi_queue(mq)
    qs = QueueSystem()
    qs.add_sub_network(station)
    qs.add_generator(make_generator(2.5), station)
    qs.run(customer_number=400, drain=True)
    s = qs.summary()["S/MQ"]
    assert s["departures"] + s["rejected"] == 400 and s["rejected"] > 0

def test_multi_queue_in_a_pqs_file():
    text = ('<B@MultiQueue>:\n    id: 1\n    name: "bank"\n    lines: 3\n    servers: 2\n'
            '    routing: "jsq_d"\n    d: 2\n    waiting_room_capacity: [3, 3, 5]\n'
            '    service_process: ["M", "D"]\n'
            '    distribution_param: [{"scale": 1, "seed": 1}, {"value": 0.5}]\n'
            '    stat_indicator: True\n'
            '<G@Generator>:\n    id: "g"\n    name: "gen"\n    distribution_param: {"scale": 0.6, "seed": 4}\n'
            '<Network>:\n    B:\n    G:\n        destination: 1\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=500)
    s = qs.summary()["bank"]
    assert s["departures"] > 500 and len(s["lines"]) == 3


# --- validation ----------------------------------------------------------------------

@pytest.mark.parametrize("kwargs, error, message", [
    (dict(lines=0), ValueError, "lines must be a whole number >= 1"),
    (dict(servers=1.5), ValueError, "servers must be a whole number >= 1"),
    (dict(routing="shortest_queue"), ValueError, "unknown routing 'shortest_queue'"),
    (dict(d=2), ValueError, "d is only used with the jsq_d routing"),
    (dict(lines=2, routing="jsq_d", d=3), ValueError, "d = 3 but only 2 lines"),
    (dict(lines=2, routing="jsq_d", when_sampled_full="wait"), ValueError, "unknown when_sampled_full"),
    (dict(when_sampled_full="reject"), ValueError, "only used with the jsq_d routing"),
    (dict(routing="jiq", jiq_fallback="shortest_queue"), ValueError, "unknown jiq_fallback"),
    (dict(jiq_fallback="jsq"), ValueError, "only used with the jiq routing"),
    (dict(servers=2, service_process=[Distribution.M]), ValueError, "service_process has 1 entries"),
    (dict(servers=2, distribution_param=[{"scale": 1}]), ValueError, "distribution_param has 1"),
    (dict(lines=3, waiting_room_capacity=[1, 2]), ValueError, "waiting_room_capacity has 2"),
    (dict(lines=2, waiting_room_capacity=[1, -1]), ValueError, "waiting_room_capacity must be"),
    (dict(total_capacity=-1), ValueError, "total_capacity must be a whole number >= 0"),
    (dict(service_discipline=Discipline.PRIO_PREEMPTIVE), ValueError, "the FIFO and PRIO disciplines"),
    (dict(service_discipline=Discipline.SIRO), ValueError, "the FIFO and PRIO disciplines"),
])
def test_validation(kwargs, error, message):
    kwargs.setdefault("distribution_param", {"scale": 1})
    with pytest.raises(error, match=message):
        MultiQueue("MQ", **kwargs)


def test_add_multi_queue_checks_its_node():
    qs = QueueSystem()
    with pytest.raises(TypeError, match="expected a MultiQueue"):
        qs.add_multi_queue(make_queue(1))
