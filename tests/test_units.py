"""Unit tests for the small building blocks: scheduler, distributions, customer, nodes."""
import numpy as np
import pytest

from pyqsys.pqs_customer import customer
from pyqsys.pqs_distribution import distribution, random_generator
from pyqsys.pqs_scheduler import scheduler
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

from helpers import make_queue


# --- scheduler -------------------------------------------------------------

def node(name="N"):
    return qn_abstract_object(name)


def test_scheduler_pops_events_in_time_order():
    s = scheduler()
    n = node()
    for t in (5.0, 1.0, 3.0, 0.0, 4.0):
        s.schedule("E", n, None, t)
    times = [s.get_next_event().time for _ in range(5)]
    assert times == [0.0, 1.0, 3.0, 4.0, 5.0]
    assert s.get_next_event() is None


def test_scheduler_keeps_insertion_order_for_equal_times():
    """Ties are served first-scheduled-first. A future heap-based scheduler must keep this."""
    s = scheduler()
    n = node()
    for label in ("a", "b", "c"):
        s.schedule(label, n, None, 2.0)
    assert [s.get_next_event().type for _ in range(3)] == ["a", "b", "c"]


def test_scheduler_tracks_current_time_and_count():
    s = scheduler()
    n = node()
    s.schedule("E", n, None, 2.5)
    s.schedule("E", n, None, 7.0)
    assert s.get_event_count() == 2
    assert s.get_current_time() == 0
    s.get_next_event()
    assert s.get_current_time() == 2.5
    assert s.get_event_count() == 1


@pytest.mark.parametrize("args, exc", [
    (("E", "not a node", None, 1.0), TypeError),
    (("E", None, "not a customer", 1.0), TypeError),
    (("E", None, None, -1.0), ValueError),
])
def test_scheduler_validates_arguments(args, exc):
    s = scheduler()
    args = tuple(node() if a is None and i == 1 else a for i, a in enumerate(args))
    with pytest.raises(exc):
        s.schedule(*args)


# --- distributions --------------------------------------------------------

def test_exponential_mean():
    g = random_generator(distribution.M, scale=0.25, seed=1)
    x = np.array([g.get_random() for _ in range(50_000)])
    assert abs(x.mean() - 0.25) < 0.01


def test_erlang_mean_and_variance():
    k, scale = 3, 1 / 12
    g = random_generator(distribution.Ek, scale=scale, shape=k, seed=1)
    x = np.array([g.get_random() for _ in range(50_000)])
    assert abs(x.mean() - k * scale) < 0.01
    assert abs(x.var() - k * scale**2) < 0.002


def test_same_seed_gives_same_sequence():
    a = random_generator(distribution.M, scale=1, seed=42)
    b = random_generator(distribution.M, scale=1, seed=42)
    assert [a.get_random() for _ in range(10)] == [b.get_random() for _ in range(10)]


def test_distribution_requires_its_parameters():
    with pytest.raises(ValueError):
        random_generator(distribution.M, seed=1)  # no scale
    with pytest.raises(ValueError):
        random_generator(distribution.Ek, scale=1)  # no shape


# --- customer --------------------------------------------------------------

def test_customer_processing_time_bookkeeping():
    c = customer(1)
    c.set_processing_time(2.0)
    c.update_consumed_time(0.5)
    assert c.get_processing_time() == (2.0, 0.5)
    with pytest.raises(ValueError):
        c.update_consumed_time(2.0)  # would exceed the processing time


@pytest.mark.parametrize("value, exc", [(1, TypeError), (0.0, ValueError), (-1.0, ValueError)])
def test_customer_rejects_invalid_processing_time(value, exc):
    with pytest.raises(exc):
        customer(1).set_processing_time(value)


def test_customer_event_log():
    c = customer(7)
    n = node()
    c.add_event(n, "EVENT_ENTER_QUEUE", 1.5)
    assert c.events == [{"queue": n, "type": "EVENT_ENTER_QUEUE", "time": 1.5}]


# --- nodes -----------------------------------------------------------------

def test_flow_splitter_rejects_probabilities_above_one():
    with pytest.raises(ValueError):
        flow_splitter("S", [0.7, 0.6])


def test_queue_event_enter_rejects_non_customer():
    q = make_queue(1.0)
    with pytest.raises(TypeError):
        q.event_enter("not a customer", 0.0)


def test_node_name():
    assert make_queue(1.0, name="Q42").get_queue_name() == "Q42"
