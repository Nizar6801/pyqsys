# Design: the loss register, and the `Rejection` node

**Status: proposed, not started.** Every rejection is recorded, with its cause and what became
of the customer, so that losses are visible and can be studied after the run. An optional
`Rejection` node collects the rejected customers of one part of a model.

## 1. What this adds

A customer can be turned away during a run: the waiting room is full, it balks at a long line, or
it reneges after waiting too long. It then goes to the node's rejection destination or, with
none, it is **lost**. Today these losses are **counted** but not **kept**: after the run, nothing
says which customers were lost, where, when, why, of which class, or after how long in the
network. And nothing draws attention to them: a model whose `rejection_destination` was
forgotten loses customers quietly.

This design adds:

- a **loss register**, always on, kept by the system: one record per rejection;
- ways to study it after the run: `losses()`, `loss_summary()`, a CSV file, intervals with
  `replicate()`;
- a **`Rejection` node**: a sink to name as a rejection destination, to collect one area's
  rejections in one place.

## 2. Where pyqsys stands (0.7.1)

| Where | A rejection happens when | Recorded today |
|---|---|---|
| `Queue` | the waiting room is full (`EVENT_REJECT`) | `rejected` in the node's summary, per class |
| `Queue` | the customer balks (`EVENT_BALK`) | `balked` |
| `Queue` | the customer reneges (`EVENT_RENEGE`) | `abandoned` |
| `PSQueue` | it is full (`EVENT_REJECT`) | `rejected` |
| `MultiQueue` | its line or the whole node is full (`_mq_reject`: `"line_full"` / `"node_full"`) | `rejection_rate`, `rejection_line_full`, `rejection_node_full`, and per priority |
| `SubNetwork` | an inner node rejects with no inner rejection destination | the station rejects in turn, in the parent network |
| the network | a rejected customer has no rejection destination | `lost` and `loss_probability` in `network_summary()` |

Every one of them calls `send_to_next(..., rejection_indicator=True)` on its network
(`pyqsys/pqs_queue_network.py`), which sends the customer to the rejection destination or, with
none, to `_leave(..., rejected=True)`; the system then appends `(created, left, lost=True)` to
`_exits`.

What is missing:

- the node statistics exist only for nodes with `stat_indicator=True`; a loss at another node
  appears only in the network's `lost` total;
- the lost customer itself (id, class, priority, cause, times) is not kept;
- a customer rejected twice (at Q1, sent to Q2, rejected again) is seen as two unrelated counts;
- `replicate()` gives no interval per cause for the whole network.

## 3. The register

The system keeps one **record per rejection**, whatever the node, its `stat_indicator`, or the
rejection destination:

| Field | Meaning | Example |
|---|---|---|
| `customer` | the customer's id | 1734 |
| `customer_class`, `priority` | at the rejection | `"card"`, 0 |
| `node` | the node that rejected it, named as in `summary()` ("sub-network/node" inside a sub-network) | `"LEDGER"` |
| `cause` | why (section 4) | `"waiting_room_full"` |
| `time` | when | 815.9 |
| `created` | when the customer was created | 812.4 |
| `time_in_network` | `time − created` | 3.5 |
| `outcome` | `"lost"`, or the node it was sent to | `"lost"`, `"REVIEW"` |
| `rejection_number` | 1 for the customer's first rejection, 2 for the next, ... | 1 |

- A customer rejected at Q1, sent to Q2 and rejected again there gives two records: (Q1,
  outcome Q2, number 1) and (Q2, outcome lost, number 2).
- The **lost customers** are the records whose outcome is `"lost"`: one per lost customer. Their
  number is the network's `lost` of today.
- Customers still in the system at the end of the run, and customers held by blocking
  (`block_senders`), are not rejections: they are not in the register.

**Memory.** Records are small tuples, not customers. A system option chooses how much is kept:

| `QueueSystem(losses=...)` | Keeps |
|---|---|
| `"records"` (default) | one record per rejection |
| `"counts"` | only the counts per node × cause × class: for very long runs |
| `"history"` | the records, plus the full event history of each rejected customer: for debugging |

## 4. Causes

| Cause | Node | Event |
|---|---|---|
| `"waiting_room_full"` | `Queue`, `PSQueue` | `EVENT_REJECT` |
| `"line_full"` | `MultiQueue` | its line is full |
| `"node_full"` | `MultiQueue` | the whole node is full |
| `"balked"` | `Queue` | `EVENT_BALK` |
| `"reneged"` | `Queue` | `EVENT_RENEGE` |

Later features add their own: `"deadline"` (the network deadline of the todo list),
`"class_not_accepted"` (the strict mode of the planned `ClassSwitch`). The causes are listed in
`pyqsys.LOSS_CAUSES`.

**How the cause is known.** The node that rejects sets it on the customer
(`customer._loss_cause = "balked"`) just before `send_to_next(..., rejection_indicator=True)`, at
each of the five places of section 2. Reading the customer's last event instead would be
fragile (a sub-network adds its own events). A rejection with no cause set is recorded as
`"rejected"`, and a test checks that every rejection path of every node sets one.

## 5. Where it is recorded

In `QueueNetwork.send_to_next`, when `rejection_indicator` is true: the record is made there,
with the outcome, because that is where the rejection destination is known.

**Sub-networks.** The register belongs to the system; a sub-network's inner network receives it
when the sub-network is added to its parent. A rejection inside a sub-network is recorded **once**,
at the inner node:

- with an inner rejection destination: outcome that inner node;
- with none: the sub-network passes the rejection to its parent (as today); the record is kept
  open on the customer, and the parent completes its outcome (its rejection destination for the
  sub-network, or lost), instead of making a second record.

**Network totals.** `_customer_left` keeps appending to `_exits` as today; the lost customers of
the register and the `lost` of `network_summary()` are the same customers (a test checks it).

## 6. Studying the losses after the run

```python
qs.run(until=10_000)

qs.losses()                                   # every record, as a list of dicts
qs.losses(node="LEDGER", cause="reneged")     # filters: node, cause, customer_class, outcome
qs.losses(warmup=500)                         # records with time in [warmup, end of the run]

qs.loss_summary(warmup=500)
# {"total": 112, "lost": 97, "rate": 0.0118,
#  "by_cause": {"waiting_room_full": 80, "reneged": 32},
#  "by_node":  {"LEDGER": {"waiting_room_full": 80}, "FRAUD": {"reneged": 32}},
#  "by_class": {"card": 70, "transfer": 42},
#  "time_in_network": {"mean": 3.1, "p50": 2.4, "p90": 7.9}}   # of the lost customers

pyqsys.plot.save_losses_csv(qs, "losses.csv")  # one line per record
```

- `network_summary()` gets `"losses_by_cause"`: the counts per cause, beside `lost` and
  `loss_probability`.
- `replicate()` gives a confidence interval for the rate of each cause and for the lost rate:
  `results["(losses)"]["by_cause"]["reneged"]["rate"]`.
- `compare()` uses the same entry, so two designs can be compared on their losses.

## 7. Making losses noticeable

The register makes losses **available**; this makes them **noticed** where they would otherwise
be invisible. At the end of a run, one `UserWarning` is issued if customers were **lost** at
nodes that collect no statistics (`stat_indicator=False`): there, nothing else reports them.

```
UserWarning: 37 customers were lost at nodes without statistics (Q3: 37, waiting_room_full);
see QueueSystem.losses()
```

Losses at nodes with statistics are in their summaries already and raise no warning: a loss
model (M/M/c/c, M/M/1/K) loses customers on purpose. `QueueSystem(warn_losses=False)` turns the
warning off.

## 8. The `Rejection` node

A sink to name as a `rejection_destination` (or a `destination`), to gather the rejected
customers of one part of a model:

```python
checkout_rejected = Rejection("rejected at checkout")
qs.add_rejection(checkout_rejected)
qs.add_queue(pay,    destination=ledger, rejection_destination=checkout_rejected)
qs.add_queue(verify, destination=pay,    rejection_destination=checkout_rejected)

checkout_rejected.summary()      # count, rate, by cause, by origin node, by class
checkout_rejected.customers()    # its records (those of the register that ended here)
```

- A customer that reaches it **leaves the network as lost** (`_leave(..., rejected=True)`): adding
  a `Rejection` node must not change `lost` or `loss_probability`. The register's outcome is the
  node's name (`"rejected at checkout"`), and the record is counted as lost.
- It takes no time, has no line, and no destination.
- It appears in `summary()` (under its name), in the network drawing, and in `.pqs` files as a
  node type:

```text
<R@Rejection>:
    id: "r"
    name: "rejected at checkout"
<Network>:
    R:
    PAY:
        destination: "ledger"
        rejection_destination: "r"
```

## 9. Validation

**Consistency** (deterministic, or on any run):

- the lost records of the register = `network_summary()["lost"]`;
- per node and cause, the register's counts = the node's `rejected`, `balked` and `abandoned`
  (nodes with statistics), and for a `MultiQueue` its line-full and node-full rejections;
- every rejection path of every node sets a cause (no `"rejected"` left);
- a customer rejected twice: two records, numbers 1 and 2, the right outcomes;
- sub-networks: a rejection inside, with and without an inner rejection destination, gives one
  record with the right outcome; the sub-network passed up to its parent's rejection destination;
- a node with `stat_indicator=False`: its losses are in the register, and the warning is issued
  once;
- a `Rejection` node: `lost` and `loss_probability` unchanged when it is added.

**Against queueing theory** (with `replicate()` and confidence intervals):

| Model | Exact value checked against the register |
|---|---|
| M/M/c/c (Erlang B), λ = 2, μ = 1, c = 3 | lost rate / λ = B(3, 2) = 4/19 = 0.2105 |
| M/M/1/K, ρ = 0.8, K = 5 (one in service, `waiting_room_capacity=4`) | lost rate / λ = (1 − ρ) ρ⁵ / (1 − ρ⁶) = 0.0888 |
| a tandem Q1 → Q2, each M/M/1/K, with Q1's rejections sent to Q2 | the register's records of Q1 (outcome Q2) and of Q2 (outcome lost) match each queue's blocking probability |

**Cost.** The register adds one tuple per rejection; a test on a long loss model checks that the
run time grows by less than 5 %.

## 10. Documentation

- Chapter 5 (statistics): a section "Losses: which customers, where and why", with `losses()`,
  `loss_summary()`, the CSV file and `replicate()`.
- Chapter 9 ("Where impatient customers go"): the causes, and the `Rejection` node.
- Chapter 6 (`.pqs`): the node type `Rejection`.
- README feature list, CHANGELOG.

## 11. Phases (one branch and one PR each)

1. **The register**: the records, the causes set by each node, the recording in `send_to_next`,
   sub-networks, the `losses=` option, `losses()` and `loss_summary()`, and the consistency tests.
2. **Analysis and visibility**: `network_summary()["losses_by_cause"]`, `replicate()` and
   `compare()`, the CSV file, the warning, and the tests against theory.
3. **The `Rejection` node**: the node, `add_rejection`, `.pqs`, the drawing, and the documentation
   of the three phases. Then a release.

## 12. Open questions (proposed answers in bold)

1. Always on, or opt-in? **Always on** (`"records"`), since the point is to see what was not
   looked for; `"counts"` for very long runs.
2. One record per rejection, or one per lost customer? **Per rejection**, with the outcome; the
   lost customers are a filter on it.
3. The cause: set by the node, or read from the customer's last event? **Set by the node**, with a
   test that every path sets it.
4. The warning: only for losses at nodes without statistics (proposed), for every loss, or none?
   **Only where nothing else reports them**, with `warn_losses=False` to turn it off.
5. A customer sent to a `Rejection` node: counted as lost? **Yes**, so that adding the node
   changes no result.
6. Which release? **0.8.0** (a new feature; no change in the results of existing models), and
   the Kelly networks in the next one, since their `ClassSwitch` strict mode and the network
   deadline use this register.
