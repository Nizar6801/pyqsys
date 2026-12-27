# Design: MultiQueue, several lines served by a pool of servers

**Status: implemented and released in version 0.6.0** (25 December 2026). Written before
the code and agreed on 23 December 2026; built in five phases (pull requests #6 to #10), released
with #13. The user guide is [chapter 12](../12_multi_queue.md). This document keeps the design as
it was decided, with the open questions and their answers (section 14).

Notes from the implementation, where it refined the design:

- The discipline parameter is named `service_discipline`, as in `Queue` (written `discipline` below).
- Server rules (phase 3) add a fourth group of free servers: servers *preferring other
  priorities* come after the general ones (section 5).
- With per-line capacities, routing skips full lines, so the "n independent M/M/1/K" row of
  section 12 does not hold; the test compares with the exact two-line Markov chain instead.
- Jockeying (phase 4): a customer who moves to a line with a free eligible server starts at
  once; a line's W and Wq start when the customer joined it; with every server fixed to its own
  line and threshold 1, the node is exactly M/M/n in L and W (tested).
- Preemption (phase 5): an interrupted customer resumes the work left in time units, whatever
  server takes them; a line where the newcomer can preempt counts as having room, and the
  victim returns to its line even if that line is full. Version 0.7.0 added the other
  interruption policies and a resumption cost ([design](design_interruptions.md)).

## 1. Goal

A new node, `MultiQueue`, models **n waiting lines** and **m servers** in one place
(n and m can differ), with:

- routing of arriving customers to a line: JSQ, JIQ, JSQ(d), random;
- one service law for all servers, or one per server;
- capacity limits per line and for the whole node;
- customer priorities, with servers that are reserved for some priorities or that
  only prefer them;
- jockeying (customers moving from one line to another);
- later: preemption.

### Why a new node

Today a `Router` in front of several `Queue` nodes gives JSQ and round robin, but it
cannot model:

1. servers shared between lines (each `Queue` owns its own servers);
2. a different service law for each server (a `Queue` has one `service_process`);
3. customers moving between lines after they joined;
4. servers that serve only some priorities.

The new node keeps the lines and the servers in the same object, so it can do all of
this.

## 2. Vocabulary and conventions

| Term | Meaning |
|---|---|
| line | one of the n waiting lines, numbered `0 .. n-1` |
| server | one of the m servers, numbered `0 .. m-1` |
| priority | `Customer.priority`, set by the `Generator`: **lower number = higher priority** (same as `Discipline.PRIO`) |
| eligible server | a server whose rule allows it to serve this customer from this line (section 6) |
| capacity | counts **waiting** customers only, like `Queue.waiting_room_capacity`: `None` = no limit, `0` = no waiting, `k` = at most k waiting |

## 3. Interface

```python
from pyqsys import MultiQueue, Distribution, Discipline

bank = MultiQueue(
    "bank",
    lines=3,
    servers=5,

    # routing of arrivals (section 4)
    routing="jsq_d",            # "jsq" | "jiq" | "jsq_d" | "random"
    d=2,                        # only for "jsq_d"
    when_sampled_full="reject", # "reject" | "any_line"  (jsq_d only)
    jiq_fallback="jsq",         # "jsq" | "random"       (jiq only)
    seed=7,                     # routing, ties, jockeying choices

    # service (section 5)
    service_process=Distribution.M,           # one Distribution, or a list of m
    distribution_param={"scale": 1.0, "seed": 3},   # one dict, or a list of m

    # order among waiting customers a server may take (section 6)
    discipline=Discipline.FIFO,  # FIFO | PRIO  (PRIO_PREEMPTIVE: phase 5)

    # server rules (section 6); None = every server is general and serves every line
    server_rules=[
        {"priorities": [0], "mode": "exclusive"},
        {"priorities": [0], "mode": "preferred"},
        {},
        {},
        {"lines": [2]},
    ],

    # capacities (section 7)
    waiting_room_capacity=4,    # one int/None for all lines, or a list of n
    total_capacity=8,           # whole node, None = no limit

    # jockeying (section 8)
    jockeying=False,
    jockey_threshold=1,

    stat_indicator=True,
)

system.add_multi_queue(bank, destination=next_node, rejection_destination=None)
```

Validation at construction (clear `ValueError` / `TypeError` messages, as the other
nodes do):

- `lines >= 1`, `servers >= 1`;
- `routing` in the list; `1 <= d <= lines`;
- list parameters have exactly n (lines) or m (servers) entries;
- each server rule only uses the keys `priorities`, `mode`, `lines`; `mode` in
  `exclusive`, `preferred`; line numbers in `0 .. n-1`;
- every line is reachable by at least one server (otherwise customers sent there
  would wait forever): this is an **error** at construction (Q4).

## 4. Routing of arrivals

On arrival, the node first finds the **candidate lines** for the customer:

- a line with no eligible server for this customer's priority is never a candidate;
- a full line (waiting customers = its capacity, and no free eligible server) is never
  a candidate.

Then:

| Policy | Choice among the candidate lines |
|---|---|
| `random` | uniform at random |
| `jsq` | fewest customers (waiting + in service); ties at random |
| `jiq` | a line that has a **free eligible server** and nobody waiting; several: at random. None: use `jiq_fallback` (`jsq` or `random`) |
| `jsq_d` | draw d lines uniformly at random among **all** n lines (the textbook definition), keep the candidates among them, join the one with the fewest customers. If none of the d is a candidate: `when_sampled_full` = `reject` (default) rejects the customer, `any_line` falls back to JSQ over all candidates |

"Number of customers" of a line = customers waiting in it + customers of that line in
service. With a shared pool, a customer in service is still counted on the line it
came from.

If there is no candidate line, or the node is at `total_capacity`, the customer is
**rejected** (section 7).

The routing code is written once, in small functions shared with `Router`
(phase 1 adds `jiq` and `jsq_d` to `Router` for the case of one server per queue).

## 5. Service

- `service_process` / `distribution_param` is either one value (all servers) or a list
  of m values (one per server).
- The service time is drawn **when the customer starts**, from the law of **the server
  that takes the customer**. Each server has its own random stream (seeded from its
  `distribution_param`, or derived from a base seed when one dict is shared), so runs
  are reproducible.
- `Customer.get_processing_time()` is set at the start of service; disciplines that
  need the service time in advance (SPT, BIFS) are **not** supported in this node,
  because the time depends on the server that will be chosen.

### Which free server takes a customer

When several eligible servers are free, the order is:

1. `exclusive` servers for this priority,
2. `preferred` servers for this priority,
3. general servers,
4. within the same group: the lowest server number (ordered entry, as `Queue` does).

This keeps general servers free for the other customers. Alternative orders (e.g.
"fastest server first" or "random") could be a parameter later.

## 6. Server rules and priorities

Each server has a rule (a dict, possibly empty):

| Key | Meaning |
|---|---|
| `priorities` | the priorities this rule is about, e.g. `[0]` or `[0, 1]` |
| `mode` | `exclusive`: serves **only** these priorities, stays idle otherwise. `preferred`: serves these priorities **first**, others when none of these is waiting |
| `lines` | the lines this server may take customers from. Missing = all lines (shared pool) |

- An empty rule `{}` is a **general server**: any priority, any line.
- `lines` covers both ways of attaching servers to lines:
  - **shared pool**: no `lines` anywhere;
  - **fixed**: each server lists its line(s), e.g. servers 0-1 → line 0, server 2 →
    line 1, servers 3-4 → line 2.
- `priorities` without `mode` is an error; `mode` without `priorities` too.

### Which waiting customer a free server takes

Each waiting customer carries a **line time**: the time they joined their current
line. It is set when the customer joins a line on arrival, and **reset when they
jockey** to another line (they start again at the back, as in a real bank). Inside a
line, customers are always in line-time order.

A server that becomes free (end of service, end of a rule change later) chooses as
follows, over **all the lines it serves**:

1. **Allowed customers**: keep the waiting customers this server may take (its
   `lines`, and for an `exclusive` server only its priorities).
2. **Best priority**:
   - `preferred` server: if at least one of its priorities is waiting, keep only
     those;
   - `discipline=PRIO`: keep only the customers with the lowest priority number;
   - `discipline=FIFO` with a general server: keep everyone.
3. **Earliest line time**: take the customer who joined their line first. Ties (same
   time in two lines): the lowest line number.

Consequences:

- **FIFO with general servers**: step 2 keeps everyone and the earliest line time in a
  line is always its head, so the server simply **compares the heads of its lines**
  and takes the one who joined first.
- **Priorities** (`PRIO`, `exclusive`, `preferred`): the server **looks inside the
  lines**, because the customer it may or should take is not always at the head.
  Example: an `exclusive` server for priority 0, with a normal customer at the head of
  a line and a priority-0 customer third, takes the third one.
- **Jockeying**: because the line time restarts, a customer who moves never jumps
  ahead of the people already waiting in the new line.

The alternative "server picks a line first (longest line, round robin), then takes its
head" was considered and not kept (see Q2).

## 7. Capacities and rejection

- `waiting_room_capacity`: per line, one value for all or a list of n.
- `total_capacity`: customers waiting in the whole node.
- A customer who finds a free eligible server starts at once and never counts
  against a capacity.
- Rejected customers go to `rejection_destination` (or leave), as for `Queue`.
- Two causes are recorded separately: `line_full` (no candidate line) and
  `node_full` (`total_capacity` reached).
- Jockeying never breaks a capacity: a customer only moves to a line with room;
  moving does not change the total.
- `block_senders` (the sender keeps the customer until a place frees up) is left for
  later.

## 8. Jockeying

When `jockeying=True`, after every arrival, departure and line move:

- for every pair of lines (i, j) where line j has **fewer customers** (see below) than
  line i by more than `jockey_threshold`, the **last** customer waiting in line i
  moves to the end of line j, **if** line j has room and has an eligible server for
  that customer; their **line time** is reset to the time of the move (section 6);
- repeat until no move is possible (each move reduces the gap, so this ends);
- among several possible moves, take the longest line i first, then the shortest
  line j, ties at random.

Each move is recorded on the customer as `EVENT_JOCKEY` (so the event list shows it)
and counted.

What "fewer customers" counts (Q3):

- **shared pool** (at least one server has no `lines` rule): customers **waiting**
  only, the classic rule when servers are shared;
- **fixed servers** (every server has a `lines` rule): customers waiting **+ in
  service** of the line, because each line then has its own servers.

## 9. Statistics

`summary()` returns the usual dictionary for the **whole node**, plus:

| Key | Content |
|---|---|
| `lines` | one usual summary dict per line (L, Lq, W, Wq, number distribution...) |
| `server_utilization` | list of m values (already computed by `_queue_metrics_2`) |
| `rejection_rate`, `rejection_line_full`, `rejection_node_full` | rejections per time unit, total and by cause |
| `jockeys`, `jockey_rate` | number of moves, and moves per time unit |
| `by_class` | as today, per customer class |
| `by_priority` | waiting time and wait probability per priority |

Implementation: one `_queue_metrics_2` for the whole node and one per line, so
`number_distribution`, `times`, percentiles, `compare`, `replicate_to_precision` and
the plots keep working unchanged.

## 10. Events and scheduler

The node uses the existing scheduler events:

| Event | Meaning |
|---|---|
| `EVENT_ENTER_QUEUE` | arrival at the node, routing decided, line recorded |
| `EVENT_START_PROC` | a server takes the customer |
| `EVENT_END_PROC` | end of service: free the server, pick the next customer, try jockeying |
| `EVENT_REJECT` | no room |
| `EVENT_JOCKEY` | new, recorded on the customer only (no scheduler entry: it happens at the same time as the event that caused it) |

Breakdowns, vacations, balking and reneging are **out of scope** for the first
version; the node raises a clear error if those parameters are passed.

## 11. `.pqs` format

`MultiQueue` is added to the class and method mappings in `lang/pqs.py`
(`add_multi_queue`). Lists (per server / per line) and server rules are written as
in Python, e.g.

```
MultiQueue bank:
    lines = 3
    servers = 5
    routing = "jsq_d"
    d = 2
    server_rules = [{"priorities": [0], "mode": "exclusive"}, {}, {}, {}, {}]
    destination = exit
```

(exact syntax to follow chapter 6 when implemented).

## 12. Validation against theory (tests)

| Case | Expected result |
|---|---|
| n = 1, m = c, FIFO | M/M/c (Erlang C) |
| n = 1, m = c, waiting capacity K − c | M/M/c/K |
| n = m = 1, capacity | M/M/1/K |
| `random` routing, n = m, fixed servers | n independent M/M/1 |
| same, with per-line capacity | n independent M/M/1/K |
| `jsq_d` with d = n | same results as `jsq` (same seed) |
| `jsq_d`, large n, d = 2 | fraction of lines with at least k customers ≈ λ^((dᵏ−1)/(d−1)) (mean field) |
| n = m = 1, PRIO, two priorities | Cobham's formula (non-preemptive M/M/1 priority) |
| every server `exclusive` to one priority | one independent M/M/c per priority |
| `preferred` servers | priority-class wait between "all general" and "all exclusive" |
| jockeying on vs off, JSQ routing | mean wait with jockeying ≤ without |
| per-server laws, one line | utilisation of each server follows the ordered-entry order |
| reproducibility | same seeds → same results |

Tests use long runs and confidence intervals (`replicate_to_precision`) as the
existing statistics tests do.

## 13. Implementation phases

Each phase is one branch and one pull request, with tests and documentation.

1. **Router**: add `jiq` and `jsq_d` (with `d`) to `Router`; shared routing
   functions; `.pqs` support; chapter 10 updated.
2. **MultiQueue core**: lines, server pool, per-server service laws, routing
   policies, capacities, rejection, statistics, `add_multi_queue`.
3. **Server rules**: `priorities`, `mode`, `lines`; PRIO discipline;
   `by_priority` statistics.
4. **Jockeying**.
5. **Preemption** (`PRIO_PREEMPTIVE`: a high-priority arrival interrupts a
   lower-priority customer on an eligible server, who goes back to the head of its
   line and later resumes), `.pqs` support for everything, a new documentation
   chapter, a notebook.

## 14. Decisions (formerly open questions)

- **Q1. Capacity counting. DECIDED (2026-12-23).** Capacities count **waiting
  customers only**, as `Queue.waiting_room_capacity` does (section 7). The K of
  M/M/c/K is obtained with a waiting capacity of K − c.
- **Q2. How a free server chooses. DECIDED (2026-12-23).** Allowed customers, then
  best priority, then earliest **line time** (the time the customer joined their
  current line, reset when they jockey); see section 6. With FIFO and general servers
  this means comparing the heads of the lines; with priorities the server looks
  inside the lines. Rejected alternatives: "earliest arrival at the node" (a jockeying
  customer would keep their seniority and could be served from the back of a line)
  and "pick a line first (longest line, round robin), then take its head".
- **Q3. Jockeying comparison. DECIDED (2026-12-23).** Waiting customers only with
  a shared pool; waiting + in service when every server is fixed to lines by a
  `lines` rule (section 8).
- **Q4. Unreachable lines. DECIDED (2026-12-23).** A line that no server can serve
  is a `ValueError` at construction (section 3).
- **Q5. Priorities in capacities. DECIDED (2026-12-23).** No limit per priority in
  this design; it may be added later if needed.
- **Q6. Free-server order. DECIDED (2026-12-23).** Exclusive → preferred → general
  → lowest server number (section 5). "Fastest first" and "random" may become
  options later.
