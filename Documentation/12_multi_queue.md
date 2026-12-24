# Several lines, a pool of servers: MultiQueue

A `Queue` has one waiting line and its own servers. A `Router` in front of several queues (chapter 10) gives several lines, but each line keeps its own servers. A `MultiQueue` puts **n waiting lines** and **m servers** in one node, and the number of lines and the number of servers may differ. Examples are a bank with three lines in front of four tellers, or a set of check-in desks.

This chapter covers the first version of the node:

- the routing of arriving customers to a line: `"jsq"`, `"jiq"`, `"jsq_d"` or `"random"`;
- one service law for every server, or one per server;
- a capacity per line and for the whole node, with the rejections counted by cause;
- the usual statistics for the node, and the same statistics for each line.

Every server serves every line, in order of arrival. Servers reserved for some customers, priorities and customers who change lines will come in later versions (see the end of the chapter).

## A first example

Customers arrive at rate 3.2 at a bank with 3 lines and 4 tellers. Each teller takes one time unit on average, and at most 5 customers can wait in each line:

```python
from pyqsys import QueueSystem, MultiQueue, Generator, Distribution

qs = QueueSystem()
bank = MultiQueue("bank", lines=3, servers=4, routing="jsq", seed=1,
                  distribution_param={"scale": 1, "seed": 2},     # mean service 1, every server
                  waiting_room_capacity=5, stat_indicator=True)
qs.add_multi_queue(bank)
qs.add_generator(Generator("G", distribution_param={"scale": 1 / 3.2, "seed": 3}), bank)
qs.run(until=5000)
s = qs.summary(warmup=100)["bank"]
print("W =", round(s["W"], 2), " Wq =", round(s["Wq"], 2), " utilization =", round(s["utilization"], 2))
print("servers:", [round(u, 2) for u in s["server_utilization"]])
print("lines W:", [round(line["W"], 2) for line in s["lines"]])
print("rejected per time unit:", round(s["rejection_rate"], 3))
```

```text
W = 1.66  Wq = 0.67  utilization = 0.8
servers: [0.87, 0.84, 0.78, 0.71]
lines W: [1.66, 1.66, 1.66]
rejected per time unit: 0.013
```

- `add_multi_queue(node, destination, rejection_destination)` adds the node, like `add_queue`. Both destinations are optional; without them, customers leave the system.
- The summary has every measure of a queue (chapter 5) for the whole node, plus `lines`, a list with one summary per line.
- A free teller takes the customer who joined their line first. With tellers that serve every line, the lines therefore do not change the order of service: the node behaves like one M/M/4 queue (W = 1.75 without a capacity), and every line has the same W.
- When several tellers are free, the one with the lowest number takes the customer (ordered entry). That is why teller 0 is the busiest.

## Routing: which line does a customer join?

A customer who finds a free server starts at once. Otherwise, the customer joins one of the lines that still have room, chosen by `routing`:

| `routing` | Line joined |
|---|---|
| `"jsq"` (default) | the line with the fewest customers (waiting, plus in service coming from that line); ties at random |
| `"jiq"` | a line with a free server and nobody waiting. If there is none, `jiq_fallback` decides: `"jsq"` (default) or `"random"` |
| `"jsq_d"` | draw `d` lines (default 2) among all n, and join the shortest of those with room. If none of them has room, `when_sampled_full` decides: `"reject"` (default) or `"any_line"` (JSQ over every line with room) |
| `"random"` | any line with room, uniformly |

`seed` drives every random choice of the routing (ties, samples, random lines), so seeded runs are reproducible.

## One service law per server

`service_process` and `distribution_param` take one value for every server, or a list with one value per server. The service time is drawn when the service starts, from the law of the server that takes the customer. Here, a trainee works at half the speed of the other two tellers:

```python
def tellers(params, until=5000):
    qs = QueueSystem()
    node = MultiQueue("bank", lines=2, servers=3, distribution_param=params,
                      seed=1, stat_indicator=True)
    qs.add_multi_queue(node)
    qs.add_generator(Generator("G", distribution_param={"scale": 1 / 1.5, "seed": 3}), node)
    qs.run(until=until)
    return qs.summary(warmup=100)["bank"]

trainee_last = tellers([{"scale": 1, "seed": 4}, {"scale": 1, "seed": 5}, {"scale": 2, "seed": 6}])
trainee_first = tellers([{"scale": 2, "seed": 6}, {"scale": 1, "seed": 4}, {"scale": 1, "seed": 5}])
print("trainee last:  W =", round(trainee_last["W"], 2), [round(u, 2) for u in trainee_last["server_utilization"]])
print("trainee first: W =", round(trainee_first["W"], 2), [round(u, 2) for u in trainee_first["server_utilization"]])
```

```text
trainee last:  W = 1.51 [0.69, 0.55, 0.53]
trainee first: W = 1.63 [0.81, 0.61, 0.48]
```

A free server with a lower number is taken first. When the trainee is server 0, it gets more customers, and their service takes twice as long: W goes up by 8 %. Put the fastest servers first.

With one `distribution_param` for all the servers, server 0 uses its seed, and the other servers use random streams derived from it. With a list, each server uses its own seed.

## Capacities and rejections

Capacities count **waiting** customers only, as in a `Queue`. A customer who starts service at once never counts against a capacity.

- `waiting_room_capacity`: per line, one value for all the lines or a list with one value per line (`None` = no limit, `0` = no waiting).
- `total_capacity`: waiting customers in the whole node (`None` = no limit).

A customer is rejected when every server is busy and either the node is full (`node_full`) or no line has room (`line_full`; with `"jsq_d"` and `when_sampled_full="reject"`, also when none of the sampled lines has room). Rejected customers go to the `rejection_destination`, or leave. The summary counts them in `rejected` and `blocking_probability` as for a queue, and gives `rejection_rate`, `rejection_line_full` and `rejection_node_full`: the rejections per time unit, in total and by cause.

With one line, m servers and a waiting capacity of K − m, the node is an M/M/m/K queue.

## Statistics

`summary()` gives, for the whole node, every measure of a queue (`L`, `Lq`, `W`, `Wq`, `utilization`, `server_utilization` with one value per server, percentiles, `classes`, ...) plus:

| Key | Content |
|---|---|
| `lines` | one summary per line: `L`, `Lq`, `W`, `Wq`, `throughput`, `arrivals`, `N_max`, ... Its `utilization` is `None`: the servers belong to the node |
| `rejection_rate` | rejections per time unit |
| `rejection_line_full`, `rejection_node_full` | the same, by cause |

`number_distribution()`, `times()`, `replicate()`, `compare()`, `batch_means()` and the plots work on a `MultiQueue` as on a `Queue`, for the whole node. `replicate()` gives confidence intervals for the numbers of the node, not for the `lines` list.

## In a .pqs file

The type is `MultiQueue`. Lists are written as in Python:

```text
<B@MultiQueue>:
    id: 1
    name: "bank"
    lines: 3
    servers: 2
    routing: "jsq_d"
    d: 2
    waiting_room_capacity: [3, 3, 5]
    service_process: ["M", "D"]
    distribution_param: [{"scale": 1, "seed": 1}, {"value": 0.5}]
    stat_indicator: True
<G@Generator>:
    id: "g"
    name: "gen"
    distribution_param: {"scale": 0.6, "seed": 4}
<Network>:
    B:
    G:
        destination: 1
```

In the `<Network>` section, a `MultiQueue` takes a `destination` and a `rejection_destination`, like a `Queue`.

## What comes next

The design (`Documentation/design_multi_queue.md`) adds, in later versions:

- **server rules**: servers that serve only some lines, servers reserved for some priorities (`exclusive`) or that serve them first (`preferred`), and the `PRIO` discipline;
- **jockeying**: a customer at the end of a long line moves to a shorter one;
- **preemption**: a high-priority customer interrupts a lower-priority one.

Until then, every server serves every line, in FIFO order. `MultiQueue` has no breakdowns, vacations, balking or reneging, and SPT or BIFS cannot be used: the service time depends on the server, which is only known when the service starts.
