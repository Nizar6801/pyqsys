"""Priority 3 of Analysis/4_statistics_review.md: warm-up detection (MSER-5),
busy periods, costs, results as a table."""
import pytest

import theory
from helpers import make_generator, make_queue
from pyqsys import (Generator, Queue, QueueSystem, compare, cost_rate, replicate,
                    suggest_warmup, to_dataframe, to_rows)


def run_queue(lam, mu=1.0, servers=1, until=20_000, generator=None, **kwargs):
    qs = QueueSystem()
    q = make_queue(mu, servers=servers, **kwargs)
    qs.add_queue(q)
    qs.add_generator(generator or make_generator(lam), q)
    qs.run(until=until)
    return qs, q


# --- S11: warm-up detection --------------------------------------------------------

def overloaded_start():
    """Arrivals at 1.5 for 300 time units (a backlog builds up), then 0.5:
    the backlog takes about 300 more units to clear."""
    return run_queue(None, generator=Generator("G", rate_schedule=[(0, 1.5), (300, 0.5)],
                                               distribution_param={"seed": 1}))


@pytest.mark.slow
@pytest.mark.parametrize("measure", ["L", "W", "Wq"])
def test_mser_finds_the_end_of_an_overloaded_start(measure):
    qs, q = overloaded_start()
    w = suggest_warmup(q, measure, end_time=qs.end_time)
    assert w["reliable"]
    assert 300 <= w["warmup"] <= 1500, w
    s = qs.summary(warmup=w["warmup"])["Q"]
    assert s["L"] == pytest.approx(theory.mm1(0.5, 1.0)["L"], rel=0.06)
    assert qs.summary()["Q"]["L"] > 2                  # without the warm-up: badly biased


def test_mser_suggests_little_for_a_light_queue():
    qs, q = run_queue(0.5)
    assert suggest_warmup(q, "L", end_time=qs.end_time)["warmup"] <= 0.05 * qs.end_time


def test_mser_says_when_the_run_is_too_short():
    """Still overloaded at the end: the transient never ends in this run."""
    qs, q = run_queue(None, until=280, generator=Generator(
        "G", rate_schedule=[(0, 1.5), (300, 0.5)], distribution_param={"seed": 1}))
    w = suggest_warmup(q, "L", end_time=qs.end_time)
    assert w["reliable"] is False


def test_mser_validation():
    qs, q = run_queue(0.5, until=30)
    with pytest.raises(ValueError, match="measure must be"):
        suggest_warmup(q, "X")
    with pytest.raises(ValueError, match="too few observations"):
        suggest_warmup(q, "W")


# --- S12: busy periods -------------------------------------------------------------

@pytest.mark.slow
def test_busy_periods_of_mm1():
    lam, mu = 0.6, 1.0
    qs, q = run_queue(lam, mu, until=50_000)
    s = qs.summary(warmup=100)["Q"]
    assert s["busy_period_mean"] == pytest.approx(1 / (mu - lam), rel=0.04)
    assert s["idle_period_mean"] == pytest.approx(1 / lam, rel=0.03)
    assert s["busy_periods"] / (qs.end_time - 100) == pytest.approx(lam * (1 - lam / mu), rel=0.03)


def test_busy_periods_of_fixed_times():
    """Arrivals every 4, services of 1: busy 1, idle 3, one busy period per arrival."""
    from pyqsys import Distribution
    qs = QueueSystem()
    q = Queue("Q", service_process=Distribution.D, distribution_param={"value": 1},
              stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("G", Distribution.D, {"value": 4}), q)
    qs.run(until=100)
    s = qs.summary(warmup=2)["Q"]           # starts in an idle period: not counted
    assert s["busy_period_mean"] == pytest.approx(1)
    assert s["idle_period_mean"] == pytest.approx(3)
    assert s["busy_periods"] == 24          # 4, 8, ..., 96 (the one at 100 is not over)


# --- S13: costs --------------------------------------------------------------------------

@pytest.mark.slow
def test_costs_find_the_best_number_of_servers():
    """lambda = 3, mu = 1, a server costs 1 per unit of time, a waiting
    customer 5: the exact cost c + 5 Lq(M/M/c) is lowest with 6 servers."""
    simulated, exact = {}, {}
    for c in range(4, 8):
        qs, q = run_queue(3.0, servers=c)
        simulated[c] = cost_rate(qs, 200, server=1, waiting=5)["total"]
        exact[c] = c + 5 * theory.mmc(3, 1, c)["Lq"]
        assert simulated[c] == pytest.approx(exact[c], rel=0.04), c
    assert min(simulated, key=simulated.get) == min(exact, key=exact.get) == 6


def test_cost_rate_parts():
    qs, q = run_queue(2.0, waiting_room=1, until=2000)
    s = qs.summary(100)["Q"]
    c = cost_rate(qs, 100, waiting=2, in_system={"Q": 1, "OTHER": 9}, server=3, lost=4)
    q_cost = c["nodes"]["Q"]
    assert q_cost["waiting"] == pytest.approx(2 * s["Lq"])
    assert q_cost["in_system"] == pytest.approx(s["L"])
    assert q_cost["servers"] == 3
    assert q_cost["lost"] == pytest.approx(4 * s["rejected"] / (s["end_time"] - 100))
    assert c["total"] == pytest.approx(sum(v for k, v in q_cost.items() if k != "total"))


def two_servers(c):
    def model(seeds):
        qs = QueueSystem()
        g = Generator("G", distribution_param={"scale": 1 / 3, "seed": seeds.next()})
        q = Queue("Q", server_capacity=c, distribution_param={"scale": 1, "seed": seeds.next()},
                  stat_indicator=True)
        qs.add_queue(q)
        qs.add_generator(g, q)
        return qs
    return model


def test_costs_in_replicate_and_compare():
    costs = {"server": 1, "waiting": 5}
    res = replicate(two_servers(5), replications=4, seed=1, warmup=100, until=2000, costs=costs)
    assert res["(cost)"]["total"].n == 4 and res["(cost)"]["Q"].mean == res["(cost)"]["total"].mean
    diff = compare(two_servers(5), two_servers(6), replications=4, seed=1, warmup=100,
                   until=2000, costs=costs)
    d = diff["difference"]["(cost)"]["total"]
    assert d.mean == pytest.approx(diff["B"]["(cost)"]["total"].mean - diff["A"]["(cost)"]["total"].mean)


# --- S14: results as a table --------------------------------------------------------

def test_to_rows_of_a_summary_and_of_replications():
    qs, q = run_queue(1.5, servers=2, until=500)
    rows = to_rows(qs.summary())
    by_measure = {(r["node"], r["measure"]): r["value"] for r in rows}
    assert by_measure[("Q", "L")] == qs.summary()["Q"]["L"]
    assert ("Q", "server_utilization[2]") in by_measure
    assert all(set(r) == {"node", "measure", "value"} for r in rows)

    res = replicate(two_servers(5), replications=3, seed=1, until=300)
    rows = to_rows(res)
    w = next(r for r in rows if r["node"] == "Q" and r["measure"] == "W")
    assert w["mean"] == res["Q"]["W"].mean and w["n"] == 3
    assert any(r["node"] == "(network)" for r in rows)


def test_to_rows_of_one_node_and_of_classes():
    qs = QueueSystem()
    q = make_queue(2.0)
    qs.add_queue(q)
    qs.add_generator(Generator("A", distribution_param={"scale": 1, "seed": 1}, customer_class="A"), q)
    qs.run(until=300)
    rows = to_rows(qs.summary()["Q"])
    assert any(r["measure"] == "W" for r in rows)
    assert any(r["node"] == "/A" and r["measure"] == "W" for r in rows)


def test_to_dataframe():
    pd = pytest.importorskip("pandas")
    qs, q = run_queue(1.0, until=300)
    df = to_dataframe(qs.summary())
    assert isinstance(df, pd.DataFrame) and list(df.columns) == ["node", "measure", "value"]
