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

A class can also have its own route through the network, and customers can change class on the way ([chapter 13](13_class_networks.md)).

## Priorities

The priority is a number. **Lower numbers are served first**: priority 0 before priority 1. Two disciplines use it:

| Discipline | Behaviour |
|---|---|
| `Discipline.PRIO` | **Non-preemptive.** When a server becomes free, it takes the waiting customer with the lowest priority number; between equal priorities, the first to arrive. A customer in service is never interrupted. |
| `Discipline.PRIO_PREEMPTIVE` | **Preemptive.** In addition, when every server is busy, an arriving customer interrupts the customer in service with the highest priority number, if that number is higher than its own. The interrupted customer goes back to the waiting room. By default it later **resumes**: it only needs the service it had not yet received (the next section gives the other choices). |

Details:

- With a single priority level, both disciplines serve in arrival order and give exactly the same results as FIFO.
- In `PRIO_PREEMPTIVE`, when several customers could be interrupted, the one with the highest priority number is chosen; among those, the one that started last.
- An interrupted customer's waiting time `Wq` is its total time in the queue minus its service, its lost work and its set-ups (next section). Its event log shows an `EVENT_PREEMPT` entry.
- An interrupted customer always goes back to the waiting room, even if a limited waiting room is full.

## What an interrupted customer does: resume, repeat, repeat_new

When the interrupted customer gets a server back, `interrupted` says what it does:

| `interrupted` | The customer... | For example |
|---|---|---|
| `"resume"` (default) | does the work it had left | a download that continues where it stopped |
| `"repeat"` | does all its work again: the same amount (`"restart"` is another name) | a machining step that must start from the raw part |
| `"repeat_new"` | does a new amount of work, drawn again from the service law | a task that is started over in a new way |

`resume_cost_process` and `resume_cost_param` add a **resumption cost**: a set-up time the server spends before the customer's work, each time an interrupted customer gets a server back (never on a first start). If the set-up itself is interrupted, it is lost, and done again at the next resumption. A `*_param` without its `*_process` means an exponential law.

A machine with urgent jobs (priority 0, rate 0.4) and normal jobs (priority 1, rate 0.8), whose service takes 0.5 on average:

```python
from pyqsys import QueueSystem, Queue, Generator, Discipline

def machine(policy, cost=None):
    qs = QueueSystem()
    extra = {"resume_cost_param": {"scale": cost, "seed": 5}} if cost else {}
    q = Queue("Q", service_discipline=Discipline.PRIO_PREEMPTIVE, interrupted=policy,
              distribution_param={"scale": 0.5, "seed": 3}, stat_indicator=True, **extra)
    qs.add_queue(q)
    qs.add_generator(Generator("urgent", customer_class="urgent", priority=0,
                               distribution_param={"scale": 2.5, "seed": 1}), q)
    qs.add_generator(Generator("normal", customer_class="normal", priority=1,
                               distribution_param={"scale": 1.25, "seed": 2}), q)
    qs.run(until=200_000)
    s = qs.summary(warmup=1000)["Q"]
    print(policy, cost, round(s["classes"]["normal"]["W"], 2), round(s["wasted_work"], 3),
          round(s["resume_cost_time"], 3), round(s["utilization"], 3), round(s["useful_utilization"], 3))

for policy in ("resume", "repeat_new", "repeat"):
    machine(policy)
machine("resume", cost=0.1)
```

| `interrupted` | W of the normal jobs | `wasted_work` | `resume_cost_time` | `utilization` | `useful_utilization` |
|---|---|---|---|---|---|
| `"resume"` | 1.58 | 0 | 0 | 0.602 | 0.602 |
| `"repeat_new"` | 1.60 | 0.056 | 0 | 0.602 | 0.535 |
| `"repeat"` | 3.63 | 0.084 | 0 | 0.703 | 0.602 |
| `"resume"`, set-up of 0.1 on average | 1.73 | 0 | 0.013 | 0.618 | 0.602 |

The urgent jobs are never interrupted: their W is 0.62 in every case.

- **`"repeat"` more than doubles the time of the normal jobs.** A long job is interrupted more often, and each time it starts its whole work again. The machine is busy 70 % of the time instead of 60 %: the extra 10 % is work that is lost.
- **`"repeat_new"` gives the same times as `"resume"` here**, because the service is exponential: a new exponential draw is like the time left, it has no memory. The busy time is the same too, but it is counted differently: the attempts that were cut are wasted work, and the attempt that finishes is the service. With other laws (fixed times, for example), `"repeat_new"` and `"resume"` differ.
- **A set-up of 0.1** costs 0.013 per job on average, and adds 0.15 to the time of the normal jobs.

The new measures (in `summary()`, and per class in `classes`):

| Key | Meaning |
|---|---|
| `interruptions` | interruptions per customer (preemptions and breakdowns) |
| `interruption_rate` | interruptions per time unit |
| `wasted_work` | work done in attempts that were lost, per customer |
| `resume_cost_time` | set-up time per customer |
| `useful_utilization` | `utilization` without the wasted work and the set-ups |

For every customer, W = Wq + service + wasted work + set-up time: the service is the useful work only.

The policy can depend on the cause of the interruption: `interrupted={"preemption": "repeat", "breakdown": "resume"}` (a cause not given resumes). Breakdowns are in [chapter 11](11_breakdowns_vacations_batches.md).

The tests check the three policies against the formulas of the completion time of a service interrupted at random times, with and without a set-up (`tests/test_interruptions.py`).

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
    interrupted: "resume"
    distribution_param: { "scale": 0.25, "seed": 3 }
    stat_indicator: True
```
