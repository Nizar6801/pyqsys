"""Independent replications and confidence intervals.

A single run gives one number with no idea of its precision. The standard remedy
is to run the same model several times with independent random streams, and to
report the mean of each measure with a confidence interval:

    from pyqsys.statistics import replicate

    def model(seeds):
        qs = QueueSystem()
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

from pyqsys.pqs_queue_system import _check_run_length

__all__ = ["Estimate", "Seeds", "batch_means", "compare", "confidence_interval", "cost_rate",
           "profile", "replicate", "replicate_to_precision", "suggest_warmup", "t_quantile",
           "to_dataframe", "to_rows"]


Estimate = namedtuple("Estimate", ["mean", "half_width", "low", "high", "confidence", "n", "values"])
Estimate.__doc__ = """Mean of n replications with its confidence interval [low, high]
(mean ± half_width). `values` holds the n individual results."""


class Seeds:
    """Hands out independent seeds for the random elements of one replication.

    Call next() once for each seed the model needs (generators, queues, splitters,
    QueueSystem). Two Seeds objects created from different SeedSequences never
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


# the keys of the whole network's results and of the costs in replicate()
NETWORK = "(network)"
COST = "(cost)"


def _run(model, child, warmup, customer_number, until, drain, target_wait, costs=None):
    """One replication: (summary, network summary, cost or None). `child` is
    copied, so the same child given twice gives the same seeds (common random
    numbers)."""
    fresh = np.random.SeedSequence(child.entropy, spawn_key=child.spawn_key)
    qs = model(Seeds(fresh))
    qs.run(customer_number=customer_number, until=until, drain=drain)
    cost = _flat_cost(cost_rate(qs, warmup, **costs)) if costs else None
    return qs.summary(warmup, target_wait=target_wait), qs.network_summary(warmup), cost


def _combine(runs, confidence):
    """{node: {measure: Estimate}} from a list of (summary, network summary)."""
    summaries = [run[0] for run in runs]
    results = {}
    for name in summaries[0]:
        results[name] = _estimates([run[name] for run in summaries], confidence)
        if "classes" in summaries[0][name]:
            classes = {}
            for cls in summaries[0][name]["classes"]:
                per_run = [run[name]["classes"].get(cls) for run in summaries]
                if all(p is not None for p in per_run):
                    classes[cls] = _estimates(per_run, confidence)
            results[name]["classes"] = classes
    networks = [run[1] for run in runs]
    if all(n is not None for n in networks):
        results[NETWORK] = _estimates(networks, confidence)
        for key in ("classes", "exit_classes"):
            groups = {}
            for cls in networks[0].get(key, {}):
                per_run = [n.get(key, {}).get(cls) for n in networks]
                if all(p is not None for p in per_run):
                    groups[cls] = _estimates(per_run, confidence)
            results[NETWORK][key] = groups
    if all(run[2] is not None for run in runs):
        results[COST] = _estimates([run[2] for run in runs], confidence)
    return results


def _check_replications(replications, name="replications"):
    if isinstance(replications, bool) or not isinstance(replications, int) or replications < 2:
        raise ValueError("%s must be an int >= 2, got %r" % (name, replications))


def replicate(model, replications=30, seed=None, warmup=0.0, confidence=0.95,
              customer_number=None, until=None, drain=False, target_wait=None, costs=None):
    """Run `model` several times with independent random streams.

    Args:
        model: a function model(seeds) -> QueueSystem, building the model and
            seeding every random element with seeds.next().
        replications: number of independent runs (at least 2).
        seed: master seed. The same master seed gives the same results.
        warmup: start of each run to ignore (see queue.summary()).
        confidence: 0.90, 0.95 or 0.99.
        customer_number, until, drain: how long each run lasts (see QueueSystem.run()).
        target_wait: adds each queue's service_level (see QueueSystem.summary()).
        costs: a dict of cost_rate() arguments, e.g. {"server": 1, "waiting": 5}:
            adds "(cost)" with an Estimate of the total cost per unit of time
            and of each node's.

    Returns:
        {node name: {measure: Estimate}} for every node with stat_indicator=True,
        plus {"classes": {class: {measure: Estimate}}} when customers have classes,
        and "(network)": the whole network (QueueSystem.network_summary()) in an
        open network, with its "classes" (each class's time in the network, by
        class at creation) and "exit_classes" (by class at exit). A measure that
        is a list (server_utilization) gives a list
        of Estimates. A measure is left out when it could not be computed in
        some replication (e.g. blocking_probability with no arrival).
    """
    _check_replications(replications)
    _check_run_length(customer_number, until)
    master = np.random.SeedSequence(seed)
    runs = [_run(model, child, warmup, customer_number, until, drain, target_wait, costs)
            for child in master.spawn(replications)]
    return _combine(runs, confidence)


def replicate_to_precision(model, node, measure="W", relative=0.02, absolute=None,
                           min_replications=10, max_replications=500, seed=None,
                           warmup=0.0, confidence=0.95, customer_number=None, until=None,
                           drain=False, target_wait=None):
    """Add replications until a measure is known precisely enough.

    The run stops as soon as the confidence interval of `measure` at `node`
    has a half-width of at most `relative` times its mean (e.g. 0.02: ± 2 %),
    or at most `absolute` if given; and never before min_replications.
    node: a node name of summary(), or "(network)".

    Returns the results of replicate() with the replications made, plus two
    entries: "replications" (how many were made) and "precision_reached"
    (False if max_replications was reached first). With the same seed, the
    results are those of replicate(seed=..., replications=n) for the same n.

    Stopping as soon as the precision is reached slightly lowers the true
    coverage of the interval when few replications are made: keep
    min_replications at 10 or more.
    """
    _check_replications(min_replications, "min_replications")
    _check_replications(max_replications, "max_replications")
    _check_run_length(customer_number, until)
    if max_replications < min_replications:
        raise ValueError("max_replications must be >= min_replications")
    if absolute is None and (relative is None or relative <= 0):
        raise ValueError("give relative > 0 or absolute > 0")
    if absolute is not None and absolute <= 0:
        raise ValueError("absolute must be > 0")
    master = np.random.SeedSequence(seed)
    runs = []
    while True:
        child = master.spawn(1)[0]           # the same children as master.spawn(n)
        runs.append(_run(model, child, warmup, customer_number, until, drain, target_wait))
        if len(runs) < min_replications:
            continue
        results = _combine(runs, confidence)
        if node not in results:
            raise ValueError("no results for node %r (known: %s)" % (node, ", ".join(results)))
        if measure not in results[node]:
            raise ValueError("measure %r of %r could not be estimated" % (measure, node))
        estimate = results[node][measure]
        limit = absolute if absolute is not None else relative * abs(estimate.mean)
        reached = estimate.half_width <= limit
        if reached or len(runs) >= max_replications:
            results["replications"] = len(runs)
            results["precision_reached"] = reached
            return results


def compare(model_a, model_b, replications=30, seed=None, warmup=0.0, confidence=0.95,
            customer_number=None, until=None, drain=False, target_wait=None, costs=None):
    """Compare two designs with common random numbers.

    Each replication runs both models with the same seeds: model_a(seeds) and
    model_b(seeds) must call seeds.next() in the same order for the same
    random elements (the arrivals, the services of the "same" queue, ...).
    Both designs then see the same customers, and the difference of a measure
    is much more precise than with independent runs.

    Returns {"A": results of model_a, "B": results of model_b,
             "difference": {node: {measure: Estimate of B - A}}} for the nodes
    and measures present in both (and "(network)", and "(cost)" with costs=).
    If the interval of a difference does not contain 0, the designs differ
    for that measure.
    """
    _check_replications(replications)
    _check_run_length(customer_number, until)
    master = np.random.SeedSequence(seed)
    runs_a, runs_b = [], []
    for child in master.spawn(replications):
        runs_a.append(_run(model_a, child, warmup, customer_number, until, drain, target_wait, costs))
        runs_b.append(_run(model_b, child, warmup, customer_number, until, drain, target_wait, costs))

    def differences(get):
        out = {}
        firsts = [get(a) for a, _ in zip(runs_a, runs_b)]
        seconds = [get(b) for b in runs_b]
        if any(x is None for x in firsts + seconds):
            return out
        for key in firsts[0]:
            pairs = [(x.get(key), y.get(key)) for x, y in zip(firsts, seconds)]
            if all(_is_number(x) and _is_number(y) for x, y in pairs):
                out[key] = confidence_interval([y - x for x, y in pairs], confidence)
        return out

    difference = {}
    common = [name for name in runs_a[0][0] if name in runs_b[0][0]]
    for name in common:
        difference[name] = differences(lambda run, name=name: run[0][name])
    network = differences(lambda run: run[1])
    if network:
        difference[NETWORK] = network
    if costs:
        difference[COST] = differences(lambda run: run[2])
    return {"A": _combine(runs_a, confidence), "B": _combine(runs_b, confidence),
            "difference": difference}


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _estimates(summaries, confidence):
    """Estimate of each numeric measure present in every summary; a list of
    numbers of the same length in every summary gives a list of Estimates."""
    measures = {}
    for key, first in summaries[0].items():
        if key in ("warmup", "end_time", "classes", "exit_classes"):
            continue
        values = [s.get(key) for s in summaries]
        if all(_is_number(v) for v in values):
            measures[key] = confidence_interval(values, confidence)
        elif all(isinstance(v, list) and len(v) == len(first) and all(_is_number(x) for x in v)
                 for v in values) and first:
            measures[key] = [confidence_interval([v[i] for v in values], confidence)
                             for i in range(len(first))]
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
    from pyqsys.node.pqs_multi_queue import MultiQueue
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
        if isinstance(node, (Queue, MultiQueue)):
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


# --- profiles: results for each period of the day ------------------------------

def profile(system, node, period, slots, skip_periods=0, target_wait=None, confidence=0.95):
    """Results for each part of a repeating period (e.g. each hour of the day),
    with a confidence interval over the periods (days) of one long run.

    Args:
        system: the QueueSystem, after its run.
        node: a node name (as in summary()) or the node itself.
        period: the length of the cycle, e.g. 24 for days in hours.
        slots: an int (the period cut into that many equal slots), or a list
            of (start, end) times inside the period, e.g. [(0, 8), (8, 17), (17, 24)].
        skip_periods: complete periods to ignore at the start (warm-up).
        target_wait: adds service_level for each slot.

    Returns a list, one dict per slot: {"start", "end", measure: Estimate}.
    L, Lq, utilization, throughput, arrivals and the loss probabilities are
    measured inside the slot. W, Wq and service_level are those of the
    customers who ARRIVED in the slot, even if they left after it. A measure
    is None when it could not be computed in at least 2 periods.

    The periods are treated as independent observations. This holds when the
    system empties between periods (a night) or when the periods are long
    compared with the time customers stay; otherwise, use replicate() runs.
    """
    if isinstance(node, str):
        name, found = node, None
        for candidate in system._queue_nodes():
            if candidate.get_queue_name() == name.split("/")[-1]:
                found = candidate
        if found is None:
            raise ValueError("no node named %r" % name)
        node = found
    if system.end_time is None:
        raise RuntimeError("run the simulation before asking for a profile")
    if not period > 0:
        raise ValueError("period must be > 0")
    if isinstance(slots, int) and not isinstance(slots, bool):
        if slots < 1:
            raise ValueError("slots must be >= 1")
        slots = [(period * i / slots, period * (i + 1) / slots) for i in range(slots)]
    slots = [(float(a), float(b)) for a, b in slots]
    if any(not 0 <= a < b <= period for a, b in slots):
        raise ValueError("every slot (start, end) must have 0 <= start < end <= period")
    complete = int(system.end_time // period)
    days = range(skip_periods, complete)
    if len(days) < 2:
        raise ValueError("a profile needs at least 2 complete periods after skip_periods "
                         "(the run has %d)" % complete)

    result = []
    for a, b in slots:
        values = {}
        for d in days:
            start, end = d * period + a, d * period + b
            s = node.summary(start, end)
            day = {m: s.get(m) for m in ("L", "Lq", "utilization")}
            # counts in [start, end), so that the slots split the day exactly
            n = node.counts(start, end)
            day["arrivals"] = n["arrivals"]
            day["throughput"] = n["departures"] / (end - start)
            for key, lost in (("blocking_probability", "rejected"),
                              ("balking_probability", "balked"),
                              ("abandonment_probability", "abandoned")):
                day[key] = n[lost] / n["arrivals"] if n["arrivals"] else None
            times = node.times_by_arrival(start, end)
            waits, totals = times["Wq"], times["W"]
            day["W"] = sum(totals) / len(totals) if totals else None
            day["Wq"] = sum(waits) / len(waits) if waits else None
            if target_wait is not None:
                day["service_level"] = (sum(w <= target_wait for w in waits) / len(waits)
                                        if waits else None)
            for m, v in day.items():
                if _is_number(v):
                    values.setdefault(m, []).append(v)
                else:
                    values.setdefault(m, [])
        slot = {"start": a, "end": b, "periods": len(days)}
        for m, v in values.items():
            slot[m] = confidence_interval(v, confidence) if len(v) >= 2 else None
        result.append(slot)
    return result


# --- costs ---------------------------------------------------------------------

def _per_node(value, name):
    if isinstance(value, dict):
        return value.get(name, 0)
    return value


def cost_rate(system, warmup=0.0, waiting=0.0, in_system=0.0, server=0.0, lost=0.0):
    """Cost per unit of time of each queue and of the whole system, over
    [warmup, end of the run]:

        waiting * Lq + in_system * L + server * servers + lost * (lost customers / time)

    waiting: cost per customer and unit of time spent waiting.
    in_system: cost per customer and unit of time spent in the queue (waiting
        or being served).
    server: cost per server and unit of time (paid whether busy or not).
    lost: cost per customer rejected, balking or abandoning.
    Each can be a number (the same for every queue) or a dict {node name: value}
    (missing names cost 0). Only nodes that collect statistics are counted.

    Returns {"total": rate, "nodes": {name: {"waiting", "in_system", "servers",
    "lost", "total"}}}. replicate(costs={...}) and compare(costs={...}) give
    confidence intervals for them.
    """
    summaries = system.summary(warmup)
    nodes = {}
    for name, s in summaries.items():
        if "Lq" not in s:                      # a section: no costs
            continue
        duration = s["end_time"] - s["warmup"]
        servers = len(s["server_utilization"]) if s.get("server_utilization") else 1
        lost_customers = s["rejected"] + s["balked"] + s["abandoned"]
        parts = {"waiting": _per_node(waiting, name) * s["Lq"],
                 "in_system": _per_node(in_system, name) * s["L"],
                 "servers": _per_node(server, name) * servers,
                 "lost": _per_node(lost, name) * lost_customers / duration}
        parts["total"] = sum(parts.values())
        nodes[name] = parts
    return {"total": sum(n["total"] for n in nodes.values()), "nodes": nodes}


def _flat_cost(cost):
    """{"total": x, "<node>": node total} for replicate()."""
    flat = {"total": cost["total"]}
    for name, parts in cost["nodes"].items():
        flat[name] = parts["total"]
    return flat


# --- warm-up detection ---------------------------------------------------------------

def suggest_warmup(node, measure="L", end_time=None, observations=500, batch=5):
    """Suggest a warm-up with the MSER-5 rule (White, 1997).

    The run is turned into a series: for "L", the time-average number of
    customers over `observations` equal slices of [0, end_time]; for "W" or
    "Wq", the times of the customers in the order they arrived. The series is
    averaged in batches of `batch` values, and the warm-up is the start d that
    minimizes the variance of the mean of what is left, sum((y - mean)^2) /
    (n - d)^2, over the first half of the batches.

    Returns {"warmup": time to pass to summary(warmup=...), "measure",
    "batches", "truncated" (batches removed), "reliable"}. reliable is False
    when the best truncation is at the end of the first half: the run is too
    short to see the end of the transient; make it longer.
    """
    if measure == "L":
        end = end_time if end_time is not None else node.metrics_2.last_event_time
        if end <= 0:
            raise ValueError("nothing to analyse: run the simulation first")
        intervals = np.array(node.metrics_2.intervals(end), dtype=float)
        edges = np.linspace(0, end, observations + 1)
        values = []
        for a, b in zip(edges[:-1], edges[1:]):
            overlap = np.clip(np.minimum(intervals[:, 1], b) - np.maximum(intervals[:, 0], a), 0, None)
            values.append(float(np.dot(overlap, intervals[:, 2] + intervals[:, 3])) / (b - a))
        times = edges[:-1]
    elif measure in ("W", "Wq"):
        rows = node.metrics_2.schape_times[1:]
        if end_time is not None:
            rows = [r for r in rows if r[0] <= end_time]
        rows = sorted(rows, key=lambda r: r[0] - r[3])          # by arrival
        values = [r[3] if measure == "W" else r[1] for r in rows]
        times = [r[0] - r[3] for r in rows]
    else:
        raise ValueError("measure must be 'L', 'W' or 'Wq'")
    n = len(values) // batch
    if n < 10:
        raise ValueError("too few observations for MSER (%d batches): run longer" % n)
    y = np.array(values[:n * batch], dtype=float).reshape(n, batch).mean(axis=1)
    best, best_d = math.inf, 0
    for d in range(n // 2 + 1):
        rest = y[d:]
        stat = float(((rest - rest.mean()) ** 2).sum()) / (n - d) ** 2
        if stat < best:
            best, best_d = stat, d
    return {"warmup": float(times[best_d * batch]) if best_d else 0.0,
            "measure": measure, "batches": n, "truncated": best_d,
            "reliable": best_d < n // 2}


# --- results as a table -------------------------------------------------------------

def to_rows(results):
    """Turn summary(), network_summary() or replicate() results into a list of
    rows (dicts), one per node and measure, for a spreadsheet or pandas:

    - summary(): {"node", "measure", "value"};
    - replicate()/compare()["difference"]: {"node", "measure", "mean",
      "half_width", "low", "high", "n"}.
    Per-class results get the node "node/class" (and "(network)/exit:class" for
    the network by class at exit); a list (server_utilization)
    gives one row per server, "server_utilization[1]", ...
    """
    rows = []

    def add(node, measure, value):
        if isinstance(value, Estimate):
            rows.append({"node": node, "measure": measure, "mean": value.mean,
                         "half_width": value.half_width, "low": value.low,
                         "high": value.high, "n": value.n})
        elif isinstance(value, list):
            for i, v in enumerate(value, 1):
                add(node, "%s[%d]" % (measure, i), v)
        elif value is None or _is_number(value):
            rows.append({"node": node, "measure": measure, "value": value})

    if "warmup" in results and "end_time" in results:
        results = {"": results}                   # a single node's summary
    for node, measures in results.items():
        if not isinstance(measures, dict):
            continue                              # "replications", "precision_reached"
        for measure, value in measures.items():
            if measure in ("warmup", "end_time"):
                continue
            if measure in ("classes", "exit_classes"):
                prefix = "%s/" % node if measure == "classes" else "%s/exit:" % node
                for cls, per_class in value.items():
                    for m, v in per_class.items():
                        add("%s%s" % (prefix, cls), m, v)
            else:
                add(node, measure, value)
    return rows


def to_dataframe(results):
    """to_rows() as a pandas DataFrame (pandas must be installed)."""
    try:
        import pandas as pd
    except ImportError:
        raise ImportError("to_dataframe needs pandas: pip install pandas, or use to_rows()") from None
    return pd.DataFrame(to_rows(results))
