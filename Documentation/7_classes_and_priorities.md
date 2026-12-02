# Customer classes and priorities

Customers can belong to **classes** (labels such as `"A"` or `"urgent"`) and have a **priority**. Both are set by the generator that creates them:

```python
from pyqsys import QueueSystem, Queue, Generator, Discipline

qs = QueueSystem()
q = Queue("Q", service_discipline=Discipline.PRIO_PREEMPTIVE,
          distribution_param={"scale": 1/4, "seed": 1}, stat_indicator=True)
qs.add_queue(q)
qs.add_generator(Generator("GA", distribution_param={"scale": 1/1.0, "seed": 2},
                           customer_class="A", priority=0), q)
qs.add_generator(Generator("GB", distribution_param={"scale": 1/1.5, "seed": 3},
                           customer_class="B", priority=1), q)
qs.run(until=40_000)

classes = qs.summary(warmup=200)["Q"]["classes"]
print(classes["A"]["W"], classes["B"]["W"])      # 0.330  0.891
```

## Classes

A class is only a label: it does not change how customers are served. `summary()` reports, for each class, the measures that follow individual customers:

| Measure | Meaning |
|---|---|
| `W`, `Wq` | mean time in the queue / waiting, for this class |
| `throughput` | departures of this class per unit of time |
| `departures`, `customers_measured` | counts, as in the overall summary |

They are under `summary()[node]["classes"][class]`. The entry is empty (`{}`) when customers have no class. `replicate()` gives a confidence interval for each of them: `results["Q"]["classes"]["A"]["W"]`.

Time averages (`L`, `Lq`, `utilization`) are reported for the queue as a whole. For one class, use Little's law: `L_A = throughput_A × W_A`.

## Priorities

The priority is a number. **Lower numbers are served first**: priority 0 before priority 1. Two disciplines use it:

| Discipline | Behaviour |
|---|---|
| `Discipline.PRIO` | **Non-preemptive.** When a server becomes free, it takes the waiting customer with the lowest priority number; between equal priorities, the first to arrive. A customer in service is never interrupted. |
| `Discipline.PRIO_PREEMPTIVE` | **Preemptive resume.** In addition, when every server is busy, an arriving customer interrupts the customer in service with the highest priority number, if that number is higher than its own. The interrupted customer goes back to the waiting room and later **resumes**: it only needs the service it had not yet received. |

Details:

- With a single priority level, both disciplines serve in arrival order and give exactly the same results as FIFO.
- In `PRIO_PREEMPTIVE`, when several customers could be interrupted, the one with the highest priority number is chosen; among those, the one that started last.
- An interrupted customer's waiting time `Wq` is its total time in the queue minus its whole service demand. Its event log shows an `EVENT_PREEMPT` entry.
- An interrupted customer always goes back to the waiting room, even if a limited waiting room is full.

## Checked against theory

For an M/M/1 queue with two classes (λ_A = 1, λ_B = 1.5, μ = 4), the test suite compares the simulation with Cobham's formula (non-preemptive) and the preemptive-resume formula:

| Discipline | W of class A | W of class B |
|---|---|---|
| `PRIO` | 0.456 (theory 0.458) | 0.808 (theory 0.806) |
| `PRIO_PREEMPTIVE` | 0.330 (theory 0.333) | 0.891 (theory 0.889) |
| `FIFO` | 0.667 (theory 0.667) | 0.667 (theory 0.667) |

## In a `.pqs` file

```
<GA@Generator>:
    id: "a"
    name: "ga"
    customer_class: "A"
    priority: 0
    distribution_param: { "scale": 1, "seed": 1 }

<Q@Queue>:
    id: 1
    name: "q"
    service_discipline: "PRIO_PREEMPTIVE"
    distribution_param: { "scale": 0.25, "seed": 3 }
    stat_indicator: True
```
