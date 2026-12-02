# Data

The example scripts in [`examples/`](../examples) write their simulation results here as CSV files, named after the script:

- `<example>_metrics.csv`: one row per event: time, interval length, customers waiting, in service, in system, rejected so far, average number in system, average number waiting
- `<example>_metrics_time.csv`: one row per departure: time, waiting time, service time, total time, mean time in system, mean waiting time

The files are generated outputs and are not stored in git: they are large (up to ~8 MB each) and quick to recreate. To regenerate them all (about a minute):

```bash
pip install -e ".[plot]"
for f in examples/*.py; do MPLBACKEND=Agg python "$f"; done
```

(`MPLBACKEND=Agg` skips the plot windows.) Section-based examples write the section metrics, which have fewer columns.
