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

__all__ = ["Estimate", "Seeds", "batch_means", "confidence_interval", "replicate", "t_quantile"]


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


# the key of the whole network's results in replicate()
NETWORK = "(network)"


def replicate(model, replications=30, seed=None, warmup=0.0, confidence=0.95,
              customer_number=None, until=None, drain=False, target_wait=None):
    """Run `model` several times with independent random streams.

    Args:
        model: a function model(seeds) -> queue_system, building the model and
            seeding every random element with seeds.next().
        replications: number of independent runs (at least 2).
        seed: master seed. The same master seed gives the same results.
        warmup: start of each run to ignore (see queue.summary()).
        confidence: 0.90, 0.95 or 0.99.
        customer_number, until, drain: how long each run lasts (see QueueSystem.run()).
        target_wait: adds each queue's service_level (see QueueSystem.summary()).

    Returns:
        {node name: {measure: Estimate}} for every node with stat_indicator=True,
        plus {"classes": {class: {measure: Estimate}}} when customers have classes,
        and "(network)": the whole network (QueueSystem.network_summary()) in an
        open network.
        A measure is left out when it could not be computed in some replication
        (e.g. blocking_probability with no arrival).
    """
    if isinstance(replications, bool) or not isinstance(replications, int) or replications < 2:
        raise ValueError("replications must be an int >= 2, got %r" % (replications,))
    master = np.random.SeedSequence(seed)
    runs = []
    networks = []
    for child in master.spawn(replications):
        qs = model(Seeds(child))
        qs.run(customer_number=customer_number, until=until, drain=drain)
        runs.append(qs.summary(warmup, target_wait=target_wait))
        networks.append(qs.network_summary(warmup))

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
    if all(n is not None for n in networks):
        results[NETWORK] = _estimates(networks, confidence)
    return results


def _estimates(summaries, confidence):
    """Estimate of each numeric measure present in every summary."""
    measures = {}
    for key, first in summaries[0].items():
        if key in ("warmup", "end_time", "classes"):
            continue
        values = [s.get(key) for s in summaries]
        if first is None or any(v is None or isinstance(v, bool) or not isinstance(v, (int, float))
                                for v in values):
            continue
        measures[key] = confidence_interval(values, confidence)
    return measures


# --- batch means: a confidence interval from one long run --------------------

def batch_means(node, batches=20, warmup=0.0, end_time=None, confidence=0.95):
    """Confidence intervals from a single long run, by the method of batch means.

    The observation window [warmup, end_time] is split into `batches` parts:
    - time averages (L, Lq, utilization, throughput): equal slices of time;
    - per-customer times (W, Wq): equal groups of consecutive customers (in the
      order they left), among those who arrived after the warm-up.
    The batch averages are treated as independent observations: each measure
    gets an Estimate (mean, Student-t interval, and the batch averages as
    `values`).

    Batches are only nearly independent when they are long compared with the
    time the system "remembers". result["lag1_autocorrelation"] gives, for each
    measure, the correlation between consecutive batch averages. A clearly
    positive value (above about 2 / sqrt(batches), i.e. 0.45 for 20 batches)
    means the batches are too short and the interval too narrow: use fewer,
    longer batches or a longer run. Smaller values, and negative ones, are
    consistent with independent batches.

    Args:
        node: a Queue, PSQueue or SectionEdge created with stat_indicator=True,
            after the run.
        end_time: end of the window (default: the node's last event; pass
            qs.end_time to include the time after it).

    Returns:
        {measure: Estimate, ..., "lag1_autocorrelation": {measure: float}}
    """
    if isinstance(batches, bool) or not isinstance(batches, int) or batches < 2:
        raise ValueError("batches must be an int >= 2, got %r" % (batches,))
    whole = node.summary(warmup=warmup, end_time=end_time)
    start, end = whole["warmup"], whole["end_time"]

    series = {}
    # time averages over equal slices of [start, end], in one pass over the
    # recorded intervals (vectorised)
    from pyqsys.node.pqs_queue import Queue
    from pyqsys.node.pqs_nt_section_edge import SectionEdge
    intervals = np.array(node.metrics_2.intervals(end), dtype=float)
    departures = np.array([row[0] for row in node.get_metrics("Basic")[1][1:]], dtype=float)
    edges = np.linspace(start, end, batches + 1)
    for i in range(batches):
        a, b = edges[i], edges[i + 1]
        overlap = np.clip(np.minimum(intervals[:, 1], b) - np.maximum(intervals[:, 0], a), 0, None) \
            if len(intervals) else np.zeros(0)
        width = b - a
        # departures in [a, b) (the last slice includes b)
        left = np.searchsorted(departures, a, side="left")
        right = np.searchsorted(departures, b, side="right" if i == batches - 1 else "left")
        series.setdefault("throughput", []).append((right - left) / width)
        if isinstance(node, SectionEdge):
            series.setdefault("L", []).append(float(np.dot(overlap, intervals[:, 2])) / width)
            continue
        waiting, in_service = intervals[:, 2], intervals[:, 3]
        series.setdefault("L", []).append(float(np.dot(overlap, waiting + in_service)) / width)
        series.setdefault("Lq", []).append(float(np.dot(overlap, waiting)) / width)
        if isinstance(node, Queue):
            busy = float(np.dot(overlap, in_service)) / width / node.server_capacity
        else:      # processor sharing: fraction of time the queue is not empty
            busy = float(overlap[(waiting + in_service) > 0].sum()) / width
        series.setdefault("utilization", []).append(busy)

    # per-customer times: equal groups of customers, in departure order
    times = node.get_metrics("Basic")[1]
    queue_like = len(times[0]) >= 4          # queues: [time, waiting, service, total]
    if queue_like:
        measured = [(row[3], row[1]) for row in times[1:]
                    if row[0] - row[3] >= start and row[0] <= end]
    else:                                     # sections: [time, time in section]
        measured = [(row[1], None) for row in times[1:]
                    if row[0] - row[1] >= start and row[0] <= end]
    size = len(measured) // batches
    if size < 1:
        raise ValueError("only %d customers were measured: not enough for %d batches"
                         % (len(measured), batches))
    for i in range(batches):
        group = measured[i * size:(i + 1) * size]
        series.setdefault("W", []).append(sum(w for w, _ in group) / size)
        if queue_like:
            series.setdefault("Wq", []).append(sum(q for _, q in group) / size)

    result = {key: confidence_interval(values, confidence) for key, values in series.items()}
    result["lag1_autocorrelation"] = {key: _lag1(values) for key, values in series.items()}
    return result


def _lag1(values):
    """Lag-1 autocorrelation of a series (0 when it is constant)."""
    n = len(values)
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values)
    if var == 0:
        return 0.0
    return sum((values[i] - mean) * (values[i + 1] - mean) for i in range(n - 1)) / var
