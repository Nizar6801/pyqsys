# pyqsys

**pyqsys** simulates queueing systems and queueing networks: customers arrive, wait, are served and move from one station to the next. It is written in pure Python with NumPy, and every model it offers is checked against queueing theory.

It is meant for **learning** queueing theory, by comparing simulations with the formulas, and for **studying** systems that the formulas cannot handle: call centres with busy hours and impatient callers, production lines with breakdowns and limited buffers, networks with priorities.

## Install

```bash
pip install "git+https://github.com/Nizar6801/pyqsys.git" matplotlib
```

The package is named `pyqns` and imported as `import pyqsys`. It needs Python 3.10 or later.

## A first simulation

```python
from pyqsys import QueueSystem, Queue, Generator

qs = QueueSystem()
counter = Queue("counter", distribution_param={"scale": 1.0, "seed": 2}, stat_indicator=True)
qs.add_queue(counter)
qs.add_generator(Generator("arrivals", distribution_param={"scale": 1.25, "seed": 1}), counter)
qs.run(until=20_000)

s = qs.summary(warmup=500)["counter"]
print("L =", round(s["L"], 2), " W =", round(s["W"], 2))    # theory: L = 4, W = 5
```

## Where to go next

| If you want to... | Read |
|---|---|
| learn with exercises | the [notebooks](notebooks.md): a first queue, pooling servers, how long to simulate, a call centre |
| understand how pyqsys works | [Introduction](1_Introduction.md), [System overview](2_System_Overview.md), [Simulation step by step](3_simulation step by step.md) |
| get results you can trust | [Statistics](5_statistics.md): warm-up, replications, confidence intervals |
| model real systems | [Classes and priorities](7_classes_and_priorities.md), [Impatient customers](9_impatience_and_arrival_rates.md), [Routing and blocking](10_routing_and_blocking.md), [Breakdowns, vacations, batches](11_breakdowns_vacations_batches.md), [Several lines, a pool of servers](12_multi_queue.md), [Several classes with their own networks](13_class_networks.md) |
| write models as text files | [The .pqs format](6_pqs_format.md) |

The source code, the examples and the tests are on [GitHub](https://github.com/Nizar6801/pyqsys).
