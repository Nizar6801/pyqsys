# Routing policies and blocking

A `FlowSplitter` sends customers at random, with fixed probabilities. This chapter adds three ways to route that come closer to real systems:

- different probabilities for each **customer class**;
- a **Router** that looks at the network: join the shortest queue, or serve the queues in turn;
- **blocking**: a customer who cannot enter a full queue waits where it is, instead of being lost.

## Routing by customer class

`class_probabilities` gives each class its own probabilities. Here, class A always goes to the first counter; class B goes there one time in four:

```python
from pyqsys import QueueSystem, Queue, Generator, FlowSplitter

qs = QueueSystem()
c1 = Queue("C1", distribution_param={"scale": 0.2, "seed": 1}, stat_indicator=True)
c2 = Queue("C2", distribution_param={"scale": 0.2, "seed": 2}, stat_indicator=True)
qs.add_queue(c1)
qs.add_queue(c2)
split = FlowSplitter("S", seed=3, class_probabilities={"A": [1, 0], "B": [0.25, 0.75]})
qs.add_flow_splitter(split, [c1, c2])
qs.add_generator(Generator("A", distribution_param={"scale": 1, "seed": 4}, customer_class="A"), split)
qs.add_generator(Generator("B", distribution_param={"scale": 0.5, "seed": 5}, customer_class="B"), split)
qs.run(until=5000)

s = qs.summary()
print("C1 classes:", sorted(s["C1"]["classes"]), "  C2 classes:", sorted(s["C2"]["classes"]))
```

A class that is not listed uses `probability_list`, if one is given. Otherwise, a customer of that class is an error.

## Router: join the shortest queue, round robin

`Router(name, policy)` chooses the destination of each customer when it arrives:

| Policy | Destination |
|---|---|
| `"shortest_queue"` | the queue with the fewest customers (waiting or being served); ties are broken at random, with the router's `seed` |
| `"round_robin"` | each destination in turn: 1, 2, ..., n, 1, 2, ... |

It is added with `add_router`, like a flow splitter. The comparison below routes the same customers (rate 3) to two servers (rate 2 each) in three ways:

```python
from pyqsys import QueueSystem, Queue, Generator, FlowSplitter, Router

def mean_time_in_system(make_node, add):
    qs = QueueSystem()
    q1 = Queue("Q1", distribution_param={"scale": 0.5, "seed": 2}, stat_indicator=True)
    q2 = Queue("Q2", distribution_param={"scale": 0.5, "seed": 3}, stat_indicator=True)
    qs.add_queue(q1)
    qs.add_queue(q2)
    node = make_node()
    getattr(qs, add)(node, [q1, q2])
    qs.add_generator(Generator("G", distribution_param={"scale": 1 / 3, "seed": 1}), node)
    qs.run(until=10_000)
    s = qs.summary(warmup=100)
    served = s["Q1"]["throughput"] + s["Q2"]["throughput"]
    return (s["Q1"]["W"] * s["Q1"]["throughput"] + s["Q2"]["W"] * s["Q2"]["throughput"]) / served

print("random     W =", round(mean_time_in_system(lambda: FlowSplitter("S", [0.5, 0.5], seed=1), "add_flow_splitter"), 2))
print("round robin W =", round(mean_time_in_system(lambda: Router("R", "round_robin"), "add_router"), 2))
print("shortest   W =", round(mean_time_in_system(lambda: Router("R", "shortest_queue", seed=1), "add_router"), 2))
```

This short run prints about 1.9, 1.5 and 1.2; longer runs give 2.0, 1.55 and about 1.25. With a single shared queue (M/M/2), W would be 1.14:

- **Random splitting** gives two independent M/M/1 queues: W = 1 / (μ − λ/2) = 2.
- **Round robin** sends each queue every second customer. These arrivals are more regular (Erlang-2 inter-arrival times), which makes the waits shorter: the E2/M/1 queue gives W = 1.549.
- **Join the shortest queue** comes closest to the shared queue: it almost never leaves a customer waiting while the other server is idle.

In a `.pqs` file:

```text
<R@Router>:
    id: "r"
    name: "router"
    policy: "shortest_queue"
    seed: 3
```

and in the network section, `destination: 1, 2` gives the queues to choose from.

## Blocking when the next queue is full

By default, a customer sent to a full queue is rejected: it goes to that queue's rejection destination, or leaves the system. On a production line, a finished part cannot vanish: it stays on its machine until there is room after it, and the machine cannot start on the next part. This is **blocking after service**.

`block_senders=True` asks for it, on the queue that is full. It needs a finite `waiting_room_capacity`:

```python
from pyqsys import QueueSystem, Queue, Generator

qs = QueueSystem()
m2 = Queue("M2", waiting_room_capacity=1, block_senders=True,          # 1 place before machine 2
           distribution_param={"scale": 1 / 1.5, "seed": 3}, stat_indicator=True)
m1 = Queue("M1", distribution_param={"scale": 1 / 2, "seed": 2}, stat_indicator=True)
qs.add_queue(m2)
qs.add_queue(m1, m2)
qs.add_generator(Generator("parts", distribution_param={"scale": 1, "seed": 1}), m1)
qs.run(until=20_000)

s = qs.summary(warmup=100)
print("M1: L =", round(s["M1"]["L"], 2), " (exact 2.66)")       # this run: 2.57
print("M2: L =", round(s["M2"]["L"], 2), " (exact 1.08), parts lost:", s["M2"]["rejected"])
```

No part is lost, but machine 1 spends about 20 % of its time blocked, holding a finished part. Its queue is longer than the 1.0 of an M/M/1 queue without blocking.

What happens, step by step:

1. Machine 1 finishes a part while machine 2's places are all taken. The part stays in machine 1's server (`EVENT_BLOCKED` in its log), and machine 1 does not start the next part.
2. When a place frees at machine 2 (a service ends, or a waiting customer reneges), the first blocked part moves in. Machine 1 then starts its next part.

Some rules:

- Only a `Queue` can be blocked. Customers arriving from a generator, a splitter or a router are still rejected when the queue is full.
- A blocked customer has finished its service: a higher priority (`PRIO_PREEMPTIVE`) cannot interrupt it.
- In `summary()`, the blocked time counts as time in the sending queue (in its `L` and `W`).
- Blocking in a loop can stop everything: if each queue of a cycle is full and waiting for the next one, nobody can move (a deadlock). Leave enough places in a cycle.

In a `.pqs` file, add `block_senders: True` to the queue.

The tests check the example above against the exact Markov chain of this two-machine line (`tests/theory.py`, `tandem_blocking`).
