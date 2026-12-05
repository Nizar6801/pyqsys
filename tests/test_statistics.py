"""summary() with warm-up, run(until=...), replications and confidence intervals."""
import math

import pytest

import theory
from helpers import assert_close, make_generator, make_queue, single_queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.node.pqs_queue import _queue_metrics_2, queue
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object
from pyqsys.node.pqs_timeshare_queue import ps_queue
from pyqsys.pqs_distribution import distribution
from pyqsys.pqs_queue_system import queue_system
from pyqsys.statistics import Seeds, confidence_interval, replicate, t_quantile

N = 60_000


# --- summary(): exact windowing on a hand-made history --------------------------

def test_summary_window_is_exact():
    """One server. Customer A: in 1, out 3. Customer B: in 5, out 9.
    Window [2, 10]: one customer present during [2, 3] and [5, 9] = 5 time units."""
    node = qn_abstract_object("Q")
    m = _queue_metrics_2("Q", collect_data=True)

    def visit(enter):
        return [{"queue": node, "type": "EVENT_ENTER_QUEUE", "time": enter},
                {"queue": node, "type": "EVENT_START_PROC", "time": enter}]

    m.customer_arrival(0, 1, 1.0)
    m.customer_departure(0, 0, 3.0, visit(1.0), node)
    m.customer_arrival(0, 1, 5.0)
    m.customer_departure(0, 0, 9.0, visit(5.0), node)

    s = m.summary(warmup=2.0, end_time=10.0, servers=1)
    assert s["L"] == pytest.approx(5 / 8)
    assert s["Lq"] == 0
    assert s["utilization"] == pytest.approx(5 / 8)
    assert s["W"] == pytest.approx(4.0)        # only B entered after the warm-up
    assert s["customers_measured"] == 1
    assert s["departures"] == 2                # both left inside the window
    assert s["throughput"] == pytest.approx(2 / 8)
    assert s["arrivals"] == 1
    assert s["blocking_probability"] == 0


def test_summary_without_warmup_matches_get_metrics():
    _, q = single_queue(2, 4, 5000)
    numbers, times = q.get_metrics("Full")
    s = q.summary()
    assert s["L"] == pytest.approx(numbers[-1][6])
    assert s["Lq"] == pytest.approx(numbers[-1][7])
    assert s["W"] == pytest.approx(times[-1][4])
    assert s["Wq"] == pytest.approx(times[-1][5])


@pytest.mark.parametrize("warmup, end", [(-1, 10), (10, 10), (20, 10)])
def test_summary_rejects_an_empty_window(warmup, end):
    _, q = single_queue(2, 4, 100)
    with pytest.raises(ValueError):
        q.summary(warmup=warmup, end_time=end)


# --- summary(): the measures agree with theory ---------------------------------

@pytest.mark.slow
def test_summary_mm2_utilization_and_throughput():
    lam, mu, c = 3, 2, 2
    qs, q = single_queue(lam, mu, N, servers=c)
    s, th = qs.summary(warmup=100)["Q"], theory.mmc(lam, mu, c)
    assert_close(s["utilization"], lam / (c * mu), 0.03, "M/M/2 utilisation")
    assert_close(s["throughput"], lam, 0.03, "throughput")
    assert_close(s["W"], th["W"], 0.06, "W")


@pytest.mark.slow
def test_summary_mm1k_blocking_probability():
    lam, mu, K = 3, 4, 3
    qs, q = single_queue(lam, mu, N, waiting_room=K - 1)
    s, th = qs.summary(warmup=100)["Q"], theory.mm1k(lam, mu, K)
    assert_close(s["blocking_probability"], th["P_block"], 0.05, "blocking probability")
    assert_close(s["throughput"], th["lam_eff"], 0.03, "throughput = lambda (1 - P_block)")
    assert_close(s["L"], th["L"], 0.05, "L")


@pytest.mark.slow
def test_summary_ps_queue_utilization():
    lam, mu = 2, 4
    qs = queue_system()
    q = ps_queue("PS", quantum=0.01, stat_indicator=True, distribution_param={"scale": 1 / mu, "seed": 2})
    qs.add_ps_queue(q)
    qs.add_generator(make_generator(lam), q)
    qs.run(30_000)
    s = qs.summary(warmup=100)["PS"]
    assert_close(s["utilization"], lam / mu, 0.03, "PS utilisation (busy fraction)")
    assert_close(s["W"], theory.mm1(lam, mu)["W"], 0.06, "PS W")


def test_section_summary():
    gamma, mu, p = 2, 6, 0.25
    qs = queue_system()
    section = section_edge("SECTION", stat_indicator=True)
    q1 = make_queue(mu, name="Q1")
    split = flow_splitter("SPLIT", [p, 1 - p], seed=7)
    qs.add_generator(make_generator(gamma), section)
    qs.add_queue(q1, split)
    qs.add_section_edge(section, [q1, None])
    qs.add_flow_splitter(split, [q1, section])
    qs.run(until=5000)
    s = qs.summary(warmup=100)
    th = theory.mm1(gamma / (1 - p), mu)
    assert set(s) == {"SECTION", "Q1"}
    assert_close(s["SECTION"]["W"], th["L"] / gamma, 0.08, "time in section")
    assert_close(s["SECTION"]["throughput"], gamma, 0.05, "exits per unit of time")
    assert_close(s["SECTION"]["L"], th["L"], 0.08, "customers in section")


def test_system_summary_needs_a_run_and_skips_nodes_without_stats():
    qs = queue_system()
    with pytest.raises(RuntimeError, match="run the simulation"):
        qs.summary()
    q = queue("Q", distribution_param={"scale": 0.25, "seed": 1})  # no stat_indicator
    qs.add_queue(q)
    qs.add_generator(make_generator(2), q)
    qs.run(100)
    assert qs.summary() == {}


# --- run(until=...) ---------------------------------------------------------

def test_run_until_stops_at_the_time_limit():
    qs = queue_system()
    q = make_queue(4)
    qs.add_queue(q)
    qs.add_generator(make_generator(2), q)
    qs.run(until=500)
    assert qs.end_time == 500
    assert qs.scheduler.get_current_time() <= 500
    assert qs.scheduler.next_event_time() > 500   # the next event was left alone
    s = qs.summary()["Q"]
    assert s["end_time"] == 500
    assert_close(s["arrivals"], 2 * 500, 0.1, "arrivals in 500 time units")


def test_run_until_and_customer_number_stop_at_the_first_limit():
    qs = queue_system()
    q = make_queue(4)
    qs.add_queue(q)
    qs.add_generator(make_generator(2), q)
    qs.run(customer_number=50, until=10_000)
    assert qs.end_time < 10_000                  # 50 customers came long before
    assert qs.end_time == qs.scheduler.get_current_time()


def test_run_needs_a_stopping_rule():
    # there is no default length any more (it was 10 customers, far too few)
    qs = queue_system()
    q = make_queue(4)
    qs.add_queue(q)
    qs.add_generator(make_generator(2), q)
    with pytest.raises(ValueError, match="say when the run stops"):
        qs.run()
    assert qs.end_time is None                   # nothing was simulated
    qs.run(10)                                   # a positional number still works
    assert sum(1 for _, kind in q.metrics_2.event_log if kind in ("in", "reject")) <= 10


@pytest.mark.parametrize("until, exc", [(0, ValueError), (-5, ValueError), ("10", TypeError)])
def test_run_until_validation(until, exc):
    qs = queue_system()
    with pytest.raises(exc):
        qs.run(until=until)


def test_run_cqn_end_time_is_the_horizon():
    qs = queue_system(seed=1)
    q = make_queue(1)
    qs.add_queue(q, q)
    qs.run_CQN(2, 50)
    assert qs.end_time == 50


# --- replications and confidence intervals ----------------------------------

def _mm1_model(seeds, lam=2, mu=4):
    qs = queue_system()
    q = queue("Q", stat_indicator=True, distribution_param={"scale": 1 / mu, "seed": seeds.next()})
    qs.add_queue(q)
    qs.add_generator(make_generator(lam, seed=seeds.next()), q)
    return qs


@pytest.mark.slow
def test_replications_cover_the_theory():
    r = replicate(_mm1_model, replications=20, seed=1, warmup=100, until=2000)["Q"]
    th = theory.mm1(2, 4)
    for key in ("L", "W", "Wq"):
        assert r[key].low <= th[key] <= r[key].high, (key, r[key])
    assert r["utilization"].low <= 0.5 <= r["utilization"].high
    assert r["W"].n == 20 and len(r["W"].values) == 20


def test_replications_are_reproducible_and_independent():
    a = replicate(_mm1_model, replications=5, seed=3, until=200)["Q"]["W"]
    b = replicate(_mm1_model, replications=5, seed=3, until=200)["Q"]["W"]
    c = replicate(_mm1_model, replications=5, seed=4, until=200)["Q"]["W"]
    assert a.values == b.values                  # same master seed, same results
    assert a.values != c.values
    assert len(set(a.values)) == 5               # the replications differ


def test_more_replications_give_a_narrower_interval():
    few = replicate(_mm1_model, replications=5, seed=1, until=300)["Q"]["W"]
    many = replicate(_mm1_model, replications=40, seed=1, until=300)["Q"]["W"]
    assert many.half_width < few.half_width


def test_seeds_are_distinct():
    import numpy as np
    seeds = Seeds(np.random.SeedSequence(1))
    values = [seeds.next() for _ in range(100)]
    assert len(set(values)) == 100


def test_replicate_validation():
    with pytest.raises(ValueError):
        replicate(_mm1_model, replications=1, until=10)


def test_confidence_interval():
    e = confidence_interval([1.0, 2.0, 3.0, 4.0, 5.0], 0.95)
    assert e.mean == 3.0
    std = math.sqrt(2.5)
    assert e.half_width == pytest.approx(2.776 * std / math.sqrt(5))
    assert (e.low, e.high) == pytest.approx((3.0 - e.half_width, 3.0 + e.half_width))
    with pytest.raises(ValueError):
        confidence_interval([1.0])


@pytest.mark.parametrize("confidence, df, expected", [
    (0.95, 1, 12.706), (0.95, 29, 2.045), (0.90, 10, 1.812), (0.99, 120, 2.617),
    (0.95, 10**9, 1.960),
])
def test_t_quantile_table(confidence, df, expected):
    assert t_quantile(confidence, df) == pytest.approx(expected, abs=0.001)


def test_t_quantile_interpolation_matches_scipy():
    stats = pytest.importorskip("scipy.stats")
    for confidence in (0.90, 0.95, 0.99):
        for df in list(range(1, 150)) + [500, 5000]:
            exact = stats.t.ppf((1 + confidence) / 2, df)
            assert t_quantile(confidence, df) == pytest.approx(exact, abs=0.001)


def test_t_quantile_validation():
    with pytest.raises(ValueError):
        t_quantile(0.8, 10)
    with pytest.raises(ValueError):
        t_quantile(0.95, 0)


# --- batch means: one long run ------------------------------------------------

@pytest.fixture(scope="module")
def long_mm1():
    qs = queue_system()
    q = make_queue(4)
    qs.add_queue(q)
    qs.add_generator(make_generator(2), q)
    qs.run(until=40_000)
    return qs, q


@pytest.mark.slow
def test_batch_means_cover_the_theory(long_mm1):
    from pyqsys import batch_means
    qs, q = long_mm1
    r = batch_means(q, batches=20, warmup=100, end_time=qs.end_time)
    th = theory.mm1(2, 4)
    expected = dict(th, utilization=0.5, throughput=2.0)
    for key in ("L", "Lq", "W", "Wq", "utilization", "throughput"):
        assert r[key].low <= expected[key] <= r[key].high, (key, r[key])
        assert r[key].n == 20 and len(r[key].values) == 20
        # no sign of positive correlation (2 / sqrt(20) ~ 0.45 is the noise level)
        assert r["lag1_autocorrelation"][key] < 2 / 20 ** 0.5, key


@pytest.mark.slow
def test_batch_time_slices_equal_summary_windows(long_mm1):
    import numpy as np
    from pyqsys import batch_means
    qs, q = long_mm1
    r = batch_means(q, batches=10, warmup=100, end_time=qs.end_time)
    edges = np.linspace(100, qs.end_time, 11)
    for i in range(10):
        window = q.summary(warmup=edges[i], end_time=edges[i + 1])
        for key in ("L", "Lq", "utilization"):
            assert r[key].values[i] == pytest.approx(window[key], rel=1e-12, abs=1e-12)


def test_batch_means_for_a_section_and_a_ps_queue():
    from pyqsys import batch_means
    qs = queue_system()
    section = section_edge("SECTION", stat_indicator=True)
    q = ps_queue("PS", quantum=0.01, stat_indicator=True, distribution_param={"scale": 0.25, "seed": 2})
    qs.add_generator(make_generator(2), section)
    qs.add_ps_queue(q, section)
    qs.add_section_edge(section, [q, None])
    qs.run(until=2000)
    sec = batch_means(section, batches=5, warmup=50, end_time=qs.end_time)
    assert set(sec) == {"L", "W", "throughput", "lag1_autocorrelation"}
    ps = batch_means(q, batches=5, warmup=50, end_time=qs.end_time)
    assert 0.3 < ps["utilization"].mean < 0.7          # busy fraction, rho = 0.5


@pytest.mark.parametrize("batches, message", [(1, "batches must be"), (10_000, "not enough")])
def test_batch_means_validation(batches, message):
    from pyqsys import batch_means
    _, q = single_queue(2, 4, 500)
    with pytest.raises(ValueError, match=message):
        batch_means(q, batches=batches)
