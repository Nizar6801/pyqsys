"""Impatient customers (balking, reneging) and time-varying arrival rates."""
import math

import numpy as np
import pytest

import theory
from helpers import ExitSpy, assert_close, make_generator, make_queue, summary
from pyqsys import Distribution, Generator, ParserException, Queue, QueueSystem, SubNetwork


def build(queue, lam, generator=None):
    qs = QueueSystem()
    qs.add_queue(queue)
    qs.add_generator(generator or make_generator(lam), queue)
    return qs


def system(queue, lam, until, generator=None):
    qs = build(queue, lam, generator)
    qs.run(until=until)
    return qs


# --- balking ----------------------------------------------------------------------

@pytest.mark.slow
def test_balking_matches_theory():
    """Join with probability 1/(n+1): the number in the system is Poisson(rho),
    even with rho = 2 > 1."""
    q = Queue("Q", distribution_param={"scale": 1 / 2, "seed": 2}, stat_indicator=True,
              balking=lambda n: n / (n + 1))
    s = system(q, 4, 20_000).summary(warmup=100)["Q"]
    th = theory.mm1_balking(4, 2)
    assert_close(s["L"], th["L"], 0.04, "L")
    assert_close(s["balking_probability"], th["P_balk"], 0.03, "P(balk)")
    assert_close(s["throughput"], th["throughput"], 0.03, "throughput")


def test_balking_list_equals_the_same_function():
    probabilities = [0.0, 0.3, 0.6, 0.9]          # 0.9 for 3 customers or more

    def run(balking):
        q = Queue("Q", distribution_param={"scale": 0.3, "seed": 2}, stat_indicator=True,
                  balking=balking)
        system(q, 3, 2000)
        return summary(q)
    assert run(probabilities) == run(lambda n: probabilities[min(n, 3)])


def test_balking_customers_go_to_the_rejection_destination():
    qs = QueueSystem()
    q = Queue("Q", distribution_param={"scale": 1, "seed": 2}, stat_indicator=True,
              balking=[0, 1])                          # nobody joins a busy server
    other = make_queue(50, name="OTHER", servers=10)
    qs.add_queue(other)
    qs.add_queue(q, None, other)
    qs.add_generator(make_generator(2), q)
    spy = ExitSpy(q)
    qs.run(until=200)
    s = qs.summary()["Q"]
    assert s["balked"] > 0 and s["Lq"] == 0             # nobody ever waits
    assert qs.summary()["OTHER"]["arrivals"] == s["balked"]
    balked = [c for _, c, rejected, _ in spy.records if rejected]
    assert len(balked) == s["balked"]
    assert all(any(e["type"] == "EVENT_BALK" and e["queue"] is q for e in c.events)
               for c in balked)


@pytest.mark.parametrize("balking", [[], [0.5, 1.5], "0.5", [True]])
def test_balking_validation(balking):
    with pytest.raises(ValueError):
        Queue("Q", distribution_param={"scale": 1}, balking=balking)


def test_balking_function_must_return_a_probability():
    q = Queue("Q", distribution_param={"scale": 1, "seed": 1}, balking=lambda n: 2)
    with pytest.raises(ValueError, match="between 0 and 1"):
        system(q, 1, 10)


# --- reneging -------------------------------------------------------------------

@pytest.mark.slow
def test_reneging_matches_theory():
    """M/M/1+M: lambda = mu = 4, patience exponential with mean 1."""
    q = Queue("Q", distribution_param={"scale": 1 / 4, "seed": 2}, stat_indicator=True,
              patience_process=Distribution.M, patience_param={"scale": 1, "seed": 5})
    s = system(q, 4, 20_000).summary(warmup=100)["Q"]
    th = theory.mm1_impatient(4, 4, 1)
    for key, measure in (("L", "L"), ("Lq", "Lq"), ("throughput", "throughput")):
        assert_close(s[key], th[measure], 0.04, key)
    assert_close(s["abandonment_probability"], th["P_abandon"], 0.05, "P(abandon)")


def test_customers_in_service_never_renege():
    q = Queue("Q", distribution_param={"scale": 1 / 4, "seed": 2}, stat_indicator=True,
              patience_param={"scale": 0.2, "seed": 5})     # very impatient
    qs = build(q, 4)
    spy = ExitSpy(q)                 # after the queue is added: that sets its callbacks
    qs.run(until=500)
    served = [c for _, c, rejected, _ in spy.records if not rejected]
    reneged = [c for _, c, rejected, _ in spy.records if rejected]
    assert served and reneged
    assert not any(e["type"] == "EVENT_RENEGE" for c in served for e in c.events)
    for c in reneged:                                    # left while waiting, never started
        types = [e["type"] for e in c.events]
        assert "EVENT_START_PROC" not in types and types[-1] == "EVENT_RENEGE"


def test_listeners_do_not_see_stale_renege_events():
    q = Queue("Q", distribution_param={"scale": 1 / 4, "seed": 2}, stat_indicator=True,
              patience_param={"scale": 1, "seed": 5})
    qs = QueueSystem()
    qs.add_queue(q)
    qs.add_generator(make_generator(4), q)
    reneges = []
    qs.add_listener(reneges.append, event_types=["EVENT_RENEGE"])
    qs.run(until=500)
    assert len(reneges) == qs.summary()["Q"]["abandoned"] > 0


def test_reneging_inside_a_sub_network():
    qs = QueueSystem()
    station = SubNetwork("S")
    q = Queue("Q", distribution_param={"scale": 1 / 4, "seed": 2}, stat_indicator=True,
              patience_param={"scale": 0.5, "seed": 5})
    station.add_queue(q)
    qs.add_sub_network(station)
    qs.add_generator(make_generator(4), station)
    qs.run(until=500)
    assert qs.summary()["S/Q"]["abandoned"] > 0


# --- time-varying arrival rates -------------------------------------------------

def arrivals_by_hour(generator, until):
    """Creation times of the customers made by `generator` until `until`."""
    qs = QueueSystem()
    q = make_queue(100, servers=50)
    qs.add_queue(q)
    qs.add_generator(generator, q)
    spy = ExitSpy(q)
    qs.run(until=until, drain=True)
    return np.sort([c.events[0]["time"] for _, c, _, _ in spy.records])


@pytest.mark.slow
def test_daily_rate_schedule():
    g = Generator("G", rate_schedule=[(0, 2), (8, 5), (17, 1)], schedule_period=24,
                  distribution_param={"seed": 3})
    t = arrivals_by_hour(g, 24 * 200) % 24
    for lo, hi, rate in ((0, 8, 2), (8, 17, 5), (17, 24, 1)):
        expected = rate * (hi - lo) * 200
        assert abs(((t >= lo) & (t < hi)).sum() - expected) < 4 * math.sqrt(expected)


@pytest.mark.slow
def test_rate_function():
    def rate(t):
        return 3 + 2 * math.sin(2 * math.pi * t / 10)
    g = Generator("G", rate_function=rate, max_rate=5, distribution_param={"seed": 4})
    t = arrivals_by_hour(g, 10 * 300) % 10
    high, low = ((t >= 0) & (t < 5)).sum(), ((t >= 5) & (t < 10)).sum()
    # integral of the rate: 15 + 20/pi over the first half period, 15 - 20/pi over the second
    for n, expected in ((high, (15 + 20 / math.pi) * 300), (low, (15 - 20 / math.pi) * 300)):
        assert abs(n - expected) < 4 * math.sqrt(expected)


def test_schedule_ending_at_zero_stops_the_arrivals():
    g = Generator("G", rate_schedule=[(0, 5), (10, 0)], distribution_param={"seed": 1})
    t = arrivals_by_hour(g, 1000)
    assert t.max() < 10 and 30 < len(t) < 80


def test_same_seed_same_arrivals():
    def run():
        return arrivals_by_hour(Generator("G", rate_schedule=[(0, 2), (5, 4)], schedule_period=10,
                                          distribution_param={"seed": 9}), 100)
    assert np.array_equal(run(), run())


@pytest.mark.parametrize("kwargs", [
    dict(rate_schedule=[(1, 2)]),                          # must start at 0
    dict(rate_schedule=[(0, 2), (0, 3)]),                  # starts must increase
    dict(rate_schedule=[(0, -1)]),
    dict(rate_schedule=[(0, 0)]),
    dict(rate_schedule=[(0, 2), (5, 1)], schedule_period=3),
    dict(rate_function=lambda t: 1),                       # needs max_rate
    dict(rate_function=lambda t: 1, max_rate=1, rate_schedule=[(0, 1)]),
    dict(schedule_period=24),                              # nothing to repeat
    dict(rate_schedule=[(0, 1)], distribution_param={"seed": 1, "scale": 2}),
])
def test_rate_validation(kwargs):
    kwargs.setdefault("distribution_param", {"seed": 1})
    with pytest.raises((ValueError, TypeError)):
        Generator("G", **kwargs)


def test_plain_generators_are_unchanged():
    """No schedule: exactly the same arrivals as before (same draws)."""
    g = make_generator(2, seed=7)
    t = arrivals_by_hour(g, 50)
    from pyqsys import RandomGenerator
    r = RandomGenerator(Distribution.M, scale=0.5, seed=7)
    expected = [0.0]
    while True:
        nxt = expected[-1] + r.get_random()
        if nxt > 50:
            break
        expected.append(nxt)
    assert len(t) == len(expected) and np.allclose(t, expected)


# --- .pqs files ------------------------------------------------------------------

def test_impatience_and_schedules_in_a_pqs_file():
    text = ('<G@Generator>:\n    id: "g"\n    name: "gen"\n'
            '    rate_schedule: [[0, 2], [8, 6], [17, 1]]\n    schedule_period: 24\n'
            '    distribution_param: {"seed": 1}\n'
            '<Q@Queue>:\n    id: 1\n    name: "q"\n    distribution_param: {"scale": 0.25, "seed": 2}\n'
            '    balking: [0, 0, 0.5, 1]\n'
            '    patience_param: {"scale": 1, "seed": 3}\n    stat_indicator: True\n'
            '<Network>:\n    Q:\n        destination: None\n    G:\n        destination: 1\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=24 * 20)
    s = qs.summary()["q"]
    assert s["balked"] > 0 and s["abandoned"] > 0
