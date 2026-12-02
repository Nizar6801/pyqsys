"""Single-queue models checked against closed-form queueing theory.

These are statistical tests: they use fixed seeds and long runs, and accept a
small relative error. A failure means the simulator (or its metrics) disagrees
with theory, not that a number changed slightly.
"""
import pytest

import theory
from helpers import ExitSpy, assert_close, make_generator, make_queue, single_queue, summary
from pyqsys.pqs_discipline import discipline
from pyqsys.pqs_distribution import distribution
from pyqsys.pqs_queue_system import queue_system
from pyqsys.node.pqs_queue import queue

N = 60_000  # customers per run


@pytest.mark.slow
@pytest.mark.parametrize("lam, mu", [(2, 4), (3, 5)])
def test_mm1(lam, mu):
    _, q = single_queue(lam, mu, N)
    s, th = summary(q), theory.mm1(lam, mu)
    for k in ("L", "Lq", "W", "Wq"):
        assert_close(s[k], th[k], 0.05, f"M/M/1 {k}")


@pytest.mark.slow
def test_mmc_two_servers():
    lam, mu, c = 3, 2, 2
    _, q = single_queue(lam, mu, N, servers=c)
    s, th = summary(q), theory.mmc(lam, mu, c)
    for k in ("L", "W", "Wq"):
        assert_close(s[k], th[k], 0.06, f"M/M/2 {k}")


@pytest.mark.slow
def test_mek1_pollaczek_khinchine():
    lam, mu, k = 2, 4, 3
    _, q = single_queue(lam, mu, N, dist=distribution.Ek, k=k)
    s, th = summary(q), theory.mek1(lam, mu, k)
    for key in ("L", "W", "Wq"):
        assert_close(s[key], th[key], 0.05, f"M/E3/1 {key}")


@pytest.mark.slow
def test_mg1_high_variability_pollaczek_khinchine():
    """G service with mean 1/mu and squared coefficient of variation 2."""
    lam, mean_s = 2, 0.25
    var_s = 2 * mean_s**2
    qs = queue_system()
    q = queue("Q", service_process=distribution.G, stat_indicator=True,
              distribution_param={"mean": mean_s, "variance": var_s, "seed": 2})
    qs.add_queue(q, None)
    qs.add_generator(make_generator(lam), q)
    qs.run(N)
    s, th = summary(q), theory.mg1(lam, mean_s, var_s)
    for key in ("L", "W"):
        assert_close(s[key], th[key], 0.06, f"M/G/1 {key}")


@pytest.mark.slow
def test_mm1k_blocking_probability():
    lam, mu, K = 3, 4, 3  # 1 server + 2 waiting places
    _, q = single_queue(lam, mu, N, waiting_room=K - 1)
    s, th = summary(q), theory.mm1k(lam, mu, K)
    assert_close(s["rejected"] / N, th["P_block"], 0.05, "M/M/1/K blocking probability")
    assert_close(s["W"], th["W"], 0.05, "M/M/1/K W")


@pytest.mark.slow
def test_mm1k_mean_number_in_system():
    lam, mu, K = 3, 4, 3
    _, q = single_queue(lam, mu, N, waiting_room=K - 1)
    assert_close(summary(q)["L"], theory.mm1k(lam, mu, K)["L"], 0.05, "M/M/1/K L")


# --- service disciplines -------------------------------------------------------

@pytest.mark.slow
def test_mmcc_loss_system_erlang_b():
    """waiting_room_capacity=0: no waiting room, a customer who finds every
    server busy is rejected (C9)."""
    lam, mu, c = 3, 1, 4
    _, q = single_queue(lam, mu, N, servers=c, waiting_room=0)
    s, th = summary(q), theory.erlang_b(lam, mu, c)
    assert_close(s["rejected"] / N, th["P_block"], 0.05, "Erlang B blocking probability")
    assert_close(s["L"], th["L"], 0.05, "M/M/4/4 L")
    assert s["Wq"] == 0  # nobody ever waits


@pytest.mark.slow
@pytest.mark.parametrize("disc", [discipline.FILO, discipline.SIRO])
def test_order_independent_disciplines_have_same_mean_as_fifo(disc):
    """For M/M/1, any discipline that ignores service times has the same mean W as FIFO."""
    lam, mu = 2, 4
    _, q = single_queue(lam, mu, N, disc=disc)
    assert_close(summary(q)["W"], theory.mm1(lam, mu)["W"], 0.05, f"{disc} W")


@pytest.mark.slow
def test_spt_beats_fifo_and_bifs_is_worse():
    lam, mu = 3, 4
    w = {d: summary(single_queue(lam, mu, N, disc=d)[1])["W"]
         for d in (discipline.SPT, discipline.FIFO, discipline.BIFS)}
    assert w[discipline.SPT] < 0.9 * w[discipline.FIFO]
    assert w[discipline.BIFS] > 1.1 * w[discipline.FIFO]


# --- processor-sharing queue ---------------------------------------------------

def _ps_system(lam, mu, servers, customers=30_000):
    from pyqsys.node.pqs_timeshare_queue import ps_queue
    qs = queue_system()
    q = ps_queue("PS", server_capacity=servers, quantum=0.01, stat_indicator=True,
                 distribution_param={"scale": 1 / mu, "seed": 2})
    qs.add_ps_queue(q)
    qs.add_generator(make_generator(lam), q)
    spy = ExitSpy(q)
    qs.run(customers)
    return q, spy


@pytest.mark.slow
def test_ps_queue_true_sojourn_matches_mm1_ps():
    """M/M/1-PS has the same mean sojourn time as M/M/1-FIFO: 1/(mu-lambda).
    Measured from the customers' own event logs, not from the queue metrics."""
    lam, mu = 2, 4
    q, spy = _ps_system(lam, mu, servers=1)
    soj = spy.sojourn_times()
    assert_close(sum(soj) / len(soj), theory.mm1(lam, mu)["W"], 0.05, "PS sojourn")


@pytest.mark.slow
def test_ps_queue_metrics_match_theory():
    lam, mu = 2, 4
    q, _ = _ps_system(lam, mu, servers=1)
    assert_close(summary(q)["W"], theory.mm1(lam, mu)["W"], 0.05, "PS metrics W")


@pytest.mark.slow
def test_ps_queue_short_jobs_are_not_delayed_by_long_ones():
    """Signature of processor sharing: E[sojourn | service = s] = s / (1 - rho).
    Under FIFO, short jobs would instead wait as long as everyone else (about Wq + s)."""
    lam, mu = 2, 4
    rho = lam / mu
    _, spy = _ps_system(lam, mu, servers=1)
    short = [(soj, c.processing_time) for _, c, _, soj in spy.served() if c.processing_time < 0.1]
    mean_soj = sum(t for t, _ in short) / len(short)
    mean_s = sum(s for _, s in short) / len(short)
    assert_close(mean_soj, mean_s / (1 - rho), 0.10, "PS sojourn of short jobs")
