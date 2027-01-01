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
| `W`, `Wq` | mean time in the system / waiting, per customer. For an interrupted customer, W = Wq + service + wasted work + set-up time |
| `utilization` | mean number of busy servers divided by the number of servers (for a `PSQueue`: fraction of time it is not empty) |
| `throughput` | departures per unit of time |
| `blocking_probability` | rejected arrivals / all arrivals (limited waiting room) |
| `arrivals`, `departures`, `rejected` | counts inside the observation window |
| `customers_measured` | number of customers used for `W` and `Wq` |
| `balked`, `abandoned` and their probabilities | impatient customers ([chapter 9](9_impatience_and_arrival_rates.md)) |
| `servers_down`, `servers_on_vacation` | time-average number of broken servers / of servers on vacation ([chapter 11](11_breakdowns_vacations_batches.md)) |
| `interruptions`, `interruption_rate`, `wasted_work`, `resume_cost_time`, `useful_utilization` | interrupted services (preemptions, breakdowns): per customer and per time unit, the work lost and the set-up time per customer, and the utilization without them ([chapter 7](7_classes_and_priorities.md#what-an-interrupted-customer-does-resume-repeat-repeat_new)) |
| `servers_blocked` | time-average number of servers holding a customer blocked by a full next queue ([chapter 10](10_routing_and_blocking.md)) |
| `W_std`, `W_max`, `W_p50`, `W_p90`, `W_p95`, `W_p99` (and the same for `Wq`) | spread of the times: standard deviation, maximum and percentiles (section 1.1) |
| `waiting_probability` | fraction of the measured customers who had to wait |
| `service_level`, `target_wait` | with `summary(target_wait=t)`: fraction of the measured customers who waited at most `t` |
| `N_max` | largest number of customers present during the window |
| `busy_periods`, `busy_period_mean`, `idle_period_mean` | periods with at least one customer present / with none, that start and end inside the window: their number and mean length |

Nodes inside a sub-network (a station) are reported as `"station/node"`, for example `"S1/QUEUE1"`. A `SectionEdge` reports `L`, `W` (time spent inside the section) and `throughput`. You can also call `summary()` on a single node: `q1.summary(warmup=100, end_time=qs.end_time)`.

### 1.1 Beyond the averages: spread, service level, distributions

Two systems with the same mean waiting time can treat their unlucky customers very differently. Requirements are often written as percentiles or service levels: "95 % of patients seen within 4 hours", "80 % of calls answered within 20 seconds". `summary()` gives them for every queue:

```python
from pyqsys import QueueSystem, Queue, Generator

qs = QueueSystem()
q = Queue("Q", server_capacity=4, distribution_param={"scale": 1, "seed": 2}, stat_indicator=True)
qs.add_queue(q)
qs.add_generator(Generator("G", distribution_param={"scale": 1 / 3, "seed": 1}), q)
qs.run(until=20_000)

s = qs.summary(warmup=500, target_wait=0.5)["Q"]
print("mean wait          :", round(s["Wq"], 3))
print("90 % wait at most  :", round(s["Wq_p90"], 3))
print("P(wait)            :", round(s["waiting_probability"], 3), " (Erlang C: 0.509)")
print("waited <= 0.5      :", round(s["service_level"], 3), " (exact: 0.691)")
```

- The percentiles use the customers measured for `W` and `Wq` (arrived after the warm-up, gone before the end). With fewer than 100 of them, the percentiles are `None`: they would be misleading.
- With impatient customers, these measures cover the customers who were *served*; the others are counted by `abandonment_probability`.
- `replicate()` gives a confidence interval for each of them, like for the means. Use it for the high percentiles: the tail of a single run is noisy.

`plot_time_distribution` draws the distribution of `W` or `Wq`: a histogram, and the cumulative curve with the 50, 90 and 95 % percentiles and the service level marked:

```python
from pyqsys.plot import plot_time_distribution

plot_time_distribution(q, "Wq", warmup=500, target_wait=0.5)    # add show=True to open the window
```

![](./Images/wait_distribution.png)

About half of the customers do not wait (Erlang C: 1 − 0.509). The histogram shows those who did; the cumulative curve includes everybody, and starts at the fraction who did not wait.

`q.times(warmup=...)` returns the measured times themselves, `{"W": [...], "Wq": [...]}`, for your own analysis.

**Distribution of the number of customers.** `q.number_distribution(warmup=...)` returns a list `p`, where `p[n]` is the fraction of the time with `n` customers present. It is used to size a waiting room: the room must hold the numbers that are reached often enough.

```python
from pyqsys.plot import plot_number_distribution

p = q.number_distribution(warmup=500)
print("P(more than 8 present):", round(sum(p[9:]), 4))
plot_number_distribution(q, warmup=500)      # theory=[...] adds exact values as points
```

![](./Images/number_distribution.png)

**Per class**, `summary()["Q"]["classes"]` now also gives `L` and `Lq` (by Little's law, counting the customers who abandoned too), `arrivals`, `rejected`, `balked`, `abandoned` and `abandonment_probability`.

### 1.2 The whole network

`qs.network_summary(warmup=...)` follows each customer from its creation to the moment it leaves the network:

| Measure | Meaning |
|---|---|
| `W` and its spread (`W_std`, `W_max`, `W_p50` ... `W_p99`) | time from creation to leaving, for the customers who left normally |
| `throughput`, `departures` | customers leaving normally |
| `lost`, `loss_probability` | customers who left because they were rejected, balked or abandoned with no rejection destination |

With customer classes, `network_summary()["classes"]` gives the same measures for each class the customers were created with, and `["exit_classes"]` for each class they left with (they differ when a `ClassSwitch` changes classes, [chapter 13](13_class_networks.md)). `network_times(warmup, customer_class=..., exit_class=...)` gives the individual times of one class.

It is `None` in a closed network, where nobody leaves. `replicate()` reports it as `"(network)"`. `summary()` keeps one entry per node, so code that loops over it is not affected. `plot_time_distribution(qs, "W")` draws the distribution of the time through the whole network.

### 1.3 Saving the results table

`save_summary_csv` writes every measure of every node in a CSV file, one row per node, with a last row `"(network)"` for the whole network. It opens directly in a spreadsheet:

```python no-run
from pyqsys.plot import save_summary_csv

save_summary_csv(qs, "results.csv", warmup=500, target_wait=0.5)
```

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

### Choosing the warm-up automatically

`suggest_warmup()` applies the **MSER-5** rule: it cuts the run into small batches, and chooses the start that makes the mean of what is left the most precise. Here the queue is overloaded for 300 time units, then normal; the backlog takes about 300 more units to clear:

```python
from pyqsys import QueueSystem, Queue, Generator, suggest_warmup

qs = QueueSystem()
q = Queue("Q", distribution_param={"scale": 1, "seed": 2}, stat_indicator=True)
qs.add_queue(q)
qs.add_generator(Generator("G", rate_schedule=[(0, 1.5), (300, 0.5)],
                           distribution_param={"seed": 1}), q)
qs.run(until=20_000)

w = suggest_warmup(q, "L", end_time=qs.end_time)
print("suggested warm-up:", w["warmup"])                                   # 600
print("L with it:", round(qs.summary(warmup=w["warmup"])["Q"]["L"], 3))   # 0.977 (exact 1.0)
print("L without:", round(qs.summary()["Q"]["L"], 3))                     # 2.446
```

- `measure` is `"L"` (the number of customers over time), `"W"` or `"Wq"` (the times of the customers in the order they arrived).
- `w["reliable"]` is `False` when the best start is at the middle of the run, the latest the rule may choose: the transient lasts too long for this run, so make it longer.
- With replications, choose the warm-up on one run, and use it for all of them.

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

## 6. Making decisions

The tools above describe one system. The ones below help choose between systems.

### 6.1 Comparing two designs

Is design B better than design A? Two separate confidence intervals answer badly: when they overlap, nothing can be concluded, even if B is better. `compare()` runs both designs **with the same random numbers**, so both see the same customers, and gives a confidence interval for the **difference** B − A:

```python
from pyqsys import QueueSystem, Queue, Generator, compare

def design(service_rate):
    def model(seeds):
        qs = QueueSystem()
        arrivals = Generator("G", distribution_param={"scale": 1 / 0.8, "seed": seeds.next()})
        q = Queue("Q", distribution_param={"scale": 1 / service_rate, "seed": seeds.next()},
                  stat_indicator=True)
        qs.add_queue(q)
        qs.add_generator(arrivals, q)
        return qs
    return model

res = compare(design(1.0), design(1.05), replications=10, seed=4, warmup=500, until=8_000)
d = res["difference"]["Q"]["W"]
print(f"W changes by {d.mean:.2f} ± {d.half_width:.2f}   (exact: -1.0)")
print(f"separate intervals: ± {res['A']['Q']['W'].half_width:.2f} and ± {res['B']['Q']['W'].half_width:.2f}")
```

A server 5 % faster cuts W from 5 to 4. With the same random numbers, the two runs of each replication are 95 % correlated: the interval of the difference (± 0.14) is 2.6 times narrower than with independent runs (√(0.31² + 0.19²) = ± 0.36). The same precision with independent runs would take about 7 times more replications.

- Both models must call `seeds.next()` **in the same order** for the same random elements: the arrivals first, then the queue, and so on. Then the same seed drives the same element in both designs.
- If the interval of a difference does not contain 0, the designs differ for that measure.
- `res["A"]` and `res["B"]` are the results of each design, as `replicate()` would give them.

### 6.2 Running until the result is precise enough

Instead of choosing a number of replications, choose a precision. `replicate_to_precision()` adds replications until the confidence interval of one measure is narrow enough:

```python
from pyqsys import replicate_to_precision

res = replicate_to_precision(design(1.25), "Q", "W", relative=0.03,      # ± 3 %
                             seed=2, warmup=200, until=5_000)
w = res["Q"]["W"]
print(f"{res['replications']} replications: W = {w.mean:.3f} ± {w.half_width:.3f}   (exact 2.222)")
```

- `relative=0.03` asks for a half-width of at most 3 % of the mean; `absolute=0.1` asks for at most 0.1. The node can be `"(network)"`.
- It makes at least `min_replications` (10) and at most `max_replications` (500). `res["precision_reached"]` is `False` if it stopped at the maximum.
- The results are the same as `replicate()` with the same seed and the same number of replications.

### 6.3 The utilization of each server

`summary()["Q"]["server_utilization"]` gives the fraction of the time each server is busy. Servers are numbered, and a customer takes the free server with the lowest number, so the first servers are the busiest:

```python
from pyqsys.plot import plot_server_utilization

qs = QueueSystem()
q = Queue("Q", server_capacity=4, distribution_param={"scale": 1, "seed": 2}, stat_indicator=True)
qs.add_queue(q)
qs.add_generator(Generator("G", distribution_param={"scale": 1 / 3, "seed": 1}), q)
qs.run(until=20_000)
print(qs.summary(warmup=500)["Q"]["server_utilization"])     # about [0.85, 0.79, 0.72, 0.64]
plot_server_utilization(q, warmup=500, end_time=qs.end_time)
```

![](./Images/server_utilization.png)

The mean of the servers is `utilization`. With a loss system (no waiting room), the utilization of server k is known exactly (Erlang B), and the tests check it.

### 6.4 Profiles: results for each period of the day

With arrival rates that change over the day ([chapter 9](9_impatience_and_arrival_rates.md)), daily averages hide the busy hours. `profile()` cuts each day of a long run into slots, measures each slot, and gives a confidence interval over the days:

```python
from pyqsys import profile
from pyqsys.plot import plot_profile

qs = QueueSystem()
centre = Queue("centre", server_capacity=8, stat_indicator=True,
               distribution_param={"scale": 5 / 60, "seed": 2},           # calls of 5 minutes
               patience_param={"scale": 2 / 60, "seed": 3})               # patience of 2 minutes
qs.add_queue(centre)
qs.add_generator(Generator("calls", rate_schedule=[(0, 40), (2, 90), (6, 60), (10, 0)],
                           schedule_period=24, distribution_param={"seed": 1}), centre)
qs.run(until=24 * 30)                                                     # 30 days

hours = profile(qs, "centre", period=24, slots=[(h, h + 1) for h in range(10)],
                target_wait=20 / 3600)                                     # 20 seconds
for h in hours:
    print(f"{8 + int(h['start'])}:00  {h['abandonment_probability'].mean:6.1%} hang up, "
          f"{h['service_level'].mean:6.1%} answered within 20 s")
plot_profile(hours, "abandonment_probability", ylabel="fraction of the callers")
```

![](./Images/profile.png)

With 8 agents, about 13 % of the callers hang up between 10:00 and 14:00, against less than 1 % in the morning: the daily average (about 8 %) hides both.

- `slots` is a list of `(start, end)` inside the period, or a number of equal slots.
- `W`, `Wq` and `service_level` are those of the customers who **arrived** in the slot, even if they were served after it. The other measures are measured inside the slot.
- `skip_periods` ignores the first periods (warm-up).
- The days are treated as independent observations. This holds when the system empties between days, as here at night. Otherwise, use replications.

### 6.5 Costs

Many decisions are a trade-off: more servers cost more, but customers wait less. `cost_rate()` turns the results into a cost per unit of time:

    waiting × Lq + in_system × L + server × servers + lost × (lost customers per unit of time)

```python
from pyqsys import cost_rate

for servers in range(4, 8):
    qs = QueueSystem()
    q = Queue("Q", server_capacity=servers, distribution_param={"scale": 1, "seed": 2},
              stat_indicator=True)
    qs.add_queue(q)
    qs.add_generator(Generator("G", distribution_param={"scale": 1 / 3, "seed": 1}), q)
    qs.run(until=20_000)
    cost = cost_rate(qs, warmup=200, server=1, waiting=5)
    print(servers, "servers: cost per unit of time", round(cost["total"], 2))
```

A server costs 1 per unit of time and a waiting customer 5. The cost is lowest with **6 servers** (6.5 per unit of time, exact 6.50): with 5, the waiting costs more than the server saved, and with 7, the extra server costs more than the waiting it saves.

- Each cost can be a number, or a dict `{node name: cost}` to give each queue its own.
- `lost` is the cost of each customer rejected, balking or abandoning.
- `replicate(..., costs={"server": 1, "waiting": 5})` and `compare(..., costs=...)` add `"(cost)"`, with confidence intervals for the total and for each queue.

## 7. Results as a table

`to_rows()` turns the results of `summary()`, `network_summary()`, `replicate()` or `compare()["difference"]` into a list of rows, one per node and measure. `to_dataframe()` gives the same as a pandas DataFrame (pandas must be installed):

```python no-run
from pyqsys import to_rows, to_dataframe

rows = to_rows(results)          # [{"node": "Q", "measure": "W", "mean": ..., "half_width": ...}, ...]
df = to_dataframe(results)       # pandas: filter, sort, pivot, export to Excel...
df.pivot(index="measure", columns="node", values="mean")
```

Per-class results get the node name `"node/class"`, and the utilization of each server one row per server (`server_utilization[1]`, ...). To save the results of every node as a CSV file, see `save_summary_csv()` (section 1.3).
