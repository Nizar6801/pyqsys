# Examples

Each script builds a model, runs it, saves its metrics as CSV files in [`../Data`](../Data/README.md), and plots the running averages (except 12, which prints a table). The plots and CSV files come from `pyqsys.plot` (`plot_running_averages`, `plot_compare`, `plot_time_distribution`, `plot_number_distribution`, `save_csv`, `save_summary_csv`).

```bash
pip install -e ".[plot]"                  # pyqsys + matplotlib
python examples/01_mm1_queue.py           # opens the plot window
MPLBACKEND=Agg python examples/01_mm1_queue.py   # no window (e.g. on a server)
```

| Script | Model |
|---|---|
| `01_mm1_queue.py` | M/M/1 queue |
| `01b_mm1k_queue.py` | M/M/1/4: one server and 3 waiting places |
| `02_network_with_one_queue.py` | A network with one M/M/1 queue inside a measured section |
| `03_flow_splitter.py` | A flow splitter that sends customers to two M/M/1 queues |
| `04_tandem_queues.py` | M/M/1 queues in tandem |
| `05_limited_waiting_room.py` | M/M/1 queue with a limited waiting room (rejections) |
| `06_jackson_network.py` | Jackson network: three queues with probabilistic routing |
| `06b_jackson_network_multiple_arrivals.py` | The same Jackson network with three arrival streams |
| `07_processor_sharing_queue.py` | M/M/1 queue with processor sharing (time-share service) |
| `08_e2m1_queue.py` | E2/M/1 queue: Erlang-2 arrivals, exponential service |
| `09_spt_queue.py` | M/M/1 queue served Shortest Processing Time first |
| `10_sub_network.py` | A sub-network ("station") holding one queue |
| `10b_sub_network_stations.py` | Several stations built from the same sub-network |
| `11_closed_network.py` | Closed network: a fixed population circulating between three queues |
| `12_confidence_intervals.py` | M/M/1 with warm-up and 30 replications: 95 % confidence intervals next to theory (no plot, no CSV) |
| `13_waiting_time_distribution.py` | M/M/4: percentiles of the waiting time, probability of waiting and service level next to Erlang C; plots of the waiting-time and number distributions; the results table as CSV |

The same kind of models, written as declarative `.pqs` files, are in [`../Test_pqs_files`](../Test_pqs_files).
