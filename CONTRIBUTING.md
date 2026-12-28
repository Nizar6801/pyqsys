# Contributing to pyqsys

Thank you for your interest. Bug reports, questions, ideas and pull requests are all welcome.

## Reporting a bug or asking a question

Open an [issue](https://github.com/Nizar6801/pyqsys/issues). For a bug, please give:

- the pyqsys version (`python -c "import pyqsys; print(pyqsys.__version__)"`) and your Python version;
- a short script, or a `.pqs` model, that shows the problem, with fixed seeds;
- what you expected, and what you got. If you compare with a formula of queueing theory, say which one.

## Setting up

```bash
git clone https://github.com/Nizar6801/pyqsys.git
cd pyqsys
pip install -e ".[dev]"          # editable install, with the test tools
pip install -e ".[docs]"         # to build the website: mkdocs serve
```

## Running the tests

```bash
pytest -m "not slow"    # quick checks, about a minute
pytest                  # full suite, with the long statistical runs: 10 to 20 minutes
```

`tests/test_docs.py` runs every code block of the documentation chapters and loads every `.pqs` model in them, so the documented numbers stay true.

## Making a change

- One change per branch and per pull request. Continuous integration runs the full suite on Linux (Python 3.10 to 3.14) and Windows, builds the package and the website.
- **Test against theory where you can.** A new modelling feature comes with a test that compares the simulator with an exact result (`tests/theory.py` holds the formulas), judged by a confidence interval or a tolerance that the test explains. A hand-driven case with fixed times, where every time can be checked by hand, is welcome too.
- Keep runs reproducible: give seeds in tests, and draw secondary random numbers from their own streams (see `derived_rng` in `pyqsys/pqs_distribution.py`).
- Document the feature in the chapter it belongs to (`Documentation/`), with an example whose printed numbers are the ones the code gives.
- Add a line to the `Unreleased` section of [CHANGELOG.md](CHANGELOG.md).
- For a larger feature, a short design first helps: see the examples in [`Documentation/design/`](Documentation/design/).

## Ideas

The JOSS paper and the design documents list what pyqsys does not do yet, for example service times that depend on the customer class at the same queue, server schedules, fork and join, or state-dependent service rates. If you would like to work on one, open an issue first so we can agree on the design.
