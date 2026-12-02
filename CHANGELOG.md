# Changelog

All notable changes to PyQSys. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [semantic versioning](https://semver.org/).

## [0.1.0]

The first release. It follows the code review in [`Analysis/`](Analysis/README.md): the simulator was checked against queueing theory, its bugs were fixed, and it gained packaging, tests, statistics and new features.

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

[0.1.0]: https://github.com/Nizar6801/pyqsys/releases/tag/v0.1.0
