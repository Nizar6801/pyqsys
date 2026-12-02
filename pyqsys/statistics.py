"""Independent replications and confidence intervals.

A single run gives one number with no idea of its precision. The standard remedy
is to run the same model several times with independent random streams, and to
report the mean of each measure with a confidence interval:

    from pyqsys.statistics import replicate

    def model(seeds):
        qs = queue_system()
        q = queue("Q", distribution_param={"scale": 1/4, "seed": seeds.next()},
                  stat_indicator=True)
        qs.add_queue(q)
        qs.add_generator(generator("G", distribution.M,
                                   distribution_param={"scale": 1/2, "seed": seeds.next()}), q)
        return qs

    results = replicate(model, replications=30, seed=1, warmup=100, until=2000)
    print(results["Q"]["W"])        # Estimate(mean=0.50, half_width=0.01, ...)
"""
import math
from collections import namedtuple

import numpy as np

__all__ = ["Estimate", "Seeds", "confidence_interval", "replicate", "t_quantile"]


Estimate = namedtuple("Estimate", ["mean", "half_width", "low", "high", "confidence", "n", "values"])
Estimate.__doc__ = """Mean of n replications with its confidence interval [low, high]
(mean ± half_width). `values` holds the n individual results."""


class Seeds:
    """Hands out independent seeds for the random elements of one replication.

    Call next() once for each seed the model needs (generators, queues, splitters,
    queue_system). Two Seeds objects created from different SeedSequences never
    give overlapping streams, unlike seed, seed + 1, ...
    """

    def __init__(self, seed_sequence):
        self._sequence = seed_sequence

    def next(self):
        child = self._sequence.spawn(1)[0]
        return int(child.generate_state(1, dtype=np.uint64)[0])


# Two-sided Student-t quantiles: t such that P(|T| <= t) = confidence, for the
# usual confidence levels. Degrees of freedom 1-30, 40, 60, 120 and infinity.
_T_DF = list(range(1, 31)) + [40, 60, 120, math.inf]
_T_TABLE = {
    0.90: [6.314, 2.920, 2.353, 2.132, 2.015, 1.943, 1.895, 1.860, 1.833, 1.812,
           1.796, 1.782, 1.771, 1.761, 1.753, 1.746, 1.740, 1.734, 1.729, 1.725,
           1.721, 1.717, 1.714, 1.711, 1.708, 1.706, 1.703, 1.701, 1.699, 1.697,
           1.684, 1.671, 1.658, 1.645],
    0.95: [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
           2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
           2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042,
           2.021, 2.000, 1.980, 1.960],
    0.99: [63.657, 9.925, 5.841, 4.604, 4.032, 3.707, 3.499, 3.355, 3.250, 3.169,
           3.106, 3.055, 3.012, 2.977, 2.947, 2.921, 2.898, 2.878, 2.861, 2.845,
           2.831, 2.819, 2.807, 2.797, 2.787, 2.779, 2.771, 2.763, 2.756, 2.750,
           2.704, 2.660, 2.617, 2.576],
}


def t_quantile(confidence, df):
    """Two-sided Student-t quantile for confidence 0.90, 0.95 or 0.99.

    Exact (to 3 decimals) for df <= 30, 40, 60, 120; between those, interpolated
    linearly in 1/df, which is accurate to about 0.001.
    """
    if confidence not in _T_TABLE:
        raise ValueError("confidence must be one of %s, got %r" % (sorted(_T_TABLE), confidence))
    if df < 1:
        raise ValueError("need at least 2 values (df >= 1), got df=%r" % (df,))
    values = _T_TABLE[confidence]
    if df in _T_DF:
        return values[_T_DF.index(df)]
    for i in range(29, len(_T_DF) - 1):  # df between two tabulated values from 30 up
        lo, hi = _T_DF[i], _T_DF[i + 1]
        if lo < df < hi:
            x, x_lo, x_hi = 1 / df, 1 / lo, (0 if hi == math.inf else 1 / hi)
            return values[i + 1] + (values[i] - values[i + 1]) * (x - x_hi) / (x_lo - x_hi)
    raise ValueError("df must be a positive integer, got %r" % (df,))


def confidence_interval(values, confidence=0.95):
    """Mean of independent observations with a Student-t confidence interval."""
    values = [float(v) for v in values]
    n = len(values)
    if n < 2:
        raise ValueError("a confidence interval needs at least 2 values, got %d" % n)
    mean = sum(values) / n
    std = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1))
    half_width = t_quantile(confidence, n - 1) * std / math.sqrt(n)
    return Estimate(mean, half_width, mean - half_width, mean + half_width, confidence, n, values)


def replicate(model, replications=30, seed=None, warmup=0.0, confidence=0.95,
              customer_number=None, until=None, drain=False):
    """Run `model` several times with independent random streams.

    Args:
        model: a function model(seeds) -> queue_system, building the model and
            seeding every random element with seeds.next().
        replications: number of independent runs (at least 2).
        seed: master seed. The same master seed gives the same results.
        warmup: start of each run to ignore (see queue.summary()).
        confidence: 0.90, 0.95 or 0.99.
        customer_number, until, drain: how long each run lasts (see QueueSystem.run()).

    Returns:
        {node name: {measure: Estimate}} for every node with stat_indicator=True,
        plus {"classes": {class: {measure: Estimate}}} when customers have classes.
        A measure is left out when it could not be computed in some replication
        (e.g. blocking_probability with no arrival).
    """
    if isinstance(replications, bool) or not isinstance(replications, int) or replications < 2:
        raise ValueError("replications must be an int >= 2, got %r" % (replications,))
    master = np.random.SeedSequence(seed)
    runs = []
    for child in master.spawn(replications):
        qs = model(Seeds(child))
        qs.run(customer_number=customer_number, until=until, drain=drain)
        runs.append(qs.summary(warmup))

    results = {}
    for name in runs[0]:
        results[name] = _estimates([run[name] for run in runs], confidence)
        if "classes" in runs[0][name]:
            classes = {}
            for cls in runs[0][name]["classes"]:
                per_run = [run[name]["classes"].get(cls) for run in runs]
                if all(p is not None for p in per_run):
                    classes[cls] = _estimates(per_run, confidence)
            results[name]["classes"] = classes
    return results


def _estimates(summaries, confidence):
    """Estimate of each numeric measure present in every summary."""
    measures = {}
    for key, first in summaries[0].items():
        if key in ("warmup", "end_time", "classes"):
            continue
        values = [s.get(key) for s in summaries]
        if first is None or any(v is None for v in values):
            continue
        measures[key] = confidence_interval(values, confidence)
    return measures
