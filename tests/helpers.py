"""Small helpers to build models and read results in tests."""
from pyqsys.node.pqs_generator import Generator
from pyqsys.node.pqs_queue import Queue
from pyqsys.pqs_distribution import Distribution
from pyqsys.pqs_discipline import Discipline
from pyqsys.pqs_queue_system import QueueSystem


def make_generator(lam, seed=1, name="GEN"):
    return Generator(name, Distribution.M, distribution_param={"scale": 1 / lam, "seed": seed})


def make_queue(mu, seed=2, name="Q", servers=1, waiting_room=None,
               disc=Discipline.FIFO, dist=Distribution.M, k=None):
    if dist == Distribution.Ek:
        param = {"scale": 1 / (k * mu), "shape": k, "seed": seed}
    else:
        param = {"scale": 1 / mu, "seed": seed}
    return Queue(name, waiting_room_capacity=waiting_room, server_capacity=servers,
                 service_discipline=disc, service_process=dist,
                 distribution_param=param, stat_indicator=True)


def single_queue(lam, mu, customers, **queue_kwargs):
    """Generator -> one queue -> exit. Returns (system, queue)."""
    qs = QueueSystem()
    q = make_queue(mu, **queue_kwargs)
    qs.add_queue(q, None)
    qs.add_generator(make_generator(lam), q)
    qs.run(customers)
    return qs, q


def summary(q):
    """Read the library's own metrics for a queue (or PSQueue), from get_metrics("Full").

    It can be called several times: get_metrics is idempotent since bug C6 was fixed
    (test_fixed_bugs.py::test_c6_get_metrics_is_idempotent).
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


def _random_params(rnd):
    return {"dist": rnd.distribution.name, "seed": rnd.seed,
            "scale": getattr(rnd, "scale", None), "shape": getattr(rnd, "shape", None)}


def network_structure(entries):
    """Plain-data description of a network (a QueueNetwork list of entries):
    for each node, its kind, type, name, parameters and destinations by name.
    Used to compare how two parsers build the same .pqs file."""
    from pyqsys import FlowSplitter, Generator, PSQueue, Queue, SectionEdge, SubNetwork

    def name(node):
        return None if node is None else node.get_queue_name()

    out = []
    for kind, node, destinations, rejection in entries:
        item = {"kind": kind, "type": type(node).__name__, "name": node.get_queue_name()}
        if isinstance(node, Generator):
            item["random"] = _random_params(node.rnd_generator)
        elif isinstance(node, (Queue, PSQueue)):
            item.update(servers=node.server_capacity, waiting_room=node.waiting_room_capacity,
                        discipline=node.service_discipline.name, random=_random_params(node.rnd_generator),
                        stats=node.metrics_2.collect_data)
            if isinstance(node, PSQueue):
                item["quantum"] = node.quantum
        elif isinstance(node, FlowSplitter):
            item["probabilities"] = list(node.probability_list)
        elif isinstance(node, SectionEdge):
            item["stats"] = node.metrics_2.collect_data
        if isinstance(node, SubNetwork):
            item["type"] = "SubNetwork:" + type(node).__name__.lower()
            item["members"] = network_structure(node.queue_network)
        # "no destination" is stored as None or [None] depending on the network:
        # both mean the customer leaves, so they compare equal here
        item["destinations"] = (None if destinations is None or list(destinations) == [None]
                                else [name(d) for d in destinations])
        item["rejection"] = name(rejection)
        out.append(item)
    return out
