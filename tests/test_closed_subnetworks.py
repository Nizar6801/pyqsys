"""Closed networks whose nodes are sub-networks (stations)."""
import pytest

import theory
from helpers import ExitSpy, assert_close, make_queue
from pyqsys import QueueSystem, SubNetwork

POPULATION, HORIZON = 5, 3000.0


def station(name, mu, seed):
    s = SubNetwork(name)
    q = make_queue(mu, seed=seed, name=name + "_Q")
    s.add_queue(q)
    return s, q


@pytest.mark.slow
def test_closed_network_of_two_stations_matches_mva():
    """S1 -> S2 -> S1 ..., each station holding one exponential server."""
    qs = QueueSystem(seed=1)
    s1, q1 = station("S1", 10, 3)
    s2, q2 = station("S2", 5, 4)
    qs.add_sub_network(s1, s2)
    qs.add_sub_network(s2, s1)
    qs.run_CQN(POPULATION, HORIZON)

    th = theory.mva([10, 5], [[0, 1], [1, 0]], POPULATION)
    summaries = qs.summary(warmup=50)
    assert set(summaries) == {"S1/S1_Q", "S2/S2_Q"}     # the queues inside the stations
    for i, name in enumerate(("S1/S1_Q", "S2/S2_Q")):
        s = summaries[name]
        assert_close(s["throughput"], th["X"][i], 0.04, "station %d throughput" % (i + 1))
        assert_close(s["W"], th["W"][i], 0.06, "station %d W" % (i + 1))
        assert_close(s["L"], th["L"][i], 0.06, "station %d L" % (i + 1))


@pytest.mark.slow
def test_station_and_plain_queue_together():
    qs = QueueSystem(seed=2)
    s1, q1 = station("S1", 8, 5)
    q2 = make_queue(6, seed=6, name="PLAIN")
    qs.add_sub_network(s1, q2)
    qs.add_queue(q2, s1)
    qs.run_CQN(POPULATION, HORIZON)
    th = theory.mva([8, 6], [[0, 1], [1, 0]], POPULATION)
    summaries = qs.summary(warmup=50)
    assert_close(summaries["PLAIN"]["L"], th["L"][1], 0.06, "plain queue L")
    assert_close(summaries["S1/S1_Q"]["L"], th["L"][0], 0.06, "station L")


def test_start_nodes_place_every_customer():
    qs = QueueSystem(seed=1)
    s1, q1 = station("S1", 1, 3)
    s2, q2 = station("S2", 1, 4)
    qs.add_sub_network(s1, s2)
    qs.add_sub_network(s2, s1)
    spy = ExitSpy(q2)
    qs.run_CQN(4, 0.001, start_nodes=[s2])   # stop almost at once
    # all 4 customers started in S2: one in service, three waiting
    assert len(q2.list_customers_benning_served) + len(q2.list_waiting_customers) + len(spy.records) == 4
    assert len(q1.list_customers_benning_served) + len(q1.list_waiting_customers) <= len(spy.records)


def test_start_nodes_validation():
    qs = QueueSystem(seed=1)
    s1, _ = station("S1", 1, 3)
    other, _ = station("OTHER", 1, 4)
    qs.add_sub_network(s1, s1)
    with pytest.raises(ValueError, match="'OTHER' is not part of the network"):
        qs.run_CQN(2, 10, start_nodes=[other])


def test_a_closed_network_needs_somewhere_to_start():
    with pytest.raises(ValueError, match="at least one queue or sub-network"):
        QueueSystem(seed=1).run_CQN(2, 10)
