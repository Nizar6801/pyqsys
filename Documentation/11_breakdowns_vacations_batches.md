# Breakdowns, vacations and batch arrivals

Real servers are not always there: machines break down, and an operator may leave when there is nothing to do. Customers do not always come one at a time either: a bus brings a group, and an order brings several parts. This chapter shows how to model all three.

## Server breakdowns and repairs

Each server works for a random time, breaks down, is repaired, and starts working again:

- `breakdown_param` (and optionally `breakdown_process`) gives the time to failure;
- `repair_param` (and optionally `repair_process`) gives the repair time.

A `*_param` given without its `*_process` means an exponential distribution.

```python
from pyqsys import QueueSystem, Queue, Generator

qs = QueueSystem()
machine = Queue("M", distribution_param={"scale": 0.5, "seed": 2}, stat_indicator=True,
                breakdown_param={"scale": 10, "seed": 3},     # fails every 10 on average
                repair_param={"scale": 2, "seed": 4})         # repaired in 2 on average
qs.add_queue(machine)
qs.add_generator(Generator("G", distribution_param={"scale": 1, "seed": 1}), machine)
qs.run(until=20_000)

s = qs.summary(warmup=100)["M"]
print("L =", round(s["L"], 2), " (exact 2.33; without breakdowns: 1.0)")
print("time broken =", round(s["servers_down"], 3), " (exact 1/6 = 0.167)")
```

The breakdowns only take 1/6 of the time, but L more than doubles: while the machine is being repaired, customers keep arriving and queue up.

How it works:

- The time to failure runs whether the server is busy or idle.
- With several servers, each one breaks down and is repaired independently.
- When a busy server breaks, the customer it was serving goes back to the head of the waiting room (`EVENT_INTERRUPTED` in its log). When a server is free again, this customer **resumes** its service with the work it has left (`interrupted="resume"`, the default), **starts again** from zero (`"repeat"`, or `"restart"`), or does a new amount of work drawn again (`"repeat_new"`). The work lost is reported as `wasted_work`. With `PRIO_PREEMPTIVE`, the policy can differ by cause: `interrupted={"breakdown": "repeat", "preemption": "resume"}`. A resumption cost (`resume_cost_process`, `resume_cost_param`) adds a set-up time before each resumption. See [chapter 7](7_classes_and_priorities.md#what-an-interrupted-customer-does-resume-repeat-repeat_new) for the policies, the cost and their measures.
- `summary()` gives `servers_down`, the time-average number of broken servers.

The tests check this example against the exact Markov chain of the M/M/1 queue with breakdowns (`tests/theory.py`, `mm1_breakdowns`).

## Server vacations

With `vacation_param` (and optionally `vacation_process`), a server that has nobody to serve leaves for a vacation. When it comes back, it serves the waiting customers, or leaves again if nobody is waiting (*multiple vacations*). An operator who does other work when the queue is empty, or a bus that does a round, behave like this.

```python
from pyqsys import QueueSystem, Queue, Generator, Distribution

qs = QueueSystem()
q = Queue("Q", distribution_param={"scale": 0.5, "seed": 2}, stat_indicator=True,
          vacation_process=Distribution.D, vacation_param={"value": 1})   # vacations of 1
qs.add_queue(q)
qs.add_generator(Generator("G", distribution_param={"scale": 1, "seed": 1}), q)
qs.run(until=20_000)

s = qs.summary(warmup=100)["Q"]
print("W =", round(s["W"], 3), " (exact 1.5)")
print("on vacation =", round(s["servers_on_vacation"], 3), " (exact 0.5)")
```

A classic result explains the value of W: the time in an M/G/1 queue with vacations is the time without vacations, plus E[V²] / (2 E[V]) for vacation times V. Here it is 1 / (2 − 1) + 1 / 2 = 1.5.

- The servers start the run on vacation, because nobody is there yet.
- `summary()` gives `servers_on_vacation`, the time-average number of servers on vacation. With one server, this is 1 − ρ.
- Vacations and breakdowns cannot be combined on the same queue.

## Batch arrivals

`batch_size` makes each arrival of a generator bring several customers at once:

- `batch_size=3`: always 3 customers;
- `batch_size=[0.5, 0.3, 0.2]`: 1 customer with probability 0.5, 2 with probability 0.3, 3 with probability 0.2.

```python
from pyqsys import QueueSystem, Queue, Generator

qs = QueueSystem()
q = Queue("Q", distribution_param={"scale": 0.4, "seed": 2}, stat_indicator=True)
qs.add_queue(q)
qs.add_generator(Generator("G", distribution_param={"scale": 1, "seed": 1},
                           batch_size=[0.5, 0.3, 0.2]), q)
qs.run(until=20_000)

s = qs.summary(warmup=100)["Q"]
print("L =", round(s["L"], 2), " (exact 3.25)")
print("throughput =", round(s["throughput"], 2), " (1 batch x 1.7 customers per unit of time)")
```

The batches arrive at rate 1, with 1.7 customers on average. The service rate is 2.5, so the load is ρ = 1.7 / 2.5 = 0.68. For this M^X/M/1 queue, L = ρ (1 + E[X²] / E[X]) / (2 (1 − ρ)) = 3.25. With the same load spread over single arrivals, L would only be 2.1: arriving together makes customers wait for each other.

- The customers of a batch arrive at the same time and in order. Each one takes a free server if there is one, and the others wait.
- Batches work with every kind of generator, including time-varying rates (chapter 9).
- `run(customer_number=n)` counts customers, not batches. The last batch is created whole, so a few more customers may come.

## In a `.pqs` file

```text
<G@Generator>:
    id: "g"
    name: "gen"
    batch_size: [0.5, 0.5]
    distribution_param: { "scale": 1, "seed": 1 }

<M@Queue>:
    id: 1
    name: "machine"
    distribution_param: { "scale": 0.3, "seed": 2 }
    breakdown_param: { "scale": 10, "seed": 3 }
    repair_process: "D"
    repair_param: { "value": 1 }
    interrupted: "restart"
    stat_indicator: True

<Network>:
    M:
        destination: None
    G:
        destination: 1
```

`vacation_process` and `vacation_param` are written the same way.

## Ending a run

Breakdowns, repairs and vacations go on for ever, even with no customer. Stop a run with `until=...`, or with `customer_number=...`. With `drain=True`, the run goes on until every customer has left, and then stops.
