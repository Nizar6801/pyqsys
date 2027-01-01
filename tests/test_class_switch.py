"""ClassSwitch (Kelly networks, phase 3): a node that changes the class of the
customers going through it. With class networks, the customer then follows the
network of its new class (Documentation/design/design_class_networks.md, section 8).
"""
import pytest

from helpers import assert_close
from pyqsys import (ClassNetwork, ClassSwitch, Distribution, FlowSplitter, Generator, Queue,
                    QueueSystem, SubNetwork, replicate, to_rows)


def queue(name, service=0.5, seed=None):
    if seed is None:
        return Queue(name, service_process=Distribution.D, distribution_param={"value": service},
                     stat_indicator=True)
    return Queue(name, distribution_param={"scale": service, "seed": seed}, stat_indicator=True)


def generator(name, cls, every=2.0, seed=None, priority=0):
    if seed is None:
        return Generator(name, Distribution.D, {"value": every}, customer_class=cls, priority=priority)
    return Generator(name, Distribution.M, {"scale": every, "seed": seed}, customer_class=cls,
                     priority=priority)


def collect(qs):
    left = []
    original = qs.queue_network._on_exit

    def hook(time, customer, rejected):
        left.append(customer)
        original(time, customer, rejected)
    qs.queue_network._on_exit = hook
    return left


def path(customer):
    return tuple(e["queue"].get_queue_name() for e in customer.events
                 if e["type"] in ("EVENT_ENTER_QUEUE", "EVENT_ENTER_SUB_NT"))


def changes(customer):
    return [(e["from"], e["to"]) for e in customer.events if e["type"] == "EVENT_CLASS_CHANGE"]


def payments_with_review(seed=1, review=0.3, priorities=None, fixed=True):
    """Cards: FRAUD -> SW -> LEDGER; at SW a share `review` becomes "review":
    SW -> MANUAL -> LEDGER. Transfers: AML -> SW (passes unchanged) -> LEDGER."""
    qs = QueueSystem()
    if fixed:
        fraud, aml, manual, ledger = queue("FRAUD"), queue("AML"), queue("MANUAL"), queue("LEDGER", 0.2)
    else:
        fraud, aml = queue("FRAUD", 1.0, seed), queue("AML", 1 / 0.8, seed + 1)
        manual, ledger = queue("MANUAL", 2.0, seed + 2), queue("LEDGER", 1.0, seed + 3)
    for q in (fraud, aml, manual, ledger):
        qs.add_queue(q)
    sw = ClassSwitch("SW", {"card": {"card": 1 - review, "review": review}}, seed=seed + 4,
                     priorities=priorities)
    card, transfer, rev = ClassNetwork("card"), ClassNetwork("transfer"), ClassNetwork("review")
    if fixed:
        card.add_generator(generator("cards", "card", 2.0, priority=1), fraud)
        transfer.add_generator(generator("transfers", "transfer", 3.0, priority=1), aml)
    else:
        card.add_generator(generator("cards", "card", 1 / 0.4, seed + 5), fraud)
        transfer.add_generator(generator("transfers", "transfer", 1 / 0.3, seed + 6), aml)
    card.add_queue(fraud, sw)
    card.add_class_switch(sw, ledger)
    card.add_queue(ledger, None)
    transfer.add_queue(aml, sw)
    transfer.add_class_switch(sw, ledger)
    transfer.add_queue(ledger, None)
    rev.add_class_switch(sw, manual)
    rev.add_queue(manual, ledger)
    rev.add_queue(ledger, None)
    for network in (card, transfer, rev):
        qs.add_routes(network)
    return qs, sw


# --- the class change ---------------------------------------------------------------------

def test_a_customer_follows_the_network_of_its_new_class():
    qs, sw = payments_with_review()
    left = collect(qs)
    qs.run(until=400)
    reviewed = [c for c in left if c.customer_class == "review"]
    kept = [c for c in left if c.initial_class == "card" and c.customer_class == "card"]
    assert reviewed and kept
    assert {path(c) for c in reviewed} == {("FRAUD", "SW", "MANUAL", "LEDGER")}
    assert {path(c) for c in kept} == {("FRAUD", "SW", "LEDGER")}
    assert all(c.initial_class == "card" and changes(c) == [("card", "review")] for c in reviewed)
    assert all(changes(c) == [] for c in kept)


def test_a_class_that_is_not_listed_goes_through_unchanged():
    qs, sw = payments_with_review()
    left = collect(qs)
    qs.run(until=400)
    transfers = [c for c in left if c.initial_class == "transfer"]
    assert transfers
    assert all(c.customer_class == "transfer" and changes(c) == [] for c in transfers)
    assert {path(c) for c in transfers} == {("AML", "SW", "LEDGER")}
    assert all(old == "card" for old, _ in sw.changes)          # only cards are drawn


def test_stage_classes_give_a_deterministic_revisit():
    """B: Q1 -> Q3 -> Q1 -> exit, written B1: Q1 -> Q3 -> SW, and B2: SW -> Q1."""
    qs = QueueSystem()
    q1, q3 = queue("Q1"), queue("Q3")
    qs.add_queue(q1)
    qs.add_queue(q3)
    sw = ClassSwitch("SW", {"B1": {"B2": 1.0}})
    b1, b2 = ClassNetwork("B1"), ClassNetwork("B2")
    b1.add_generator(generator("GB", "B1", 3.0), q1)
    b1.add_queue(q1, q3)
    b1.add_queue(q3, sw)
    b1.add_class_switch(sw, None)          # never used: every B1 becomes a B2
    b2.add_class_switch(sw, q1)
    b2.add_queue(q1, None)
    qs.add_routes(b1)
    qs.add_routes(b2)
    left = collect(qs)
    qs.run(until=60)
    assert left and {path(c) for c in left} == {("Q1", "Q3", "SW", "Q1")}
    assert all(c.initial_class == "B1" and c.customer_class == "B2" for c in left)


def test_the_priority_option():
    qs, _ = payments_with_review(priorities={"review": 0})
    left = collect(qs)
    qs.run(until=400)
    assert {c.priority for c in left if c.customer_class == "review"} == {0}
    assert {c.priority for c in left if c.customer_class != "review"} == {1}


def test_without_class_networks():
    """A switch with a destination, then a flow splitter by class."""
    qs = QueueSystem()
    q1, qa, qb = queue("Q1", 0.2), queue("QA", 0.2), queue("QB", 0.2)
    for q in (qa, qb):
        qs.add_queue(q)
    split = FlowSplitter("SPLIT", class_probabilities={"A": [1, 0], "B": [0, 1]})
    qs.add_flow_splitter(split, [qa, qb])
    sw = ClassSwitch("SW", {"A": {"A": 0.5, "B": 0.5}}, seed=3)
    qs.add_class_switch(sw, split)
    qs.add_queue(q1, sw)
    qs.add_generator(generator("G", "A", 1.0), q1)
    left = collect(qs)
    qs.run(until=400)
    assert {path(c)[-1] for c in left if c.customer_class == "A"} == {"QA"}
    assert {path(c)[-1] for c in left if c.customer_class == "B"} == {"QB"}
    assert all(c.initial_class == "A" for c in left)


def test_a_switch_inside_a_sub_network():
    def model(b_has_station):
        qs = QueueSystem()
        station = SubNetwork("STATION")
        inner, sw = queue("INNER"), ClassSwitch("SW", {"A": {"B": 1.0}})
        station.add_queue(inner, sw)
        station.add_class_switch(sw, None)
        q2 = queue("Q2")
        qs.add_sub_network(station)
        qs.add_queue(q2)
        a, b = ClassNetwork("A"), ClassNetwork("B")
        a.add_generator(generator("GA", "A", 2.0), station)
        a.add_sub_network(station, None)
        if b_has_station:
            b.add_sub_network(station, q2)
        b.add_queue(q2, None)
        qs.add_routes(a)
        qs.add_routes(b)
        return qs
    qs = model(True)
    left = collect(qs)
    qs.run(until=30)
    assert left and {path(c) for c in left} == {("STATION", "INNER", "SW", "Q2")}
    assert all(c.customer_class == "B" for c in left)
    with pytest.raises(ValueError, match="sub-network STATION can change customers to class 'B'"):
        model(False).run(until=30)


# --- statistics ---------------------------------------------------------------------------

def test_the_switch_counts_its_draws():
    qs, sw = payments_with_review(review=0.2, fixed=False)
    qs.run(until=20_000)
    summary = sw.summary()
    total = summary["changes"][("card", "card")] + summary["changes"][("card", "review")]
    assert total > 5000
    assert_close(summary["fractions"][("card", "review")], 0.2, 0.06, "share reviewed")


def test_network_results_by_class_at_creation_and_at_exit():
    qs, _ = payments_with_review()
    qs.run(until=400)
    net = qs.network_summary(warmup=20)
    assert set(net["classes"]) == {"card", "transfer"}               # at creation
    assert set(net["exit_classes"]) == {"card", "transfer", "review"}
    by_exit = net["exit_classes"]
    assert by_exit["card"]["departures"] + by_exit["review"]["departures"] \
        == net["classes"]["card"]["departures"]
    reviewed = qs.network_times(warmup=20, exit_class="review")["W"]
    cards = qs.network_times(warmup=20, customer_class="card")["W"]
    assert reviewed and len(reviewed) < len(cards)
    nodes = {row["node"] for row in to_rows({"(network)": net})}
    assert {"(network)/card", "(network)/exit:review"} <= nodes


def test_replicate_gives_intervals_by_exit_class():
    results = replicate(lambda seeds: payments_with_review(seeds.next() % 1000, fixed=False)[0],
                        replications=4, seed=2, warmup=200, until=4_000)
    assert "review" in results["(network)"]["exit_classes"]
    assert "review" not in results["(network)"]["classes"]
    assert results["(network)"]["exit_classes"]["review"]["W"].n == 4


# --- checks --------------------------------------------------------------------------------

@pytest.mark.parametrize("switches, message", [
    ({}, "non-empty dict"),
    ([("A", "B")], "non-empty dict"),
    ({"A": {}}, "outputs of class 'A'"),
    ({"A": {"B": 0.5}}, "add up to 0.5 instead of 1"),
    ({"A": {"B": 1.5, "C": -0.5}}, "number >= 0"),
    ({"A": {"B": "1"}}, "number >= 0"),
    ({None: {"B": 1.0}}, "invalid input class"),
    ({"A": {None: 1.0}}, "invalid output class"),
])
def test_bad_switches(switches, message):
    with pytest.raises(ValueError, match=message):
        ClassSwitch("SW", switches)


def test_a_bad_priority():
    with pytest.raises(ValueError, match="priority of class 'B' must be a number"):
        ClassSwitch("SW", {"A": {"B": 1.0}}, priorities={"B": "high"})


def test_add_class_switch_takes_a_class_switch():
    qs = QueueSystem()
    with pytest.raises(TypeError, match="expected a ClassSwitch"):
        qs.add_class_switch(queue("Q"))


def test_the_new_class_network_must_contain_the_switch():
    qs = QueueSystem()
    q1, q2 = queue("Q1"), queue("Q2")
    qs.add_queue(q1)
    qs.add_queue(q2)
    sw = ClassSwitch("SW", {"A": {"B": 1.0}})
    a, b = ClassNetwork("A"), ClassNetwork("B")
    a.add_generator(generator("GA", "A"), q1)
    a.add_queue(q1, sw)
    a.add_class_switch(sw, None)
    b.add_queue(q2, None)                     # B's network does not contain SW
    qs.add_routes(a)
    qs.add_routes(b)
    with pytest.raises(ValueError, match="ClassSwitch SW can change customers to class 'B', but is not "
                                         "in the class network of 'B'"):
        qs.run(until=10)


def test_a_class_switch_of_the_wrong_kind_in_a_class_network():
    qs = QueueSystem()
    q1 = queue("Q1")
    qs.add_queue(q1)
    a = ClassNetwork("A")
    a.add_class_switch(q1, None)
    with pytest.raises(TypeError, match="Q1 is a Queue, not a ClassSwitch"):
        qs.add_routes(a)


# --- against the product form (BCMP, with class switching) -------------------------------

@pytest.mark.slow
def test_class_switching_against_theory():
    """Cards 0.4, transfers 0.3; 5 % of the cards become reviews after FRAUD, then
    MANUAL (mu = 0.5) and LEDGER. Rates: MANUAL 0.02, LEDGER still 0.7.
    W by class at creation: card = 1/0.6 + 0.95/0.3 + 0.05 (1/0.48 + 1/0.3) = 5.104."""
    qs, sw = payments_with_review(seed=7, review=0.05, fixed=False)
    qs.run(until=200_000)
    s, net = qs.summary(warmup=2_000), qs.network_summary(warmup=2_000)
    w_manual, w_ledger = 1 / (0.5 - 0.02), 1 / (1 - 0.7)
    assert_close(s["MANUAL"]["throughput"], 0.02, 0.08, "throughput MANUAL")
    assert_close(s["MANUAL"]["W"], w_manual, 0.06, "W MANUAL")
    assert_close(s["LEDGER"]["W"], w_ledger, 0.05, "W LEDGER")
    w_card = 1 / 0.6 + w_ledger + 0.05 * w_manual
    assert abs(w_card - 5.104) < 0.001
    assert_close(net["classes"]["card"]["W"], w_card, 0.04, "W card (at creation)")
    assert_close(net["classes"]["transfer"]["W"], 2.0 + w_ledger, 0.04, "W transfer")
    assert_close(net["exit_classes"]["review"]["W"], 1 / 0.6 + w_manual + w_ledger, 0.06, "W review")
    assert_close(net["exit_classes"]["card"]["W"], 1 / 0.6 + w_ledger, 0.04, "W card (kept)")
    assert_close(sw.summary()["fractions"][("card", "review")], 0.05, 0.08, "share reviewed")
