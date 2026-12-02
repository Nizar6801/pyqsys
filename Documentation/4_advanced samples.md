# Queueing networks

This chapter shows how to build networks of queues with PyQSys. Each section ends with the value given by queueing theory.

- [Queueing networks](#queueing-networks)
  - [Tandem queues](#tandem-queues)
    - [Step 1 -- Create the model](#step-1----create-the-model)
    - [Step 2 -- Run the simulation](#step-2----run-the-simulation)
    - [Step 3 -- Analyse the results](#step-3----analyse-the-results)
  - [Flow splitter](#flow-splitter)
  - [Jackson network](#jackson-network)
  - [Closed queueing network](#closed-queueing-network)
  - [Sub-networks (stations)](#sub-networks-stations)


## Tandem queues
Let's simulate five identical M/M/1 queues in tandem: a customer goes through all of them, one after the other.

```mermaid
flowchart LR
        Node_0(GEN1)--> Node_1(SECTION_1)
        Node_1(SECTION_1)--> Node_2(QUEUE_0)
        Node_2(QUEUE_0)--> Node_3(QUEUE_1)
        Node_3(QUEUE_1)--> Node_4(QUEUE_2)
        Node_4(QUEUE_2)--> Node_5(QUEUE_3)
        Node_5(QUEUE_3)--> Node_6(QUEUE_4)
        Node_6(QUEUE_4)--> Node_7(SECTION_1 End)
        Node_7(SECTION_1 End)--> End( )
```

The five queues are enclosed by *SECTION_1* and *SECTION_1 End*. These are the two ends of one `SectionEdge`, which measures the part of the network between them.

### Step 1 -- Create the model

* A **QueueSystem** and a **Generator** (Poisson arrivals at rate λ):

```python
from pyqsys import QueueSystem, Generator, Queue, SectionEdge, Distribution

lambda_rate, mu_rate = 2, 4

qs = QueueSystem()
source = Generator("GEN1", Distribution.M,
                   distribution_param={"scale": 1 / lambda_rate, "seed": 12347})
```

* A network section:

```python
section = SectionEdge("SECTION_1", stat_indicator=True)
```

> Note:
> * The name, **SECTION_1**, identifies this part of the network in the results.
> * With `stat_indicator=True`, the section collects statistics: the number of customers inside it, and the time they spend in it.

* The five queues:

```python
queues = [Queue("QUEUE_%d" % i,
                server_capacity=1,
                service_process=Distribution.M,
                distribution_param={"scale": 1 / mu_rate, "seed": 100 + i})
          for i in range(5)]
```

> Note:
> * Each queue has its own seed, so their service times are independent, and the run is reproducible.
> * `stat_indicator` is left at its default, `False`: these queues do not collect statistics. Only the section does.

* Finally, we add the nodes, from the last to the first, so that each destination exists when it is used:

```python
qs.add_queue(queues[-1], section)                   # after the last queue: the end of the section
for i in range(len(queues) - 2, -1, -1):
    qs.add_queue(queues[i], queues[i + 1])          # each queue sends its customers to the next one
qs.add_section_edge(section, [queues[0], None])
qs.add_generator(source, section)
```

`add_section_edge()` takes the section and a list of two nodes:
* the first node inside the section;
* the node that receives the customers when they leave the section, or `None` when they leave the system, as here.

### Step 2 -- Run the simulation

```python
qs.run(until=10_000)
```

### Step 3 -- Analyse the results

The section reports the time spent between its two ends, and the number of customers inside:

```python
s = qs.summary(warmup=100)["SECTION_1"]
print("time in the section W =", round(s["W"], 3), " (theory 2.5: five M/M/1 queues of 0.5)")
print("customers inside    L =", round(s["L"], 3), " (theory 5.0)")
```

By Burke's theorem, the customers leaving an M/M/1 queue form a Poisson process again. Each of the five queues therefore behaves as an M/M/1 queue with W = 0.5.

`get_metrics("Full")` on a section returns two tables:

* the number of customers, one row per event:

  | Column | `"Basic"` | `"Full"` |
  | -----| :---: | :---: |
  |Time | X | X |
  |Delta-time | X | X |
  |customers in system | X | X |
  |Average customer number in system |  | X |

* the times, one row per customer leaving the section:

  | Column | `"Basic"` | `"Full"` |
  | -----| :---: | :---: |
  |Time| X | X |
  |Time in system| X | X |
  |Mean time in system| | X |

```python
from pyqsys.plot import plot_running_averages

plot_running_averages(section, "Five M/M/1 queues in tandem")   # add show=True to open the window
```

![](./Images/tendem_queues_figure1.png)

## Flow splitter

A queue has one destination. To send the customers leaving a node to several nodes, chosen at random, use a **FlowSplitter**:
  * each destination has a probability;
  * each customer goes to one destination, drawn with these probabilities;
  * the probabilities must add up to 1, and there must be one destination per probability.

The model:

```mermaid
flowchart LR
        Node_0(GEN1)--> Node_1(SECTION_1)
        Node_1(SECTION_1)--> Node_2(split)
        Node_2(split)--0.5--> Node_3(QUEUE1)
        Node_3(QUEUE1)--> Node_6(SECTION_1 End)
        Node_2(split)--0.5--> Node_5(QUEUE2)
        Node_5(QUEUE2)--> Node_6(SECTION_1 End)
        Node_6(SECTION_1 End)--> End( )
```

```python
from pyqsys import QueueSystem, Generator, Queue, FlowSplitter, SectionEdge

qs = QueueSystem()
section = SectionEdge("SECTION_1", stat_indicator=True)
q1 = Queue("QUEUE1", distribution_param={"scale": 1 / 4, "seed": 23456}, stat_indicator=True)
q2 = Queue("QUEUE2", distribution_param={"scale": 1 / 4, "seed": 54867}, stat_indicator=True)
split = FlowSplitter("split", [0.5, 0.5], seed=7)

qs.add_queue(q1, section)
qs.add_queue(q2, section)
qs.add_flow_splitter(split, [q1, q2])          # one destination per probability, in order
qs.add_section_edge(section, [split, None])
qs.add_generator(Generator("GEN1", distribution_param={"scale": 1 / 2, "seed": 12347}), section)

qs.run(until=10_000)
s = qs.summary(warmup=100)
print("time in the section =", round(s["SECTION_1"]["W"], 3), " (theory 0.333)")
print("QUEUE1 throughput   =", round(s["QUEUE1"]["throughput"], 3), " (theory 1.0)")
```

> Notes:
> * `FlowSplitter(name, probabilities, seed=...)`: the seed makes the random routing reproducible.
> * `add_flow_splitter(splitter, destinations)` takes the destination nodes in the same order as the probabilities. They must already be added to the system.

Each queue receives half of the customers (λ = 1) and behaves as an M/M/1 queue with W = 1/(4 − 1) = 0.333.

![](./Images/flow_dispatcher_figure1.png)

## Jackson network
As defined in [Wikipedia](https://en.wikipedia.org/wiki/Jackson_network):

> A Jackson network consists of a number of nodes, where each node represents a queue in which the service rate can be both node-dependent (different nodes have different service rates) and state-dependent (service rates change depending on queue lengths). Jobs travel among the nodes following a fixed routing matrix. All jobs at each node belong to a single "class" and jobs follow the same service-time distribution and the same routing mechanism. Consequently, there is no notion of priority in serving the jobs: all jobs at each node are served on a first-come, first-served basis.

Let's simulate this Jackson network:

```mermaid
flowchart LR
        Node_0(GEN1)--0.125--> Node_1(QUEUE1)
        Node_1(QUEUE1) --0.1--> Node_5( )
        Node_2(QUEUE2) --0.6--> Node_6( )
        Node_1(QUEUE1) --0.6--> Node_2(QUEUE2)
        Node_2(QUEUE2) --0.3--> Node_3(QUEUE3)
        Node_3(QUEUE3) --0.2--> Node_4( )
        Node_0(GEN1)--0.5  --> Node_2(QUEUE2)
        Node_0(GEN1)--0.375--> Node_3(QUEUE3)
        Node_2(QUEUE2) --0.1--> Node_1(QUEUE1)
        Node_3(QUEUE3) --0.4--> Node_2(QUEUE2)
        Node_1(QUEUE1) --0.3--> Node_3(QUEUE3 )
        Node_3(QUEUE3) --0.4--> Node_1(QUEUE1)
```

A queue has a single destination, so each branching point is a flow splitter. A section around the network measures the time customers spend in it. In PyQSys:

```mermaid
flowchart LR
        Node_0(GEN1)--> Node_1(SECTION_1)
        Node_1(SECTION_1)--> Node_2(split0)
        Node_2(split0)--0.125--> Node_3(QUEUE1)
        Node_3(QUEUE1)--> Node_4(split1)
        Node_4(split1)--0.6--> Node_5(QUEUE2)
        Node_5(QUEUE2)--> Node_6(split2)
        Node_6(split2)--0.1--> Node_3(QUEUE1)
        Node_6(split2)--0.3--> Node_8(QUEUE3)
        Node_8(QUEUE3)--> Node_9(split3)
        Node_9(split3)--0.4--> Node_3(QUEUE1)
        Node_9(split3)--0.4--> Node_5(QUEUE2)
        Node_9(split3)--0.2--> Node_17(SECTION_1 End)
        Node_6(split2)--0.6--> Node_17(SECTION_1 End)
        Node_4(split1)--0.3--> Node_8(QUEUE3)
        Node_4(split1)--0.1--> Node_17(SECTION_1 End)
        Node_2(split0)--0.5--> Node_5(QUEUE2)
        Node_2(split0)--0.375--> Node_8(QUEUE3)
        Node_17(SECTION_1 End)--> End( )
```

* The system, the generator and the section:

```python
from pyqsys import QueueSystem, Generator, Queue, FlowSplitter, SectionEdge

qs = QueueSystem()
source = Generator("GEN1", distribution_param={"scale": 1 / 2, "seed": 12347})
section = SectionEdge("SECTION_1", stat_indicator=True)
```

* The three queues. `QUEUE2` has two servers:

```python
q1 = Queue("QUEUE1", server_capacity=1, distribution_param={"scale": 1 / 10, "seed": 23456},
           stat_indicator=True)
q2 = Queue("QUEUE2", server_capacity=2, distribution_param={"scale": 1 / 10, "seed": 32417},
           stat_indicator=True)
q3 = Queue("QUEUE3", server_capacity=1, distribution_param={"scale": 1 / 10, "seed": 65489},
           stat_indicator=True)
```

* The flow splitters: `split0` spreads the arrivals over the three queues, and `split1`, `split2`, `split3` route the customers leaving each queue. Their last destination is the end of the section, where customers leave the network:

```python
split0 = FlowSplitter("split0", [1/8, 4/8, 3/8], seed=1)
split1 = FlowSplitter("split1", [0.6, 0.3, 0.1], seed=2)   # to QUEUE2, QUEUE3, out
split2 = FlowSplitter("split2", [0.1, 0.3, 0.6], seed=3)   # to QUEUE1, QUEUE3, out
split3 = FlowSplitter("split3", [0.4, 0.4, 0.2], seed=4)   # to QUEUE1, QUEUE2, out
```

* The nodes. A flow splitter or a section must come after its destinations:

```python
qs.add_queue(q1, split1)
qs.add_queue(q2, split2)
qs.add_queue(q3, split3)
qs.add_flow_splitter(split0, [q1, q2, q3])
qs.add_section_edge(section, [split0, None])
qs.add_flow_splitter(split1, [q2, q3, section])
qs.add_flow_splitter(split2, [q1, q3, section])
qs.add_flow_splitter(split3, [q1, q2, section])
qs.add_generator(source, section)
```

* The run and the results:

```python
qs.run(until=20_000)
s = qs.summary(warmup=100)
print("time in the network =", round(s["SECTION_1"]["W"], 3), " (theory 0.314)")
for name, rate in (("QUEUE1", 1.25), ("QUEUE2", 2.5), ("QUEUE3", 1.875)):
    print(name, "arrival rate =", round(s[name]["throughput"], 3), " (theory %s)" % rate)
```

Jackson's theorem gives the theory values. Each queue receives the external arrivals plus the customers routed back to it: λ = γ + λP gives the rates 1.25, 2.5 and 1.875. Each queue then behaves as an independent M/M/1 queue (M/M/2 for `QUEUE2`) with that rate.

![](./Images/jakson_qnt.png)

## Closed queueing network

A closed queueing network, also known as a Gordon–Newell network, differs from a Jackson network:

* **No entry or exit**: customers neither enter nor leave during the simulation.
* **Initial placement**: a fixed number of customers start in the network, each in a queue chosen at random.
* **Customer movement**: after its service, a customer moves to another queue, chosen with the routing probabilities.
* **No generator**: since nobody arrives, the network has no generator.

Let's simulate this network:

```mermaid
flowchart LR
        Node_0(split1)--0.6--> Node_1(QUEUE2)
        Node_1(QUEUE2)--> Node_2(split2)
        Node_2(split2)--0.4--> Node_3(QUEUE1)
        Node_3(QUEUE1)--> Node_0(split1)
        Node_2(split2)--0.6--> Node_5(QUEUE3)
        Node_5(QUEUE3)--> Node_6(split3)
        Node_6(split3)--0.5--> Node_3(QUEUE1)
        Node_6(split3)--0.5--> Node_1(QUEUE2)
        Node_0(split1)--0.4--> Node_5(QUEUE3)
```

```python
from pyqsys import QueueSystem, Queue, FlowSplitter

qs = QueueSystem(seed=1)          # seeds the initial placement of the customers

queues = [Queue("QUEUE%d" % (i + 1), distribution_param={"scale": 1 / 10, "seed": seed},
                stat_indicator=True)
          for i, seed in enumerate((23456, 32417, 65489))]
q1, q2, q3 = queues
split1 = FlowSplitter("split1", [0.6, 0.4], seed=11)     # to QUEUE2, QUEUE3
split2 = FlowSplitter("split2", [0.4, 0.6], seed=12)     # to QUEUE1, QUEUE3
split3 = FlowSplitter("split3", [0.5, 0.5], seed=13)     # to QUEUE1, QUEUE2

qs.add_queue(q1, split1)
qs.add_queue(q2, split2)
qs.add_queue(q3, split3)
qs.add_flow_splitter(split1, [q2, q3])
qs.add_flow_splitter(split2, [q1, q3])
qs.add_flow_splitter(split3, [q1, q2])
```

A closed network runs with `run_CQN()`:

```python
qs.run_CQN(100, 2500)             # 100 customers, 2500 units of time
```

`run_CQN()` takes:
* the number of customers in the network;
* the simulated time to run.

Each customer starts in a queue chosen at random among all the queues (and sub-networks). The optional `start_nodes=[...]` chooses where they start.

What matters in a closed network is how the customers spread over the queues once the system has settled:

```python
s = qs.summary(warmup=200)
for name, L, X in (("QUEUE1", 6.96, 8.746), ("QUEUE2", 74.84, 9.995), ("QUEUE3", 18.2, 9.496)):
    print(name, "L =", round(s[name]["L"], 1), "(theory %s)" % L,
          "  throughput =", round(s[name]["throughput"], 2), "(theory %s)" % X)
```

The theory values come from Mean Value Analysis. `QUEUE2` receives the most traffic: it is the bottleneck, it works almost all the time (throughput close to its service rate, 10), and three quarters of the customers wait in it.

The throughputs are close to theory, but the queue lengths can be noticeably off, for example about 15 for `QUEUE3` against 18.2. With 100 customers and a saturated bottleneck, the customers shift between the queues very slowly, so 2,500 units of time hold only a few independent "swings". Batch means ([chapter 5](5_statistics.md)) show how imprecise a single number is here:

```python
from pyqsys import batch_means

L3 = batch_means(q3, batches=10, warmup=200, end_time=qs.end_time)["L"]
print("QUEUE3 L = %.1f ± %.1f" % (L3.mean, L3.half_width))    # about 15.5 ± 6.1: 18.2 is inside
```

A run of 20,000 units gives 17.9 ± 2.2.

```python
from pyqsys.plot import plot_compare

plot_compare([q1, q2, q3], "Closed queueing network")     # add show=True to open the window
```

![](./Images/closed_qnt.png)

## Sub-networks (stations)

A **SubNetwork** groups several nodes into one node of a larger network: a "station". The same station design can be used several times.

To define a station type, create a class derived from `SubNetwork`. In `__init__`, create its nodes and add them to the station, with the same methods as for a network: `add_queue()`, `add_flow_splitter()`, `add_section_edge()`.

* A customer entering the station goes to the **first node added** to it.
* A customer leaving the last node (no destination) leaves the station, and continues in the parent network.

```python
from pyqsys import QueueSystem, Generator, Queue, SubNetwork


class Station(SubNetwork):
    """A station with one M/M/1 queue."""

    def __init__(self, name, mu_rate=4, seed=None):
        super().__init__(name)
        self.q1 = Queue("QUEUE1",
                        distribution_param={"scale": 1 / mu_rate, "seed": seed},
                        stat_indicator=True)
        self.add_queue(self.q1)              # no destination: customers leave the station
```

To add a station to a network, use `add_sub_network()`. It takes the station and its destination; leave the destination out when it is the last node:

```python
qs = QueueSystem()
source = Generator("GEN1", distribution_param={"scale": 1 / 2, "seed": 12347})

station1 = Station("station1", seed=1)
station2 = Station("station2", seed=2)
station3 = Station("station3", seed=3)

qs.add_sub_network(station3)                 # the last station: customers then leave
qs.add_sub_network(station2, station3)
qs.add_sub_network(station1, station2)
qs.add_generator(source, station1)

qs.run(until=20_000)
```

The nodes inside the stations appear in `summary()` as `"station/node"`:

```python
s = qs.summary(warmup=100)
for name in ("station1/QUEUE1", "station2/QUEUE1", "station3/QUEUE1"):
    print(name, "W =", round(s[name]["W"], 3), " (theory 0.5)")
```

> Notes:
> * To measure a whole station rather than each node, put its nodes inside a `SectionEdge`.
> * A station can hold queues, processor-sharing queues, flow splitters and sections.
> * In a `.pqs` file, a station type is declared with `<Station@@SubNetwork>` ([chapter 6](6_pqs_format.md#33-sub-network-classes-namesubnetwork)).

![](./Images/sub_network.png)
