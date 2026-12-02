# PyQSys test suite

This is step 1 of the migration plan in [`Analysis/3_decision.md`](../Analysis/3_decision.md): a safety net to have in place before any refactoring.

## Running

```bash
pip install -e ".[dev]"   # pyqsys + pytest
pytest                      # full suite, about 2 minutes
pytest -m "not slow"        # quick checks only, ~1 s
pytest -rxX                 # also list the known bugs (xfail) and their reasons
```

Run from the repository root. The pytest settings in `pyproject.toml` restrict collection to `tests/`, because the `test*.py` scripts at the root are manual experiments. GitHub Actions (`.github/workflows/tests.yml`) runs the suite on every push to `main` and every pull request.

## What the files check

| File | Kind of check |
|---|---|
| `test_units.py` | Scheduler ordering and tie-breaking, distributions, customer bookkeeping, argument validation |
| `test_single_queue_theory.py` | M/M/1, M/M/2 (Erlang C), M/E₃/1 (Pollaczek–Khinchine), M/M/1/K blocking, conservation law for FILO/SIRO, SPT < FIFO < BIFS, processor sharing |
| `test_networks.py` | Tandem queues (Burke), Jackson network with feedback + section time (Little), flow-splitter probabilities, closed network vs exact MVA |
| `test_parser.py` | Every `.pqs` file in `Test_pqs_files/` loads and runs; a model built from a `.pqs` file gives *identical* results to the same model built in Python |
| `test_regression.py` | Exact outputs of short seeded runs (golden values). A pure refactor must not change them |
| `test_known_bugs.py` | One strict-xfail test per open bug, written as the behaviour we want (currently none) |
| `test_fixed_bugs.py` | Regression tests for the bugs fixed so far |
| `test_rejection.py` | Routing of rejected customers (C1), including sub-networks |
| `test_api.py` | The public names exported by `pyqsys`, the old names as aliases, `.pqs` files with the new type names (identical results) |
| `test_pqs_format.py` | The `.pqs` specification (Documentation/6_pqs_format.md): every example file builds its reference network (`data/pqs_structures.json`), each rule of the format, each difference with the previous parser, error messages |
| `test_closed_subnetworks.py` | Closed networks of stations (and a station with a plain queue) against MVA; `start_nodes`; `summary()` names `station/node` |
| `test_distributions.py` | D, U, H2, Empirical: moments, seeds, M/G/1 against Pollaczek–Khinchine, parameter checks, use in `.pqs` |
| `test_routing.py` | Flow-splitter probabilities (≥ 0, adding up to 1) and destination counts, checked when the model is built, in Python and in `.pqs` files |
| `test_plot.py` | `pyqsys.plot`: CSV tables, the two plots for queues and sections, the message without matplotlib |
| `test_docs.py` | The code of every documentation chapter and of the README runs as written, and every complete `.pqs` example in them loads |
| `test_callbacks.py` | `add_listener()`: every event in order, filters, sub-network inner nodes, no stale end of service, `stop()`, results unchanged |
| `test_priorities.py` | Customer classes, PRIO and PRIO_PREEMPTIVE against Cobham's and the preemptive-resume formulas; one priority level = FIFO exactly; classes in `replicate()` and `.pqs` |
| `test_drain.py` | `run(..., drain=True)`: every customer leaves, no arrival after the limit, the run before the limit unchanged, listeners and `stop()` during the drain |
| `test_statistics.py` | `summary()` and its warm-up window (with an exact hand-computed case), `run(until=...)`, replications, confidence intervals, the Student-t table, batch means (theory, slices equal to `summary()` windows) |
| `test_impatience.py` | Balking (join probability 1/(n+1)) and reneging (M/M/1+M) against exact birth–death results; stale renege events; time-varying arrival rates (schedules, rate functions); `.pqs` |
| `test_routing_policies.py` | Routing by customer class; `Router` round robin against E2/M/1, join the shortest queue between M/M/2 and round robin; blocking after service against the exact Markov chain of a two-machine line, no customer lost, no preemption of a blocked customer; `.pqs` |
| `test_breakdowns_batches.py` | Breakdowns against the exact Markov chain, resume and restart, interrupted customers finish, blocked customers on a broken server; vacations against the decomposition result; batches against M^X/M/1, one server per customer of a batch; the drain ends; `.pqs` |
| `test_spread.py` | Percentiles of W and Wq (M/M/1, with replications), probability of waiting and service level (Erlang C), number distribution (M/M/1, M/M/1/K), whole-network times and losses (tandem, M/M/1/K), per-class results, blocked servers (Markov chain) |
| `test_decisions.py` | `compare()` (exact difference, common random numbers narrow the interval), `replicate_to_precision()` (stops at the target, same runs as `replicate()`), utilization of each server (Erlang B with ordered entry, preemption, breakdowns, blocking), `profile()` (daily schedule, slots, waits counted by arrival) |
| `test_analysis_tools.py` | MSER-5 warm-up (overloaded start, light queue, too-short run), busy periods (M/M/1 and fixed times), costs (M/M/c staffing optimum, parts, in `replicate()` and `compare()`), `to_rows()` and `to_dataframe()` |
| `theory.py` | The closed-form formulas used as reference |
| `helpers.py` | Model builders, `summary()` of a queue's metrics, and `ExitSpy`, which measures sojourn times and throughput *independently* of the library's metrics |

## How to read the results

- **Theory tests** are statistical: fixed seeds, long runs, 5–8 % tolerance. A failure means the simulator disagrees with queueing theory.
- **Known bugs are `xfail(strict=True)`.** They are expected to fail today. When you fix one, its test starts passing, and pytest reports it as `XPASS(strict)`, which counts as a failure. Remove the `xfail` marker in the same commit. A fix can't go unnoticed, and a bug can't silently come back.
- **Golden values** (`test_regression.py`) change for legitimate reasons when a fix changes results, for example C14 or a single seeded RNG. Check that the theory tests still pass, re-record the values, and say so in the commit message.
- `conftest.py` checks, around every test, that Python's and NumPy's *global* random generators were not touched. Every random draw in PyQSys must come from a node's own seeded generator (R1–R3). Tests that use a flow splitter or `run_CQN` therefore pass a `seed=` so that they stay deterministic.

## What the suite already revealed

Writing the tests turned up four more bugs, all now in `Analysis/1_analysis.md`: C12 (PS-queue metrics), C14 (L with rejections), C15 (`.pqs` destination lists) and C16 (closed-network metrics). In every one of these cases the **simulation is correct** and only the **metrics or the parser** are wrong. That supports the decision to keep the engine and rewrite the metrics and parser modules.
