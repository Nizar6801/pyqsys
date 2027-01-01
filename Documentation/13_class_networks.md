# Several classes with their own networks (Kelly networks)

In a payment platform, card payments go through fraud screening and then the ledger; bank transfers go through anti-money-laundering checks and then the same ledger. Both classes of customers share the LEDGER station, but each follows its own path. A queueing network where **each class of customers has its own route through shared stations** is a Kelly network (multi-class networks in the BCMP family).

pyqsys models it in three steps:

1. create the stations once and add them to the system, without destinations;
2. describe the network of each class with a `ClassNetwork`: its generator, the stations it visits, and where it goes after each one;
3. add each class network with `add_routes()`.

A customer then follows the network of its class. A `ClassSwitch` node changes a customer's class on the way, for example a card payment sent to manual review.

## A first example: cards and transfers

Cards arrive at rate 0.4 and visit FRAUD (μ = 1) then LEDGER (μ = 1); transfers arrive at rate 0.3 and visit AML (μ = 0.8) then LEDGER:

```python
from pyqsys import QueueSystem, Queue, Generator, ClassNetwork

qs = QueueSystem()
fraud = Queue("FRAUD", distribution_param={"scale": 1.0, "seed": 1}, stat_indicator=True)   # mu = 1
aml = Queue("AML", distribution_param={"scale": 1.25, "seed": 2}, stat_indicator=True)      # mu = 0.8
ledger = Queue("LEDGER", distribution_param={"scale": 1.0, "seed": 3}, stat_indicator=True) # mu = 1
for station in (fraud, aml, ledger):
    qs.add_queue(station)                      # the shared stations, without destinations

card = ClassNetwork("card")
card.add_generator(Generator("cards", distribution_param={"scale": 1 / 0.4, "seed": 4},
                             customer_class="card"), fraud)
card.add_queue(fraud, ledger)
card.add_queue(ledger, None)

transfer = ClassNetwork("transfer")
transfer.add_generator(Generator("transfers", distribution_param={"scale": 1 / 0.3, "seed": 5},
                                 customer_class="transfer"), aml)
transfer.add_queue(aml, ledger)
transfer.add_queue(ledger, None)

qs.add_routes(card)
qs.add_routes(transfer)
qs.run(until=100_000)

net = qs.network_summary(warmup=2_000)
for cls, measures in net["classes"].items():
    print(cls, "W =", round(measures["W"], 2), " throughput =", round(measures["throughput"], 3))
print("LEDGER W =", round(qs.summary(warmup=2_000)["LEDGER"]["W"], 2))
```

```text
transfer W = 5.35  throughput = 0.303
card W = 5.02  throughput = 0.401
LEDGER W = 3.35
```

`network_summary()["classes"]` gives, for each class, its time through the network (W, from creation to leaving), its throughput and its losses. This network has a product form: every station behaves as an M/M/1 queue fed by all the classes that visit it. LEDGER receives 0.4 + 0.3 = 0.7, so its W is 1 / (1 − 0.7) = 3.33, and each class's W is the sum over its route:

| Class | Route | W (exact) | W (simulated) |
|---|---|---|---|
| card | FRAUD, LEDGER | 1/(1 − 0.4) + 3.33 = **5.00** | 5.02 |
| transfer | AML, LEDGER | 1/(0.8 − 0.3) + 3.33 = **5.33** | 5.35 |

## The rules

- **The stations** (`Queue`, `PSQueue`, `MultiQueue`, sub-networks) are added to the system first, with `add_queue()` and the like. A station visited only by classes with a network needs no destination.
- **The routing nodes** of a class network (its generator, flow splitters, routers, section edges and class switches) are added to the system by `add_routes()`; you don't add them yourself.
- `ClassNetwork` has the same methods as `QueueSystem`: `add_generator`, `add_queue`, `add_ps_queue`, `add_multi_queue`, `add_sub_network`, `add_flow_splitter`, `add_router`, `add_section_edge` and `add_class_switch`, with the same destinations and rejection destinations. A node can be given as an object or by its name.
- **A customer whose class has a network follows it**, whatever the nodes' own destinations. Customers without a class, or of a class without a network, use the nodes' own destinations as usual, so both kinds of routing can be mixed.
- **A class gets its network once**: a second `add_routes()` for the same class is an error. To change a class network, build a new `QueueSystem`.
- `qs.class_networks()` returns `{class: ClassNetwork}`.

`add_routes()` checks the class network before changing anything: every node of the right kind, the stations already in the system, the generator creating this class, every destination inside the class network, a router's policy suited to its destinations. At the start of the run, a generator outside the class network that creates this class must lead into it.

**Loops with probabilities** need nothing more: a flow splitter in the class network sends part of the customers back. When two classes need different probabilities at a branch point, give each class network its own splitter (a splitter takes no time), or use one splitter with `class_probabilities`.

```python no-run
desk = FlowSplitter("DESK", [0.9, 0.1])
card.add_queue(fraud, desk)
card.add_flow_splitter(desk, [ledger, fraud])     # 10 % of the cards go through FRAUD again
```

## Changing class on the way: `ClassSwitch`

A `ClassSwitch` changes the class of the customers going through it, with a probability per output class. It takes no time. Here, 5 % of the cards become "review" after FRAUD: they go to MANUAL (μ = 0.5), then to LEDGER:

```python
from pyqsys import ClassSwitch

qs = QueueSystem()
fraud = Queue("FRAUD", distribution_param={"scale": 1.0, "seed": 1}, stat_indicator=True)
aml = Queue("AML", distribution_param={"scale": 1.25, "seed": 2}, stat_indicator=True)
ledger = Queue("LEDGER", distribution_param={"scale": 1.0, "seed": 3}, stat_indicator=True)
manual = Queue("MANUAL", distribution_param={"scale": 2.0, "seed": 6}, stat_indicator=True)  # mu = 0.5
for station in (fraud, aml, ledger, manual):
    qs.add_queue(station)

sw = ClassSwitch("SW", {"card": {"card": 0.95, "review": 0.05}}, seed=7)

card = ClassNetwork("card")
card.add_generator(Generator("cards", distribution_param={"scale": 1 / 0.4, "seed": 4},
                             customer_class="card"), fraud)
card.add_queue(fraud, sw)
card.add_class_switch(sw, ledger)              # the cards that stay cards
card.add_queue(ledger, None)

review = ClassNetwork("review")
review.add_class_switch(sw, manual)            # the cards that became reviews
review.add_queue(manual, ledger)
review.add_queue(ledger, None)

transfer = ClassNetwork("transfer")
transfer.add_generator(Generator("transfers", distribution_param={"scale": 1 / 0.3, "seed": 5},
                                 customer_class="transfer"), aml)
transfer.add_queue(aml, ledger)
transfer.add_queue(ledger, None)

for network in (card, review, transfer):
    qs.add_routes(network)
qs.run(until=100_000)

net = qs.network_summary(warmup=2_000)
print("by class at creation:", {c: round(m["W"], 2) for c, m in net["classes"].items()})
print("by class at exit:    ", {c: round(m["W"], 2) for c, m in net["exit_classes"].items()})
print("share reviewed:", round(sw.summary()["fractions"][("card", "review")], 4))
```

```text
by class at creation: {'transfer': 5.35, 'card': 5.13}
by class at exit:     {'transfer': 5.35, 'card': 5.02, 'review': 7.11}
share reviewed: 0.0508
```

- `ClassSwitch(name, {input class: {output class: probability}})`: the probabilities of each input class add up to 1, and keeping the class is one of the outputs. A customer of a class that is not listed goes through unchanged.
- **The switch is in the network of every class concerned**: in "card", with the destination of the cards that stay cards; in "review", with the destination of the new reviews. The customer leaves the switch with its new class, and the network of that class says where it goes. At the start of the run, the network of every class a switch can give must contain the switch.
- `priorities={"review": 0}` gives a new priority to the customers that change to these classes; the others keep theirs.
- The change is in the customer's history (`EVENT_CLASS_CHANGE`, with `from` and `to`), the customer keeps its class at creation in `initial_class`, and `sw.summary()` counts the draws.
- Without class networks, a switch is added with `qs.add_class_switch(switch, destination)`, like any node, for example in front of a flow splitter by class.

**Results by class at creation or at exit.** `network_summary()["classes"]` groups the customers by the class they were created with, and `["exit_classes"]` by the class they left with. The cards by class at creation include the reviewed ones: W = 1.67 + 3.33 + 0.05 × 1/(0.5 − 0.02) = **5.10**. The reviews at exit took 1.67 + 2.08 + 3.33 = **7.08**, and the cards that stayed cards **5.00**.

`network_times()` gives the individual times, with the same two filters:

```python
reviews = qs.network_times(warmup=2_000, exit_class="review")["W"]
cards = qs.network_times(warmup=2_000, customer_class="card")["W"]
print(len(reviews), "reviews among", len(cards), "cards; the longest review took", round(max(reviews), 1))
```

```text
2004 reviews among 39249 cards; the longest review took 41.2
```

With `replicate()` (chapter 5), the network results come with confidence intervals for each class, at creation and at exit; `to_rows()` names them `"(network)/card"` and `"(network)/exit:review"`.

## Drawing the class networks

`draw_network()` prints a [Mermaid](https://mermaid.js.org/) diagram. Given the `QueueSystem`, it draws the links of every class, each labelled with the classes that use it (`customer_class="review"` draws one class):

```python
from pyqsys.utilities.pqs_mermaind_diagram import draw_network

draw_network(qs)
```

```mermaid
flowchart LR
	N0(cards) -->|card| N1(FRAUD)
	N1(FRAUD) -->|card| N2(SW)
	N2(SW) -->|card| N3(LEDGER)
	N3(LEDGER) -->|card, review, transfer| End0( )
	N2(SW) -->|review| N4(MANUAL)
	N4(MANUAL) -->|review| N3(LEDGER)
	N5(transfers) -->|transfer| N6(AML)
	N6(AML) -->|transfer| N3(LEDGER)
```

Rejections are drawn as dotted arrows, and a flow splitter's arrows carry their probability.

## Visiting a station twice: stage classes

A class network gives each station one destination per class, so a fixed route that visits Q1, then Q3, then Q1 again, then leaves, cannot be written in one class network: Q1 would need two destinations. It is written with **stage classes**: B1 for the first pass, B2 for the second, and a switch that turns every B1 into a B2:

```python
qs = QueueSystem()
q1 = Queue("Q1", distribution_param={"scale": 0.5, "seed": 1}, stat_indicator=True)
q3 = Queue("Q3", distribution_param={"scale": 0.5, "seed": 2}, stat_indicator=True)
qs.add_queue(q1)
qs.add_queue(q3)
back = ClassSwitch("BACK", {"B1": {"B2": 1.0}})

b1 = ClassNetwork("B1")                        # first visit: Q1, then Q3
b1.add_generator(Generator("G", distribution_param={"scale": 4, "seed": 3}, customer_class="B1"), q1)
b1.add_queue(q1, q3)
b1.add_queue(q3, back)
b1.add_class_switch(back, None)                # not used: every B1 becomes a B2

b2 = ClassNetwork("B2")                        # second visit: Q1, then out
b2.add_class_switch(back, q1)
b2.add_queue(q1, None)

qs.add_routes(b1)
qs.add_routes(b2)
qs.run(until=20_000)
s = qs.summary(warmup=500)
print("Q1 throughput =", round(s["Q1"]["throughput"], 3), " Q3 throughput =", round(s["Q3"]["throughput"], 3))
print("exit classes:", list(qs.network_summary(warmup=500)["exit_classes"]))
```

```text
Q1 throughput = 0.506  Q3 throughput = 0.253
exit classes: ['B2']
```

Every customer visits Q1 twice, so Q1 handles twice the arrival rate of 0.25.

## In a `.pqs` file

The stations are declared as usual and listed in `<Network>`, without destinations. Each class network is a `<Network%"card">` section, with the same syntax as `<Network>`:

```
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

`ClassSwitch` is a node type like the others. The details, and a complete model, are in [chapter 6, section 3.5](6_pqs_format.md#class-networks).

## Limits

- Class networks run in open networks (`run()`); closed networks (`run_CQN()`) don't support them yet.
- A station has one service law for every class: service times per class at a shared station are not supported yet.
- A sub-network can be a node of a class network, but the links inside a sub-network are the same for every class (its inner flow splitters can still route by class).

The design, with the alternatives considered, is in [`Documentation/design/design_class_networks.md`](../Documentation/design/design_class_networks.md).
