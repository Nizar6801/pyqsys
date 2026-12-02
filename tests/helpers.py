"""Small helpers to build models and read results in tests."""
from pyqsys.node.pqs_generator import generator
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_distribution import distribution
from pyqsys.pqs_discipline import discipline
from pyqsys.pqs_queue_system import queue_system


def make_generator(lam, seed=1, name="GEN"):
    return generator(name, distribution.M, distribution_param={"scale": 1 / lam, "seed": seed})


def make_queue(mu, seed=2, name="Q", servers=1, waiting_room=None,
               disc=discipline.FIFO, dist=distribution.M, k=None):
    if dist == distribution.Ek:
        param = {"scale": 1 / (k * mu), "shape": k, "seed": seed}
    else:
        param = {"scale": 1 / mu, "seed": seed}
    return queue(name, waiting_room_capacity=waiting_room, server_capacity=servers,
                 service_dicipline=disc, service_process=dist,
                 distribution_param=param, stat_indicator=True)


def single_queue(lam, mu, customers, **queue_kwargs):
    """Generator -> one queue -> exit. Returns (system, queue)."""
    qs = queue_system()
    q = make_queue(mu, **queue_kwargs)
    qs.add_queue(q, None)
    qs.add_generator(make_generator(lam), q)
    qs.run(customers)
    return qs, q


def summary(q):
    """Read the library's own metrics for a queue (or ps_queue).

    Call it only once per queue: get_metrics("Full") is not idempotent (bug C6).
    """
    numbers, times = q.get_metrics("Full")
    last_n, last_t = numbers[-1], times[-1]
    return {
        "T": last_n[0],
        "rejected": last_n[5],
        "served": len(times) - 1,
        "L": last_n[6],
        "Lq": last_n[7],
        "W": last_t[4],
        "Wq": last_t[5],
    }


class ExitSpy:
    """Independent measurement that does not use the library's metrics.

    Wraps a node's `event_enter` and `send_to_next` to timestamp every visit.
    Install it *after* the node has been added to the system (that is when the
    callbacks are injected).

    records: list of (exit_time, customer, rejected, sojourn_time_of_this_visit)
    """

    def __init__(self, node):
        self.records = []
        self._entered = {}
        self._orig_enter = node.event_enter
        self._orig_next = node.send_to_next
        node.event_enter = self._enter
        node.send_to_next = self._exit

    def _enter(self, customer, time):
        self._entered[id(customer)] = time
        return self._orig_enter(customer, time)

    def _exit(self, time, node, customer, destination_queue_index=0, rejection_indicator=False):
        sojourn = time - self._entered.pop(id(customer))
        self.records.append((time, customer, rejection_indicator, sojourn))
        return self._orig_next(time, node, customer, destination_queue_index, rejection_indicator)

    def served(self):
        return [r for r in self.records if not r[2]]

    def sojourn_times(self):
        return [r[3] for r in self.served()]


def assert_close(measured, expected, rel, what=""):
    assert abs(measured - expected) <= rel * abs(expected), (
        f"{what}: simulated {measured:.4f} vs theory {expected:.4f} (tolerance {rel:.0%})"
    )
