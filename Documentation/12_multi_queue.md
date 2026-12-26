# Several lines, a pool of servers: MultiQueue

A `Queue` has one waiting line and its own servers. A `Router` in front of several queues (chapter 10) gives several lines, but each line keeps its own servers. A `MultiQueue` puts **n waiting lines** and **m servers** in one node, and the number of lines and the number of servers may differ. Examples are a bank with three lines in front of four tellers, or a set of check-in desks.

The node has:

- the routing of arriving customers to a line: `"jsq"`, `"jiq"`, `"jsq_d"` or `"random"`;
- one service law for every server, or one per server;
- a capacity per line and for the whole node, with the rejections counted by cause;
- **server rules**: servers that take customers only from some lines, and servers reserved for some priorities (`exclusive`) or that serve them first (`preferred`);
- the `FIFO`, `PRIO` and `PRIO_PREEMPTIVE` disciplines: with **preemption**, an urgent customer interrupts a less urgent one;
- **jockeying**: customers who move from a long line to a shorter one;
- the usual statistics for the node, the same statistics for each line, and results per priority.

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
- A free teller takes the customer who joined their line first. With tellers that serve every line (no server rules), the lines therefore do not change the order of service: the node behaves like one M/M/4 queue (W = 1.75 without a capacity), and every line has the same W.
- When several tellers are free, the one with the lowest number takes the customer (ordered entry). That is why teller 0 is the busiest.

## Routing: which line does a customer join?

A customer can only join a line that has a server allowed to serve them (see the server rules below), and that has room or a free server. Among those lines, `routing` chooses:

| `routing` | Line joined |
|---|---|
| `"jsq"` (default) | the line with the fewest customers (waiting, plus in service coming from that line); ties at random |
| `"jiq"` | a line with a free server for this customer and nobody waiting. If there is none, `jiq_fallback` decides: `"jsq"` (default) or `"random"` |
| `"jsq_d"` | draw `d` lines (default 2) among all n, and join the shortest of those with room. If none of them has room, `when_sampled_full` decides: `"reject"` (default) or `"any_line"` (JSQ over every line with room) |
| `"random"` | any line with room, uniformly |

If the chosen line has a free server for this customer, the service starts at once; otherwise the customer waits in that line. A full line is never chosen: with `"random"` routing and a capacity per line, a customer who would have found a full line goes to another one, so the lines are not independent M/M/1/K queues.

`seed` drives every random choice of the routing (ties, samples, random lines), so seeded runs are reproducible.

## Server rules: lines and priorities

By default every server is **general**: it serves every line and every customer. `server_rules` gives one rule per server, as a dict (`{}` = general):

| Key | Meaning |
|---|---|
| `lines` | the lines the server takes customers from, e.g. `[0]` or `[1, 2]`. Missing: all lines |
| `priorities` and `mode` | `"exclusive"`: the server serves **only** these priorities, and stays idle otherwise. `"preferred"`: it serves them **first**, and the others when none of these is waiting |

A customer's priority is set by its `Generator(..., priority=p)`; a lower number is a higher priority, as in chapter 7. A server that may serve a customer from a line is **eligible** for them.

Servers fixed to lines model separate counters. Here servers 0 and 1 take line 0, and server 2 takes line 1:

```python no-run
MultiQueue("desks", lines=2, servers=3, server_rules=[{"lines": [0]}, {"lines": [0]}, {"lines": [1]}])
```

Every line must have at least one server that takes customers from it; otherwise creating the node fails. A customer whose priority no server may serve is rejected (`line_full`).

**Which server takes an arriving customer.** Among the free eligible servers: one exclusive to the customer's priority, then one preferring it, then a general one, then one preferring other priorities; the lowest number first in each group. This keeps the general servers free for everybody.

**Which customer a free server takes.** It looks at the customers waiting in its lines that it may serve. A `preferred` server keeps those of its priorities, if any is waiting. With `service_discipline=Discipline.PRIO`, it keeps the best priority. Then it takes the one who joined their line first (ties: the lowest line number). An exclusive server therefore looks inside the lines: a priority-0 customer who is third in line is served before the two people in front.

### Example: business customers

Four tellers and one line. Business customers (priority 0) arrive at rate 0.8 and the others (priority 1) at rate 2.2; a service takes 1 on average. The function returns the mean waiting time of each priority, from `by_priority`:

```python
from pyqsys import Discipline

def bank(server_rules=None, discipline=Discipline.FIFO, until=20000):
    qs = QueueSystem()
    node = MultiQueue("bank", servers=4, distribution_param={"scale": 1, "seed": 2},
                      service_discipline=discipline, server_rules=server_rules,
                      stat_indicator=True)
    qs.add_multi_queue(node)
    qs.add_generator(Generator("business", distribution_param={"scale": 1 / 0.8, "seed": 3},
                               priority=0), node)
    qs.add_generator(Generator("others", distribution_param={"scale": 1 / 2.2, "seed": 4},
                               priority=1), node)
    qs.run(until=until)
    by_priority = qs.summary(warmup=200)["bank"]["by_priority"]
    return round(by_priority[0]["Wq"], 2), round(by_priority[1]["Wq"], 2)

business = {"priorities": [0], "mode": "exclusive"}
print("all general, FIFO :", bank())
print("all general, PRIO :", bank(discipline=Discipline.PRIO))
print("1 exclusive teller:", bank([business, {}, {}, {}]))
print("1 preferred teller:", bank([dict(business, mode="preferred"), {}, {}, {}]))
```

```text
all general, FIFO : (0.53, 0.53)
all general, PRIO : (0.16, 0.67)
1 exclusive teller: (0.39, 1.02)
1 preferred teller: (0.39, 0.55)
```

(Runs ten times longer give the same values within 0.02.)

- **PRIO** helps business customers the most: every teller serves them first.
- **An exclusive teller** cuts their wait by a quarter, but the other customers wait twice as long: three tellers do all their work, and the fourth often stays idle.
- **A preferred teller** gives business customers the same gain, and costs the others almost nothing: the teller serves them whenever no business customer is waiting.

The same four set-ups, run for 200 000 time units:

![Mean wait of business customers and of the others, for four set-ups of the tellers](./Images/mq_server_rules.png)

## Preemption: urgent customers interrupt the others

With `service_discipline=Discipline.PRIO_PREEMPTIVE`, the node works as with `PRIO`, and in addition an arriving customer who finds no free server for them on their line **interrupts** a customer of lower priority:

- the interrupted customer is the one with the lowest priority on a server that may serve the newcomer on that line; among several, the one who started last;
- the interrupted customer goes back to the **head of their own line**, keeps their line time, and later **resumes** with the work they had left (in time units, whatever server takes them then). `interrupted` gives the other choices, as in a `Queue` ([chapter 7](7_classes_and_priorities.md#what-an-interrupted-customer-does-resume-repeat-repeat_new)): `"repeat"` (all the work again) or `"repeat_new"` (a new service time, drawn from the law of the **server that takes the customer back**). `resume_cost_process` and `resume_cost_param` add a set-up time before each resumption, one law for all servers or a list with one per server; the set-up is drawn from the cost law of the server that takes the customer back;
- a line where the newcomer can interrupt someone counts as having room. The interrupted customer goes back to their line even if it is full: capacities limit who gets in, not who comes back;
- the interrupted customer gets an `EVENT_PREEMPT`, and the summary counts the `preemptions`.

An emergency desk with 2 doctors: urgent patients (priority 0) arrive at rate 0.5, the others at rate 1.1, and a consultation takes 1 on average. The mean time in the system for each priority, and for everybody:

```python
def desk(discipline, until=60000):
    qs = QueueSystem()
    node = MultiQueue("desk", servers=2, distribution_param={"scale": 1, "seed": 2},
                      service_discipline=discipline, stat_indicator=True)
    qs.add_multi_queue(node)
    qs.add_generator(Generator("urgent", distribution_param={"scale": 1 / 0.5, "seed": 3},
                               priority=0), node)
    qs.add_generator(Generator("normal", distribution_param={"scale": 1 / 1.1, "seed": 4},
                               priority=1), node)
    qs.run(until=until)
    s = qs.summary(warmup=200)["desk"]
    return round(s["by_priority"][0]["W"], 2), round(s["by_priority"][1]["W"], 2), round(s["W"], 2)

for discipline in (Discipline.FIFO, Discipline.PRIO, Discipline.PRIO_PREEMPTIVE):
    print(discipline, desk(discipline))
```

```text
FIFO (2.75, 2.76, 2.76)
PRIO (1.46, 3.34, 2.76)
PRIO_PREEMPTIVE (1.05, 3.52, 2.75)
```

(Runs longer than this one: 1.47 and 3.4 with `PRIO`, 1.05 and 3.6 with preemption.)

- The mean over everybody does not change: with exponential services, the servers do the same work in any order (M/M/2: W = 2.78).
- `PRIO` serves urgent patients first, but they still wait for a consultation already started.
- With preemption, urgent patients ignore the others completely: they see an M/M/2 queue of their own (W = 1.07). The others pay for it.

![Mean time in the system of urgent patients and of the others, with FIFO, PRIO and PRIO_PREEMPTIVE](./Images/mq_preemption.png)

Over 200 000 time units, the urgent patients' bar with preemption stops on the M/M/2 line, and every pair of bars keeps the same mean over everybody.

## Jockeying: moving to a shorter line

With `jockeying=True`, customers change lines, as in a supermarket. After every arrival and every departure, while a line i has more customers than a line j by more than `jockey_threshold` (default 1), the **last** customer waiting in line i moves to the end of line j, if line j has room and a server that may serve them. Among several possible moves, the longest line goes first, then the shortest target; ties at random.

- The customer who moves starts again at the back: their **line time** restarts at the move, so they never pass the people already waiting in the new line. If the new line has a free server for them, their service starts at once.
- What is compared depends on the servers. When every server is fixed to lines (a `lines` rule on every server), each line has its own servers, and the count is the customers waiting **plus** those in service from the line. Otherwise (a shared pool), only the **waiting** customers are compared.
- Each move adds an `EVENT_JOCKEY` to the customer's events. The summary gives `jockeys` (the number of moves) and `jockey_rate` (moves per time unit), and each line gives `jockeys_in` and `jockeys_out`.

Three counters, each with its own line; customers arrive at rate 2.4 and a service takes 1 on average. Customers who choose their line at random (`"random"`), or the shortest one (`"jsq"`), with and without jockeying:

```python
def counters(routing, jockeying, until=10000):
    qs = QueueSystem()
    node = MultiQueue("counters", lines=3, servers=3, routing=routing, seed=1,
                      server_rules=[{"lines": [0]}, {"lines": [1]}, {"lines": [2]}],
                      distribution_param={"scale": 1, "seed": 2},
                      jockeying=jockeying, stat_indicator=True)
    qs.add_multi_queue(node)
    qs.add_generator(Generator("G", distribution_param={"scale": 1 / 2.4, "seed": 3}), node)
    qs.run(until=until)
    s = qs.summary(warmup=200)["counters"]
    return round(s["W"], 2), round(s["jockey_rate"], 2)

for routing in ("random", "jsq"):
    for jockeying in (False, True):
        print(routing, "jockeying" if jockeying else "no jockeying", counters(routing, jockeying))
```

```text
random no jockeying (4.97, 0.0)
random jockeying (2.09, 1.37)
jsq no jockeying (2.22, 0.0)
jsq jockeying (2.03, 0.59)
```

(Runs ten times longer give the same values within 0.05.)

- **Random choice, no jockeying**: three independent M/M/1 queues at load 0.8, W = 5.
- **With jockeying** (threshold 1), no server stays idle while someone waits: the node holds as many customers as one M/M/3 queue, whose W is 2.08. The price is 1.4 moves per time unit.
- **Joining the shortest line** already balances the lines on arrival (W = 2.22); jockeying fixes what the departures unbalance, with fewer moves.

The number of customers in each line, between times 200 and 400 of the same run with random choice. Without jockeying, a line can hold 15 customers while another counter is idle. With jockeying, the three lines (waiting customers plus the one in service) never differ by more than one customer:

![Customers in each of the three lines over time, without and with jockeying](./Images/mq_line_lengths.png)

How the choice of a line matters as the load grows. Each point is a run of 40 000 time units; the grey bands are the formulas. Random choice gives three M/M/1 queues (top band); jockeying gives one shared line, an M/M/3 queue (bottom band). Looking at two lines (`"jsq_d"`, `d=2`) already gets most of the way, and joining the shortest line gets closer still:

![Mean time in the system against the load for four ways of choosing a line, with the M/M/1 and M/M/3 formulas](./Images/mq_routing_load.png)

The gap grows with the load: at 0.9, a customer who picks a line at random spends 2.6 times longer in the bank than with jockeying.

With a shared pool and FIFO servers, a free server already takes the customer who joined their line first, whatever the line: jockeying then changes the lines (their lengths, capacities and statistics), not when the customers who stay are served. The customer who moves restarts at the back, so moving can even make them wait longer.

The charts of this chapter are drawn by `Documentation/Images/make_multi_queue_charts.py` from seeded runs of these models: run it again to redraw them.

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

A customer is rejected when no line has a free server for them and either the node is full (`node_full`) or none of the lines they may join has room (`line_full`; with `"jsq_d"` and `when_sampled_full="reject"`, also when none of the sampled lines has room; and when no server may serve their priority). Rejected customers go to the `rejection_destination`, or leave. The summary counts them in `rejected` and `blocking_probability` as for a queue, and gives `rejection_rate`, `rejection_line_full` and `rejection_node_full`: the rejections per time unit, in total and by cause.

With one line, m servers and a waiting capacity of K − m, the node is an M/M/m/K queue.

## Statistics

`summary()` gives, for the whole node, every measure of a queue (`L`, `Lq`, `W`, `Wq`, `utilization`, `server_utilization` with one value per server, percentiles, `classes`, ...) plus:

| Key | Content |
|---|---|
| `lines` | one summary per line: `L`, `Lq`, `W`, `Wq`, `throughput`, `arrivals`, `N_max`, ... Its `utilization` is `None`: the servers belong to the node. With jockeying, a line's `W` and `Wq` start when the customer joined that line, and its `arrivals` include the customers who moved in |
| `rejection_rate` | rejections per time unit |
| `rejection_line_full`, `rejection_node_full` | the same, by cause |
| `preemptions` | services interrupted by a higher priority (`PRIO_PREEMPTIVE`) |
| `interruptions`, `interruption_rate`, `wasted_work`, `resume_cost_time`, `useful_utilization` | the cost of the interruptions, as in a `Queue` ([chapter 7](7_classes_and_priorities.md#what-an-interrupted-customer-does-resume-repeat-repeat_new)). In `by_priority`, `Wq` excludes the lost work and the set-ups too |
| `jockeys`, `jockey_rate` | moves between lines: their number, and per time unit. Each line also gives `jockeys_in` and `jockeys_out` |
| `by_priority` | for each priority: `W`, `Wq`, `waiting_probability`, `throughput`, `departures`, `rejected`, `customers_measured` |

`number_distribution()`, `times()`, `replicate()`, `compare()`, `batch_means()` and the plots work on a `MultiQueue` as on a `Queue`, for the whole node. `replicate()` gives confidence intervals for the numbers of the node, not for `lines` or `by_priority`.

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
    service_discipline: "PRIO_PREEMPTIVE"
    interrupted: "repeat_new"
    resume_cost_process: "D"
    resume_cost_param: {"value": 0.1}
    server_rules: [{"priorities": [0], "mode": "preferred"}, {"lines": [1, 2]}]
    jockeying: True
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

## Limits

`MultiQueue` has no breakdowns, vacations, balking or reneging, and SPT or BIFS cannot be used: the service time depends on the server, which is only known when the service starts.
