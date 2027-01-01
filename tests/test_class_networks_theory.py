"""Class networks (Kelly networks, phase 2): the results per class against the
product form of Kelly networks (Kelly 1975; Baskett, Chandy, Muntz and Palacios 1975).

With Poisson arrivals for each class, and stations where every class has the
same exponential service law served FIFO (or processor-sharing stations, any
law), each station j behaves as an M/M/c queue fed by the total rate Lambda_j of
the visits it gets from all classes. A visit takes on average the mean time of
that queue (1 / (mu_j - Lambda_j) with one server), and a class's mean time in
the network is the sum over its visits. The exact values are those of the design
(Documentation/design/design_class_networks.md, section 9).
"""
import pytest

import theory
from helpers import assert_close
from pyqsys import (ClassNetwork, Distribution, FlowSplitter, Generator, PSQueue, Queue,
                    QueueSystem, replicate)

UNTIL, WARMUP = 150_000, 2_000


def exp_queue(name, mu, seed, servers=1):
    return Queue(name, server_capacity=servers, distribution_param={"scale": 1 / mu, "seed": seed},
                 stat_indicator=True)


def poisson(name, cls, lam, seed):
    return Generator(name, Distribution.M, {"scale": 1 / lam, "seed": seed}, customer_class=cls)


def payments(seeds, ledger=None, station=exp_queue):
    """Cards (0.4) FRAUD -> LEDGER, transfers (0.3) AML -> LEDGER; mu: 1, 0.8, 1."""
    qs = QueueSystem()
    fraud = station("FRAUD", 1.0, seeds.next())
    aml = station("AML", 0.8, seeds.next())
    ledger = ledger(seeds.next()) if ledger else station("LEDGER", 1.0, seeds.next())
    for q in (fraud, aml, ledger):
        qs.add_queue(q) if isinstance(q, Queue) else qs.add_ps_queue(q)
    add = "add_queue" if isinstance(fraud, Queue) else "add_ps_queue"
    card, transfer = ClassNetwork("card"), ClassNetwork("transfer")
    card.add_generator(poisson("cards", "card", 0.4, seeds.next()), fraud)
    getattr(card, add)(fraud, ledger)
    getattr(transfer, add)(aml, ledger)
    transfer.add_generator(poisson("transfers", "transfer", 0.3, seeds.next()), aml)
    (card.add_queue if isinstance(ledger, Queue) else card.add_ps_queue)(ledger, None)
    (transfer.add_queue if isinstance(ledger, Queue) else transfer.add_ps_queue)(ledger, None)
    qs.add_routes(card)
    qs.add_routes(transfer)
    return qs


class FixedSeeds:
    """seeds.next() for a single run, without replicate()."""
    def __init__(self, start):
        self.value = start

    def next(self):
        self.value += 1
        return self.value


def run(model, start=10):
    qs = model(FixedSeeds(start))
    qs.run(until=UNTIL)
    return qs.summary(warmup=WARMUP), qs.network_summary(warmup=WARMUP)


# --- a shared station --------------------------------------------------------------------

@pytest.mark.slow
def test_shared_station():
    s, net = run(payments)
    # each station: an M/M/1 fed by all the classes that visit it
    assert_close(s["FRAUD"]["W"], 1 / (1 - 0.4), 0.03, "W FRAUD")
    assert_close(s["AML"]["W"], 1 / (0.8 - 0.3), 0.03, "W AML")
    assert_close(s["LEDGER"]["W"], 1 / (1 - 0.7), 0.05, "W LEDGER")
    # at the shared station, both classes see the same mean time
    for cls in ("card", "transfer"):
        assert_close(s["LEDGER"]["classes"][cls]["W"], 1 / 0.3, 0.06, "W LEDGER " + cls)
    # each class's time in the network: the sum over its route
    assert_close(net["classes"]["card"]["W"], 5.000, 0.04, "W card")
    assert_close(net["classes"]["transfer"]["W"], 5.333, 0.04, "W transfer")
    # throughputs
    assert_close(net["classes"]["card"]["throughput"], 0.4, 0.02, "throughput card")
    assert_close(net["classes"]["transfer"]["throughput"], 0.3, 0.02, "throughput transfer")
    assert_close(s["LEDGER"]["throughput"], 0.7, 0.02, "throughput LEDGER")
    # the classes add up to the whole network
    assert net["classes"]["card"]["departures"] + net["classes"]["transfer"]["departures"] \
        == net["departures"]


@pytest.mark.slow
def test_routes_in_opposite_directions():
    """A: Q1 -> Q2 (0.3), B: Q2 -> Q1 (0.2), mu = 1: Lambda = 0.5 at each station."""
    def model(seeds):
        qs = QueueSystem()
        q1, q2 = exp_queue("Q1", 1.0, seeds.next()), exp_queue("Q2", 1.0, seeds.next())
        qs.add_queue(q1)
        qs.add_queue(q2)
        a, b = ClassNetwork("A"), ClassNetwork("B")
        a.add_generator(poisson("GA", "A", 0.3, seeds.next()), q1)
        a.add_queue(q1, q2)
        a.add_queue(q2, None)
        b.add_generator(poisson("GB", "B", 0.2, seeds.next()), q2)
        b.add_queue(q2, q1)
        b.add_queue(q1, None)
        qs.add_routes(a)
        qs.add_routes(b)
        return qs
    s, net = run(model)
    for q in ("Q1", "Q2"):
        assert_close(s[q]["W"], 2.0, 0.04, "W " + q)
        assert_close(s[q]["throughput"], 0.5, 0.02, "throughput " + q)
    assert_close(net["classes"]["A"]["W"], 4.0, 0.04, "W A")
    assert_close(net["classes"]["B"]["W"], 4.0, 0.05, "W B")


@pytest.mark.slow
def test_a_loop_with_probabilities():
    """Cards: 10 % of FRAUD's output to DESK (mu = 0.5) and back to FRAUD.
    Traffic equations: FRAUD 0.4 / 0.9 = 0.444, DESK 0.044; W_card = 5.577."""
    def model(seeds):
        qs = QueueSystem()
        fraud, aml = exp_queue("FRAUD", 1.0, seeds.next()), exp_queue("AML", 0.8, seeds.next())
        ledger, desk = exp_queue("LEDGER", 1.0, seeds.next()), exp_queue("DESK", 0.5, seeds.next())
        for q in (fraud, aml, ledger, desk):
            qs.add_queue(q)
        card, transfer = ClassNetwork("card"), ClassNetwork("transfer")
        split = FlowSplitter("SPLIT", [0.9, 0.1], seed=seeds.next())
        card.add_generator(poisson("cards", "card", 0.4, seeds.next()), fraud)
        card.add_queue(fraud, split)
        card.add_flow_splitter(split, [ledger, desk])
        card.add_queue(desk, fraud)
        card.add_queue(ledger, None)
        transfer.add_generator(poisson("transfers", "transfer", 0.3, seeds.next()), aml)
        transfer.add_queue(aml, ledger)
        transfer.add_queue(ledger, None)
        qs.add_routes(card)
        qs.add_routes(transfer)
        return qs
    s, net = run(model)
    lam_fraud = 0.4 / 0.9
    assert_close(s["FRAUD"]["throughput"], lam_fraud, 0.02, "throughput FRAUD")
    assert_close(s["DESK"]["throughput"], 0.1 * lam_fraud, 0.05, "throughput DESK")
    assert_close(s["FRAUD"]["W"], 1 / (1 - lam_fraud), 0.04, "W FRAUD")
    assert_close(s["DESK"]["W"], 1 / (0.5 - 0.1 * lam_fraud), 0.06, "W DESK")
    w_card = (1 / 0.9) / (1 - lam_fraud) + (0.1 / 0.9) / (0.5 - 0.1 * lam_fraud) + 1 / 0.3
    assert abs(w_card - 5.577) < 0.001
    assert_close(net["classes"]["card"]["W"], w_card, 0.04, "W card")


@pytest.mark.slow
def test_processor_sharing_stations_are_insensitive():
    """PSQueue stations with FIXED service times: the same means as with
    exponential ones, since processor sharing depends only on the mean."""
    def ps(name, mu, seed):
        return PSQueue(name, quantum=0.02, service_process=Distribution.D,
                       distribution_param={"value": 1 / mu}, stat_indicator=True)
    qs = payments(FixedSeeds(30), station=ps)
    qs.run(until=60_000)
    s, net = qs.summary(warmup=WARMUP), qs.network_summary(warmup=WARMUP)
    assert_close(s["LEDGER"]["W"], 1 / 0.3, 0.06, "W LEDGER")
    assert_close(net["classes"]["card"]["W"], 5.000, 0.06, "W card")
    assert_close(net["classes"]["transfer"]["W"], 5.333, 0.06, "W transfer")


@pytest.mark.slow
def test_a_shared_station_with_two_servers():
    """LEDGER with two servers (mu = 1 each): an M/M/2 with Lambda = 0.7."""
    s, net = run(lambda seeds: payments(seeds, ledger=lambda seed: exp_queue("LEDGER", 1.0, seed, 2)))
    w_ledger = theory.mmc(0.7, 1.0, 2)["W"]
    assert_close(s["LEDGER"]["W"], w_ledger, 0.03, "W LEDGER")
    assert_close(net["classes"]["card"]["W"], 1 / 0.6 + w_ledger, 0.03, "W card")
    assert_close(net["classes"]["transfer"]["W"], 2.0 + w_ledger, 0.03, "W transfer")


# --- the statistics per class ---------------------------------------------------------

def test_replicate_gives_an_interval_per_class():
    results = replicate(payments, replications=8, seed=3, warmup=1_000, until=15_000)
    card = results["(network)"]["classes"]["card"]["W"]
    transfer = results["(network)"]["classes"]["transfer"]["W"]
    assert card.low <= 5.000 <= card.high
    assert transfer.low <= 5.333 <= transfer.high
    assert card.n == 8


def test_network_times_per_class():
    qs = payments(FixedSeeds(50))
    qs.run(until=3_000)
    everyone = qs.network_times(warmup=100)["W"]
    card = qs.network_times(warmup=100, customer_class="card")["W"]
    transfer = qs.network_times(warmup=100, customer_class="transfer")["W"]
    assert card and transfer and len(card) + len(transfer) == len(everyone)
    assert qs.network_times(warmup=100, customer_class=None)["W"] == []    # no customer without a class
    net = qs.network_summary(warmup=100)
    assert net["classes"]["card"]["customers_measured"] == len(card)
    assert net["classes"]["card"]["W"] == pytest.approx(sum(card) / len(card))


def test_network_summary_without_classes_has_empty_classes():
    qs = QueueSystem()
    q = exp_queue("Q", 1.0, 1)
    qs.add_queue(q)
    qs.add_generator(Generator("G", Distribution.M, {"scale": 2.0, "seed": 2}), q)
    qs.run(until=500)
    assert qs.network_summary()["classes"] == {}


def test_lost_customers_per_class():
    """Cards are lost at a full FRAUD (no waiting room); transfers are never lost."""
    qs = QueueSystem()
    fraud = Queue("FRAUD", waiting_room_capacity=0, distribution_param={"scale": 1.0, "seed": 1},
                  stat_indicator=True)
    aml = exp_queue("AML", 5.0, 2)
    qs.add_queue(fraud)
    qs.add_queue(aml)
    card, transfer = ClassNetwork("card"), ClassNetwork("transfer")
    card.add_generator(poisson("cards", "card", 1.0, 3), fraud)
    card.add_queue(fraud, None)
    transfer.add_generator(poisson("transfers", "transfer", 0.5, 4), aml)
    transfer.add_queue(aml, None)
    qs.add_routes(card)
    qs.add_routes(transfer)
    qs.run(until=20_000)
    net = qs.network_summary(warmup=500)
    # M/M/1/1 (Erlang B with one server): P = a / (1 + a) = 0.5
    assert_close(net["classes"]["card"]["loss_probability"], 0.5, 0.04, "loss card")
    assert net["classes"]["transfer"]["lost"] == 0
    assert net["classes"]["card"]["lost"] + net["classes"]["transfer"]["lost"] == net["lost"]
