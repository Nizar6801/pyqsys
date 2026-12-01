"""Routing of customers rejected by a full waiting room (bug C1, fixed).

A rejected customer goes to the rejection destination if one is set, otherwise it
leaves the system. It must never continue to the normal destination.
"""
from helpers import make_generator, make_queue, summary
from pyqsys.node.pqs_sub_queue_network import sub_network
from pyqsys.pqs_queue_system import queue_system

CUSTOMERS = 2000


def _small_queue():
    """Overloaded queue (lambda=4, mu=2) with 1 waiting place: rejects a lot."""
    return make_queue(2, seed=2, name="Q1", waiting_room=1)


def _sink(name, seed):
    """Fast queue with many servers: never rejects, only counts customers."""
    return make_queue(100, seed=seed, name=name, servers=50)


def test_rejected_customers_leave_the_system():
    qs = queue_system()
    q1, normal = _small_queue(), _sink("NORMAL", 3)
    qs.add_queue(normal, None)
    qs.add_queue(q1, normal)
    qs.add_generator(make_generator(4), q1)
    qs.run(CUSTOMERS)
    s1 = summary(q1)
    assert s1["rejected"] > 0
    assert summary(normal)["served"] <= s1["served"]


def test_rejected_customers_go_only_to_rejection_destination():
    qs = queue_system()
    q1, normal, overflow = _small_queue(), _sink("NORMAL", 3), _sink("OVERFLOW", 4)
    qs.add_queue(normal, None)
    qs.add_queue(overflow, None)
    qs.add_queue(q1, normal, overflow)
    qs.add_generator(make_generator(4), q1)
    qs.run(CUSTOMERS)
    s1 = summary(q1)
    assert summary(normal)["served"] <= s1["served"]
    assert summary(overflow)["served"] == s1["rejected"]


def _with_station(station_rejection_destination):
    """Generator -> STATION (sub-network holding Q1) -> NORMAL, with the station's
    own rejection destination set at the parent level."""
    qs = queue_system()
    q1, normal, overflow = _small_queue(), _sink("NORMAL", 3), _sink("OVERFLOW", 4)
    station = sub_network("STATION")
    station.add_queue(q1)
    qs.add_queue(normal, None)
    qs.add_queue(overflow, None)
    qs.add_sub_network(station, normal, overflow if station_rejection_destination else None)
    qs.add_generator(make_generator(4), station)
    qs.run(CUSTOMERS)
    return summary(q1), summary(normal), summary(overflow)


def test_sub_network_rejection_goes_to_the_stations_rejection_destination():
    s1, normal, overflow = _with_station(station_rejection_destination=True)
    assert s1["rejected"] > 0
    assert normal["served"] <= s1["served"]
    assert overflow["served"] == s1["rejected"]


def test_sub_network_rejection_without_destination_leaves_the_system():
    s1, normal, overflow = _with_station(station_rejection_destination=False)
    assert s1["rejected"] > 0
    assert normal["served"] <= s1["served"]
    assert overflow["served"] == 0


def test_sub_network_inner_rejection_destination():
    """A rejection destination set *inside* the sub-network takes precedence."""
    qs = queue_system()
    q1, inner, normal = _small_queue(), _sink("INNER", 5), _sink("NORMAL", 3)
    station = sub_network("STATION")
    station.add_queue(q1, None, inner)
    station.add_queue(inner, None)
    qs.add_queue(normal, None)
    qs.add_sub_network(station, normal)
    qs.add_generator(make_generator(4), station)
    qs.run(CUSTOMERS)
    s1 = summary(q1)
    assert s1["rejected"] > 0
    assert summary(inner)["served"] == s1["rejected"]
