# About PyQSys

**PyQSys** is a Python library for simulating queueing systems and queueing networks:

* **Theoretical alignment**: PyQSys follows the concepts of queueing theory, such as [Kendall's notation](https://en.wikipedia.org/wiki/Kendall%27s_notation), [Jackson networks](https://en.wikipedia.org/wiki/Jackson_network) and [Gordon–Newell (closed) networks](https://en.wikipedia.org/wiki/Gordon%E2%80%93Newell_theorem). Its test suite checks the simulation against the corresponding formulas.
* **Ease of use**: simulating a queueing network takes three steps: build the model, run the simulation, and analyse the results.
* **Adaptability**: new queue types, service distributions and disciplines fit into the same framework.

PyQSys uses discrete-event simulation:

* **Nodes** (generators, queues, splitters, ...) create events and handle them when they occur.
* A **scheduler** keeps the list of pending events. It picks the next event and moves the simulated time forward.

---
## Installation

PyQSys needs Python 3.10 or later and numpy.

```bash
pip install "git+https://github.com/Nizar6801/pyqsys.git@v0.2.0"
```

The package is named **`pyqns`** (Queue Network System), and imported as **`pyqsys`**. It will also be published on PyPI (`pip install pyqns`). Each [release](https://github.com/Nizar6801/pyqsys/releases) has the package files attached.

From a clone of the repository:

```bash
pip install -e ".[plot]"     # adds matplotlib, for the plots
pip install -e ".[dev]"      # adds the test tools
```

It runs on Linux, Windows and macOS. The test suite runs on Python 3.10 to 3.14.

---
## First simulation

Before describing everything PyQSys offers, let's simulate an M/M/1 queue.

> An M/M/1 queue represents the queue length in a system having a single server, where arrivals are determined by a Poisson process and job service times have an exponential distribution. The model name is written in Kendall's notation.
> *Source: [Wikipedia](https://en.wikipedia.org/wiki/M/M/1_queue)*

### Step 1 -- Create the model

* We start with a **QueueSystem**, which holds the network and runs the simulation.

```python
from pyqsys import QueueSystem, Generator, Queue, Distribution, Discipline

qs = QueueSystem()
```

* Next, a **Generator** creates the customers. Arrivals follow a Poisson process with rate λ, so the times between arrivals are exponential with mean 1/λ.

```python
lambda_rate = 2

source = Generator("GEN1", Distribution.M,
                   distribution_param={"scale": 1 / lambda_rate, "seed": 12347})
```

* Then a **Queue**, with:
  * a waiting room with unlimited places (the default),
  * a single server,
  * exponential service times with rate μ (mean 1/μ).

```python
mu_rate = 4

q1 = Queue("QUEUE1",
           server_capacity=1,
           waiting_room_capacity=None,          # unlimited
           service_process=Distribution.M,
           distribution_param={"scale": 1 / mu_rate, "seed": 23456},
           service_discipline=Discipline.FIFO,
           stat_indicator=True)                 # collect statistics
```

* Finally, we add the nodes to the system. This also says where customers go: from the generator to `q1`, and out of the system after `q1`.

```python
qs.add_queue(q1)                 # no destination: customers leave after q1
qs.add_generator(source, q1)     # the generator sends its customers to q1
```

### Step 2 -- Run the simulation

```python
qs.run(until=25_000)             # simulate 25,000 units of time
```

### Step 3 -- Analyse the results

`summary()` gives the usual performance measures. The `warmup` argument ignores the start of the run, when the system is still empty:

```python
s = qs.summary(warmup=100)["QUEUE1"]
print("mean number of customers L =", round(s["L"], 3))      # theory: 1.0
print("mean time in the system  W =", round(s["W"], 3))      # theory: 0.5
print("server utilisation         =", round(s["utilization"], 3))   # theory: 0.5
```

* **W**, the mean time in the system, is the average time a customer spends in the queue, waiting plus being served.
* **L**, the mean number of customers, is the time-average number of customers in the system, waiting or being served.

Averages are not the whole story: `summary()` also gives percentiles of the times (`W_p90`, `Wq_p95`, ...), the probability of waiting and, with `summary(target_wait=t)`, the fraction of customers who waited at most `t` ([chapter 5](5_statistics.md)).

To see how these averages settle over time, plot them:

```python
from pyqsys.plot import plot_running_averages

plot_running_averages(q1, "M/M/1 queue")     # add show=True to open the window
```

![](./Images/introduction_fing1.png)

The next chapters describe the components of PyQSys ([System overview](2_System_Overview.md)), more queues step by step ([Simulation step by step](3_simulation%20step%20by%20step.md)) and networks ([Advanced samples](4_advanced%20samples.md)).
