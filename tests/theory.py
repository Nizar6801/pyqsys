"""Closed-form queueing-theory results used as the reference for the simulator.

All rates are per unit of time. Notation:
    lam = arrival rate (lambda), mu = service rate of one server, c = number of servers,
    L = mean number in system, Lq = mean number waiting, W = mean time in system,
    Wq = mean waiting time.
"""
import math
from math import factorial

import numpy as np


def mm1(lam, mu):
    rho = lam / mu
    assert rho < 1, "unstable queue"
    L = rho / (1 - rho)
    W = 1 / (mu - lam)
    return {"L": L, "Lq": rho * rho / (1 - rho), "W": W, "Wq": W - 1 / mu}


def mmc(lam, mu, c):
    """M/M/c (Erlang C)."""
    a = lam / mu
    rho = a / c
    assert rho < 1, "unstable queue"
    tail = a**c / (factorial(c) * (1 - rho))
    p0 = 1 / (sum(a**k / factorial(k) for k in range(c)) + tail)
    p_wait = tail * p0
    Lq = p_wait * rho / (1 - rho)
    Wq = Lq / lam
    return {"L": Lq + a, "Lq": Lq, "W": Wq + 1 / mu, "Wq": Wq, "P_wait": p_wait}


def erlang_b(lam, mu, c):
    """M/M/c/c loss system (no waiting room): blocking probability (Erlang B)."""
    a = lam / mu
    terms = [a**k / factorial(k) for k in range(c + 1)]
    p_block = terms[c] / sum(terms)
    return {"P_block": p_block, "L": a * (1 - p_block), "W": 1 / mu}


def mm1k(lam, mu, K):
    """M/M/1/K: K = maximum number in the system (1 in service + K-1 waiting)."""
    rho = lam / mu
    probs = np.array([rho**n for n in range(K + 1)])
    probs /= probs.sum()
    L = float(sum(n * p for n, p in enumerate(probs)))
    p_block = float(probs[K])
    lam_eff = lam * (1 - p_block)
    return {"L": L, "P_block": p_block, "W": L / lam_eff, "lam_eff": lam_eff}


def mg1(lam, mean_s, var_s):
    """M/G/1 (Pollaczek-Khinchine)."""
    rho = lam * mean_s
    assert rho < 1, "unstable queue"
    es2 = var_s + mean_s**2
    Wq = lam * es2 / (2 * (1 - rho))
    W = Wq + mean_s
    return {"L": lam * W, "Lq": lam * Wq, "W": W, "Wq": Wq}


def mek1(lam, mu, k):
    """M/E_k/1: Erlang-k service with mean 1/mu."""
    return mg1(lam, 1 / mu, 1 / (k * mu * mu))


def visit_ratios(P):
    """Solve v = v P for a closed network, normalised so that v[0] = 1."""
    P = np.asarray(P, dtype=float)
    n = len(P)
    A = (P.T - np.eye(n))
    A[0] = 0
    A[0, 0] = 1
    b = np.zeros(n)
    b[0] = 1
    return np.linalg.solve(A, b)


def mva(mus, P, N):
    """Exact Mean Value Analysis for a closed network of single-server FIFO
    exponential queues.

    Returns per-node mean number L, mean response time W and throughput X.
    """
    mus = np.asarray(mus, dtype=float)
    v = visit_ratios(P)
    L = np.zeros(len(mus))
    for n in range(1, N + 1):
        W = (1 + L) / mus
        X = n / float(np.sum(v * W))
        L = X * v * W
    return {"L": L, "W": W, "X": X * v}


def mm1_priority(lams, mu, preemptive):
    """M/M/1 with priority classes (class 0 first), same exponential service rate.

    Non-preemptive (Cobham): Wq_k = W0 / ((1 - s_{k-1}) (1 - s_k)), W0 = sum(lam_i) / mu^2.
    Preemptive resume: W_k = (1/mu) / (1 - s_{k-1})
                             + (sum_{i<=k} lam_i / mu^2) / ((1 - s_{k-1}) (1 - s_k)),
    where s_k = sum_{i<=k} lam_i / mu. Returns the list of W_k.
    """
    sigma = [0.0]
    for lam in lams:
        sigma.append(sigma[-1] + lam / mu)
    assert sigma[-1] < 1, "unstable queue"
    W = []
    for k in range(len(lams)):
        before, upto = sigma[k], sigma[k + 1]
        if preemptive:
            residual = sum(lams[:k + 1]) / mu**2
            W.append((1 / mu) / (1 - before) + residual / ((1 - before) * (1 - upto)))
        else:
            W0 = sum(lams) / mu**2
            W.append(W0 / ((1 - before) * (1 - upto)) + 1 / mu)
    return W


def birth_death(birth, death, nmax=400):
    """Stationary distribution of a birth-death process with rates birth(n)
    (n -> n+1) and death(n) (n -> n-1), truncated at nmax."""
    p = [1.0]
    for n in range(1, nmax + 1):
        p.append(p[-1] * birth(n - 1) / death(n))
    p = np.array(p)
    return p / p.sum()


def mm1_balking(lam, mu):
    """M/M/1 where an arrival seeing n customers joins with probability 1/(n+1):
    the number in the system is Poisson(rho) (even for rho > 1)."""
    rho = lam / mu
    p_balk = 1 - (1 - np.exp(-rho)) / rho
    return {"L": rho, "P_balk": p_balk, "throughput": mu * (1 - np.exp(-rho))}


def mm1_impatient(lam, mu, theta, nmax=400):
    """M/M/1+M: a waiting customer abandons at rate theta (exponential patience,
    mean 1/theta); the customer in service does not."""
    p = birth_death(lambda n: lam, lambda n: mu + (n - 1) * theta, nmax)
    n = np.arange(len(p))
    L = float((n * p).sum())
    Lq = float((np.maximum(n - 1, 0) * p).sum())
    abandon_rate = theta * Lq
    return {"L": L, "Lq": Lq, "P_abandon": abandon_rate / lam,
            "throughput": lam - abandon_rate, "W": L / lam}


def e2m1_round_robin(lam, mu):
    """Poisson(lam) arrivals split round robin between 2 queues: each receives
    every second customer, i.e. Erlang-2 inter-arrival times (phase rate lam).
    E2/M/1 (GI/M/1): W = 1 / (mu (1 - sigma)), sigma = (lam / (lam + mu (1 - sigma)))^2."""
    sigma = 0.5
    for _ in range(10_000):
        sigma = (lam / (lam + mu * (1 - sigma))) ** 2
    return {"W": 1 / (mu * (1 - sigma)), "sigma": sigma}


def tandem_blocking(lam, mu1, mu2, waiting2, nmax=150):
    """Two single-server queues in tandem: Poisson(lam) -> Q1 (mu1) -> Q2 (mu2),
    Q2 with `waiting2` waiting places and blocking after service: when Q2 is
    full, Q1's server holds its finished customer until Q2 has room.

    Exact continuous-time Markov chain on (n1, n2, blocked), n1 truncated at nmax.
    n1 counts Q1's customers, including a blocked one; n2 counts Q2's.
    """
    cap2 = 1 + waiting2
    states = [(n1, n2, b) for n1 in range(nmax + 1) for n2 in range(cap2 + 1) for b in (0, 1)
              if not (b == 1 and (n1 == 0 or n2 < cap2))]
    index = {s: i for i, s in enumerate(states)}
    Q = np.zeros((len(states), len(states)))

    def add(s, t, rate):
        Q[index[s], index[t]] += rate
        Q[index[s], index[s]] -= rate

    for (n1, n2, b) in states:
        if n1 < nmax:
            add((n1, n2, b), (n1 + 1, n2, b), lam)
        if n1 >= 1 and b == 0:                       # Q1 finishes a service
            if n2 < cap2:
                add((n1, n2, 0), (n1 - 1, n2 + 1, 0), mu1)
            else:
                add((n1, n2, 0), (n1, n2, 1), mu1)   # Q2 full: Q1 blocked
        if n2 >= 1:                                  # Q2 finishes a service
            if b == 1:                               # the blocked customer moves in
                add((n1, n2, 1), (n1 - 1, n2, 0), mu2)
            else:
                add((n1, n2, 0), (n1, n2 - 1, 0), mu2)
    A = np.vstack([Q.T, np.ones(len(states))])
    rhs = np.zeros(len(states) + 1)
    rhs[-1] = 1
    p = np.linalg.lstsq(A, rhs, rcond=None)[0]
    n1 = np.array([s[0] for s in states])
    n2 = np.array([s[1] for s in states])
    blocked = np.array([s[2] for s in states])
    return {"L1": float(p @ n1), "L2": float(p @ n2), "P_blocked": float(p @ blocked),
            "throughput": float(mu2 * p[n2 >= 1].sum())}


def mm1_breakdowns(lam, mu, xi, eta, nmax=400):
    """M/M/1 whose server fails at rate xi (busy or idle) and is repaired at
    rate eta; an interrupted service resumes (for exponential services, the
    same as restarting). Exact Markov chain on (n, server up or down)."""
    states = [(n, d) for n in range(nmax + 1) for d in (0, 1)]
    index = {s: i for i, s in enumerate(states)}
    Q = np.zeros((len(states), len(states)))

    def add(s, t, rate):
        Q[index[s], index[t]] += rate
        Q[index[s], index[s]] -= rate

    for (n, d) in states:
        if n < nmax:
            add((n, d), (n + 1, d), lam)
        if d == 0:
            add((n, 0), (n, 1), xi)
            if n >= 1:
                add((n, 0), (n - 1, 0), mu)
        else:
            add((n, 1), (n, 0), eta)
    A = np.vstack([Q.T, np.ones(len(states))])
    rhs = np.zeros(len(states) + 1)
    rhs[-1] = 1
    p = np.linalg.lstsq(A, rhs, rcond=None)[0]
    n = np.array([s[0] for s in states])
    down = np.array([s[1] for s in states])
    L = float(p @ n)
    return {"L": L, "W": L / lam, "P_down": float(p @ down), "availability": eta / (xi + eta)}


def mm1_vacations(lam, mu, vacation_mean, vacation_second_moment):
    """M/M/1 with multiple vacations: the decomposition result
    W = W(M/M/1) + E[V^2] / (2 E[V])."""
    W = 1 / (mu - lam) + vacation_second_moment / (2 * vacation_mean)
    return {"W": W, "L": lam * W}


def mx_m1(lam, mu, batch_probabilities):
    """M^X/M/1: batches arrive at rate lam, with P(size = k) = batch_probabilities[k-1].
    L = rho (1 + E[X^2] / E[X]) / (2 (1 - rho)), rho = lam E[X] / mu."""
    sizes = np.arange(1, len(batch_probabilities) + 1)
    p = np.asarray(batch_probabilities, dtype=float)
    ex, ex2 = float(p @ sizes), float(p @ sizes ** 2)
    rho = lam * ex / mu
    L = rho * (1 + ex2 / ex) / (2 * (1 - rho))
    return {"L": L, "W": L / (lam * ex), "rho": rho}


def mm1_time_quantiles(lam, mu, p):
    """M/M/1 FIFO: the time in the system is exponential with rate mu - lam;
    the waiting time is 0 with probability 1 - rho, otherwise exponential.
    Returns the p-quantiles of W and Wq."""
    rho, r = lam / mu, mu - lam
    W = -math.log(1 - p) / r
    Wq = 0.0 if p <= 1 - rho else -math.log((1 - p) / rho) / r
    return {"W": W, "Wq": Wq, "W_std": 1 / r}


def mmc_wait_tail(lam, mu, c, t):
    """M/M/c FIFO: P(Wq > t) = C(c, a) exp(-(c mu - lam) t)."""
    return mmc(lam, mu, c)["P_wait"] * math.exp(-(c * mu - lam) * t)


def ordered_entry_utilization(lam, mu, c):
    """M/M/c/c loss system where a customer takes the free server with the lowest
    number: server k (1-based) carries the traffic lost by servers 1..k-1 and
    not by 1..k, so its utilization is a (B(k-1) - B(k)), B = Erlang B, a = lam/mu."""
    a = lam / mu
    B = [1.0]                                     # B(0) = 1: everything is "lost"
    for k in range(1, c + 1):
        B.append(a * B[-1] / (k + a * B[-1]))     # Erlang B recursion
    return [a * (B[k - 1] - B[k]) for k in range(1, c + 1)]
