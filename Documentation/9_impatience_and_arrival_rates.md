# Impatient customers and time-varying arrivals

Real customers do not always wait: some refuse to join a long queue (**balking**), others give up after waiting too long (**reneging**, or abandonment). And arrivals are rarely constant: a call centre is busier at 10 am than at 3 am. This chapter shows how to model all three.

## Balking: refusing to join

`balking` gives the probability that an arriving customer refuses to join, as a function of the number `n` of customers already in the queue (waiting or being served):

```python
from pyqsys import QueueSystem, Queue, Generator

qs = QueueSystem()
q = Queue("Q", distribution_param={"scale": 1 / 2, "seed": 2}, stat_indicator=True,
          balking=lambda n: n / (n + 1))      # join with probability 1/(n+1)
qs.add_queue(q)
qs.add_generator(Generator("G", distribution_param={"scale": 1 / 4, "seed": 1}), q)
qs.run(until=20_000)

s = qs.summary(warmup=100)["Q"]
print("L =", round(s["L"], 3), " (theory 2.0)")
print("P(balk) =", round(s["balking_probability"], 4), " (theory 0.5677)")
```

Here the arrival rate (4) is twice the service rate (2): without balking, the queue would grow forever. With this balking rule, the number of customers in the system follows a Poisson distribution with mean λ/μ = 2.

`balking` can also be a list of probabilities by `n`: `balking=[0, 0, 0.5, 1]` means nobody refuses when 0 or 1 customer is present, half refuse when 2 are present, and everybody refuses from 3 on (the last value is used for larger `n`). The list form also works in `.pqs` files.

## Reneging: giving up while waiting

`patience_process` and `patience_param` give each waiting customer a patience time. A customer whose service has not started by then leaves:

```python
from pyqsys import QueueSystem, Queue, Generator, Distribution

qs = QueueSystem()
q = Queue("Q", distribution_param={"scale": 1 / 4, "seed": 2}, stat_indicator=True,
          patience_process=Distribution.M,
          patience_param={"scale": 1, "seed": 5})          # mean patience: 1
qs.add_queue(q)
qs.add_generator(Generator("G", distribution_param={"scale": 1 / 4, "seed": 1}), q)
qs.run(until=20_000)

s = qs.summary(warmup=100)["Q"]
print("P(abandon) =", round(s["abandonment_probability"], 4), " (theory 0.2564)")
print("throughput =", round(s["throughput"], 3), " (theory 2.974)")
```

- Only *waiting* customers renege: once its service has started, a customer stays until the end.
- Any distribution can be used for the patience (`Distribution.D` for a fixed patience, ...). `patience_param` alone means exponential patience.
- A customer interrupted by a higher priority (`PRIO_PREEMPTIVE`) and sent back to the waiting room does not renege.

The theory value comes from the M/M/1+M model, a birth–death process where the departure rate with n customers is μ + (n − 1)θ.

## Where impatient customers go

Rejected (full waiting room), balked and reneged customers all leave the queue the same way: to its **rejection destination** if it has one, otherwise out of the system:

```python no-run
qs.add_queue(q, destination, rejection_destination)
```

`summary()` counts them separately:

| Measure | Meaning |
|---|---|
| `rejected`, `blocking_probability` | turned away by a full waiting room |
| `balked`, `balking_probability` | refused to join |
| `abandoned`, `abandonment_probability` | gave up while waiting |

The probabilities are per arriving customer. `W` and `Wq` only cover the customers who were served. The customers' event logs show `EVENT_BALK` and `EVENT_RENEGE`, and `add_listener()` reports `EVENT_RENEGE` events.

## Time-varying arrival rates

A generator can follow a **rate schedule**: a list of `(start, rate)` steps, optionally repeated with a period. Here, 2 arrivals per hour at night, 5 during the day (8 am to 5 pm) and 1 in the evening, every day:

```python
from pyqsys import QueueSystem, Queue, Generator

qs = QueueSystem()
q = Queue("Q", server_capacity=3, distribution_param={"scale": 0.5, "seed": 2}, stat_indicator=True)
qs.add_queue(q)
qs.add_generator(Generator("G", rate_schedule=[(0, 2), (8, 5), (17, 1)], schedule_period=24,
                           distribution_param={"seed": 1}), q)
qs.run(until=24 * 50)                       # 50 days
print("arrivals per day =", round(qs.summary()["Q"]["arrivals"] / 50, 1), " (expected 68)")
```

The arrivals form a non-homogeneous Poisson process: within each step, they are Poisson with that step's rate. For a smooth pattern, give a function and an upper bound of it:

```python
import math

busy_hours = Generator("G", rate_function=lambda t: 3 + 2 * math.sin(2 * math.pi * t / 24),
                       max_rate=5, distribution_param={"seed": 1})
```

- `distribution_param` then only takes a `seed`; the schedule replaces `generation_process`.
- Without `schedule_period`, the last step lasts forever. If its rate is 0, the generator stops creating customers.
- With `summary(warmup=..., end_time=...)`, you can look at one part of the day at a time, for example the morning peak.

In a `.pqs` file:

```text
<G@Generator>:
    id: "g"
    name: "gen"
    rate_schedule: [[0, 2], [8, 5], [17, 1]]
    schedule_period: 24
    distribution_param: { "seed": 1 }

<Q@Queue>:
    id: 1
    name: "q"
    distribution_param: { "scale": 0.25, "seed": 2 }
    balking: [0, 0, 0.5, 1]
    patience_param: { "scale": 1, "seed": 3 }
    stat_indicator: True

<Network>:
    Q:
        destination: None
    G:
        destination: 1
```
