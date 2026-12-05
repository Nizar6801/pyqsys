# PyQSys simulation step by step

Let's see how to simulate various queueing systems with PyQSys. Each section ends with the value given by queueing theory, to compare with the simulation.

- [PyQSys simulation step by step](#pyqsys-simulation-step-by-step)
  - [M/M/1 queue](#mm1-queue)
    - [Step 1 -- Create the model](#step-1----create-the-model)
    - [Step 2 -- Run the simulation](#step-2----run-the-simulation)
    - [Step 3 -- Analyse the results](#step-3----analyse-the-results)
  - [M/E2/1 queue (Erlang service)](#me21-queue-erlang-service)
  - [M/M/c queue (several servers)](#mmc-queue-several-servers)
  - [M/M/1/K queue (limited waiting room)](#mm1k-queue-limited-waiting-room)
  - [Processor-sharing queue](#processor-sharing-queue)


## M/M/1 queue
In Kendall's notation, this system is **M/M/1/∞/∞/FIFO**. Each part of the notation describes one characteristic of the system:

|Parameter|Description|Value|Meaning|
|---|---|:---|:---|
|A|The arrival process|M|Poisson process|
|S|The service time distribution|M|Exponential (Markovian)|
|c|The number of servers|1|One server|
|K|The capacity of the system|∞ (default)|Unlimited|
|N|The calling population|∞ (default)|Unlimited|
|D|The queue's discipline|FIFO (default)|First in, first out|

The model:

```mermaid
flowchart LR
    A(Generator) --> B(Queue)
    B --> C( )
```

### Step 1 -- Create the model

* We start with a **QueueSystem**.

```python
from pyqsys import QueueSystem, Generator, Queue, Distribution, Discipline

qs = QueueSystem()
```

* Next, a **Generator** creates the customers, with Poisson arrivals at rate λ.

```python
lambda_rate = 2

source = Generator("GEN1", Distribution.M,
                   distribution_param={"scale": 1 / lambda_rate, "seed": 12347})
```

> Notes:
> The keys of `distribution_param` depend on the distribution. For Poisson arrivals (`Distribution.M`, exponential times between arrivals):
> * **scale** is the mean time between two arrivals: 1/λ, where λ is the arrival rate.
> * **seed** (optional) makes the run reproducible: with the same seed, the same sequence of times is drawn at each run.
>
> The other distributions and their parameters are listed in [chapter 6, section 3.4](6_pqs_format.md#34-distributions-and-their-parameters).

* Then a **Queue** with:
  * a waiting room with unlimited places,
  * a single server,
  * exponential service times with rate μ.

```python
mu_rate = 4

q1 = Queue("QUEUE1",
           server_capacity=1,
           waiting_room_capacity=None,
           service_process=Distribution.M,
           distribution_param={"scale": 1 / mu_rate, "seed": 23456},
           service_discipline=Discipline.FIFO,
           stat_indicator=True)
```

All the parameters of Kendall's notation appear here, except the population N, which is always infinite for an open network.

> Note:
> `waiting_room_capacity` is the number of customers that can wait while every server is busy:
> * `None` (the default): unlimited;
> * `0`: no waiting room. A customer who finds every server busy is rejected (loss system, M/M/c/c);
> * `n`: at most `n` customers wait. The next ones are rejected.
>
> Before version 0.1.0, `0` meant unlimited. Models that wrote `0` for an unlimited waiting room must now use `None`, or leave the parameter out.

When `stat_indicator` is `True`, the queue collects statistics during the run: `summary()` and `get_metrics()` read them.

* Finally, we add the nodes to the system. This also defines the links between them.

```python
qs.add_queue(q1)                 # no destination: customers leave the system after q1
qs.add_generator(source, q1)     # the generator sends its customers to q1
```

`add_generator()` takes the generator and the node that receives its customers. `add_queue()` takes the queue and the node that receives the customers it has served. That second argument is left out here, because `q1` is the last node.

### Step 2 -- Run the simulation

```python
qs.run(until=20_000)             # simulate 20,000 units of time
```

`run(until=t)` stops at the simulated time `t`. `run(customer_number=n)` stops after `n` customers have been created. Give at least one of them: there is no default length. With `drain=True`, the run creates no more customers at the limit, but lets those in the system finish ([chapter 5](5_statistics.md)).

### Step 3 -- Analyse the results

`summary()` gives the performance measures of every node that collects statistics. `warmup` ignores the start of the run, when the system is still empty:

```python
s = qs.summary(warmup=100)["QUEUE1"]
print("L  =", round(s["L"], 3), " (theory 1.0)")        # mean number in the system
print("Lq =", round(s["Lq"], 3), " (theory 0.5)")       # mean number waiting
print("W  =", round(s["W"], 3), " (theory 0.5)")        # mean time in the system
print("Wq =", round(s["Wq"], 3), " (theory 0.25)")      # mean waiting time
print("utilisation =", round(s["utilization"], 3), " (theory 0.5)")
```

`summary()` also gives the throughput, the blocking probability, counts of arrivals and departures, and the spread of the times: percentiles (`W_p90`, `Wq_p95`, ...), maximum, standard deviation, the probability of waiting and the service level. To know how precise these values are, use replications or batch means ([chapter 5](5_statistics.md)).

The detailed history is available too. `get_metrics("Full")` returns two tables. The first row of each holds the column names, and each following row is one event:

* the number of customers, one row per event:

  | Column | `"Basic"` | `"Full"` |
  | -----| :---: | :---: |
  |Time | X | X |
  |Delta-time | X | X |
  |customers in queue| X | X |
  |customers in service |  X | X |
  |customers in system | X | X |
  |customers rejected | X | X |
  |Average customer number in system |  | X |
  |Average customer number in queue | | X |

* the times, one row per departing customer:

  | Column | `"Basic"` | `"Full"` |
  | -----| :---: | :---: |
  |Time| X | X |
  |Waiting time| X | X |
  |Service time| X | X |
  |Total time| X | X |
  |Mean time in system| | X |
  |Mean time in queue| | X |

```python
numbers, times = q1.get_metrics("Full")
print(numbers[0])        # the column names
print(len(times) - 1, "customers left the queue")
```

`pyqsys.plot` draws the running averages, and saves the tables as CSV files:

```python
from pyqsys.plot import plot_running_averages, save_csv

plot_running_averages(q1, "M/M/1 queue")    # add show=True to open the window
save_csv(q1, "Data/mm1")                    # Data/mm1_metrics.csv, Data/mm1_metrics_time.csv
```

![](./Images/introduction_fing1.png)

The distributions have their own plots, `plot_time_distribution()` and `plot_number_distribution()`, and `save_summary_csv()` saves the results of every node as one table ([chapter 5, section 1.1](5_statistics.md#11-beyond-the-averages-spread-service-level-distributions)).

![](./Images/MM1_customer_number.png)

![](./Images/MM1_times.png)

## M/E2/1 queue (Erlang service)

The same system, with service times following an *Erlang* distribution instead of an exponential one:

```python
from pyqsys import QueueSystem, Generator, Queue, Distribution

mu_rate, k = 4, 2

qs = QueueSystem()
q1 = Queue("QUEUE1",
           service_process=Distribution.Ek,
           distribution_param={"scale": 1 / (k * mu_rate), "shape": k, "seed": 23456},
           stat_indicator=True)
qs.add_queue(q1)
qs.add_generator(Generator("GEN1", Distribution.M,
                           distribution_param={"scale": 1 / 2, "seed": 12347}), q1)
qs.run(until=20_000)
s = qs.summary(warmup=100)["QUEUE1"]
print("W =", round(s["W"], 3), " (theory 0.4375, Pollaczek-Khinchine)")
```

> Important:
> The *Erlang* distribution has two parameters:
> * **shape** (k): the number of exponential phases, a whole positive number (1, 2, 3, ...);
> * **scale**: the mean of one phase. The mean service time is shape × scale: here 2 × 1/8 = 0.25, the same as in the M/M/1 example.

> Note:
> With *shape* = 1, the Erlang distribution is the exponential distribution.

The service times vary less than exponential ones, so customers wait less: W = 0.4375 instead of 0.5.

![](./Images/ME21_fing1.png)

![](./Images/ME1_customer_number.png)

![](./Images/ME21_times.png)

## M/M/c queue (several servers)

The first example again, but with two servers:

```python
from pyqsys import QueueSystem, Generator, Queue, Distribution

qs = QueueSystem()
q1 = Queue("QUEUE1",
           server_capacity=2,
           distribution_param={"scale": 1 / 4, "seed": 23456},
           stat_indicator=True)
qs.add_queue(q1)
qs.add_generator(Generator("GEN1", distribution_param={"scale": 1 / 2, "seed": 12347}), q1)
qs.run(until=20_000)
s = qs.summary(warmup=100)["QUEUE1"]
print("W =", round(s["W"], 3), " (theory 0.267, Erlang C)")
print("utilisation per server =", round(s["utilization"], 3), " (theory 0.25)")
```

> Note:
> `server_capacity` is now 2. `Distribution.M` is the default service process, so it can be left out.

![](./Images/MM2_fing1.png)

## M/M/1/K queue (limited waiting room)

Now we limit the waiting room, and see how it affects the waiting time, the number of customers, and the customers turned away.

> Note:
> An M/M/1/K queue holds at most K customers, including the one being served. In PyQSys, the waiting room only counts the customers who wait. To model M/M/c/K, set `waiting_room_capacity` to K minus the number of servers. With `waiting_room_capacity=0`, the queue has no waiting room at all: this is the M/M/c/c loss system (Erlang B).

```python
from pyqsys import QueueSystem, Generator, Queue

qs = QueueSystem()
q1 = Queue("QUEUE1",
           waiting_room_capacity=3,          # K = 1 + 3 = 4
           server_capacity=1,
           distribution_param={"scale": 1 / 4, "seed": 23456},
           stat_indicator=True)
qs.add_queue(q1)
qs.add_generator(Generator("GEN1", distribution_param={"scale": 1 / 2, "seed": 12347}), q1)
qs.run(until=20_000)
s = qs.summary(warmup=100)["QUEUE1"]
print("blocking probability =", round(s["blocking_probability"], 4), " (theory 0.0323)")
print("throughput =", round(s["throughput"], 3), " (theory 1.935)")
```

Rejected customers leave the system. To send them somewhere else, give the queue a rejection destination: `qs.add_queue(q1, destination, rejection_destination)`.

![](./Images/MM1n_figure1.png)

## Processor-sharing queue

PyQSys has a processor-sharing queue, also called a time-sharing queue.

> Processor sharing or egalitarian processor sharing is a service policy where the customers, clients or jobs are all served simultaneously, each receiving an equal fraction of the service capacity available. In such a system all jobs start service immediately (there is no queueing).
> *Source: [Wikipedia](https://en.wikipedia.org/wiki/Processor_sharing)*

How the PyQSys processor-sharing queue works:
* **Quantum**: the service of each customer is cut into slices of fixed length, the quanta.
* **Allocation**: the server gives one quantum at a time to each customer, in turn (round robin).
* **Interruption**: when a quantum ends, the server goes to the next customer.
* **Last slice**: the last slice of a customer's service can be shorter than a quantum.
* **Arrival**: a new customer joins the round when the current quantum ends, or when the current service ends, whichever comes first.

The first example again, with a processor-sharing queue:

```python
from pyqsys import QueueSystem, Generator, PSQueue

qs = QueueSystem()
q1 = PSQueue("QUEUE1",
             server_capacity=1,
             distribution_param={"scale": 1 / 4, "seed": 23456},
             quantum=1 / 10,
             stat_indicator=True)
qs.add_ps_queue(q1)
qs.add_generator(Generator("GEN1", distribution_param={"scale": 1 / 2, "seed": 12347}), q1)
qs.run(until=20_000)
s = qs.summary(warmup=100)["QUEUE1"]
print("W =", round(s["W"], 3), " (theory 0.5: the same mean as FIFO)")
```

`quantum` is the length of a time slice.

> Notes:
> * The discipline of a `PSQueue` is always processor sharing.
> * `server_capacity` can be larger than 1: several processors then share the customers.
> * With exponential service, processor sharing gives the same *mean* time in the system as FIFO. Short jobs finish faster and long jobs slower: a job needing a service time s spends s / (1 − ρ) on average.

![](./Images/Time_shering_queue.png)
