"""Class networks (Kelly networks, phase 1): the nodes are created once, the
network of each class is written on them with a ClassNetwork and added with
QueueSystem.add_routes(). A customer is routed by the network of its class,
whatever the nodes' own destinations (Documentation/design/design_class_networks.md).

These tests check the paths of single customers and the checks. The results
against the product form of Kelly networks come with the statistics per class
(phase 2).
"""
import pytest

from pyqsys import (ClassNetwork, Distribution, FlowSplitter, Generator, MultiQueue, PSQueue,
                    Queue, QueueSystem, Router, SectionEdge, SubNetwork)


# --- helpers -----------------------------------------------------------------------------

def queue(name, service=1.0, seed=1, **kwargs):
    """A queue with a fixed service time (exact paths), or exponential (seeded)."""
    if service is None:
        return Queue(name, distribution_param={"scale": 0.5, "seed": seed}, stat_indicator=True, **kwargs)
    return Queue(name, service_process=Distribution.D, distribution_param={"value": service},
                 stat_indicator=True, **kwargs)


def generator(name, cls, every=3.0, seed=None):
    """A generator of class `cls`: fixed interarrival times, or exponential with a seed."""
    if seed is None:
        return Generator(name, Distribution.D, {"value": every}, customer_class=cls)
    return Generator(name, Distribution.M, {"scale": every, "seed": seed}, customer_class=cls)


def collect(qs):
    """The customers that leave the network, as (customer, lost)."""
    left = []
    original = qs.queue_network._on_exit

    def hook(time, customer, rejected):
        left.append((customer, rejected))
        original(time, customer, rejected)
    qs.queue_network._on_exit = hook
    return left


def path(customer):
    """The nodes a customer entered, in order."""
    return [e["queue"].get_queue_name() for e in customer.events
            if e["type"] in ("EVENT_ENTER_QUEUE", "EVENT_ENTER_SUB_NT",
                             "EVENT_ENTER_SECTION", "EVENT_EXIT_SECTION")]


def paths_by_class(left):
    result = {}
    for customer, _ in left:
        result.setdefault(customer.customer_class, set()).add(tuple(path(customer)))
    return result


def payments():
    """FRAUD, AML and LEDGER, with the cards and the transfers of the design."""
    qs = QueueSystem()
    fraud, aml, ledger = queue("FRAUD", 0.5), queue("AML", 0.5), queue("LEDGER", 0.5)
    for q in (fraud, aml, ledger):
        qs.add_queue(q)
    card = ClassNetwork("card")
    card.add_generator(generator("cards", "card", 2.0), fraud)
    card.add_queue(fraud, ledger)
    card.add_queue(ledger, None)
    transfer = ClassNetwork("transfer")
    transfer.add_generator(generator("transfers", "transfer", 3.0), "AML")     # by name
    transfer.add_queue("AML", "LEDGER")
    transfer.add_queue("LEDGER", None)
    qs.add_routes(card)
    qs.add_routes(transfer)
    return qs, card, transfer


# --- each class follows its own network --------------------------------------------------

def test_each_class_follows_its_network():
    qs, _, _ = payments()
    left = collect(qs)
    qs.run(until=200)
    assert paths_by_class(left) == {"card": {("FRAUD", "LEDGER")},
                                    "transfer": {("AML", "LEDGER")}}
    assert all(not lost for _, lost in left)


def test_routes_in_opposite_directions():
    """A: Q1 -> Q2 and B: Q2 -> Q1. One destination per node cannot express it."""
    qs = QueueSystem()
    q1, q2 = queue("Q1", 0.5), queue("Q2", 0.5)
    qs.add_queue(q1)
    qs.add_queue(q2)
    a, b = ClassNetwork("A"), ClassNetwork("B")
    a.add_generator(generator("GA", "A", 2.0), q1)
    a.add_queue(q1, q2)
    a.add_queue(q2, None)
    b.add_generator(generator("GB", "B", 3.0), q2)
    b.add_queue(q2, q1)
    b.add_queue(q1, None)
    qs.add_routes(a)
    qs.add_routes(b)
    left = collect(qs)
    qs.run(until=100)
    assert paths_by_class(left) == {"A": {("Q1", "Q2")}, "B": {("Q2", "Q1")}}


def test_customers_without_a_class_network_use_the_nodes_destinations():
    qs = QueueSystem()
    q1, q2, q3 = queue("Q1", 0.5), queue("Q2", 0.5), queue("Q3", 0.5)
    qs.add_queue(q2)
    qs.add_queue(q3)
    qs.add_queue(q1, q3)                                   # the node's own destination
    qs.add_generator(generator("G_NONE", None, 3.0), q1)   # no class
    qs.add_generator(generator("G_OTHER", "other", 4.0), q1)  # a class without a network
    a = ClassNetwork("A")
    a.add_generator(generator("GA", "A", 5.0), q1)
    a.add_queue(q1, q2)
    a.add_queue(q2, None)
    qs.add_routes(a)
    left = collect(qs)
    qs.run(until=100)
    assert paths_by_class(left) == {None: {("Q1", "Q3")}, "other": {("Q1", "Q3")},
                                    "A": {("Q1", "Q2")}}


def test_a_class_network_for_a_class_nobody_has_changes_nothing():
    def run(extra):
        qs = QueueSystem()
        q1, q2 = queue("Q1", None, seed=3), queue("Q2", None, seed=4)
        qs.add_queue(q2)
        qs.add_queue(q1, q2)
        qs.add_generator(generator("G", None, 1.0, seed=5), q1)
        if extra:
            ghost = ClassNetwork("ghost")
            ghost.add_queue(q1, None)
            qs.add_routes(ghost)
        qs.run(until=2000)
        return qs.summary()
    assert run(False) == run(True)


def test_a_probabilistic_loop():
    """Cards: FRAUD, then half to LEDGER and half to DESK, and DESK back to FRAUD."""
    qs = QueueSystem()
    fraud, ledger, desk = queue("FRAUD", None, 1), queue("LEDGER", None, 2), queue("DESK", None, 3)
    for q in (fraud, ledger, desk):
        qs.add_queue(q)
    card = ClassNetwork("card")
    card.add_generator(generator("cards", "card", 4.0, seed=4), fraud)
    split = FlowSplitter("SPLIT", [0.5, 0.5], seed=5)        # not added to the system
    card.add_queue(fraud, split)
    card.add_flow_splitter(split, [ledger, desk])
    card.add_queue(desk, fraud)
    card.add_queue(ledger, None)
    qs.add_routes(card)
    left = collect(qs)
    qs.run(until=5000)
    loops = 0
    for customer, _ in left:
        p = [n for n in path(customer) if n != "SPLIT"]
        assert p[-1] == "LEDGER" and p.count("FRAUD") == p.count("DESK") + 1
        assert all(a == "FRAUD" for a in p[0::2])
        loops += p.count("DESK")
    assert 0.6 < loops / len(left) < 1.4                     # mean number of loops: 1


# --- routing nodes in class networks -----------------------------------------------------

def test_a_shared_router_chooses_among_the_destinations_of_the_class():
    qs = QueueSystem()
    qa1, qa2, qb = queue("QA1", None, 1), queue("QA2", None, 2), queue("QB", None, 3)
    for q in (qa1, qa2, qb):
        qs.add_queue(q)
    router = Router("R", policy="shortest_queue", seed=4)    # not added to the system
    a, b = ClassNetwork("A"), ClassNetwork("B")
    a.add_generator(generator("GA", "A", 1.0, seed=5), router)
    a.add_router(router, [qa1, qa2])
    a.add_queue(qa1, None)
    a.add_queue(qa2, None)
    b.add_generator(generator("GB", "B", 1.0, seed=6), router)
    b.add_router(router, [qb])
    b.add_queue(qb, None)
    qs.add_routes(a)
    qs.add_routes(b)
    left = collect(qs)
    qs.run(until=500)
    paths = paths_by_class(left)
    assert paths["A"] == {("R", "QA1"), ("R", "QA2")}
    assert paths["B"] == {("R", "QB")}


def test_round_robin_keeps_one_turn_per_list():
    qs = QueueSystem()
    q1, q2, q3 = queue("Q1", 0.1), queue("Q2", 0.1), queue("Q3", 0.1)
    for q in (q1, q2, q3):
        qs.add_queue(q)
    router = Router("R", policy="round_robin")
    a, b = ClassNetwork("A"), ClassNetwork("B")
    a.add_generator(generator("GA", "A", 1.0), router)
    a.add_router(router, [q1, q2])
    a.add_queue(q1, None)
    a.add_queue(q2, None)
    b.add_generator(generator("GB", "B", 1.0), router)
    b.add_router(router, [q3])
    b.add_queue(q3, None)
    qs.add_routes(a)
    qs.add_routes(b)
    left = collect(qs)
    qs.run(until=20)
    a_paths = [path(c)[1] for c, _ in sorted(left, key=lambda x: x[0].events[0]["time"])
               if c.customer_class == "A"]
    assert a_paths[:4] == ["Q1", "Q2", "Q1", "Q2"]


def test_a_section_edge_in_a_class_network():
    qs = QueueSystem()
    q1, q2 = queue("Q1", 0.5), queue("Q2", 0.5)
    qs.add_queue(q1)
    qs.add_queue(q2)
    section = SectionEdge("S", stat_indicator=True)
    a = ClassNetwork("A")
    a.add_generator(generator("GA", "A", 2.0), section)
    a.add_section_edge(section, [q1, q2])
    a.add_queue(q1, section)                              # leaving the section
    a.add_queue(q2, None)
    qs.add_routes(a)
    left = collect(qs)
    qs.run(until=50)
    assert paths_by_class(left) == {"A": {("S", "Q1", "S", "Q2")}}


def test_psqueue_and_multiqueue_in_class_networks():
    qs = QueueSystem()
    ps = PSQueue("PS", service_process=Distribution.D, distribution_param={"value": 0.5},
                 stat_indicator=True)
    mq = MultiQueue("MQ", lines=2, servers=2, service_process=Distribution.D,
                    distribution_param={"value": 0.5}, stat_indicator=True)
    qs.add_ps_queue(ps)
    qs.add_multi_queue(mq)
    a = ClassNetwork("A")
    a.add_generator(generator("GA", "A", 2.0), ps)
    a.add_ps_queue(ps, mq)
    a.add_multi_queue(mq, None)
    qs.add_routes(a)
    left = collect(qs)
    qs.run(until=50)
    assert paths_by_class(left) == {"A": {("PS", "MQ")}}


# --- rejections and blocking -------------------------------------------------------------

def test_rejection_destinations_per_class():
    """Q1 has no waiting room. Rejected A customers go to REVIEW, rejected B are lost."""
    qs = QueueSystem()
    q1, review = queue("Q1", 1.0, waiting_room_capacity=0), queue("REVIEW", 0.1)
    qs.add_queue(q1)
    qs.add_queue(review)
    a, b = ClassNetwork("A"), ClassNetwork("B")
    a.add_generator(generator("GA", "A", 0.3), q1)
    a.add_queue(q1, None, rejection_destination=review)
    a.add_queue(review, None)
    b.add_generator(generator("GB", "B", 0.7), q1)
    b.add_queue(q1, None)
    qs.add_routes(a)
    qs.add_routes(b)
    left = collect(qs)
    qs.run(until=50)
    a_rejected = [c for c, lost in left if c.customer_class == "A" and path(c) == ["Q1", "REVIEW"]]
    b_lost = [c for c, lost in left if c.customer_class == "B" and lost]
    assert a_rejected and b_lost
    assert not any(lost for c, lost in left if c.customer_class == "A")
    assert not any("REVIEW" in path(c) for c, _ in left if c.customer_class == "B")


def test_blocking_follows_the_class_network():
    """Q1 sends A to Q2, which blocks its senders and has no waiting room; B leaves
    after Q1 and is never blocked by Q2."""
    qs = QueueSystem()
    q1 = queue("Q1", 0.2, server_capacity=3)
    q2 = Queue("Q2", waiting_room_capacity=0, block_senders=True, service_process=Distribution.D,
               distribution_param={"value": 2.0}, stat_indicator=True)
    qs.add_queue(q2)
    qs.add_queue(q1)
    a, b = ClassNetwork("A"), ClassNetwork("B")
    a.add_generator(generator("GA", "A", 0.5), q1)
    a.add_queue(q1, q2)
    a.add_queue(q2, None)
    b.add_generator(generator("GB", "B", 0.5), q1)
    b.add_queue(q1, None)
    qs.add_routes(a)
    qs.add_routes(b)
    left = collect(qs)
    qs.run(until=100)

    def blocked(c):
        return any(e["type"] == "EVENT_BLOCKED" for e in c.events)
    assert any(blocked(c) for c, _ in left if c.customer_class == "A")
    assert not any(blocked(c) for c, _ in left if c.customer_class == "B")


# --- sub-networks ------------------------------------------------------------------------

def station_with(inner_rejection=False):
    station = SubNetwork("STATION")
    inner = queue("INNER", 1.0, waiting_room_capacity=0)
    if inner_rejection:
        spare = queue("SPARE", 0.1)
        station.add_queue(inner, None, spare)
        station.add_queue(spare, None)
    else:
        station.add_queue(inner, None)
    return station


def test_a_sub_network_as_a_node_of_a_class_network():
    qs = QueueSystem()
    station, q2 = station_with(), queue("Q2", 0.5)
    qs.add_sub_network(station)
    qs.add_queue(q2)
    a = ClassNetwork("A")
    a.add_generator(generator("GA", "A", 3.0), station)
    a.add_sub_network(station, q2)
    a.add_queue(q2, None)
    qs.add_routes(a)
    left = collect(qs)
    qs.run(until=50)
    assert paths_by_class(left) == {"A": {("STATION", "INNER", "Q2")}}


@pytest.mark.parametrize("inner_rejection", [False, True])
def test_a_rejection_inside_a_sub_network(inner_rejection):
    """Without an inner rejection destination, the station's rejection destination
    of the class applies; with one, the customer stays inside and goes on."""
    qs = QueueSystem()
    station, q2, review = station_with(inner_rejection), queue("Q2", 0.1), queue("REVIEW", 0.1)
    qs.add_sub_network(station)
    qs.add_queue(q2)
    qs.add_queue(review)
    a = ClassNetwork("A")
    a.add_generator(generator("GA", "A", 0.4), station)
    a.add_sub_network(station, q2, rejection_destination=review)
    a.add_queue(q2, None)
    a.add_queue(review, None)
    qs.add_routes(a)
    left = collect(qs)
    qs.run(until=30)
    paths = paths_by_class(left)["A"]
    if inner_rejection:
        assert paths == {("STATION", "INNER", "Q2"), ("STATION", "INNER", "SPARE", "Q2")}
    else:
        assert paths == {("STATION", "INNER", "Q2"), ("STATION", "INNER", "REVIEW")}


def test_a_generator_inside_a_sub_network_must_be_in_the_class_network():
    """The sub-network must be a node of the class network of the classes its
    generators create. (Generators inside a sub-network are not started by run()
    today, a separate issue: only the check is tested here.)"""
    qs = QueueSystem()
    station = SubNetwork("STATION")
    inner = queue("INNER", 0.5)
    station.add_queue(inner, None)
    station.add_generator(generator("G_IN", "A", 2.0), inner)
    q2 = queue("Q2", 0.5)
    qs.add_queue(q2)
    qs.add_sub_network(station)
    a = ClassNetwork("A")
    a.add_queue(q2, None)
    qs.add_routes(a)
    with pytest.raises(ValueError, match="sub-network STATION creates customers of class 'A'"):
        qs.run(until=20)


# --- a generator outside the class network ------------------------------------------------

def test_a_system_generator_leading_into_the_class_network():
    qs = QueueSystem()
    q1, q2 = queue("Q1", 0.5), queue("Q2", 0.5)
    qs.add_queue(q1, None)
    qs.add_queue(q2)
    qs.add_generator(generator("GA", "A", 2.0), q1)      # in the system, not in the class network
    a = ClassNetwork("A")
    a.add_queue(q1, q2)
    a.add_queue(q2, None)
    qs.add_routes(a)
    left = collect(qs)
    qs.run(until=20)
    assert paths_by_class(left) == {"A": {("Q1", "Q2")}}


def test_a_system_generator_leading_outside_the_class_network():
    qs = QueueSystem()
    q1, q2 = queue("Q1", 0.5), queue("Q2", 0.5)
    qs.add_queue(q1, None)
    qs.add_queue(q2)
    qs.add_generator(generator("GA", "A", 2.0), q1)
    a = ClassNetwork("A")
    a.add_queue(q2, None)
    qs.add_routes(a)
    with pytest.raises(ValueError, match="generator GA creates customers of class 'A', but sends "
                                         "them to Q1, which is not in the class network"):
        qs.run(until=20)


# --- the API -----------------------------------------------------------------------------

def test_class_networks_and_a_class_gets_its_network_once():
    qs, card, transfer = payments()
    assert qs.class_networks() == {"card": card, "transfer": transfer}
    nodes = list(qs.queue_network.queue_network)
    short = ClassNetwork("card")
    short.add_generator(generator("cards2", "card", 2.0), "FRAUD")
    short.add_queue("FRAUD", None)
    with pytest.raises(ValueError, match="class 'card' already has a network"):
        qs.add_routes(short)
    assert qs.class_networks()["card"] is card             # nothing changed
    assert list(qs.queue_network.queue_network) == nodes
    left = collect(qs)
    qs.run(until=30)
    assert ("FRAUD",) not in {tuple(path(c)) for c, _ in left}


def test_closed_networks_are_not_supported_yet():
    qs, _, _ = payments()
    with pytest.raises(NotImplementedError, match="closed networks"):
        qs.run_CQN(3, 10)


# --- checks ------------------------------------------------------------------------------

def _system():
    qs = QueueSystem()
    q1, q2 = queue("Q1"), queue("Q2")
    qs.add_queue(q1)
    qs.add_queue(q2)
    return qs, q1, q2


def test_a_class_network_needs_a_class():
    with pytest.raises(ValueError, match="needs a class"):
        ClassNetwork(None)
    with pytest.raises(TypeError, match="hashable"):
        ClassNetwork(["A"])


def test_add_routes_takes_a_class_network():
    qs, _, _ = _system()
    with pytest.raises(TypeError, match="takes a ClassNetwork"):
        qs.add_routes({"A": ["Q1"]})
    with pytest.raises(ValueError, match="is empty"):
        qs.add_routes(ClassNetwork("A"))


def test_a_queue_must_be_in_the_system():
    qs, q1, _ = _system()
    a = ClassNetwork("A")
    a.add_queue(q1, None)
    a.add_queue(queue("OUTSIDE"), None)
    with pytest.raises(ValueError, match="'OUTSIDE' is not in the system: add the queues"):
        qs.add_routes(a)


def test_an_unknown_name():
    qs, _, _ = _system()
    a = ClassNetwork("A")
    a.add_queue("NOPE", None)
    with pytest.raises(ValueError, match="no node named 'NOPE'"):
        qs.add_routes(a)


def test_a_node_of_the_wrong_kind():
    qs, q1, _ = _system()
    a = ClassNetwork("A")
    a.add_ps_queue(q1, None)
    with pytest.raises(TypeError, match="Q1 is a Queue, not a PSQueue"):
        qs.add_routes(a)


def test_a_node_added_twice():
    qs, q1, _ = _system()
    a = ClassNetwork("A")
    a.add_queue(q1, None)
    with pytest.raises(ValueError, match="added twice"):
        a.add_queue(q1, None)
    b = ClassNetwork("B")
    b.add_queue(q1, None)
    b.add_queue("Q1", None)                             # the same node, by name
    with pytest.raises(ValueError, match="added twice"):
        qs.add_routes(b)


def test_a_generator_of_another_class():
    qs, q1, _ = _system()
    a = ClassNetwork("A")
    a.add_generator(generator("GB", "B"), q1)
    a.add_queue(q1, None)
    with pytest.raises(ValueError, match="generator GB creates customers of class 'B'"):
        qs.add_routes(a)


def test_a_destination_outside_the_class_network():
    qs, q1, q2 = _system()
    a = ClassNetwork("A")
    a.add_queue(q1, q2)
    with pytest.raises(ValueError, match="Q1 sends customers to Q2, which is not in this class network"):
        qs.add_routes(a)
    b = ClassNetwork("B")
    b.add_queue(q1, None, rejection_destination=q2)
    with pytest.raises(ValueError, match="Q1 sends customers to Q2"):
        qs.add_routes(b)


def test_splitter_and_router_checks():
    qs, q1, q2 = _system()
    a = ClassNetwork("A")
    a.add_flow_splitter(FlowSplitter("S", [0.5, 0.5]), [q1])
    a.add_queue(q1, None)
    with pytest.raises(ValueError, match="has 2 probabilities but 1 destinations"):
        qs.add_routes(a)
    b = ClassNetwork("B")
    r = Router("R", policy="jsq_d", d=3)
    b.add_router(r, [q1, q2])
    b.add_queue(q1, None)
    b.add_queue(q2, None)
    with pytest.raises(ValueError, match="d = 3 but only 2 destinations"):
        qs.add_routes(b)
    c = ClassNetwork("C")
    s2 = FlowSplitter("S2", [1.0])
    c.add_router(Router("R2"), [s2])
    c.add_flow_splitter(s2, [q1])
    c.add_queue(q1, None)
    with pytest.raises(TypeError, match="every destination must be a queue"):
        qs.add_routes(c)


def test_a_routing_node_with_the_name_of_another_node():
    qs, q1, _ = _system()
    a = ClassNetwork("A")
    a.add_flow_splitter(FlowSplitter("Q1", [1.0]), [q1])
    a.add_queue(q1, None)
    with pytest.raises(ValueError, match="another node of the system is already named 'Q1'"):
        qs.add_routes(a)


def test_a_failed_add_routes_changes_nothing():
    qs, q1, q2 = _system()
    bad = ClassNetwork("A")
    bad.add_flow_splitter(FlowSplitter("S", [1.0]), [q1])
    bad.add_queue(q1, q2)                                 # Q2 is not in it
    with pytest.raises(ValueError):
        qs.add_routes(bad)
    assert qs.class_networks() == {}
    assert qs.queue_network.get_queue_by_name("S") is None
