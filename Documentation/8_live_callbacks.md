# Following a simulation live

`QueueSystem.add_listener()` calls a function of yours after every event of the simulation. Use it to watch a run as it happens: print progress, update a live plot, collect a statistic that `summary()` doesn't provide, or stop the run when something happens.

```python
from pyqsys import QueueSystem, Queue, Generator

qs = QueueSystem()
q = Queue("Q", distribution_param={"scale": 1/4, "seed": 1}, stat_indicator=True)
qs.add_queue(q)
qs.add_generator(Generator("G", distribution_param={"scale": 1/3.8, "seed": 2}), q)

longest = 0

def watch(event):
    global longest
    in_queue = len(q.list_waiting_customers) + len(q.list_customers_benning_served)
    longest = max(longest, in_queue)
    if in_queue >= 50:
        print("50 customers in the queue at t = %.1f: stopping" % event.time)
        qs.stop()

qs.add_listener(watch, event_types=["EVENT_ENTER_QUEUE"])
qs.run(until=100_000)
print("longest queue:", longest, "- simulated until", round(qs.end_time, 1))
```

## The event

The function receives a `SimulationEvent` with four fields:

| Field | Meaning |
|---|---|
| `time` | simulated time of the event |
| `type` | `"EVENT_GENERATE"` (a customer is created), `"EVENT_ENTER_QUEUE"` (it arrives at a node), `"EVENT_START_PROC"` (its service starts), `"EVENT_END_PROC"` (its service ends), `"EVENT_REJECT_ENTER"` (it is rejected by a full waiting room), `"EVENT_QUANTUM_END"` (a processor-sharing time slice ends) |
| `node` | the node concerned: inside a sub-network, the inner node, not the sub-network |
| `customer` | the customer (`None` for `EVENT_GENERATE`): its `customer_class`, `priority`, `processing_time` and `events` log are available |

The function is called **after** the event has been processed, so the node's state already includes it.

## Options

- `add_listener(callback, event_types=[...])`: receive only these event types. This is faster when you only need a few.
- `add_listener()` returns the callback. Pass it to `remove_listener()` to stop receiving events.
- Several listeners can be added. They are called in the order they were added.
- `qs.stop()`, called from a listener, ends the run after the current event. `qs.end_time` is then the time of that event, and `summary()` covers the run up to it.
- When a customer is interrupted (`PRIO_PREEMPTIVE`), its planned end of service never happens, so it is not reported.
- An error raised in a listener stops the run with that error.
- Listeners only observe: the results of a run are the same with or without them.
