"""Open and closed queueing networks checked against theory (Jackson product form, MVA)."""
import pytest

import theory
from helpers import ExitSpy, assert_close, make_generator, make_queue, summary
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system

N = 50_000


@pytest.mark.slow
def test_tandem_queues_behave_as_independent_mm1():
    """Generator -> Q1 -> Q2 -> exit (Burke's theorem)."""
    lam, mu1, mu2 = 2, 4, 5
    qs = queue_system()
    q1, q2 = make_queue(mu1, seed=2, name="Q1"), make_queue(mu2, seed=3, name="Q2")
    qs.add_queue(q2, None)
    qs.add_queue(q1, q2)
    qs.add_generator(make_generator(lam), q1)
    qs.run(N)
    assert_close(summary(q1)["W"], theory.mm1(lam, mu1)["W"], 0.05, "Q1 W")
    assert_close(summary(q2)["W"], theory.mm1(lam, mu2)["W"], 0.05, "Q2 W")


@pytest.mark.slow
def test_jackson_feedback_and_section_time():
    """Generator -> [section start] -> Q1 -> splitter: p back to Q1, 1-p -> [section end] -> exit.

    Traffic equation: lambda_1 = gamma / (1 - p). Q1 is M/M/1 with that rate (Jackson),
    and the mean time in the section is L1 / gamma (Little's law).
    """
    gamma, mu, p = 2, 6, 0.25
    lam1 = gamma / (1 - p)
    qs = queue_system()
    section = section_edge("SECTION", stat_indicator=True)
    q1 = make_queue(mu, name="Q1")
    split = flow_splitter("SPLIT", [p, 1 - p])
    qs.add_generator(make_generator(gamma), section)
    qs.add_queue(q1, split)
    qs.add_section_edge(section, [q1, None])
    qs.add_flow_splitter(split, [q1, section])
    qs.run(N)

    th = theory.mm1(lam1, mu)
    s = summary(q1)
    assert_close(s["L"], th["L"], 0.06, "Q1 L")
    assert_close(s["W"], th["W"], 0.06, "Q1 W per visit")

    _, section_times = section.get_metrics("Full")
    assert_close(section_times[-1][2], th["L"] / gamma, 0.06, "time in section")


@pytest.mark.slow
def test_flow_splitter_routes_with_given_probabilities():
    lam = 2
    qs = queue_system()
    qa, qb = make_queue(10, seed=2, name="A"), make_queue(10, seed=3, name="B")
    split = flow_splitter("SPLIT", [0.3, 0.7])
    qs.add_queue(qa, None)
    qs.add_queue(qb, None)
    qs.add_flow_splitter(split, [qa, qb])
    qs.add_generator(make_generator(lam), split)
    qs.run(20_000)
    a, b = summary(qa)["served"], summary(qb)["served"]
    assert_close(a / (a + b), 0.3, 0.05, "share routed to A")


MUS = [10, 10, 10]
ROUTING = [[0, 0.6, 0.4],
           [0.4, 0, 0.6],
           [0.5, 0.5, 0]]
POPULATION = 5
# Kept short on purpose: closed-network runs are quadratic in the number of visits
# per customer today (issue C10: each departure scans the customer's whole history).
HORIZON = 800.0


def _closed_network():
    """Three single-server queues with probabilistic routing and a fixed population
    (same topology as sample11)."""
    qs = queue_system()
    queues = [make_queue(mu, seed=10 + i, name=f"Q{i + 1}") for i, mu in enumerate(MUS)]
    splits = [flow_splitter(f"S{i + 1}", [p for p in row if p]) for i, row in enumerate(ROUTING)]
    for q, s in zip(queues, splits):
        qs.add_queue(q, s)
    for i, s in enumerate(splits):
        qs.add_flow_splitter(s, [queues[j] for j, p in enumerate(ROUTING[i]) if p])
    spies = [ExitSpy(q) for q in queues]
    qs.run_CQN(POPULATION, HORIZON)
    return queues, spies


@pytest.mark.slow
def test_closed_network_matches_mva():
    """Throughput and response time measured independently of the library's metrics,
    compared with exact Mean Value Analysis."""
    _, spies = _closed_network()
    th = theory.mva(MUS, ROUTING, POPULATION)
    for i, spy in enumerate(spies):
        X = len(spy.records) / HORIZON
        soj = spy.sojourn_times()
        W = sum(soj) / len(soj)
        assert_close(X, th["X"][i], 0.05, f"Q{i + 1} throughput")
        assert_close(W, th["W"][i], 0.06, f"Q{i + 1} W")
        assert_close(X * W, th["L"][i], 0.08, f"Q{i + 1} L (Little)")


@pytest.mark.slow
@pytest.mark.xfail(reason="C16: run_CQN logs EVENT_GENERATE at the starting queue; the departure "
                          "metrics stop at that unknown event, so most departures are never recorded")
def test_closed_network_metrics_match_mva():
    queues, _ = _closed_network()
    th = theory.mva(MUS, ROUTING, POPULATION)
    for i, q in enumerate(queues):
        s = summary(q)
        assert_close(s["L"], th["L"][i], 0.08, f"Q{i + 1} L")
        assert_close(s["served"] / HORIZON, th["X"][i], 0.05, f"Q{i + 1} throughput")
