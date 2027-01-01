# PyQSys

[![Tests](https://github.com/Nizar6801/pyqsys/actions/workflows/tests.yml/badge.svg)](https://github.com/Nizar6801/pyqsys/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/pyqns)](https://pypi.org/project/pyqns/)
[![Python 3.10 to 3.14](https://img.shields.io/badge/python-3.10%20to%203.14-blue)](https://pypi.org/project/pyqns/)
[![Documentation](https://img.shields.io/badge/docs-website-blue)](https://nizar6801.github.io/pyqsys/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/Nizar6801/pyqsys/blob/main/LICENSE)

A discrete-event simulator for **queueing systems and queueing networks**, in pure Python + NumPy, **validated against queueing theory**: the test suite checks the simulator against exact results for more than twenty models.

![Simulated / exact for ten queueing models, with 95 % confidence intervals from 20 replications each: all ten intervals contain the exact value](https://raw.githubusercontent.com/Nizar6801/pyqsys/main/Documentation/Images/validation.png)

*Simulated / exact for ten models (mean of 20 replications, 95 % confidence interval). Every interval contains the exact value. Made by [`Documentation/Images/make_validation_chart.py`](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/Images/make_validation_chart.py).*

**[Documentation](https://nizar6801.github.io/pyqsys/)** · **[Notebooks](https://github.com/Nizar6801/pyqsys/tree/main/notebooks)** · **[Changelog](https://github.com/Nizar6801/pyqsys/blob/main/CHANGELOG.md)** · **[Contributing](https://github.com/Nizar6801/pyqsys/blob/main/CONTRIBUTING.md)**

## Features

- **Nodes:** generators, queues (FIFO, FILO, SIRO, SPT, BIFS, priority with or without preemption), processor-sharing queues, multi-line queues (n lines sharing m servers), flow splitters, sections, and reusable sub-networks
- **Customer classes and priorities:** per-class W, Wq and throughput
- **Several classes with their own networks (Kelly networks):** each class follows its own route through shared stations, customers change class on the way (`ClassSwitch`), results per class through the whole network
- **Impatient customers and busy hours:** balking, reneging (abandonment), arrival rates that vary over time
- **Smarter routing:** join the shortest queue, round robin, join the idle queue, power of d choices (JSQ(d)), routing by customer class, blocking when the next queue is full
- **Unreliable servers and group arrivals:** breakdowns and repairs, server vacations, batch arrivals
- **Interrupted services:** after a preemption or a breakdown, a customer resumes, repeats its work, or repeats a new amount of work, with an optional set-up time; the work lost is measured
- **Live callbacks:** follow a run event by event, collect your own statistics, stop it on a condition
- **Laws:** exponential (`M`), Erlang (`Ek`), general with a given mean and variance (`G`), deterministic (`D`), uniform (`U`), hyper-exponential (`H2`), empirical (from observed values)
- **Networks:** multi-server queues, finite or no waiting room with rejection routing, open (Jackson) networks, and closed networks, including closed networks of sub-networks (stations)
- **Models in Python, or declared in a `.pqs` text file**
- **Metrics:** time series of the number of customers and of waiting / service times, per queue and per section, plus `summary()` (L, W, utilisation, throughput, blocking) with warm-up removal
- **Statistics:** time-limited runs, draining, independent replications or batch means with Student-t confidence intervals
- **Beyond averages:** percentiles and spread of waiting times, service level, probability of waiting, distribution of the number of customers, whole-network times and losses, blocked servers
- **Decisions:** compare two designs with common random numbers, replicate until a chosen precision, utilization of each server, hour-by-hour profiles with confidence intervals, costs
- **Analysis helpers:** automatic warm-up (MSER-5), busy periods, results as rows or a pandas DataFrame
- **Validated against queueing theory:** M/M/1, M/M/c, M/M/c/c, M/M/1/K, M/G/1, preemptive priorities, M/M/1-PS, batch arrivals, breakdowns, interrupted services, Jackson networks, multi-class (Kelly/BCMP) networks with class switching, and closed networks (MVA). See [`tests/`](https://github.com/Nizar6801/pyqsys/blob/main/tests/README.md)

## Installation

Requires Python 3.10 or later.

From [PyPI](https://pypi.org/project/pyqns/):

```bash
pip install pyqns            # the simulator
pip install "pyqns[plot]"    # adds matplotlib, for the plots
```

The package is named **`pyqns`** (Queue Network System), and imported as **`import pyqsys`**: the name `pyqsys` is used on PyPI by an unrelated project.

The latest development version, from GitHub:

```bash
pip install "git+https://github.com/Nizar6801/pyqsys.git"
```

Each [release](https://github.com/Nizar6801/pyqsys/releases) also has the package files attached.

or, from a clone of the repository:

```bash
pip install -e ".[dev]"     # editable install, with the test tools
pip install -e ".[plot]"    # adds matplotlib, used by the example scripts
```

## Quick start: an M/M/1 queue

```python
from pyqsys import QueueSystem, Queue, Generator, Distribution

lam, mu = 2, 4                                   # arrival and service rates

qs = QueueSystem()
q1 = Queue("QUEUE1", server_capacity=1,
           service_process=Distribution.M,
           distribution_param={"scale": 1 / mu, "seed": 23456},
           stat_indicator=True)
source = Generator("GEN1", Distribution.M,
                   distribution_param={"scale": 1 / lam, "seed": 12347})

qs.add_queue(q1)                                 # no destination: customers leave
qs.add_generator(source, q1)
qs.run(until=25_000)                             # simulate 25,000 time units

s = qs.summary(warmup=100)["QUEUE1"]
print("mean number in system L =", round(s["L"], 3))   # theory: 1.0
print("mean time in system   W =", round(s["W"], 3))   # theory: 0.5
```

All classes are available from `pyqsys` directly, for example `from pyqsys import QueueSystem, Queue, Generator`.

`waiting_room_capacity` limits the queue: `None` (default) is unlimited, `0` means no waiting room, and `n` lets at most `n` customers wait.

## Results you can trust: warm-up, replications, confidence intervals

```python no-run
qs.run(until=2000)                               # simulate 2000 time units
print(qs.summary(warmup=100)["QUEUE1"])          # L, Lq, W, Wq, utilization, throughput, ...

from pyqsys import replicate
results = replicate(model, replications=30, seed=1, warmup=100, until=2000)
print(results["QUEUE1"]["W"])                    # mean ± half-width of the 95 % interval
```

`model(seeds)` builds a fresh system and seeds every random element with `seeds.next()`. See [Steady-state results and confidence intervals](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/5_statistics.md) and [`examples/12_confidence_intervals.py`](https://github.com/Nizar6801/pyqsys/blob/main/examples/12_confidence_intervals.py).

## Plots and CSV export

```python no-run
from pyqsys.plot import plot_running_averages, plot_compare, save_csv

plot_running_averages(q1, "M/M/1 queue", show=True)   # running averages of L and W over time
plot_compare([q1, q2, q3], "Three queues", show=True)  # L of several nodes on one chart
save_csv(q1, "Data/mm1")                               # Data/mm1_metrics.csv, Data/mm1_metrics_time.csv

from pyqsys.plot import plot_time_distribution, plot_number_distribution, save_summary_csv

plot_time_distribution(q1, "Wq", warmup=500, target_wait=2, show=True)  # percentiles, service level
plot_number_distribution(q1, warmup=500, show=True)                     # P(N = n)
save_summary_csv(qs, "results.csv", warmup=500)                         # every measure of every node
```

The plots need matplotlib (`pip install matplotlib`, or the `[plot]` extra).

## Documentation

**Notebooks for learning** (with exercises): [a first queue](https://github.com/Nizar6801/pyqsys/blob/main/notebooks/01_first_queue.ipynb), [one queue or several?](https://github.com/Nizar6801/pyqsys/blob/main/notebooks/02_servers_and_pooling.ipynb), [how long to simulate](https://github.com/Nizar6801/pyqsys/blob/main/notebooks/03_how_long_to_simulate.ipynb), [a call centre](https://github.com/Nizar6801/pyqsys/blob/main/notebooks/04_call_centre.ipynb), [several lines, a pool of servers](https://github.com/Nizar6801/pyqsys/blob/main/notebooks/05_lines_and_servers.ipynb), [several classes, their own networks](https://github.com/Nizar6801/pyqsys/blob/main/notebooks/06_class_networks.ipynb). See [`notebooks/`](https://github.com/Nizar6801/pyqsys/tree/main/notebooks).

The chapters below also form a website (`pip install -e ".[docs]"`, then `mkdocs serve`).

- [Introduction](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/1_Introduction.md)
- [System overview](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/2_System_Overview.md)
- [Simulation step by step](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/3_simulation%20step%20by%20step.md)
- [Advanced samples](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/4_advanced%20samples.md)
- [Steady-state results and confidence intervals](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/5_statistics.md)
- [The `.pqs` model format](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/6_pqs_format.md)
- [Customer classes and priorities](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/7_classes_and_priorities.md)
- [Following a simulation live](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/8_live_callbacks.md)
- [Impatient customers and time-varying arrivals](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/9_impatience_and_arrival_rates.md)
- [Routing policies and blocking](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/10_routing_and_blocking.md)
- [Breakdowns, vacations and batch arrivals](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/11_breakdowns_vacations_batches.md)
- [Several lines, a pool of servers (MultiQueue)](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/12_multi_queue.md)
- [Several classes with their own networks (Kelly networks)](https://github.com/Nizar6801/pyqsys/blob/main/Documentation/13_class_networks.md)
- [Examples](https://github.com/Nizar6801/pyqsys/blob/main/examples/README.md): 16 runnable scripts, from M/M/1 to closed networks and confidence intervals. Example `.pqs` models: [`Test_pqs_files/`](https://github.com/Nizar6801/pyqsys/tree/main/Test_pqs_files)

## Running the tests

```bash
pip install -e ".[dev]"
pytest -m "not slow"    # quick checks, about a minute
pytest                  # full suite, with the long statistical runs: 10 to 20 minutes
```

GitHub Actions runs the suite on every push to `main` and every pull request: Python 3.10 to 3.14 on Linux, plus Windows. It also builds the package and tests the built wheel. macOS is tested in a separate workflow after each merge to `main` and every Monday (its runners are often too busy for pull requests); a macOS run cancelled for lack of a runner is started again automatically.

## Project status

The code was reviewed against queueing theory, and the improvement plan that followed is complete. See [CHANGELOG.md](https://github.com/Nizar6801/pyqsys/blob/main/CHANGELOG.md) for everything that changed.

## Releases

The changes of each version are in [CHANGELOG.md](https://github.com/Nizar6801/pyqsys/blob/main/CHANGELOG.md). To publish a version, set `__version__` in `pyqsys/__init__.py`, add its section to the changelog, and push a tag `vX.Y.Z` on `main`. The release workflow then tests and builds the package, creates the GitHub release, and publishes it to PyPI as `pyqns`.

Publishing to PyPI needs a one-time setup, with *trusted publishing* (no password or token is stored):

1. On [pypi.org](https://pypi.org/manage/account/publishing/), add a pending trusted publisher: project `pyqns`, owner `Nizar6801`, repository `pyqsys`, workflow `release.yml`, environment `pypi`.
2. On GitHub, in the repository settings: create the environment `pypi` (*Environments*), and the variable `PUBLISH_TO_PYPI` = `true` (*Secrets and variables → Actions → Variables*).

Until the variable is set, a release is only published on GitHub.

## Contributing and citing

Bug reports, questions and contributions are welcome: see [CONTRIBUTING.md](https://github.com/Nizar6801/pyqsys/blob/main/CONTRIBUTING.md). If you use pyqsys in teaching or research, please cite it: GitHub's *Cite this repository* button (from [`CITATION.cff`](https://github.com/Nizar6801/pyqsys/blob/main/CITATION.cff)) gives the reference.

## License

PyQSys is released under the [MIT License](https://github.com/Nizar6801/pyqsys/blob/main/LICENSE).
