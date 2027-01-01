# PyQSys overview
- [PyQSys overview](#pyqsys-overview)
  - [PyQSys components](#pyqsys-components)
    - [Core components](#core-components)
    - [Node components](#node-components)
    - [Tools and extensions](#tools-and-extensions)
    - [Examples](#examples)
  - [PyQSys event management](#pyqsys-event-management)
    - [General case](#general-case)
    - [Special case of the sub-network](#special-case-of-the-sub-network)
    - [Event structure](#event-structure)

## PyQSys components
As shown below, PyQSys components fall into four groups.

![PyQSys architecture](./Images/components.png)

Every class below can be imported from the package: `from pyqsys import QueueSystem, Queue, ...`.

### Core components

They are the execution environment of every model. Some of them are not called directly in normal use.

* **QueueSystem**: the main class. It holds the network and the scheduler, runs the simulation (`run()`, `run_CQN()` for closed networks), loads `.pqs` models, and gives the results (`summary()`). It can also call your functions after each event (`add_listener()`).
* **Scheduler**: keeps the pending events in time order, in a binary heap, and gives the next event to handle.
* **QueueNetwork**: keeps the nodes of the network and where each one sends its customers. It moves a customer to its next node, or out of the system, when it leaves a node.
* **Discipline**: the service disciplines (`FIFO`, `FILO`, `SIRO`, `SPT`, `BIFS`, `PRIO`, `PRIO_PREEMPTIVE`, `PS`).
* **Distribution**: the laws of inter-arrival and service times (`M`, `Ek`, `G`, `D`, `U`, `H2`, `Empirical`), and their random number generators.

### Node components

They are the building blocks of a network. They all derive from the class `Node`.

* **Generator**: creates customers (or jobs) with a given distribution of inter-arrival times, and sends them into the network. A network can have several generators. It can give its customers a class and a priority ([chapter 7](7_classes_and_priorities.md)).

  > *Exception*: a closed network keeps the same customers all the time, so it has no generator.

* **Queue**: a queue with a waiting room (unlimited, limited or none), one or more servers, a service discipline and a service-time distribution.

  > *Exception*: processor sharing has its own queue type, `PSQueue`.

* **PSQueue**: a processor-sharing (time-sharing) queue. The customers in service share the server, in small time slices (quanta).
* **FlowSplitter**: sends each incoming customer to one of several nodes, chosen at random with the given probabilities (they must add up to 1), possibly different for each customer class.
* **Router**: sends each incoming customer to one of several queues, chosen from the state of the network: the shortest queue, each in turn, an idle queue, or the shorter of d drawn at random ([chapter 10](10_routing_and_blocking.md)).
* **MultiQueue**: several waiting lines served by a shared pool of servers, with routing to the lines, a service law per server, capacities, servers fixed to lines or reserved for priorities, preemption and jockeying ([chapter 12](12_multi_queue.md)).
* **SectionEdge**: measures one part ("section") of the network, between a start and an end: the number of customers inside it and the time they spend in it.
* **SubNetwork**: a network of nodes used as one node (a "station") of a larger network. It contains queues and routing nodes, not generators: a station receives its customers from the network around it.

### Tools and extensions

* **Statistics** (`pyqsys.statistics`): independent replications and batch means, with confidence intervals ([chapter 5](5_statistics.md)).
* **Plots and CSV** (`pyqsys.plot`): `plot_running_averages()` and `plot_compare()` (averages over time), `plot_time_distribution()` and `plot_number_distribution()` (distributions, percentiles, service level), `save_csv()` (the recorded tables) and `save_summary_csv()` (the results of every node).
* **The `.pqs` format**: a model can be written as text and loaded with `qs.load_file()` or `qs.load_string()` ([chapter 6](6_pqs_format.md)). For example:

```text
<My_section@SectionEdge>:
    id: 0
    name: "SECTION_1"
    stat_indicator: True

<My_generator@Generator>:
    id: 1
    name: "GEN1"
    generation_process: "M"
    distribution_param: { "scale": 1/2, "seed": 12347 }

<My_queue@Queue>:
    id: 2
    name: "QUEUE1"
    server_capacity: 1
    service_process: "M"
    distribution_param: { "scale": 1/4, "seed": 23456 }
    service_discipline: "FIFO"
    stat_indicator: True

<Network>:
    My_queue:
        destination: 0
    My_section:
        destination: 2, None
    My_generator:
        destination: 0
```

  The same model in Python:

```python
from pyqsys import QueueSystem, Generator, Queue, SectionEdge, Distribution

lambda_rate, mu_rate = 2, 4
qs = QueueSystem()

section = SectionEdge("SECTION_1", stat_indicator=True)
source = Generator("GEN1", Distribution.M,
                   distribution_param={"scale": 1 / lambda_rate, "seed": 12347})
q1 = Queue("QUEUE1", server_capacity=1, service_process=Distribution.M,
           distribution_param={"scale": 1 / mu_rate, "seed": 23456},
           stat_indicator=True)

qs.add_queue(q1, section)                 # after q1, customers reach the end of the section
qs.add_section_edge(section, [q1, None])  # the section starts at q1; after it, customers leave
qs.add_generator(source, section)         # customers enter the section first
```

* **Mermaid diagrams**: `draw_network()` prints a [Mermaid](https://mermaid.js.org/) diagram of a network, which GitHub displays in Markdown files:

```python
from pyqsys.utilities.pqs_mermaind_diagram import draw_network

draw_network(qs.queue_network.queue_network)
```

```mermaid
flowchart LR
	Node_0(GEN1)--> Node_1(SECTION_1)
	Node_1(SECTION_1)--> Node_2(QUEUE1)
	Node_2(QUEUE1)--> Node_3(SECTION_1 End)
	Node_3(SECTION_1 End)--> End( )
```

A larger example, the Jackson network of [chapter 4](4_advanced%20samples.md#jackson-network):

![PyQSys diagram](./Images/mermaind_graph.png)

### Examples

The folder [`examples/`](../examples/README.md) holds 16 runnable scripts, from an M/M/1 queue to closed networks, confidence intervals and waiting-time distributions. [`Test_pqs_files/`](../Test_pqs_files) holds example `.pqs` models.

## PyQSys event management

PyQSys is a discrete-event simulator: everything happens through events. You do not handle events yourself in normal use, but you need to know them to add new node types, or to follow a simulation with `add_listener()` ([chapter 8](8_live_callbacks.md)).

> Note:
> There is only one **scheduler** in a simulation, even when the network contains sub-networks.

### General case

The diagram below shows how the **QueueSystem** and the nodes interact.

![PyQSys event management](./Images/events.png)

* The **QueueSystem** takes the next event from the scheduler and calls the method of the node concerned (`event_enter()`, `event_start()`, `event_end()`, ...).
* A customer arriving at a node is an **EVENT_ENTER_QUEUE** event.
* While the customer is in a queue, the queue schedules further events:
  - **EVENT_START_PROC**: the customer's service starts;
  - **EVENT_END_PROC**: its service ends;
  - **EVENT_REJECT_ENTER**: there was no place left in the waiting room;
  - **EVENT_QUANTUM_END**: a processor-sharing time slice ends;
  - **EVENT_RENEGE**: a waiting customer's patience runs out ([chapter 9](9_impatience_and_arrival_rates.md)).
* A queue with unreliable servers or vacations also schedules events of its servers, without a customer: **EVENT_BREAKDOWN**, **EVENT_REPAIR** and **EVENT_VACATION_END** ([chapter 11](11_breakdowns_vacations_batches.md)).
* A generator schedules its next **EVENT_GENERATE** each time it creates a customer (or a batch of customers).
* When a customer leaves a node, the node calls **send_to_next**, a function given by the network. The network looks up the node's destination and schedules an **EVENT_ENTER_QUEUE** for it, or lets the customer leave the system.

### Special case of the sub-network

The diagram below shows how events go through a sub-network:

![PyQSys event management in a sub-network](./Images/events_subnetwork.png)

* The **QueueSystem** treats the sub-network as an ordinary node.
* A sub-network handles two types of events:
  - **EVENT_ENTER_QUEUE**: a customer enters the sub-network. It goes to the first node added to it.
  - **EVENT_DISPATCH_SUB_NT**: wraps every event of the nodes inside the sub-network.
* When a node inside schedules an event, the sub-network wraps it in an **EVENT_DISPATCH_SUB_NT** addressed to itself and gives it to the scheduler. When that event comes, it hands the original event to the inner node.
* The nodes and routing inside the sub-network are kept by an inner **QueueNetwork**, the same class as the main network. A customer with no destination left inside leaves the sub-network and continues in the parent network.

### Event structure

An event has five fields:

![PyQSys event structure](./Images/event_structure.png)

  - **time**: the simulated time of the event.
  - **type**: the event type. The table shows which events each node type handles.

| Node type | GENERATE | ENTER | START | QUANTUM | DISPATCH | END | REJECT |
| ------- | :------: | :-------: | :-------: | :------: |  :------: |:------: | :------: |
| Generator | X | | | | | | |
| Queue | | X | X | | | X | X (and RENEGE) |
| PSQueue | | X | X | X | | X | X |
| SectionEdge | | X | | | | | |
| FlowSplitter | | X | | | | | |
| Router | | X | | | | | |
| SubNetwork | | X | | | X | | |

  - **customer**: the customer concerned (none for EVENT_GENERATE).
  - **queue**: the node that will handle the event.
  - **additional_data**: extra information. For a sub-network, it holds the original event type and the inner node.

The figure below shows how an event is wrapped when it goes through a sub-network:

![PyQSys event in a sub-network](./Images/event_structure_subnetwork.png)

Besides the scheduled events, each customer keeps a log of what happened to it (`customer.events`), with entries such as `EVENT_ENTER_QUEUE`, `EVENT_START_PROC`, `EVENT_END_PROC`, `EVENT_REJECT`, `EVENT_PREEMPT` (interrupted by a higher priority), `EVENT_BALK` (refused to join), `EVENT_RENEGE` (gave up waiting), `EVENT_ROUTE` (through a flow splitter or a router), `EVENT_BLOCKED` (finished, but the next queue is full), `EVENT_INTERRUPTED` (its server broke down), `EVENT_ENTER_SUB_NT` and `EVENT_EXIT_SUB_NT`.
