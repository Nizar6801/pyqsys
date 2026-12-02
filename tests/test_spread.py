"""Priority 1 of Analysis/4_statistics_review.md: the spread of waiting times,
service level, number distribution, whole-network results, per-class
results and blocked servers, against exact values."""
import pytest

import theory
from helpers import make_generator, make_queue
from pyqsys import (Discipline, Distribution, Generator, Queue, QueueSystem, SectionEdge,
                    SubNetwork, replicate)


def mm1_run(lam=0.8, mu=1.0, until=60_000, **queue_kwargs):
    qs = QueueSystem()
    q = make_queue(mu, **queue_kwargs)
    qs.add_queue(q)
    qs.add_generator(make_generator(lam), q)
    qs.run(until=until)
    return qs, q


# --- S1: spread of the times ------------------------------------------------------

@pytest.mark.slow
def test_mm1_percentiles_of_w_and_wq():
    """The tail of one run is noisy (rho = 0.8): replications give an interval
    for each percentile, which must contain the exact value."""
    def model(seeds):
        qs = QueueSystem()
        q = Queue("Q", distribution_param={"scale": 1, "seed": seeds.next()}, stat_indicator=True)
        qs.add_queue(q)
        qs.add_generator(Generator("G", distribution_param={"scale": 1.25, "seed": seeds.next()}), q)
        return qs

    res = replicate(model, replications=12, seed=3, warmup=500, until=25_000)["Q"]
    for p in (50, 90, 95, 99):
        th = theory.mm1_time_quantiles(0.8, 1.0, p / 100)
        for key in ("W", "Wq"):
            e = res["%s_p%d" % (key, p)]
            assert e.low <= th[key] <= e.high, (key, p, e, th[key])
    assert res["W_std"].low <= 5.0 <= res["W_std"].high       # exponential: std = mean


def test_percentiles_need_enough_customers():
    qs, _ = mm1_run(until=40)                       # a few dozen customers
    s = qs.summary()["Q"]
    assert s["customers_measured"] < 100
    assert s["W_p50"] is None and s["Wq_p99"] is None
    assert s["W_max"] is not None and s["W_std"] is not None


def test_spread_of_fixed_times():
    """Fixed arrivals every 2 and services of 1: nobody waits, everybody stays 1."""
    qs = QueueSystem()
    q = Queue("Q", service_process=Distribution.D, distribution_param={"value": 1},
              stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("G", Distribution.D, {"value": 2}), q)
    qs.run(until=1000)
    s = qs.summary(target_wait=0.5)["Q"]
    assert s["W_p50"] == s["W_p99"] == s["W_max"] == pytest.approx(1.0)
    assert s["W_std"] == pytest.approx(0.0, abs=1e-9)
    assert s["waiting_probability"] == 0 and s["service_level"] == 1
    assert s["N_max"] == 1


# --- S2: probability of waiting, service level -------------------------------------

@pytest.mark.slow
def test_mmc_waiting_probability_and_service_level():
    lam, mu, c, t = 3.0, 1.0, 4, 0.5
    qs, _ = mm1_run(lam=lam, mu=mu, servers=c, until=40_000)
    s = qs.summary(warmup=500, target_wait=t)["Q"]
    assert s["waiting_probability"] == pytest.approx(theory.mmc(lam, mu, c)["P_wait"], rel=0.04)
    assert s["service_level"] == pytest.approx(1 - theory.mmc_wait_tail(lam, mu, c, t), rel=0.02)
    assert s["target_wait"] == t


def test_service_level_only_with_a_target():
    qs, _ = mm1_run(until=500)
    s = qs.summary()["Q"]
    assert s["service_level"] is None and s["target_wait"] is None
    assert 0 < s["waiting_probability"] < 1


def test_replicate_gives_intervals_for_the_new_measures():
    def model(seeds):
        qs = QueueSystem()
        q = Queue("Q", distribution_param={"scale": 1, "seed": seeds.next()}, stat_indicator=True)
        qs.add_queue(q)
        qs.add_generator(Generator("G", distribution_param={"scale": 1.25, "seed": seeds.next()}), q)
        return qs
    res = replicate(model, replications=4, seed=1, warmup=100, until=3000, target_wait=2)
    for key in ("W_p90", "Wq_p50", "W_std", "service_level", "waiting_probability", "N_max"):
        assert key in res["Q"], key
    assert res["(network)"]["W"].mean == pytest.approx(res["Q"]["W"].mean, rel=0.01)


# --- S3: distribution of the number of customers -----------------------------------

@pytest.mark.slow
def test_mm1_number_distribution_is_geometric():
    qs, q = mm1_run(lam=0.5, until=40_000)
    p = q.number_distribution(warmup=500)
    assert sum(p) == pytest.approx(1.0)
    for n in range(5):
        assert p[n] == pytest.approx(0.5 * 0.5 ** n, rel=0.06, abs=0.004), n
    assert qs.summary(warmup=500)["Q"]["N_max"] == len(p) - 1


def test_mm1k_number_distribution():
    lam, mu, K = 1.5, 1.0, 4                          # 1 in service + 3 waiting
    qs, q = mm1_run(lam=lam, mu=mu, waiting_room=K - 1, until=20_000)
    p = q.number_distribution(warmup=200)
    rho = lam / mu
    exact = [rho ** n for n in range(K + 1)]
    exact = [x / sum(exact) for x in exact]
    assert len(p) == K + 1
    for n in range(K + 1):
        assert p[n] == pytest.approx(exact[n], rel=0.07), n
    assert p[K] == pytest.approx(qs.summary(warmup=200)["Q"]["blocking_probability"], rel=0.06)


# --- S4: the whole network -----------------------------------------------------------

@pytest.mark.slow
def test_network_summary_of_a_tandem():
    """Two M/M/1 queues in tandem (Burke): end-to-end W = sum of the two W."""
    lam = 1.0
    qs = QueueSystem()
    q2 = make_queue(2.0, seed=3, name="Q2")
    q1 = make_queue(1.5, seed=2, name="Q1")
    qs.add_queue(q2)
    qs.add_queue(q1, q2)
    qs.add_generator(make_generator(lam), q1)
    qs.run(until=40_000)
    net = qs.network_summary(warmup=500)
    expected = theory.mm1(lam, 1.5)["W"] + theory.mm1(lam, 2.0)["W"]
    assert net["W"] == pytest.approx(expected, rel=0.04)
    assert net["throughput"] == pytest.approx(lam, rel=0.02)
    assert net["lost"] == 0 and net["loss_probability"] == 0
    assert net["W_p50"] < net["W"] < net["W_p90"]          # skewed to the right


def test_network_counts_lost_customers():
    """M/M/1/2 at the entrance, no rejection destination: the lost customers
    leave the network, the others are served."""
    qs, _ = mm1_run(lam=2.0, mu=1.0, waiting_room=1, until=10_000)
    net = qs.network_summary(warmup=100)
    s = qs.summary(warmup=100)["Q"]
    assert net["lost"] == s["rejected"]
    assert net["departures"] == s["departures"]
    exact = theory.mm1k(2.0, 1.0, 2)["P_block"]
    assert net["loss_probability"] == pytest.approx(exact, rel=0.06)


def test_network_summary_is_none_for_a_closed_network():
    qs = QueueSystem(seed=1)
    s1, s2 = SubNetwork("S1"), SubNetwork("S2")
    s1.add_queue(make_queue(2.0, seed=3, name="A"))
    s2.add_queue(make_queue(1.0, seed=4, name="B"))
    qs.add_sub_network(s1, s2)
    qs.add_sub_network(s2, s1)
    qs.run_CQN(3, 100)
    assert qs.network_summary() is None                  # nobody ever leaves


def test_summary_keeps_its_entries():
    """summary() still has one entry per node: the whole network has its own method."""
    qs, _ = mm1_run(until=200)
    assert set(qs.summary()) == {"Q"}


def test_section_reports_the_spread():
    qs = QueueSystem()
    section = SectionEdge("SECTION", stat_indicator=True)
    q = make_queue(2.0)
    qs.add_generator(make_generator(1.0), section)
    qs.add_queue(q, section)
    qs.add_section_edge(section, [q, None])
    qs.run(until=3000)
    s = qs.summary(warmup=100)["SECTION"]
    assert s["W_p50"] < s["W"] < s["W_p95"] <= s["W_max"]
    assert s["W"] == pytest.approx(qs.network_summary(warmup=100)["W"], rel=0.02)


# --- S5: per class ---------------------------------------------------------------------

@pytest.mark.slow
def test_per_class_results_with_preemptive_priority():
    lams, mu = [0.3, 0.4], 1.0
    qs = QueueSystem()
    q = Queue("Q", service_discipline=Discipline.PRIO_PREEMPTIVE, stat_indicator=True,
              distribution_param={"scale": 1 / mu, "seed": 2},
              patience_param={"scale": 20, "seed": 5})          # a little impatience
    qs.add_queue(q)
    for i, (cls, lam) in enumerate(zip("AB", lams)):
        qs.add_generator(Generator(cls, distribution_param={"scale": 1 / lam, "seed": 10 + i},
                                   customer_class=cls, priority=i), q)
    qs.run(until=40_000)
    s = qs.summary(warmup=500)["Q"]
    a, b = s["classes"]["A"], s["classes"]["B"]
    # the classes add up to the whole queue (L per class by Little's law,
    # counting the customers who abandoned too)
    assert a["L"] + b["L"] == pytest.approx(s["L"], rel=0.03)
    assert a["Lq"] + b["Lq"] == pytest.approx(s["Lq"], rel=0.03)
    assert a["arrivals"] + b["arrivals"] == s["arrivals"]
    assert a["abandoned"] + b["abandoned"] == s["abandoned"]
    # the high priority (A) almost never waits long enough to abandon
    assert a["abandonment_probability"] < 0.2 * b["abandonment_probability"]
    assert a["arrivals"] == pytest.approx(0.3 * 39_500, rel=0.03)


def test_per_class_losses_are_counted():
    qs = QueueSystem()
    q = make_queue(1.0, waiting_room=0)
    qs.add_queue(q)
    qs.add_generator(Generator("A", distribution_param={"scale": 1, "seed": 1},
                               customer_class="A"), q)
    qs.add_generator(Generator("B", distribution_param={"scale": 2, "seed": 2},
                               customer_class="B"), q)
    qs.run(until=2000)
    s = qs.summary()["Q"]
    a, b = s["classes"]["A"], s["classes"]["B"]
    assert a["rejected"] + b["rejected"] == s["rejected"] > 0
    for c in (a, b):                    # at most one customer still being served at the end
        assert 0 <= c["arrivals"] - c["departures"] - c["rejected"] <= 1


# --- S6: blocked servers -------------------------------------------------------------

@pytest.mark.slow
def test_blocked_fraction_matches_the_markov_chain():
    lam, mu1, mu2, waiting2 = 1, 2, 1.5, 1
    qs = QueueSystem()
    q2 = Queue("Q2", waiting_room_capacity=waiting2, block_senders=True,
               distribution_param={"scale": 1 / mu2, "seed": 3}, stat_indicator=True)
    q1 = Queue("Q1", distribution_param={"scale": 1 / mu1, "seed": 2}, stat_indicator=True)
    qs.add_queue(q2)
    qs.add_queue(q1, q2)
    qs.add_generator(make_generator(lam), q1)
    qs.run(until=50_000)
    s = qs.summary(warmup=100)
    th = theory.tandem_blocking(lam, mu1, mu2, waiting2)
    assert s["Q1"]["servers_blocked"] == pytest.approx(th["P_blocked"], rel=0.06)
    assert s["Q2"]["servers_blocked"] == 0


def test_a_blocked_period_still_open_at_the_end_counts():
    qs = QueueSystem()
    q2 = Queue("Q2", waiting_room_capacity=0, block_senders=True,
               service_process=Distribution.D, distribution_param={"value": 100},
               stat_indicator=True)
    q1 = Queue("Q1", service_process=Distribution.D, distribution_param={"value": 1},
               stat_indicator=True)
    qs.add_queue(q2)
    qs.add_queue(q1, q2)
    qs.add_generator(Generator("G", Distribution.D, {"value": 1}), q1)
    qs.run(until=50)
    # Q2 busy from 1 to 101; Q1's second customer ends at 2 and stays blocked
    assert qs.summary()["Q1"]["servers_blocked"] == pytest.approx(48 / 50)
