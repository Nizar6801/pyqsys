# Design: interruption policies and the resumption cost (version 0.7.0)

**Status: implemented and released in version 0.7.0** (26 December 2026), in four phases:
policies in `Queue` and the statistics (#17), the resumption cost (#18), `MultiQueue` (#19) and
the documentation (#20); released with #21. The user guide is the section "What an interrupted
customer does" of [chapter 7](../7_classes_and_priorities.md). The questions of section 11
were decided with the proposed defaults: the service counts the useful work only, a set-up
that is interrupted is lost, one cost for both causes, and the names resume / repeat /
repeat_new.

Notes from the implementation:

- For resume with a fixed set-up K, the mean completion time is E[C] = s + r s (E[A] +
  (e^(rK) - 1)(1/r + E[A])) and the set-up time per customer is s (e^(rK) - 1); both were
  checked by Monte Carlo before being used in the tests.
- `"repeat_new"` draws the new demand at the interruption (so SPT and BIFS see it while the
  customer waits); in a `MultiQueue` it is drawn from the law of the server that takes the
  customer back.
- `"repeat"` after an earlier `"resume"` interruption also loses the work kept then.
- The `MultiQueue` was checked against `Queue`: the same exact times on one server, and the
  same means on one line with two servers.
- Found during phase 1 and fixed in 0.7.1 (#22): a `Queue` could not interrupt a customer whose
  start was scheduled for the same instant, so an urgent customer arriving at that instant
  waited (only with coinciding times).

## 1. What this adds

A customer's service can be interrupted:

- by **priority preemption** (`PRIO_PREEMPTIVE`), in `Queue` and `MultiQueue`;
- by a **server breakdown**, in `Queue`.

When the customer gets a server back, real systems differ in what happens to the work
already done:

| Policy | The interrupted customer, when served again | Examples |
|---|---|---|
| `"resume"` | does only the work it had left | a CPU task that keeps its state, a repair that can be continued |
| `"repeat"` | starts again from zero, with **the same** amount of work | a print job, a machining step, a computation without a checkpoint |
| `"repeat_new"` | starts again from zero, with a **new** service time drawn from the law | a phone call made again, a transmission sent again |

and each policy can add a **resumption cost**: a set-up time each time an interrupted
customer gets a server back (re-fixing a part, reloading a program, a new connection).

The literature calls them preemptive-resume, preemptive-repeat-identical and
preemptive-repeat-different (Conway, Maxwell & Miller 1967; Jaiswal 1968; Gaver 1962 for
breakdowns).

## 2. Where pyqsys stands (0.6.0)

| Cause | Node | Today |
|---|---|---|
| preemption | `Queue` (`_preempt_for`) | always resume |
| preemption | `MultiQueue` (`_preempt`) | always resume; the work left is in time units, on whatever server takes the customer |
| breakdown | `Queue` (`_interrupt_if_needed`) | `interrupted="resume"` (default) or `"restart"` (= repeat, same work) |

The measurements (`_queue_metrics_2.customer_departure`) take the whole demand as the
service time of an interrupted customer (`customer._preempted`). With `"restart"`, the work
lost at each interruption is therefore counted as **waiting**. Section 6 changes that.

## 3. Parameters

On `Queue` and `MultiQueue`:

```python
Queue("Q", ...,
      interrupted="resume",              # "resume" | "repeat" | "repeat_new", or a dict per cause
      resume_cost_process=None,          # Distribution of the set-up time; None = no cost
      resume_cost_param=None)            # its parameters, as distribution_param
```

- `interrupted` is one policy for every cause, or a dict per cause:
  `interrupted={"preemption": "resume", "breakdown": "repeat"}`. A missing key means
  `"resume"`. `MultiQueue` has no breakdowns: only `"preemption"` is accepted there.
- `"restart"` stays accepted as another name for `"repeat"`, so 0.6.0 models still run.
- `resume_cost_process` / `resume_cost_param` follow the `breakdown_*` and `repair_*`
  pairs: a `*_param` without its `*_process` means exponential; a fixed cost is
  `resume_cost_process=Distribution.D, resume_cost_param={"value": 0.2}`. In a
  `MultiQueue`, one law for every server, or a list with one per server (like
  `distribution_param`), drawn from the server that takes the customer.
- The default (`"resume"`, no cost) behaves exactly as 0.6.0.

Errors (at construction): an unknown policy or dict key; a resumption cost on a node that
can never interrupt (no `PRIO_PREEMPTIVE` and no breakdowns); `"breakdown"` in a
`MultiQueue`.

## 4. Behaviour

**The work of an attempt.** When an interrupted customer gets a server back:

1. **set-up**: if there is a resumption cost, the server first spends a set-up time drawn
   from its law (only on a resumption, never on a first start);
2. **work**, by policy:
   - `"resume"`: the work left (demand minus the useful work already done);
   - `"repeat"`: the whole demand again (the same value);
   - `"repeat_new"`: a new demand, drawn from the service law of the server that now
     takes the customer (in a `MultiQueue`, possibly another law than the first time).

**An interruption during the set-up** loses the set-up: it is done again at the next
resumption. The set-up is part of the attempt, not saved work.

**What an interruption loses**, by policy:

| Policy | Work done in this attempt | Set-up of this attempt |
|---|---|---|
| `"resume"` | kept (becomes useful work done) | lost |
| `"repeat"`, `"repeat_new"` | lost | lost |

**Unchanged**: who is interrupted and where the customer goes (the head of the waiting
room in `Queue` for a breakdown, the waiting room by priority for preemption; the head of
its own line in `MultiQueue`); a blocked customer cannot be interrupted; an interrupted
customer does not renege.

**Note on `"repeat"`.** A long service that keeps being interrupted may never finish: the
mean completion time grows like E[e^(rS)], which is infinite for exponential services when
the interruption rate r reaches the service rate. The queue is then unstable even at a low
load. That is the real behaviour of such systems; the documentation shows it.

## 5. Implementation notes

- **Per customer and per visit**: `_useful_done` (useful work already done, resume only),
  `_wasted` (work lost in interrupted attempts), `_setup` (set-up time spent, completed or
  not), `_interruptions` (count), `_attempt_setup_end` (when the current set-up ends).
  Reset on entering a node, like `_preempted` today.
- **`Queue`**: the processing time is drawn where it is today; `"repeat_new"` draws again
  at the resumption (`rnd_generator`). The end of service of an attempt is
  `start + set-up + work`; the stale-event guards (`_end_time`) already handle an
  interrupted attempt.
- **`MultiQueue`**: `_start` already knows a resumption (`_mq_resume is self`); it adds the
  set-up and, for `"repeat_new"`, draws from the new server's law.
- `customer.consumed_time` keeps its meaning (useful work done, for resume); for repeat it
  is reset to 0, as `"restart"` does today.

## 6. Statistics

For each departing customer:

- **S, the service**: the **useful** work only (the demand of the attempt that finished);
- **wasted work**: the work done in attempts that were later lost (repeat policies);
- **set-up time**: every set-up started (lost or completed);
- **Wq, the waiting**: the time not on a server.

so that **W = Wq + S + wasted work + set-up time**. W, L, Little's law and the throughput
do not change with this split.

`summary()` adds, for the node (and `by_priority` in a `MultiQueue`; `classes` in a `Queue`):

| Key | Content |
|---|---|
| `interruptions` | interruptions per departing customer (mean), and `interruption_rate` per time unit |
| `wasted_work` | mean wasted work per departing customer |
| `resume_cost_time` | mean set-up time per departing customer |
| `useful_utilization` | the share of server time doing useful work; `utilization` stays the share of time busy (useful + wasted + set-up) |

**Behaviour change**: with `interrupted="restart"` (now `"repeat"`), the lost work moves
from Wq to `wasted_work`. W is unchanged. The CHANGELOG says so.

## 7. Validation against theory

Notation: interruptions arrive at rate r while the customer is in service (r = the arrival
rate of higher priorities, or the breakdown rate ξ); after an interruption the server is
away for a time A (a busy period of the higher priorities, of mean E[S_H]/(1 − ρ_H); or a
repair R). The **completion time** C runs from the first start of an attempt to the end of
service, interruptions included. With φ = E[e^(−rS)]:

| Policy | E[C] |
|---|---|
| resume | E[S] (1 + r E[A]) |
| repeat_new | (1 − φ) / φ · (1/r + E[A]) |
| repeat | (E[e^(rS)] − 1) (1/r + E[A]) |

For priorities, 1/r + E[A] = 1 / (r (1 − ρ_H)). These three formulas were checked by a
Monte Carlo of a single customer (2026-12-26; r = 0.5, exponential A of mean 0.8): for
D(1) and M(1) services, all agree within 0.3 %, except repeat with M(1) (2 % low), whose
completion time has an infinite variance when 2r ≥ μ; at r = 0.2 it agrees (1.449 vs
1.450). Tests of `"repeat"` with exponential services must keep 2r < μ. Checks:

1. **Exponential services**: `"repeat_new"` gives exactly the same results as `"resume"`
   (no memory): same W per priority, compared with the existing preemptive-resume formulas.
2. **The highest priority** is not affected by the policy of the others: it sees an M/G/1
   (M/G/c) queue of its own, as today.
3. **E[C] per policy**, for deterministic and exponential services, measured on the lowest
   priority at a very low arrival rate (so it never waits for its own class), and for
   breakdowns.
4. **Set-up cost**: with `"resume"` and a fixed cost K, E[C] = E[S](1 + r E[A]) +
   K · E[number of resumptions], where the set-up can itself be interrupted (verify the
   exact expression before using it; a deterministic test with a hand-driven sequence of
   events checks the mechanics exactly).
5. **Accounting**: total server busy time = useful + wasted + set-up, and W = Wq + S +
   wasted + set-up, on every run.
6. **The full response time of the lower priority** under the repeat policies: compare with
   the M/G/1 preemptive-repeat priority results (Conway, Maxwell & Miller 1967, ch. 8;
   Jaiswal 1968). The formulas must be checked against a source before the test is written.
7. **Hand-driven tests** (as in the MultiQueue tests): the exact end times after one and
   two interruptions for each policy, with and without a set-up, and an interruption during
   a set-up.

## 8. .pqs files

```text
<Q@Queue>:
    name: "machine"
    service_discipline: "PRIO_PREEMPTIVE"
    interrupted: {"preemption": "repeat", "breakdown": "resume"}
    resume_cost_process: "D"
    resume_cost_param: {"value": 0.2}
```

## 9. Documentation

- Chapter 7 (priorities): the three policies and the cost, an example where the choice
  matters (deterministic services: `"repeat"` vs `"resume"`), the new statistics.
- Chapter 11 (breakdowns): `interrupted` per cause, `"restart"` as an alias.
- Chapter 12 (MultiQueue): the policies in a pool of servers (`"repeat_new"` draws from
  the new server's law).
- Chapter 5 (statistics): W = Wq + S + wasted work + set-up time.
- Possibly a notebook section: the cost of interruptions.

## 10. Phases (one branch and one PR each)

1. **Policies in `Queue`**: `"repeat"` (and the `"restart"` alias), `"repeat_new"`, the dict
   per cause, preemption policies; the statistics of section 6; tests 1, 2, 3, 5, 7.
2. **The resumption cost in `Queue`**: set-up time, lost on interruption; test 4.
3. **`MultiQueue`**: policies and cost per server; tests.
4. **Docs, `.pqs`, CHANGELOG**, then release 0.7.0.

## 11. Decisions (formerly open questions)

Decided on 26 December 2026, with the defaults this design proposed:

1. **Statistics: S is the useful work**, with the wasted work and the set-up time reported
   apart, rather than S = all the time spent on a server. So W = Wq + S + wasted work +
   set-up time, and `useful_utilization` is reported next to `utilization`.
2. **An interrupted set-up is lost** and done again at the next resumption, rather than kept.
3. **One cost for both causes** (preemption and breakdown), rather than a cost per cause like
   `interrupted`.
4. **Names: `"resume"`, `"repeat"`, `"repeat_new"`**, rather than `"restart_same"` and
   `"restart_new"`; `"restart"` stays accepted as another name for `"repeat"`.
