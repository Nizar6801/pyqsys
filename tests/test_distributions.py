"""The service and inter-arrival distributions D, U, H2 and Empirical."""
import numpy as np
import pytest

import theory
from helpers import assert_close, make_generator
from pyqsys import Distribution, Queue, QueueSystem, RandomGenerator

MEAN = 0.25
CASES = {
    Distribution.D: (dict(value=MEAN), 0.0),
    Distribution.U: (dict(low=0.1, high=0.4), 0.3 ** 2 / 12),
    Distribution.H2: (dict(mean=MEAN, scv=4), 4 * MEAN ** 2),
    Distribution.Empirical: (dict(values=[0.1, 0.2, 0.45]), float(np.var([0.1, 0.2, 0.45]))),
}


@pytest.mark.parametrize("dist", list(CASES))
def test_mean_and_variance(dist):
    params, variance = CASES[dist]
    g = RandomGenerator(dist, seed=1, **params)
    x = np.array([g.get_random() for _ in range(100_000)])
    assert abs(x.mean() - MEAN) < 0.005
    assert abs(x.var() - variance) <= 0.03 * variance + 1e-12
    assert type(g.get_random()) is float          # what Customer.set_processing_time needs


@pytest.mark.parametrize("dist", list(CASES))
def test_same_seed_same_sequence_and_name_accepted(dist):
    params, _ = CASES[dist]
    a = RandomGenerator(dist, seed=7, **params)
    b = RandomGenerator(dist.name, seed=7, **params)     # the name works too
    assert [a.get_random() for _ in range(20)] == [b.get_random() for _ in range(20)]


@pytest.mark.slow
@pytest.mark.parametrize("dist", list(CASES))
def test_mg1_pollaczek_khinchine(dist):
    """M/G/1 with each law as the service time (lambda = 2, mean service 0.25)."""
    params, variance = CASES[dist]
    lam = 2
    qs = QueueSystem()
    q = Queue("Q", service_process=dist, stat_indicator=True,
              distribution_param=dict(params, seed=2))
    qs.add_queue(q)
    qs.add_generator(make_generator(lam), q)
    qs.run(until=30_000)
    s, th = qs.summary(warmup=100)["Q"], theory.mg1(lam, MEAN, variance)
    assert_close(s["Wq"], th["Wq"], 0.08, "%s Wq" % dist.name)
    assert_close(s["W"], th["W"], 0.05, "%s W" % dist.name)


@pytest.mark.parametrize("dist, params", [
    (Distribution.D, dict(value=0)),
    (Distribution.D, dict(value="1")),
    (Distribution.U, dict(low=0.5, high=0.2)),
    (Distribution.U, dict(low=-1, high=1)),
    (Distribution.H2, dict(mean=1, scv=0.5)),
    (Distribution.H2, dict(mean=0, scv=2)),
    (Distribution.Empirical, dict(values=[])),
    (Distribution.Empirical, dict(values=[1, -2])),
    (Distribution.Empirical, dict(values="123")),
    (Distribution.U, dict(low=0.1)),                      # missing parameter
])
def test_invalid_parameters(dist, params):
    with pytest.raises(ValueError):
        RandomGenerator(dist, **params)


def test_h2_with_scv_1_is_exponential():
    g = RandomGenerator(Distribution.H2, mean=2.0, scv=1, seed=3)
    assert g.mean1 == g.mean2 == 2.0


def test_deterministic_arrivals_in_a_pqs_file():
    text = ('<G@Generator>:\n    id: "g"\n    name: "gen"\n    generation_process: "D"\n'
            '    distribution_param: {"value": 0.5}\n'
            '<Q@Queue>:\n    id: 1\n    name: "q"\n    service_process: "Empirical"\n'
            '    distribution_param: {"values": [0.1, 0.2], "seed": 1}\n    stat_indicator: True\n'
            '<Network>:\n    Q:\n        destination: None\n    G:\n        destination: 1\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=100)
    s = qs.summary()["q"]
    assert s["arrivals"] == 201                    # one every 0.5, from t = 0 to t = 100
    assert s["Wq"] == 0                            # services (<= 0.2) end before the next arrival
