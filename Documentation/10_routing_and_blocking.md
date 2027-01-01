# Routing policies and blocking

A `FlowSplitter` sends customers at random, with fixed probabilities. This chapter adds three ways to route that come closer to real systems:

- different probabilities for each **customer class**;
- a **Router** that looks at the network: join the shortest queue, serve the queues in turn, join an idle queue, or compare a few queues drawn at random;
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

When each class follows its own path through shared stations, rather than differing at one branch point, give each class its own network: see [chapter 13](13_class_networks.md).

## Router: join the shortest queue, round robin, JIQ, JSQ(d)

`Router(name, policy)` chooses the destination of each customer when it arrives:

| Policy | Destination |
|---|---|
| `"shortest_queue"` | the queue with the fewest customers (waiting or being served); ties are broken at random, with the router's `seed` |
| `"round_robin"` | each destination in turn: 1, 2, ..., n, 1, 2, ... |
| `"jiq"` | join the idle queue: a queue with a free server and nobody waiting (several: at random). If there is none, `jiq_fallback` decides: `"shortest_queue"` (the default) or `"random"` (any queue, the textbook rule) |
| `"jsq_d"` | the power of d choices: draw `d` different queues at random (default 2), and join the shortest of them; ties at random |

Except for round robin, the destinations must be queues (`Queue` or `PSQueue`). A server that is broken down or on vacation is not free, so JIQ does not count a queue with such a server as idle.

### A first router

A router sits between the arrivals and the queues. It is added with `add_router(router, destinations)`, like a flow splitter, and the generator sends its customers to the router, not to a queue. Here, customers arrive at rate 3 and the router sends each one to whichever of two servers (rate 2 each) has fewer customers:

```python
from pyqsys import QueueSystem, Queue, Generator, Router

qs = QueueSystem()
q1 = Queue("Q1", distribution_param={"scale": 0.5, "seed": 2}, stat_indicator=True)
q2 = Queue("Q2", distribution_param={"scale": 0.5, "seed": 3}, stat_indicator=True)
qs.add_queue(q1)
qs.add_queue(q2)

router = Router("R", "shortest_queue", seed=1)   # seed: to break ties at random
qs.add_router(router, [q1, q2])                  # the router chooses between Q1 and Q2
qs.add_generator(Generator("G", distribution_param={"scale": 1 / 3, "seed": 4}), router)

qs.run(until=10_000)
s = qs.summary(warmup=100)
for name in ("Q1", "Q2"):
    print(name, "served", s[name]["departures"], "  W =", round(s[name]["W"], 2))
```

The two queues serve about the same number of customers, and each customer spends about 1.2 time units in the system. For round robin, write `Router("R", "round_robin")`: it needs no seed, since nothing is random.

### Which policy is best?

To compare the policies, the function below builds the same network and runs it with a given node between the generator and the queues. It is called three times, with a `FlowSplitter` that sends each customer at random (50/50), a round-robin router and a shortest-queue router. Each call builds a new network, so each policy starts from an empty system.

```python
from pyqsys import QueueSystem, Queue, Generator, FlowSplitter, Router

def mean_time_in_system(node):
    """Run the network with `node` (a splitter or a router) in front of the two
    queues, and return the mean time in the system of all served customers."""
    qs = QueueSystem()
    q1 = Queue("Q1", distribution_param={"scale": 0.5, "seed": 2}, stat_indicator=True)
    q2 = Queue("Q2", distribution_param={"scale": 0.5, "seed": 3}, stat_indicator=True)
    qs.add_queue(q1)
    qs.add_queue(q2)

    # a splitter and a router are added with different methods
    if isinstance(node, FlowSplitter):
        qs.add_flow_splitter(node, [q1, q2])
    else:
        qs.add_router(node, [q1, q2])

    qs.add_generator(Generator("G", distribution_param={"scale": 1 / 3, "seed": 1}), node)
    qs.run(until=10_000)
    s = qs.summary(warmup=100)       # leave out the start, while the system fills up

    # Each queue has its own mean W. Over all customers, each queue's W counts
    # in proportion to the number of customers it served (its throughput).
    t1, t2 = s["Q1"]["throughput"], s["Q2"]["throughput"]
    return (s["Q1"]["W"] * t1 + s["Q2"]["W"] * t2) / (t1 + t2)

print("random      W =", round(mean_time_in_system(FlowSplitter("S", [0.5, 0.5], seed=1)), 2))
print("round robin W =", round(mean_time_in_system(Router("R", "round_robin")), 2))
print("shortest    W =", round(mean_time_in_system(Router("R", "shortest_queue", seed=1)), 2))
```

This short run prints about 1.9, 1.5 and 1.2; longer runs give 2.0, 1.55 and about 1.25. With a single shared queue (M/M/2), W would be 1.14:

- **Random splitting** gives two independent M/M/1 queues: W = 1 / (μ − λ/2) = 2.
- **Round robin** sends each queue every second customer. These arrivals are more regular (Erlang-2 inter-arrival times), which makes the waits shorter: the E2/M/1 queue gives W = 1.549.
- **Join the shortest queue** comes closest to the shared queue: it almost never leaves a customer waiting while the other server is idle.

### Many queues: JIQ and JSQ(d)

Join the shortest queue must look at every queue for every customer. With hundreds of servers, as in a data centre, that is costly, and two cheaper rules are used instead:

- **JIQ** only needs to know which servers are idle (each idle server can report itself), and picks blindly when none is;
- **JSQ(d)** looks at only `d` queues drawn at random. Already with d = 2, the waits are far shorter than with random splitting: the fraction of queues with at least k customers falls like ρ^(2^k − 1) instead of ρ^k (Mitzenmacher, "the power of two choices").

The function below builds 10 servers (rate 1 each) with arrivals at rate 9, a load of 0.9, and returns the mean time in the system for the node in front of the queues:

```python
from pyqsys import QueueSystem, Queue, Generator, FlowSplitter, Router

def mean_wait(node, n=10, load=0.9, until=2000):
    """n servers (rate 1 each), arrivals at rate load * n, `node` in front."""
    qs = QueueSystem()
    queues = [Queue("Q%d" % i, distribution_param={"scale": 1, "seed": 10 + i}, stat_indicator=True)
              for i in range(n)]
    for q in queues:
        qs.add_queue(q)
    if isinstance(node, FlowSplitter):
        qs.add_flow_splitter(node, queues)
    else:
        qs.add_router(node, queues)
    qs.add_generator(Generator("G", distribution_param={"scale": 1 / (load * n), "seed": 1}), node)
    qs.run(until=until)
    s = qs.summary(warmup=100)
    served = sum(s[q.get_queue_name()]["throughput"] for q in queues)
    return sum(s[q.get_queue_name()]["W"] * s[q.get_queue_name()]["throughput"] for q in queues) / served

print("random W =", round(mean_wait(FlowSplitter("S", [0.1] * 10, seed=1)), 2))
print("JIQ    W =", round(mean_wait(Router("R", "jiq", seed=1, jiq_fallback="random")), 2))
print("JSQ(2) W =", round(mean_wait(Router("R", "jsq_d", seed=1, d=2)), 2))
print("JSQ    W =", round(mean_wait(Router("R", "shortest_queue", seed=1)), 2))
```

This prints about 9.2, 2.4, 2.9 and 1.9 (runs ten times longer give 10.9, 2.5, 3.0 and 1.9). Random splitting gives ten M/M/1 queues at load 0.9, W = 10; one shared queue (M/M/10) would give W = 1.67. Looking at only two queues, or only at who is idle, removes most of the gap.

### In a .pqs file

The first example above, as a model file. The router has its own `id` (here `"r"`). In the `<Network>` section, the router's `destination` lists the ids of the queues it chooses from, and the generator's `destination` is the router:

```text
<Q1@Queue>:
    id: 1
    name: "Q1"
    distribution_param: {"scale": 0.5, "seed": 2}
    stat_indicator: True
<Q2@Queue>:
    id: 2
    name: "Q2"
    distribution_param: {"scale": 0.5, "seed": 3}
    stat_indicator: True
<R@Router>:
    id: "r"
    name: "router"
    policy: "shortest_queue"
    seed: 1
<G@Generator>:
    id: "g"
    name: "G"
    distribution_param: {"scale": 0.3333, "seed": 4}
<Network>:
    Q1:
    Q2:
    R:
        destination: 1, 2
    G:
        destination: "r"
```

Load it with `qs.load_file("router.pqs")`, then run it as above.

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
