# Notebooks

The [`notebooks/`](../notebooks/README.md) folder has Jupyter notebooks for learning queueing theory with pyqsys. Each one compares the simulation with the exact formulas, explains the result, and ends with exercises. They are saved with their results and figures, so you can read them on GitHub without running them.

| Notebook | You will learn |
|---|---|
| [1. A first queue](../notebooks/01_first_queue.ipynb) | build and run an M/M/1 model; compare with the formulas; Little's law; why queues explode as the load approaches 100 % |
| [2. Several servers: one queue or several?](../notebooks/02_servers_and_pooling.ipynb) | the M/M/c queue and the Erlang C formula; one shared queue, random choice and the shortest queue; the pooling effect |
| [3. How long to simulate](../notebooks/03_how_long_to_simulate.ipynb) | the warm-up; confidence intervals with replications; how the precision grows with the run length |
| [4. Case study: a call centre](../notebooks/04_call_centre.ipynb) | busy hours, impatient callers and several agents together; choosing the number of agents |
| [5. Several lines, a pool of servers](../notebooks/05_lines_and_servers.ipynb) | separate lines or one shared line; customers who change lines (jockeying) rebuild the shared line; priorities, preemption and reserved servers, against the exact formulas |
| [6. Several classes, their own networks](../notebooks/06_class_networks.ipynb) | each class with its own route through shared stations; the product form and the traffic equations; what a shared station costs one class when the other grows; customers who change class; revisits with stage classes |

To run them yourself:

```bash
pip install "git+https://github.com/Nizar6801/pyqsys.git" matplotlib jupyterlab
git clone https://github.com/Nizar6801/pyqsys.git
jupyter lab pyqsys/notebooks
```
