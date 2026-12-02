# Steady-state results and confidence intervals

A simulation run produces *one* value for each measure, and that value is random: another seed gives another value. This chapter shows how to get results you can trust and report:

1. read the measures directly with `summary()`;
2. ignore the start of the run (warm-up);
3. stop the run at a given time with `run(until=...)`;
4. run several independent replications and report a confidence interval;
5. or get a confidence interval from one long run (batch means).

## 1. `summary()`: the measures of a node

After a run, `summary()` returns the usual performance measures of every node created with `stat_indicator=True`:

```python no-run
qs.run(until=2000)
s = qs.summary()                    # {node name: {measure: value}}
print(s["QUEUE1"]["W"])
```

| Measure | Meaning |
|---|---|
| `L`, `Lq` | time-average number of customers in the system / waiting |
| `W`, `Wq` | mean time in the system / waiting, per customer |
| `utilization` | mean number of busy servers divided by the number of servers (for a `ps_queue`: fraction of time it is not empty) |
| `throughput` | departures per unit of time |
| `blocking_probability` | rejected arrivals / all arrivals (limited waiting room) |
| `arrivals`, `departures`, `rejected` | counts inside the observation window |
| `customers_measured` | number of customers used for `W` and `Wq` |
| `balked`, `abandoned` and their probabilities | impatient customers ([chapter 9](9_impatience_and_arrival_rates.md)) |
| `servers_down`, `servers_on_vacation` | time-average number of broken servers / of servers on vacation ([chapter 11](11_breakdowns_vacations_batches.md)) |

Nodes inside a sub-network (a station) are reported as `"station/node"`, for example `"S1/QUEUE1"`. A `section_edge` reports `L`, `W` (time spent inside the section) and `throughput`. You can also call `summary()` on a single node: `q1.summary(warmup=100, end_time=qs.end_time)`.

## 2. Warm-up: ignore the start of the run

A simulation usually starts with an empty system, which is not typical of the long-run behaviour: during the first time units the queue is shorter than usual. This *transient phase* biases the averages of short runs. For example, 10,000 customers of an M/M/1 queue with ρ = 0.5 give L = 0.938 instead of 1.

`summary(warmup=t)` ignores everything before time `t`:

```python no-run
s = qs.summary(warmup=100)
```

- Time averages (`L`, `Lq`, `utilization`) use only the time between `warmup` and the end of the run.
- `W` and `Wq` use only the customers who arrived after `warmup`.
- `throughput`, `arrivals`, `rejected` count only the events after `warmup`.

The warm-up is applied to the recorded data, so you can compare several warm-ups after a single run. A common way to choose it: plot the running average (for example the `numbers` table of `get_metrics("Full")`), and take a time after which the curve no longer drifts.

## 3. `run(until=...)`: stop at a given time

```python no-run
qs.run(until=2000)                         # simulate 2000 time units
qs.run(customer_number=50_000)             # as before: stop after 50,000 arrivals
qs.run(customer_number=50_000, until=2000) # whichever comes first
```

After the run, `qs.end_time` is the end of the simulated period, and `summary()` uses it as the end of the observation window. A fixed duration is the natural choice for replications: every replication then covers the same period.

### Draining: let the last customers finish

When a run stops, the customers still in the system are never measured: their time in the system is unknown. With `drain=True`, the run stops creating customers at the limit, but keeps going until every customer inside has left:

```python no-run
qs.run(customer_number=1000, drain=True)   # all 1000 customers leave and are measured
qs.run(until=2000, drain=True)             # nobody arrives after t = 2000
```

`end_time` is then the last departure. The run up to the limit is exactly the same: `summary(end_time=2000)` gives the same numbers with or without draining. Draining matters when each customer counts, for example a fixed batch of jobs. For long steady-state runs, it changes little. `replicate()` accepts `drain=True` too.

## 4. Replications and confidence intervals

`replicate()` runs a model several times with independent random streams and returns, for every measure, the mean with a Student-t confidence interval.

The model is a function that receives a `seeds` object and builds a fresh `QueueSystem`. Every random element (generator, queue, flow splitter, and the `QueueSystem` itself for closed networks) takes its seed from `seeds.next()`:

```python
from pyqsys import QueueSystem, Queue, Generator, Distribution, replicate

def model(seeds):
    qs = QueueSystem()
    q1 = Queue("QUEUE1", service_process=Distribution.M,
               distribution_param={"scale": 1/4, "seed": seeds.next()},
               stat_indicator=True)
    source = Generator("GEN1", Distribution.M,
                       distribution_param={"scale": 1/2, "seed": seeds.next()})
    qs.add_queue(q1)
    qs.add_generator(source, q1)
    return qs

results = replicate(model, replications=30, seed=1, warmup=100, until=2000)
w = results["QUEUE1"]["W"]
print("W = %.4f ± %.4f (95 %%)" % (w.mean, w.half_width))   # W = 0.4989 ± 0.0082 (95 %)
```

Each value is an `Estimate` with `mean`, `half_width`, `low`, `high`, `confidence`, `n` and the individual `values`.

- **`seed`** is the master seed: the same master seed gives exactly the same results. `seeds.next()` hands out seeds that never overlap between replications. Avoid `seed`, `seed + 1`, ... for that: neighbouring replications would share streams.
- **`confidence`** can be 0.90, 0.95 (default) or 0.99.
- **How many replications?** The half-width shrinks like 1/√n: four times more replications halve the interval. 20 to 30 is a common starting point.
- A measure that cannot be computed in some replication (e.g. `W` when nobody left) is left out of the results.

The script [`examples/12_confidence_intervals.py`](../examples/12_confidence_intervals.py) puts all of this together and compares the intervals with the M/M/1 formulas:

```
measure      simulation           theory
L            1.0009 ± 0.0203      1.0000
W            0.4989 ± 0.0082      0.5000
utilization  0.5004 ± 0.0041      0.5000
throughput   2.0045 ± 0.0147      2.0000
```

## 5. Batch means: a confidence interval from one long run

Replications need the model to be rebuilt and rerun many times. When a single long run is more convenient, `batch_means()` estimates the precision from that run alone. It splits the observation window into batches and treats the batch averages as independent observations:

```python
from pyqsys import QueueSystem, Queue, Generator, batch_means

qs = QueueSystem()
q1 = Queue("QUEUE1", distribution_param={"scale": 1/4, "seed": 1}, stat_indicator=True)
qs.add_queue(q1)
qs.add_generator(Generator("GEN1", distribution_param={"scale": 1/2, "seed": 2}), q1)
qs.run(until=40_000)

r = batch_means(q1, batches=20, warmup=100, end_time=qs.end_time)
print("W = %.4f ± %.4f" % (r["W"].mean, r["W"].half_width))          # theory: 0.5
print("lag-1 autocorrelation of W:", round(r["lag1_autocorrelation"]["W"], 2))
```

- Time averages (`L`, `Lq`, `utilization`, `throughput`) use equal slices of time. `W` and `Wq` use equal groups of consecutive customers, among those who arrived after the warm-up.
- It works for a `Queue`, a `PSQueue` and a `SectionEdge`, created with `stat_indicator=True`.
- **Check the batches are long enough.** Consecutive batches of a queue are correlated: a long queue at the end of one batch is still long at the start of the next. That *positive* correlation makes the interval too narrow. `r["lag1_autocorrelation"]` gives, for each measure, the correlation between consecutive batch averages. Estimated from only k batches, it varies by about ±2/√k even when the batches are independent: ±0.45 for 20 batches, so the −0.29 above is just noise. A value clearly above 2/√k means the batches are too short: use fewer, longer batches, or a longer run. Negative values are not a concern.
- 10 to 30 batches is usual. The first batches come after the warm-up, which still has to be removed.

Replications or batch means? Replications are simpler to trust: their runs are truly independent. Batch means save the cost of rerunning the warm-up, which matters when the warm-up is long.
