"""MultiQueue, phase 4: jockeying (customers moving to a shorter line)."""
import numpy as np
import pytest

import theory
from helpers import make_generator
from pyqsys import Distribution, MultiQueue, QueueSystem, Seeds, replicate
from pyqsys.pqs_customer import Customer


# --- driving the node by hand ----------------------------------------------------------

def bare(**kwargs):
    """A MultiQueue outside any network, services of length 10, the events it
    schedules kept in `scheduled`."""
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


def queue_up(mq, line, count, time=0.0, priority=0):
    """Put `count` customers at the end of a line, as if they had arrived."""
    added = []
    for k in range(count):
        c = Customer(len(mq.scheduled) * 100 + line * 10 + k, priority=priority)
        c._mq_line, c._mq_line_time, c._mq_arrival = line, time, time
        c.add_event(mq, "EVENT_ENTER_QUEUE", time)
        mq.lines[line].append(c)
        added.append(c)
    return added


def busy(mq, server, line, time=0.0):
    """Server `server` serving a customer from `line`."""
    c = Customer(1000 + server)
    c._mq_line, c._mq_line_time, c._mq_arrival = line, time, time
    mq._start(c, server, time)
    return c


def test_the_last_customer_moves_and_starts_again_at_the_back():
    """Shared pool (counts waiting customers): 4 waiting in line 0, none in
    line 1. Moves while the gap is above 1: 4-0 -> 3-1 -> 2-2."""
    mq = bare(lines=2, servers=1, jockeying=True)
    busy(mq, 0, 0)
    first, second, third, fourth = queue_up(mq, 0, 4)
    mq._jockey(5.0)
    assert mq.lines[0] == [first, second] and mq.lines[1] == [fourth, third]
    for moved in (third, fourth):
        assert moved._mq_line == 1 and moved._mq_line_time == 5.0
        assert moved.events[-1]["type"] == "EVENT_JOCKEY"
    assert not any(e["type"] == "EVENT_JOCKEY" for e in first.events)


def test_the_threshold():
    mq = bare(lines=2, servers=1, jockeying=True, jockey_threshold=2)
    busy(mq, 0, 0)
    queue_up(mq, 0, 3)
    mq._jockey(1.0)
    assert [len(line) for line in mq.lines] == [2, 1]          # 3-0: moves; 2-1: stays


def test_a_move_to_a_free_server_starts_at_once():
    """Fixed servers (count waiting + in service): line 1's server is idle."""
    mq = bare(lines=2, servers=2, jockeying=True, server_rules=[{"lines": [0]}, {"lines": [1]}])
    busy(mq, 0, 0)
    a, b = queue_up(mq, 0, 2)                                    # line 0 counts 3, line 1 counts 0
    mq._jockey(2.0)
    assert b._mq_server == 1 and b._mq_line == 1 and b._service_start == 2.0
    assert mq.lines == [[a], []]                                 # 2-1: stays


def test_fixed_servers_count_customers_in_service():
    """Fixed servers: 1 waiting + 1 served in line 0 against 1 served in line 1
    is a gap of 1, no move. A shared pool would compare waiting only."""
    fixed = bare(lines=2, servers=2, jockeying=True, server_rules=[{"lines": [0]}, {"lines": [1]}])
    busy(fixed, 0, 0)
    busy(fixed, 1, 1)
    queue_up(fixed, 0, 2)
    fixed._jockey(1.0)
    assert [len(line) for line in fixed.lines] == [1, 1]         # 3-1 -> 2-2
    shared = bare(lines=2, servers=2, jockeying=True)
    busy(shared, 0, 0)
    busy(shared, 1, 0)
    queue_up(shared, 0, 1)
    shared._jockey(1.0)
    assert [len(line) for line in shared.lines] == [1, 0]        # waiting 1-0: no move


def test_no_move_without_room_or_an_eligible_server():
    mq = bare(lines=2, servers=1, jockeying=True, waiting_room_capacity=[None, 0])
    busy(mq, 0, 0)
    queue_up(mq, 0, 3)
    mq._jockey(1.0)
    assert [len(line) for line in mq.lines] == [3, 0]            # line 1 has no waiting room
    rules = [{"lines": [0]}, {"lines": [1], "priorities": [0], "mode": "exclusive"}]
    mq = bare(lines=2, servers=2, jockeying=True, server_rules=rules)
    busy(mq, 0, 0)
    busy(mq, 1, 1)
    queue_up(mq, 0, 3, priority=1)
    mq._jockey(1.0)
    assert [len(line) for line in mq.lines] == [3, 0]            # nobody in line 1 serves priority 1
    queue_up(mq, 0, 1, priority=0)
    mq._jockey(2.0)
    assert [len(line) for line in mq.lines] == [3, 1]            # the last one is priority 0: moves


def test_longest_line_first_then_shortest_target():
    mq = bare(lines=3, servers=1, jockeying=True, seed=1)
    busy(mq, 0, 0)
    queue_up(mq, 0, 3)
    queue_up(mq, 1, 5)
    queue_up(mq, 2, 1)
    moves = []
    original = mq._move

    def recording(customer, i, j, time):
        moves.append((i, j))
        original(customer, i, j, time)

    mq._move = recording
    mq._jockey(1.0)
    assert moves[0] == (1, 2)                                    # 5 waiting -> 1 waiting
    assert max(len(line) for line in mq.lines) - min(len(line) for line in mq.lines) <= 1


def test_no_jockeying_by_default():
    mq = bare(lines=2, servers=1)
    busy(mq, 0, 0)
    queue_up(mq, 0, 4)
    mq._jockey(1.0)
    assert [len(line) for line in mq.lines] == [4, 0]


# --- in a run ----------------------------------------------------------------------------

def fixed_lines_model(n, lam, jockeying=True, routing="random", listener=None):
    def build(seeds):
        qs = QueueSystem()
        mq = MultiQueue("MQ", lines=n, servers=n, routing=routing, seed=seeds.next(),
                        server_rules=[{"lines": [i]} for i in range(n)],
                        distribution_param=[{"scale": 1, "seed": seeds.next()} for _ in range(n)],
                        jockeying=jockeying, stat_indicator=True)
        qs.add_multi_queue(mq)
        qs.add_generator(make_generator(lam, seed=seeds.next()), mq)
        if listener is not None:
            qs.add_listener(lambda event: listener(mq))
        return qs
    return build


def test_lines_never_differ_by_more_than_the_threshold():
    gaps = []

    def gap(mq):
        lengths = [mq.line_length(i) for i in range(mq.n)]
        gaps.append(max(lengths) - min(lengths))

    qs = fixed_lines_model(3, 2.4, listener=gap)(Seeds(np.random.SeedSequence(1)))
    qs.run(until=2000)
    s = qs.summary()["MQ"]
    assert len(gaps) > 15_000 and max(gaps) == 1
    assert s["jockeys"] > 1000


def test_jockey_statistics():
    qs = fixed_lines_model(3, 2.4)(Seeds(np.random.SeedSequence(2)))
    qs.run(until=2000)
    s = qs.summary()["MQ"]
    lines = s["lines"]
    assert sum(line["jockeys_in"] for line in lines) == sum(line["jockeys_out"] for line in lines) \
        == s["jockeys"] > 0
    assert s["jockey_rate"] == pytest.approx(s["jockeys"] / s["end_time"])
    # a line's times start when the customer joined it: shorter than in the node
    mean_line_w = sum(line["W"] * line["departures"] for line in lines) / sum(
        line["departures"] for line in lines)
    assert mean_line_w < s["W"]
    assert sum(line["departures"] for line in lines) == s["departures"]


@pytest.mark.slow
@pytest.mark.parametrize("n, lam", [(2, 1.4), (3, 2.4)])
def test_fixed_lines_with_jockeying_give_mmn(n, lam):
    """Every server fixed to its own line, threshold 1: no server is idle while
    a customer waits, so the number in the node is that of an M/M/n. (40
    replications of this node and of a Queue with n servers agree within
    0.3 %; L varies a lot between short runs, hence 16 replications for n = 2.)"""
    res = replicate(fixed_lines_model(n, lam), replications=16 if n == 2 else 8, seed=7,
                    warmup=500, until=15_000)
    th = theory.mmc(lam, 1, n)
    for measure in ("L", "W"):
        estimate = res["MQ"][measure]
        assert estimate.low - 0.02 * th[measure] <= th[measure] <= estimate.high + 0.02 * th[measure], \
            (measure, estimate.mean, th[measure])


@pytest.mark.slow
def test_jockeying_shortens_the_wait():
    """With JSQ routing the gain is small (arrivals already balance the lines);
    with random routing it is large (M/M/1 -> M/M/3)."""
    def mean(policy, jockeying):
        qs = fixed_lines_model(3, 2.4, jockeying, policy)(Seeds(np.random.SeedSequence(3)))
        qs.run(until=10_000)
        return qs.summary(warmup=200)["MQ"]["W"]

    assert mean("jsq", True) < mean("jsq", False)
    assert mean("random", True) < 0.5 * mean("random", False)


def test_jockeying_in_a_pqs_file():
    text = ('<B@MultiQueue>:\n    id: 1\n    name: "bank"\n    lines: 2\n    servers: 2\n'
            '    routing: "random"\n    seed: 2\n    jockeying: True\n    jockey_threshold: 1\n'
            '    server_rules: [{"lines": [0]}, {"lines": [1]}]\n'
            '    distribution_param: {"scale": 1, "seed": 1}\n    stat_indicator: True\n'
            '<G@Generator>:\n    id: "g"\n    name: "gen"\n    distribution_param: {"scale": 0.6, "seed": 4}\n'
            '<Network>:\n    B:\n    G:\n        destination: 1\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=1000)
    assert qs.summary()["bank"]["jockeys"] > 50


@pytest.mark.parametrize("kwargs, error, message", [
    (dict(jockey_threshold=2), ValueError, "jockey_threshold is only used with jockeying=True"),
    (dict(jockeying=True, jockey_threshold=0), ValueError, "jockey_threshold must be a whole number >= 1"),
    (dict(jockeying=True, jockey_threshold=1.5), ValueError, "jockey_threshold must be a whole number"),
    (dict(jockeying="yes"), TypeError, "jockeying must be True or False"),
])
def test_validation(kwargs, error, message):
    with pytest.raises(error, match=message):
        MultiQueue("MQ", lines=2, distribution_param={"scale": 1}, **kwargs)
