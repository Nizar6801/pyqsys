# Changelog

All notable changes to PyQSys. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [semantic versioning](https://semver.org/).

## [Unreleased]

## [0.8.0] - 2027-01-02

Several classes with their own networks (Kelly networks): each class follows its own route through shared stations, customers can change class on the way, and the results come per class.

### Added

- **Class networks in `.pqs` files**: a `<Network%"card">` section per class, with the same syntax as `<Network>` (the class is written as a value: `"card"`, or `3`); the stations are listed in `<Network>` without destinations, and the routing nodes only in the class networks. `ClassSwitch` is a node type (`switches`, `seed`, `priorities`). Errors give the line of the node concerned. `QueueSystem.class_networks()` returns the class networks a file created. Documented in chapter 6, section 3.5.
- **Drawing class networks**: `draw_network(qs)` draws the links of every class, each labelled with the classes that use it (with a flow splitter's probability, and rejections as dotted arrows); `draw_network(qs, customer_class="card")` draws one class. Called with the list of nodes, as before, it is unchanged.
- **Documentation**: chapter 13, "Several classes with their own networks (Kelly networks)": the payments example against the product form, the rules, `ClassSwitch`, results by class at creation and at exit, the drawing, stage classes, `.pqs` files, the limits. Notebook 6, "Several classes, their own networks", with exercises. Chapters 5, 7 and 10 point to it.
- **`ClassSwitch`**: a node that changes the class of the customers going through it, with given probabilities per input class (`ClassSwitch("SW", {"card": {"card": 0.95, "review": 0.05}})`); a class that is not listed goes through unchanged. It takes no time. With class networks, it is placed in the network of each class concerned (`ClassNetwork.add_class_switch`) and the customer follows the network of its new class; without them, it has a destination like any node (`QueueSystem.add_class_switch`, also in sub-networks). A deterministic revisit (Q1, Q3, then Q1 again) is written with stage classes: B1 becomes B2 at a switch. Options: a new priority for some output classes (`priorities={"review": 0}`). The change is in the customer's history (`EVENT_CLASS_CHANGE`, with `from` and `to`); `switch.summary()` counts the draws. Customers keep their class at creation in `initial_class`. Checked at the start of a run: the network of every class a switch can give contains it (also for a switch inside a sub-network).
- `network_summary()["exit_classes"]`: the results by the class the customers left with, beside `"classes"` (by class at creation); `network_times(..., exit_class=...)`; intervals in `replicate()`; rows `"(network)/exit:class"` in `to_rows()`. Checked against the traffic equations with class switching.
- **The time in the network per customer class**: `network_summary()["classes"][cls]` gives, for each class, `W` (and its spread), `throughput`, `departures`, `lost`, `loss_probability` and `customers_measured`, as for the whole network (empty when customers have no class); `network_times(..., customer_class=cls)` gives the times of one class; `replicate()` gives confidence intervals per class under `results["(network)"]["classes"]`. Checked against the product form of Kelly networks: a shared station, routes in opposite directions, a loop with probabilities, processor-sharing stations with fixed service times (insensitivity) and a shared station with two servers.
- **Class networks** (Kelly networks, first part): `ClassNetwork` and `QueueSystem.add_routes()`. The nodes are created once; the network of each customer class is written on them with the usual calls (`add_generator`, `add_queue`, `add_flow_splitter`, `add_router`, ...), as if that class were alone, and added with `add_routes`. A customer is then routed by the network of its class, whatever the nodes' own destinations: a shared queue can send each class its own way, with branches, routers and loops per class, and a rejection destination per class. Customers without a class network use the nodes' destinations as before, so existing models are unchanged. A router shared by several classes chooses among the destinations of the customer's class; blocking after service follows the customer's class network. Checks when the network is added: every node in the system (routing nodes are added by `add_routes`), the right kind of node, generators of the right class, every destination inside the class network. A class gets its network once: a second `add_routes` for the same class is an error. Not yet in closed networks (`run_CQN`). See the new chapter 13, "Several classes with their own networks", and notebook 6.
- `Documentation/design/`: the design documents of `MultiQueue` (0.6.0) and of the interruption policies (0.7.0): the choices and why, the questions decided, the implementation phases and the results from theory used to validate them. They are readable on GitHub and not part of the website.
- `CITATION.cff` (GitHub's *Cite this repository*) and `CONTRIBUTING.md`.
- README: badges (PyPI version, Python 3.10 to 3.14, documentation, licence), the validation figure (`Documentation/Images/make_validation_chart.py`), links to the documentation website, and a section on contributing and citing.

### Changed

- A `SubNetwork` refuses generators: `SubNetwork.add_generator`, and a generator member of a `.pqs` sub-network class, are errors. A generator inside a sub-network was accepted but never started, so a model with one ran silently without those arrivals. Put the generator in the main network, with the sub-network as its destination.
- Package metadata: the documentation link on PyPI goes to the website; an issues link; Python 3.10 to 3.14 and "Operating System", "Education" classifiers; more keywords.
- README: the test timings (quick run about a minute, full suite 10 to 20 minutes).

## [0.7.1] - 2026-12-26

### Fixed

- `Queue` with `PRIO_PREEMPTIVE`: an urgent customer arriving at the very instant a less urgent one was starting its service (on a free server) could not interrupt it, and waited for the whole service. Now it takes the server; the other customer, who had not begun, waits again: it is not counted as interrupted, loses no work and pays no set-up. This only happened with coinciding times, in practice with fixed (deterministic) times. A breakdown at the instant of a start is handled the same way, and a customer sent back to wait gets its patience.
- `MultiQueue`: in the same case, the customer sent back is no longer counted as preempted and interrupted, and its service time is drawn again from the law of the server that finally serves it.

## [0.7.0] - 2026-12-26

### Added

- **Interruption policies** for `Queue` (`interrupted=`): what a customer whose service was interrupted (by a higher priority with `PRIO_PREEMPTIVE`, or by a breakdown) does when it gets a server back: `"resume"` (the work it had left, the default, unchanged), `"repeat"` (all its work again; `"restart"` is another name) or `"repeat_new"` (a new service time, drawn again). One policy for both causes, or a dict per cause, such as `{"preemption": "repeat", "breakdown": "resume"}`. Priority preemption could only resume before. Works in `.pqs` files.
- **Resumption cost** for `Queue` (`resume_cost_process`, `resume_cost_param`): a set-up time the server spends each time an interrupted customer gets a server back, before its work (never on a first start). An interrupted set-up is lost and done again. Reported per customer as `resume_cost_time`; `useful_utilization` excludes it. A resumption cost on a queue that can never interrupt (no `PRIO_PREEMPTIVE`, no breakdowns) is an error. Works in `.pqs` files.
- **`MultiQueue`** takes the same `interrupted` policies and resumption cost, with `PRIO_PREEMPTIVE`. `"repeat_new"` draws the new service time from the law of the server that takes the customer back, and the set-up from that server's cost law (`resume_cost_process` / `resume_cost_param` can be one value or a list, one per server). The waiting times per priority (`by_priority`) exclude the lost work and the set-ups too.
- `summary()` reports the cost of interruptions: `interruptions` (per customer), `interruption_rate`, `wasted_work` (work done in attempts that were lost, per customer) and `useful_utilization` (`utilization` without the wasted work and the set-up time); `interruptions` and `wasted_work` per class too.
- Documentation: a new section in chapter 7, "What an interrupted customer does", with an example that compares the policies and a set-up time; the policies in chapters 11 (breakdowns) and 12 (`MultiQueue`); the new measures in chapter 5; the new `.pqs` keys in chapter 6; a line in the README.

### Changed

- With `interrupted="restart"` (now `"repeat"`), the work lost at each interruption is reported as `wasted_work` instead of being counted in the waiting time: `Wq` is lower, `W` does not change (W = Wq + service + wasted work).
- `Queue`: a service discipline without a rule for choosing the next customer is now an explicit error. Before, the end of a service would have returned early and silently lost the finished customer (no current discipline was affected). Two unreachable branches are removed.
- CI: macOS has its own workflow, `Tests (macOS)` (after each merge to `main`, every Monday, and on demand). A macOS job that GitHub cancels for lack of a runner no longer marks the main `Tests` workflow failed, and `Retry macOS` starts it again, up to 3 attempts. It looks at the jobs, not at the run: GitHub marks a run whose job got no runner as failed, not cancelled. A run where a test failed is not retried.

## [0.6.0] - 2026-12-25

### Added

- **Two new `Router` policies** for many parallel queues. `"jiq"` (join the idle queue) sends a customer to a queue with a free server and nobody waiting; when there is none, `jiq_fallback` chooses `"shortest_queue"` (default) or `"random"`. `"jsq_d"` (the power of d choices) draws `d` queues at random (default 2) and joins the shortest of them. Both work in `.pqs` files. Chapter 10 compares them with random splitting and join the shortest queue.
- **`MultiQueue`**: n waiting lines and m servers in one node (n and m may differ), added with `add_multi_queue(node, destination, rejection_destination)`. Works in `.pqs` files and inside sub-networks. New chapter 12, with charts from simulations, and notebook 5.
  - **Routing**: arrivals join a line by `"jsq"`, `"jiq"`, `"jsq_d"` or `"random"`; a free server takes the customer who joined their line first. One service law for all the servers or one per server.
  - **Capacities**: a waiting capacity per line and for the whole node; rejections counted by cause (`rejection_line_full`, `rejection_node_full`).
  - **Server rules** (`server_rules`, one dict per server): `lines` fixes a server to some lines; `priorities` with `mode` `"exclusive"` or `"preferred"` reserves it for some priorities or makes it serve them first. Arrivals only join lines with an eligible server; free servers are taken exclusive, then preferred, then general first.
  - **Priorities**: the `PRIO` discipline, and preemption with `PRIO_PREEMPTIVE`: an arriving customer with no free eligible server on their line interrupts the lowest-priority customer (the last started) on a server eligible for them; the interrupted customer goes back to the head of their line and later resumes with the work left. `EVENT_PREEMPT`, `summary()["preemptions"]`.
  - **Jockeying** (`jockeying=True`, `jockey_threshold`): after each arrival and departure, the last customer of a line longer than another by more than the threshold moves to the end of the shorter one (if it has room and an eligible server), restarting their line time. Counts are waiting customers with a shared pool, waiting plus in service when every server is fixed to lines. `EVENT_JOCKEY`, `summary()` `jockeys`, `jockey_rate`, and per line `jockeys_in`, `jockeys_out`.
  - **Statistics**: everything a `Queue` gives for the whole node, plus a summary per line (`summary()["lines"]`; a line's W and Wq start when the customer joined it) and per priority (`summary()["by_priority"]`: W, Wq, waiting probability, throughput, rejections).
- `pyqsys.node.routing`: the routing rules (JSQ, JIQ, JSQ(d) sampling) as small functions, shared by `Router` and `MultiQueue`.

### Documentation

- Chapter 12 has four charts from simulations: the waiting time of each priority for the server rules and for preemption, the length of each line over time without and with jockeying, and the mean time in the system against the load for each way of choosing a line, with the M/M/1 and M/M/3 formulas. `Documentation/Images/make_multi_queue_charts.py` draws them.

### Fixed

- A customer interrupted in a `Queue` (by a higher priority with `PRIO_PREEMPTIVE`, or by a breakdown of its server) kept the mark of that interruption after leaving. A `PSQueue` further on then misread its times there: it counted the customer's service as its whole demand and the rest as waiting. The mark is now cleared when the customer leaves, and a `PSQueue` ignores it.

## [0.5.0] - 2026-12-08

One name for each class. The old lower-case names and spellings, kept until now so that code written for the first version kept working, are removed. Code that uses only the class names (`QueueSystem`, `Queue`, `Generator`, ...) runs unchanged, with the same results.

### Removed (breaking changes)

- **The lower-case class names**: `queue_system`, `queue`, `ps_queue`, `generator`, `flow_splitter`, `section_edge`, `sub_network`, `router`, `distribution`, `discipline`, `customer`, `scheduler`, `queue_network`, `random_generator` and `qn_abstract_object` no longer exist, in the package or in its modules. Use `QueueSystem`, `Queue`, `PSQueue`, `Generator`, `FlowSplitter`, `SectionEdge`, `SubNetwork`, `Router`, `Distribution`, `Discipline`, `Customer`, `Scheduler`, `QueueNetwork`, `RandomGenerator` and `Node`.
- **The `service_dicipline` spelling**: `Queue` and `PSQueue` take `service_discipline` only (still the fourth positional argument), and so do `.pqs` files.
- **Loose `.pqs` type names**: type names are now case-sensitive and spelled like the class (`<Q@PSQueue>`, `<S@FlowSplitter>`, `<@@SubNetwork>`). A wrong spelling such as `ps_queue` or `flow_splitter` is an error that gives the right one.

### Changed

- The example scripts and `.pqs` example files use the class names.
- Error messages name the classes (`FlowSplitter 'S': ...`, `Use PSQueue for processor sharing`).
- Chapter 6 is now only the reference of the `.pqs` format.
- The diagrams of chapter 2 are redrawn with the class names and the current components (`Router`, statistics, plots, examples). They are made by `Documentation/Images/make_diagrams.py`, so they can be redrawn without draw.io; the `.drawio` files are removed.
- The documentation tests also run chapters 10 and 11; chapter 10 explains the `Router` example step by step.

## [0.4.0] - 2026-12-06

The first release on PyPI: `pip install pyqns`. The source is now public at [github.com/Nizar6801/pyqsys](https://github.com/Nizar6801/pyqsys), with the documentation at [nizar6801.github.io/pyqsys](https://nizar6801.github.io/pyqsys/).

### Changed

- **No default run length**: `run()` with neither `customer_number` nor `until` now raises a `ValueError` instead of stopping after 10 customers, a default far too short for reliable results. `replicate()`, `compare()` and `replicate_to_precision()` check this before the first replication. Calls that give a length, such as `run(50000)`, are not affected.

## [0.3.0] - 2026-12-02

Statistics for decisions: compare designs with common random numbers, run to a chosen precision, the utilization of each server, hour-by-hour profiles, costs, automatic warm-up detection, busy periods, and results as tables. Each is checked against exact queueing theory. Models written for 0.2.0 run unchanged, with the same results.

### Added

- **Comparing two designs**: `compare(model_a, model_b, ...)` runs both with common random numbers and gives a confidence interval for each difference B − A (2 to 5 times fewer replications for close designs).
- **Run until precise enough**: `replicate_to_precision(model, node, measure, relative=0.02)` adds replications until the interval is narrow enough.
- **Utilization of each server**: `summary()["server_utilization"]`, with ordered entry (a customer takes the free server with the lowest number); `replicate()` gives one interval per server; `plot_server_utilization()`; one CSV column per server in `save_summary_csv()`.
- **Profiles**: `profile(system, node, period, slots)` gives results for each period of the day, with confidence intervals over the days; waits are counted in the slot where the customer arrived; `plot_profile()`.
- Checked against the exact difference of two M/M/1 queues, Erlang B for ordered servers, and a daily schedule.
- **Warm-up detection**: `suggest_warmup(node, "L" | "W" | "Wq")`, the MSER-5 rule, with a flag when the run is too short.
- **Busy periods**: `summary()` reports `busy_periods`, `busy_period_mean` and `idle_period_mean` (checked against M/M/1: 1/(μ − λ) and 1/λ).
- **Costs**: `cost_rate(qs, waiting=..., in_system=..., server=..., lost=...)`, and `costs=` in `replicate()` and `compare()` for confidence intervals (checked against the M/M/c staffing optimum).
- **Results as a table**: `to_rows()` and `to_dataframe()` (pandas, optional).

## [0.2.0] - 2026-12-02

New modelling features (impatient customers, time-varying arrivals, routing policies, blocking, breakdowns, vacations, batches) and statistics beyond averages (percentiles, service level, distributions, whole-network results, with their plots), each checked against exact queueing theory, and teaching material (notebooks, documentation website). Nothing that worked in 0.1.0 changes: models and `.pqs` files run as before, with the same results.

### Added

- **Balking**: `Queue(balking=...)`, a function of the number of customers present or a list of probabilities. Customers refusing to join go to the rejection destination.
- **Reneging (abandonment)**: `Queue(patience_process=..., patience_param=...)`. Waiting customers leave when their patience runs out (`EVENT_RENEGE`).
- `summary()` reports `balked`, `abandoned`, `balking_probability` and `abandonment_probability`.
- **Time-varying arrival rates**: `Generator(rate_schedule=[(start, rate), ...], schedule_period=...)` or `Generator(rate_function=..., max_rate=...)`, a non-homogeneous Poisson process generated by thinning. Also usable in `.pqs` files.
- **Routing by customer class**: `FlowSplitter(class_probabilities={"A": [...], "B": [...]})`.
- **Router** node (`QueueSystem.add_router`): join the shortest queue (ties broken at random) or round robin.
- **Blocking after service**: `Queue(block_senders=True)`. When it is full, a queue sending it a customer keeps that customer in its server until a place frees, instead of losing it (`EVENT_BLOCKED`).
- **Server breakdowns and repairs**: `Queue(breakdown_param=..., repair_param=..., interrupted="resume" | "restart")`. Each server fails and is repaired independently; the customer it was serving goes back to the head of the waiting room.
- **Server vacations**: `Queue(vacation_param=...)`, multiple vacations: a server with nobody to serve leaves, and leaves again if nobody is waiting when it comes back.
- **Batch arrivals**: `Generator(batch_size=3)` or `batch_size=[p1, p2, ...]`.
- `summary()` reports `servers_down` and `servers_on_vacation`.
- `run(drain=True)` ends when only server events are left and no customer is in the system.
- Documentation chapter 11. The tests check breakdowns against their exact Markov chain, vacations against the decomposition W = W(M/M/1) + E[V²] / 2E[V], and batches against the M^X/M/1 formula.
- Documentation chapter 10. The tests check round robin against the E2/M/1 queue, and a blocking tandem against its exact Markov chain.
- Documentation chapter 9. The tests check balking (M/M/1 with join probability 1/(n+1)) and reneging (M/M/1+M) against exact birth–death results.

- **Beyond averages** : `summary()` reports the spread of `W` and `Wq` (`_std`, `_max`, `_p50`, `_p90`, `_p95`, `_p99`), `waiting_probability`, `service_level` with `summary(target_wait=t)`, `N_max` and `servers_blocked`; per class, `L`, `Lq`, `arrivals` and the lost customers. `number_distribution()` gives the time-weighted distribution of the number of customers. `QueueSystem.network_summary()` gives the whole network's times and losses (`"(network)"` in `replicate()`). Checked against M/M/1 quantiles, Erlang C, the M/M/1 and M/M/1/K distributions, Burke's tandem and the blocking Markov chain.
- **Plots and tables for the new measures** (`pyqsys.plot`): `plot_time_distribution()` (histogram and cumulative curve of `W` or `Wq`, with the percentiles and the service level; also for a section or the whole network), `plot_number_distribution()` (P(N = n), with optional exact values), `save_summary_csv()` (every measure of every node, one row per node). `times()` returns the measured times. New example `13_waiting_time_distribution.py`.
- **Teaching notebooks** (`notebooks/`): a first queue, one queue or several, how long to simulate, a call-centre case study. Saved with their outputs, run by CI.
- **Documentation website** (MkDocs, `mkdocs.yml`), built from `Documentation/` by CI, and published on GitHub Pages once the repository is public.

### Fixed

- Customers arriving at the same time (a batch, or simultaneous arrivals) could all start at once on a single free server: a customer whose service is about to start now holds its server.
- `.pqs` files: `patience_process` was not converted from a distribution name.

## [0.1.0]

The first release. It follows a code review: the simulator was checked against queueing theory, its bugs were fixed, and it gained packaging, tests, statistics and new features.

### Breaking changes

- **`waiting_room_capacity=0` now means no waiting room** (a loss system, M/M/c/c). An unlimited waiting room is `None`, the new default. Models that wrote `0` for "unlimited" must use `None` or leave the parameter out.
- **The `.pqs` parser was rewritten** from a written specification (`Documentation/6_pqs_format.md`). The example files build the same networks, with these differences:
  - the members of a `@@` class are no longer also added to the main network;
  - duplicate names, ids or links, unknown parameters, and a level-0 line without `<...>` are errors;
  - only `generation_process`, `service_process` and `service_discipline` values are converted to enums.
- A `FlowSplitter` checks its probabilities when it is built: they must be ≥ 0 and add up to 1, with one destination per probability.
- A `Queue` refuses the `PS` discipline (use `PSQueue`).
- `pyqsys.lang.parse_pqs_2` is replaced by `pyqsys.lang.pqs`. `ParserException` is now a `ValueError`.
- Customers leaving a sub-network are logged as `EVENT_EXIT_SUB_NT` (was `EVENT_ENTER_SUB_NT`).

### Added

- **Packaging**: the package is named **`pyqns`** (the name `pyqsys` is taken on PyPI by an unrelated project) and still imported as `pyqsys`. This release is on GitHub only; PyPI publication will follow; `pyproject.toml` (extras `[plot]` and `[dev]`), MIT license, GitHub Actions CI on Python 3.10–3.14 (Linux, Windows; macOS on `main`).
- **Public API**: `from pyqsys import QueueSystem, Queue, PSQueue, Generator, FlowSplitter, SectionEdge, SubNetwork, Distribution, Discipline, ...`. The old lower-case names remain as aliases of the same classes. `service_discipline=` is accepted besides `service_dicipline=`.
- **Statistics**:
  - `summary()` on nodes and on the system: L, Lq, W, Wq, utilization, throughput, blocking probability, with warm-up removal;
  - `run(until=...)` and `run(..., drain=True)`;
  - `pyqsys.replicate()` (independent replications) and `pyqsys.batch_means()` (one long run), with Student-t confidence intervals.
- **Customer classes and priorities**: `Generator(customer_class=..., priority=...)`, per-class results, disciplines `PRIO` and `PRIO_PREEMPTIVE` (preemptive resume).
- **Live callbacks**: `QueueSystem.add_listener()`, `remove_listener()`, `stop()`.
- **Closed networks of sub-networks**, and `run_CQN(..., start_nodes=[...])`.
- **Distributions** `D` (deterministic), `U` (uniform), `H2` (hyper-exponential) and `Empirical`.
- **Seeds everywhere**: `FlowSplitter(seed=...)` and `QueueSystem(seed=...)`. SIRO selection uses its own seeded stream.
- **`pyqsys.plot`**: `plot_running_averages()`, `plot_compare()`, `save_csv()`.
- **Documentation**: chapters 5 (statistics), 6 (the `.pqs` format), 7 (classes and priorities) and 8 (live callbacks). Chapters 1–4 were rewritten for the current API. The code in the documentation is run by the test suite.
- **Tests**: about 300 tests, most of them checking the simulation against closed-form results: M/M/1, M/M/c, M/M/c/c, M/M/1/K, M/G/1, processor sharing, priority queues, Jackson networks, MVA.

### Fixed

- **Results**:
  - rejected customers were also sent to the normal destination (C1);
  - the metrics of PS queues and closed networks lost most departures (C12, C16);
  - L was overestimated when customers were rejected (C14);
  - repeated `get_metrics()` calls duplicated columns (C6);
  - closed networks with PS queues crashed (C3);
  - a PS queue crashed on its first rejection (C17);
  - a customer could pass a section only once (C18).
- **The `.pqs` parser**: `FILO` was read as `FIFO` (C2), and destination lists were lost (C15); 4 of the 9 example files did not load.
- **Security**: `.pqs` files were evaluated with `eval()`/`exec()` and could run code (S1).
- **Reproducibility**: SIRO, flow splitters and `run_CQN` drew from the global random generators (R1–R3).
- **Silent failures**: bare `except` blocks, a missing `.pqs` file ignored, exceptions without messages, unknown events ignored (E1–E4).
- **Speed**: closed networks were quadratic in run length (169 s → 2.5 s, C10). The event list is now a heap, and routing a table lookup.
- `get_queue_uuid()` (C4), `get_metrics()` without statistics (C5), distribution `G` (C7), and the rejection event log (C8).

### Removed

- The duplicate `samples/` folder (its scripts could no longer run). The examples are now in `examples/`.
- Generated files from the repository: compiled `.pyc` files, the CSV files in `Data/` (the examples recreate them), draw.io temporary files.
- The course PDF and the manual test scripts at the repository root.

[Unreleased]: https://github.com/Nizar6801/pyqsys/compare/v0.8.0...HEAD
[0.8.0]: https://github.com/Nizar6801/pyqsys/releases/tag/v0.8.0
[0.7.1]: https://github.com/Nizar6801/pyqsys/releases/tag/v0.7.1
[0.7.0]: https://github.com/Nizar6801/pyqsys/releases/tag/v0.7.0
[0.6.0]: https://github.com/Nizar6801/pyqsys/releases/tag/v0.6.0
[0.5.0]: https://github.com/Nizar6801/pyqsys/releases/tag/v0.5.0
[0.4.0]: https://github.com/Nizar6801/pyqsys/releases/tag/v0.4.0
[0.3.0]: https://github.com/Nizar6801/pyqsys/tree/v0.3.0
[0.2.0]: https://github.com/Nizar6801/pyqsys/tree/v0.2.0
[0.1.0]: https://github.com/Nizar6801/pyqsys/tree/v0.1.0
