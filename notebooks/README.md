# Notebooks

Jupyter notebooks for learning queueing theory with pyqsys. Each one compares the simulation with the exact formulas and ends with exercises.

| Notebook | Topics |
|---|---|
| [01_first_queue](01_first_queue.ipynb) | M/M/1, the formulas, Little's law, the load curve |
| [02_servers_and_pooling](02_servers_and_pooling.ipynb) | M/M/c, Erlang C, one shared queue vs separate queues vs the shortest queue |
| [03_how_long_to_simulate](03_how_long_to_simulate.ipynb) | warm-up, replications, confidence intervals, run length |
| [04_call_centre](04_call_centre.ipynb) | a case study: busy hours, impatient callers, staffing |
| [05_lines_and_servers](05_lines_and_servers.ipynb) | several lines and a pool of servers (`MultiQueue`): separate vs shared lines, jockeying, priorities, preemption, reserved servers |
| [06_class_networks](06_class_networks.ipynb) | several classes with their own routes through shared stations (Kelly networks): the product form, what a shared station costs, class switching, revisits with stage classes |

Run them with:

```bash
pip install -e "..[notebooks]"
jupyter lab
```

They are saved with their outputs. After changing one, save it with fresh outputs: `python run_notebooks.py`. CI runs them all with `python notebooks/run_notebooks.py --check`.
