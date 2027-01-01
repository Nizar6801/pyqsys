# Design: one network per customer class (Kelly networks)

**Status: implemented (phases 1 to 4): class networks, statistics per class, `ClassSwitch`, `.pqs` files, drawing and documentation (chapter 13, notebook 6).** Two steps:

- **step 1**: the nodes are created once, then the network of **each class** is defined on them,
  as if that class were alone in the system, and added with `add_routes`;
- **step 2**: a `ClassSwitch` node lets a customer change class, and so move from the network of
  one class to the network of another.

Notes from the implementation (phase 1):

- The routing nodes of a class network (generators, flow splitters, routers, section edges)
  need not be added to the system first: `add_routes` adds them, with no destination of their
  own, since the system's `add_flow_splitter`, `add_router` and `add_section_edge` require
  destinations. The queues (`Queue`, `PSQueue`, `MultiQueue`, `SubNetwork`), the shared
  resources, must be in the system. A routing node with the name of another node is refused.
- A `Router` asks the network for the destinations of the customer's class
  (`QueueNetwork.destinations_for`); with `"round_robin"`, each list of destinations keeps its
  own turn.
- A failed `add_routes` changes nothing (all checks come before any change).
- A class gets its network once: a second `add_routes` for the same class is an error (decided
  after phase 3). Replacing it would have left the routing nodes the first one added in the
  system, including its generators, which kept creating customers. To change a class network,
  build a new `QueueSystem` (as `replicate()` and the notebooks already do).
- Phase 4: in `.pqs` files, the class networks are built after every `<Network>` section,
  wherever they are in the file, and `pqs.load()` returns them so that
  `QueueSystem.class_networks()` lists them. The drawing is a separate function of the existing
  module (`class_network_diagram`, called by `draw_network(qs)`): it reads the class network
  entries directly instead of walking the network, and merges a link used by several classes
  into one arrow labelled with all of them.
- Phase 3: the three decisions of section 8 were implemented as proposed:
  `network_summary()["classes"]` is by class at creation and `["exit_classes"]` by class at
  exit (`network_times(..., exit_class=...)`); `ClassSwitch(..., priorities={...})` gives a new
  priority to some output classes; a switch inside a sub-network requires the sub-network in
  the network of each output class. The switch goes through the scheduler in zero time, like a
  `FlowSplitter`, and also works without class networks (`QueueSystem.add_class_switch`, with a
  destination). The check "every output class's network contains the switch" covers all the
  output classes of the switch, even of an input class that never reaches it.
- Generators inside a sub-network were accepted but never started by `run()`. Decided after
  phase 3: sub-networks refuse generators, so the check of section 6 for them was removed.

An earlier draft described each class by a **list** of stations. It was dropped: a list is a
straight path, and cannot express a branch, a choice between queues or a loop (section 3).

## 1. What this adds

In a **Kelly network** (Kelly 1975, 1979) customers of several classes share the stations of one
network, and each class has **its own routing**: some stations are used by one class only, others
by several; with class switching (BCMP 1975) a customer can change class on the way.

**The payments example**, used throughout. Card payments and transfers share the ledger:

```
  cards     (class "card")      ─► FRAUD ─┐
                                          ├─► LEDGER ─► exit
  transfers (class "transfer")  ─► AML   ─┘
```

FRAUD is specific to cards, AML to transfers, and LEDGER is shared: cards and transfers wait in
the same line for the same server there.

**A network that a list cannot describe.** After FRAUD, 90 % of the cards go to LEDGER; 10 % go
to a manual desk, then back to FRAUD:

```
  card:  FRAUD ──90 %──► LEDGER ─► exit
           ▲  └──10 %──► DESK ─┐
           └───────────────────┘
```

## 2. Where pyqsys stands (0.7.1)

| Need | Today |
|---|---|
| a generator creates customers of a class | yes: `Generator(..., customer_class="card")` |
| statistics per class at a node | yes: `summary()[node]["classes"][cls]` (chapter 7) |
| routing by class | partly: a `FlowSplitter` can have one list of probabilities per class (`class_probabilities`, chapter 10). Kelly networks can be built today with a splitter after each shared station, sending each class its way with probabilities 1 and 0, but the model is long and hard to read |
| its own routing for each class | **no**: each node has one destination, the same for every customer |
| a class change | **no**: the class never changes |
| the time in the network per class | **no**: `network_summary()` gives one `W` for all customers |

Every node sends its customers on through one method, `QueueNetwork.send_to_next`
(`pyqsys/pqs_queue_network.py`), the generator included. The routing table is a dict
`node → (type, node, destinations, rejection destination)`.

## 3. The approach, and the alternatives considered

**Nodes once, then one network per class.** The nodes (queues, splitters, routers, ...) are
created and added to the system once. Then the network of each class is written with the usual
calls (`add_generator`, `add_queue`, `add_flow_splitter`, `add_router`, ...), on those nodes, as
if that class were alone in the system. Each class network is added with `add_routes`.

- Each class reads, and is checked, on its own.
- Nothing new to learn: the same calls, with the same meaning, once per class. Branches, choices
  between queues and loops work as in any pyqsys network.
- It is the picture of the theory: several route maps drawn on shared stations.

Alternatives considered:

| Approach | Why not |
|---|---|
| a list of stations per class (`set_routes({"card": ["FRAUD", "LEDGER"]})`) | a straight path only: no branch, no choice, no loop. Not kept, even as a shortcut for straight paths: one way to write a class network is simpler to learn, document and test; a `ClassNetwork` for a straight path takes two or three lines |
| a destination per class on each node (`add_queue(fraud, destination={"card": ..., "transfer": ...})`) | the same engine, but each class is spread over all the node calls: hard to read and check one class |
| a table (node, class) → (next node, next class, probability) | complete but abstract, and without routers; the class change is a node instead (section 8) |

**The customer keeps no routing state.** As today, the network decides from the node the customer
leaves; the only new input is the customer's class. The class networks fill one table
`(node, class) → destinations`, and `send_to_next` looks it up.

## 4. Interface

```python
qs = QueueSystem()
for q in (fraud, aml, ledger, desk):
    qs.add_queue(q)                            # 1. the nodes, once, without destinations

card = ClassNetwork("card")                    # 2. the cards' network, as if alone
card.add_generator(gen_cards, fraud)
card.add_queue(fraud, split)
card.add_flow_splitter(split, [ledger, desk])  # probabilities 0.9 / 0.1 (the node's own)
card.add_queue(desk, fraud)                    # the loop back
card.add_queue(ledger, None)                   # exit

transfer = ClassNetwork("transfer")
transfer.add_generator(gen_transfers, aml)
transfer.add_queue(aml, ledger)
transfer.add_queue(ledger, None)

qs.add_routes(card)                            # 3. added to the system
qs.add_routes(transfer)
qs.run(until=100_000)
```

- `ClassNetwork(customer_class)`: the network of one class. Its methods are the ones of
  `QueueSystem` that place a node in a network: `add_generator`, `add_queue`, `add_ps_queue`,
  `add_multi_queue`, `add_sub_network`, `add_flow_splitter`, `add_router`, `add_section_edge`
  (and `add_class_switch` in step 2), with the same destinations and rejection destinations.
  They only record the links of this class; they create nothing.
- `QueueSystem.add_routes(class_network)`: checks it (section 6) and adds its links to the
  system. A class gets its network once: a second `add_routes` for the same class is an error.
- `QueueSystem.class_networks()` returns the class networks, for checking a loaded model.
- A generator placed in a class network is added to the system by `add_routes` if it is not
  already; it must create customers of that class (section 6).

## 5. Behaviour

**Which customers use a class network.** A customer whose class has a class network is routed by
it. Every other customer (no class, or a class without a network) is routed by the system's own
destinations, as today. Both can be mixed, so **existing models are unchanged**.

**Rules in `send_to_next`**, for a customer of class c, leaving node n:

1. if c has a class network, the entry of n in it gives the destination (or the rejection
   destination for a rejected customer), **whatever n's own destination is**;
2. otherwise, n's own entry, as today.

A node's system destination is therefore used only by customers without a class network; a node
used only by classes with a network is added without a destination.

**The table.** `add_routes` fills `self._class_routes[(node, class)] = (type, node, destinations,
rejection destination)`, the same entries as today's `_routes`, one per class. The lookup is one
dict access. The routes belong to the network they are added to: a sub-network's inner network
has none (section 5.2).

**Blocking after service** (`block_senders=True`). Today a queue asks the network where its next
customer goes (`blocking_destination(node)`). It becomes `blocking_destination(node, customer)`,
looked up with the customer's class; `Queue.event_end` passes the customer just served. A class
network that sends the customer to a `FlowSplitter` or `Router` blocks as today (no blocking
through them).

**Deterministic revisits.** Q1 → Q3 → Q1 → exit, with no probability, cannot be written in one
class network: the entry of Q1 is one per class, so Q1 cannot send the customer to Q3 the first
time and out the second. It is written with **stage classes** in step 2 (section 8). Loops with
probabilities (DESK back to FRAUD above) need nothing more.

### 5.1 The nodes in a class network

- **Queues** (`Queue`, `PSQueue`, `MultiQueue`) are the shared resources: one node, in the
  networks of every class that uses it.
- **`FlowSplitter`**: its probabilities belong to the node. When two classes need different
  probabilities at a branch, the clearest is **one splitter per class network** (a splitter
  takes no time and is no resource); `class_probabilities` on one shared splitter also works.
- **`Router`**: can be shared; its policy (shortest queue, JIQ, ...) sees every customer in the
  queues, of all classes, which is what it should see.
- **`SectionEdge`**: allowed, with its two destinations per class network; its measurements cover
  every customer that crosses the section, of all classes.
- **Generators**: each in the network of the class it creates.

### 5.2 Sub-networks

A `SubNetwork` holds an inner `QueueNetwork`: a customer entering it goes to the first inner node,
moves by the inner links, and, when it has no destination left inside, is handed back to the main
network as if it had left one ordinary node.

- **A sub-network as a node of a class network** works with nothing extra: inside, the inner
  links apply (inner splitters by class included); when the customer leaves it, the main network
  looks up (sub-network, class) and sends it on.
- **A rejection inside a sub-network** with no inner rejection destination becomes a rejection by
  the sub-network, as today: the class network's rejection destination for the sub-network
  applies.
- **A generator inside a sub-network**: not possible. Sub-networks refuse generators (decided
  after phase 3: they were accepted but never started).
- **Class networks inside a sub-network** are not in scope (section 13): the inner network would
  hold its own table, looked up the same way.

## 6. Checks (errors at `add_routes` or at the start of the run)

| Check | Error |
|---|---|
| every node of a class network is a node of the system (or the generator to add) | `ValueError`, naming the node and the class |
| the class network is **closed**: every destination and rejection destination in it is a node of the same class network, or `None` (exit / lost) | `ValueError`: the customer would arrive at a node with no link for its class |
| a generator in a class network creates customers of that class | `ValueError` |
| a generator outside the class network that creates this class leads into the class network | `ValueError` at the start of the run |
| a closed network (`run_CQN`) with class networks | `NotImplementedError` (section 13) |
| step 2: every output class of a `ClassSwitch` has a class network containing the switch (or no network at all, then the system destinations) | `ValueError` at the start of the run |

Thanks to the closed-network check, a customer of a class with a network never reaches a node
without a link for its class. If it happened anyway (a bug), `send_to_next` raises an error
instead of using the node's system destination: a customer never leaves its class's network
silently.

## 7. Statistics

**Per node and class**: nothing new. `summary()["LEDGER"]["classes"]["card"]` already gives the
cards' `W`, `Wq` and throughput at the ledger. Since the class changes only in a `ClassSwitch`
(step 2), never inside a queue, a customer has one class for its whole stay at each queue, and
these statistics stay right.

**Per class, end to end** (new): `network_summary()["classes"][cls]` with `W` (and its spread),
`throughput`, `departures`, `lost`, `loss_probability` and `customers_measured`, as for the whole
network. `QueueSystem._customer_left` records the class in `_exits`;
`network_times(..., customer_class=cls)` gives the times of one class; `replicate()` gives
confidence intervals: `results["network"]["classes"]["card"]["W"]`. Customers of every class are
counted, with a class network or not. For step 2, see decision 1 of section 8.

## 8. Step 2: the class change, with a `ClassSwitch` node

A **dedicated node** changes the class, as pyqsys gives each job its own node (`FlowSplitter`
splits, `Router` chooses, `SectionEdge` measures). The queues stay untouched.

```python
sw = ClassSwitch("SW", {"card": {"card": 0.95, "review": 0.05}})   # 5 % flagged for review

card = ClassNetwork("card")
card.add_generator(gen_cards, fraud)
card.add_queue(fraud, sw)
card.add_class_switch(sw, ledger)        # a card that stays a card → LEDGER
card.add_queue(ledger, None)

review = ClassNetwork("review")
review.add_class_switch(sw, manual)      # a card that became a review → MANUAL
review.add_queue(manual, ledger)
review.add_queue(ledger, None)
```

**The node.**

- For each **input class**, the **output classes** with their probabilities, which must add up to
  1 (the check of `FlowSplitter`). Keeping the class is one of the outputs.
- A customer of a class that is **not listed** passes **unchanged**. (A first idea was one input
  class and a rejection for any other. A rejection sends a customer to a rejection destination or
  counts it as lost, so a modelling mistake would show up as a loss probability. Several input
  classes keep the single-class case and let other classes through. A strict mode that rejects
  the other classes visibly, with the cause `"class_not_accepted"`, is in the todo list with the
  loss register.)
- It takes **no time** and has no line.
- On entry: it draws the new class, records `EVENT_CLASS_CHANGE` (old and new class) in the
  customer's history, and calls `send_to_next`, as every node does. The network looks up
  (switch, **new** class) and finds the next node in the new class's network: the switch is in
  the networks of both classes, and each says where its customers go. No other rule is needed.
- Statistics: the number of changes for each (input class, output class).
- `.pqs`: a node type `ClassSwitch` with its dict.

**Deterministic revisits, with stage classes.** Q1 → Q3 → Q1 → exit for class B: class `"B1"` has
the network Q1 → Q3 → SW, with SW turning B1 into `"B2"` with probability 1, and class `"B2"` the
network SW → Q1 → exit. This is how Kelly writes revisits: the stage is part of the class.

**What step 2 adds to the code**: the node (small, like `FlowSplitter`), `add_class_switch` in
`ClassNetwork`, the customer's class at creation (`initial_class`, set by the generator), the check
of section 6, the `.pqs` node type, and the tests. `send_to_next`, the queues and the statistics
per node do not change.

**Decisions for step 2** (proposed answers in bold):

1. The network time of a customer that changed class counts for its class at creation, at exit,
   or both? **Both**: `network_summary()["classes"]` by class at creation, and
   `network_summary()["exit_classes"]` by class at exit.
2. Does a class change also change the priority (a review that becomes urgent)? **An option of
   the switch**: `ClassSwitch(..., priorities={"review": 0})`; by default the priority is kept.
3. A switch inside a sub-network: the sub-network must be in the network of each output class.
   **Checked at the start of the run.**

## 9. Validation against theory

The tests use the **product form** (Kelly 1975; BCMP 1975). With

- Poisson arrivals for each class,
- stations where every class has the same exponential service law, served FIFO, **or**
  processor-sharing stations (any service law),

each station j behaves as an M/M/c queue (M/M/1 here) fed by the **total** rate Λⱼ of the visits it
gets from all classes. The rates per class come from the **traffic equations**: for each class,
the rate at each node is its external arrival rate there plus the rates that its links (and in
step 2 the class changes) send to it; a small linear system, solved in the test. Each visit takes,
on average, 1/(μⱼ − Λⱼ) for one server, and a class's mean time in the network is the sum over its
visits, weighted by the mean number of visits.

| Step | Test | Model | Exact values |
|---|---|---|---|
| 1 | shared station | payments: λ_card = 0.4, λ_transfer = 0.3; μ_FRAUD = 1, μ_AML = 0.8, μ_LEDGER = 1 | LEDGER: Λ = 0.7, W = 3.333 per visit for both classes; W_card = 1.667 + 3.333 = **5.000**; W_transfer = 2.000 + 3.333 = **5.333** |
| 1 | opposite directions | A: Q1 → Q2 (λ = 0.3); B: Q2 → Q1 (λ = 0.2); μ = 1 | Λ = 0.5 at each station, W = 2 per visit; W_A = W_B = **4.000** (one destination per node cannot express this model today) |
| 1 | a loop with probabilities | payments, with the cards' 10 % to DESK (μ = 0.5) and back to FRAUD | FRAUD: Λ = 0.4 / 0.9 = 0.444, W = 1.800, 1.111 visits; DESK: Λ = 0.044, W = 2.195, 0.111 visits; W_card = 2.000 + 0.244 + 3.333 = **5.577** |
| 1 | PS insensitivity | the shared-station model with `PSQueue` stations and **deterministic** services | the same values as with exponential services |
| 1 | several servers | LEDGER as a `Queue` with c = 2 | the M/M/2 formula with Λ = 0.7 for the ledger term |
| 2 | class switching | payments, with 5 % of cards becoming reviews at SW, then MANUAL (μ = 0.5), then LEDGER | MANUAL: Λ = 0.02, W = 2.083; LEDGER still Λ = 0.7; W by class at creation: card = 1.667 + 3.333 + 0.05 × 2.083 = **5.104**, transfer = **5.333**; observed switching fraction 0.05 |
| 1, 2 | throughputs | all models | each class's throughput and each station's Λⱼ, from the traffic equations |

All with `replicate()` and confidence intervals, as in the other validation tests. And
deterministic tests on the event histories of single customers:

- the nodes visited by each class; a shared node sending each class its own way; a customer
  without a class network following the system destinations;
- a rejection with a rejection destination per class; blocking along a class network;
- sub-networks: as a node of a class network, a rejection inside, and a model
  with a sub-network and no class networks giving the same history as before;
- step 2: the class change in the history, unlisted classes passing unchanged, stage classes
  giving a deterministic revisit, the priority option.

## 10. `.pqs` files

The nodes are declared as today, and listed without destinations in `<Network>`. Each class
network is a links section with the same syntax as `<Network>`, with its class after `%`:

```text
<Network>:
    FRAUD:
    AML:
    LEDGER:
<Network%"card">:
    G_CARDS:
        destination: "fraud"
    FRAUD:
        destination: "ledger"
    LEDGER:
        destination: None
<Network%"transfer">:
    G_TRANSFERS:
        destination: "aml"
    AML:
        destination: "ledger"
    LEDGER:
        destination: None
```

The class is written as a value: `<Network%"card">`, or `<Network%3>` for a number. Step 2 adds
the node type `ClassSwitch`.

Why `%` and not `@`: in a header, `@` already means "is a": `<Name@Type>` declares a node and
`<Name@@SubNetwork>` a sub-network class, so `<Network@"card">` would be read as a node of type
`"card"`. `%` is free: today a header without `@` is a links section whose name must be letters,
digits and `_`, so `<Network%"card">` is refused and giving it a meaning breaks no existing file.
The parser (`_parse_header` in `pyqsys/lang/pqs.py`) gets one more kind of header, "links for a
class", next to "node", "class" and "links".

## 11. Drawing (mermaid)

`pyqsys/utilities/pqs_mermaind_diagram.py` draws one network. With class networks: one diagram per
class (`draw_graph(customer_class="card")`), and by default one diagram with the links of every
class, labelled with their class.

## 12. Documentation

- A new chapter, "Several classes with their own networks (Kelly networks)": the payments
  example, the loop, the rules of section 5 in short, the statistics, the class change, the stage
  classes, the `.pqs` form; chapter 10 (routing) points to it.
- Chapter 6 (`.pqs` format): the class networks sections and `ClassSwitch`.
- Chapter 5 (statistics): `network_summary()["classes"]` (and `["exit_classes"]`).
- README feature list, CHANGELOG; a notebook with the payments example and its exact values.

## 13. Not in scope

- class networks in **closed networks** (`run_CQN`): the population is per chain of classes
  (MVA per class for the tests);
- **service times per class** at a shared station (one law per class at LEDGER): a separate
  feature, the gap noted in the JOSS paper; it would also let the PS tests use different rates;
- **class networks inside a sub-network**;
- a **shortcut for wiring shared by several classes** (e.g. copying a class network under another
  class): explicit at first, a shortcut later if models get long.

## 14. Phases (one branch and one PR each)

1. **Class networks**: `ClassNetwork`, `add_routes`, the table
   (node, class), the rules in `send_to_next`, blocking, the checks of section 6, and the
   deterministic tests.
2. **Statistics and validation**: `network_summary()["classes"]`, `network_times` per class,
   `replicate()` support, and the product-form tests of step 1.
3. **`ClassSwitch`** (step 2): the node, `add_class_switch`, `initial_class`, the checks, the
   decisions of section 8, and the class-switching tests.
4. **`.pqs`, drawing and documentation**: the class networks sections, `ClassSwitch` in `.pqs`, the
   drawing per class, the chapter, README, CHANGELOG, the notebook. Then a release (0.8.0: a new
   feature, no change in behaviour for existing models).

## 15. Open questions (proposed answers in bold)

1. Names: `ClassNetwork` for the object, `add_routes` for adding it? **Yes**, as suggested.
2. A node in a class network, written by node or by name? **Both**, as in `.pqs` files by id.
3. A customer of a class with a network, at a node without a link for its class: an error or the
   node's system destination? **An error** (the closed-network check makes it impossible in a
   checked model).
4. Different probabilities per class at a branch: one splitter per class network, or
   `class_probabilities` on a shared splitter? **Both work; the documentation shows one splitter
   per class network**, the clearer.
5. A class without a network, in a system with class networks: follows the system destinations?
   **Yes**, so class networks can be added to an existing model one class at a time.
6. The three decisions of step 2 (section 8).

## References

- F. P. Kelly, Networks of queues with customers of different types, *Journal of Applied
  Probability* 12 (1975) 542–554.
- F. P. Kelly, *Reversibility and Stochastic Networks*, Wiley (1979), chapter 3.
- F. Baskett, K. M. Chandy, R. R. Muntz, F. G. Palacios, Open, closed, and mixed networks of
  queues with different classes of customers, *Journal of the ACM* 22 (1975) 248–260.
