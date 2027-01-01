"""Class networks in .pqs files: <Network%"card"> sections and the ClassSwitch node type
(Documentation/6_pqs_format.md, section 3.5; design_class_networks.md, section 10)."""
from pathlib import Path

import pytest

from helpers import assert_close
from pyqsys import ClassNetwork, ClassSwitch, ParserException, QueueSystem
from pyqsys.lang.pqs import parse

PAYMENTS = Path(__file__).parent / "data" / "payments_classes.pqs"


def load(text):
    qs = QueueSystem()
    qs.load_string(text)
    return qs


def node(name, id_, kind="Queue", extra=""):
    if kind == "Generator":
        params = '    distribution_param: {"scale": 2, "seed": 1}\n'
    elif kind == "ClassSwitch":
        params = ""
    else:
        params = '    distribution_param: {"scale": 0.5, "seed": 2}\n'
    return '<%s@%s>:\n    id: %r\n    name: "%s"\n%s%s' % (name, kind, id_, name, params, extra)


def links(header, *entries):
    """entries: (name, destination or None, or "" for no destination line)."""
    text = "<%s>:\n" % header
    for name, destination in entries:
        text += "    %s:\n" % name
        if destination != "":
            text += "        destination: %s\n" % destination
    return text


TWO_QUEUES = (node("GA", "ga", "Generator", '    customer_class: "A"\n') + node("Q1", 1) + node("Q2", 2)
              + links("Network", ("Q1", ""), ("Q2", "")))


# --- the header ---------------------------------------------------------------------------

@pytest.mark.parametrize("header, cls", [
    ('<Network%"card">:', "card"),
    ("<Network%3>:", 3),
    ("<Network % 'card' >:", "card"),
    ('<Links%"a@b%c">:', "a@b%c"),
    ('<Network%"card">     # a comment', "card"),
])
def test_the_class_is_written_as_a_value(header, cls):
    rule = parse(header + "\n    Q:\n")[0]
    assert (rule.kind, rule.customer_class) == ("class links", cls)


@pytest.mark.parametrize("header, message", [
    ("<Network%>:", "the class is missing after '%'"),
    ("<Network%None>:", "must be a string or a number"),
    ("<Network%True>:", "must be a string or a number"),
    ("<Network%[1, 2]>:", "must be a string or a number"),
    ('<Net work%"a">:', "is not a valid name"),
    ("<Network%card>:", "line 1"),                       # not a value
])
def test_bad_headers(header, message):
    with pytest.raises(ParserException, match=message):
        parse(header + "\n    Q:\n")


# --- building -----------------------------------------------------------------------------

def test_the_payments_model_from_a_file():
    qs = QueueSystem()
    qs.load_file(str(PAYMENTS))
    networks = qs.class_networks()
    assert sorted(networks) == ["card", "review", "transfer"]
    assert all(isinstance(n, ClassNetwork) for n in networks.values())
    card = [(kind, n.get_queue_name(), [d.get_queue_name() if d else None for d in dests])
            for kind, n, dests, _ in networks["card"].entries]
    assert card == [("GENERATOR", "cards", ["FRAUD"]), ("QUEUE", "FRAUD", ["SW"]),
                    ("SWITCH", "SW", ["LEDGER"]), ("QUEUE", "LEDGER", [None])]
    # the generators and the switch, listed only in class networks, are in the system
    kinds = {n.get_queue_name(): kind for kind, n, *_ in qs.queue_network.queue_network}
    assert kinds == {"FRAUD": "QUEUE", "AML": "QUEUE", "LEDGER": "QUEUE", "MANUAL": "QUEUE",
                     "cards": "GENERATOR", "SW": "SWITCH", "transfers": "GENERATOR"}
    assert isinstance(qs.queue_network.get_queue_by_name("SW"), ClassSwitch)


@pytest.mark.slow
def test_the_payments_model_from_a_file_against_theory():
    """The same model as tests/test_class_switch.py, loaded from .pqs: cards 0.4,
    transfers 0.3, 5 % of the cards reviewed (MANUAL, mu = 0.5)."""
    qs = QueueSystem()
    qs.load_file(str(PAYMENTS))
    qs.run(until=100_000)
    net = qs.network_summary(warmup=2_000)
    w_manual, w_ledger = 1 / (0.5 - 0.02), 1 / (1 - 0.7)
    assert_close(net["classes"]["card"]["W"], 1 / 0.6 + w_ledger + 0.05 * w_manual, 0.05, "W card")
    assert_close(net["classes"]["transfer"]["W"], 2.0 + w_ledger, 0.05, "W transfer")
    assert_close(net["exit_classes"]["review"]["W"], 1 / 0.6 + w_manual + w_ledger, 0.07, "W review")


def test_a_class_switch_without_class_networks():
    text = (node("G", "g", "Generator", '    customer_class: "A"\n') + node("Q1", 1)
            + node("SW", "sw", "ClassSwitch", '    switches: {"A": {"B": 1.0}}\n    priorities: {"B": 0}\n')
            + links("Network", ("Q1", None), ("SW", 1), ("G", '"sw"')))
    qs = load(text)
    sw = qs.queue_network.get_queue_by_name("SW")
    assert sw.switches == {"A": (["B"], [1.0])} and sw.priorities == {"B": 0}
    qs.run(until=50)
    assert sw.changes[("A", "B")] > 10
    assert qs.class_networks() == {}


def test_a_number_as_the_class():
    text = (node("G", "g", "Generator", "    customer_class: 3\n") + node("Q1", 1)
            + links("Network", ("Q1", "")) + links("Network%3", ("G", 1), ("Q1", None)))
    assert list(load(text).class_networks()) == [3]


def test_order_inside_a_class_network_does_not_matter():
    text = TWO_QUEUES + links('Network%"A"', ("Q2", None), ("Q1", 2), ("GA", 1))
    qs = load(text)
    qs.run(until=40)
    assert qs.network_summary()["classes"]["A"]["departures"] > 5


def test_class_networks_come_after_every_network_section_whatever_the_order():
    text = (node("GA", "ga", "Generator", '    customer_class: "A"\n') + node("Q1", 1) + node("Q2", 2)
            + links('Network%"A"', ("GA", 1), ("Q1", 2), ("Q2", None))
            + links("Network", ("Q1", ""), ("Q2", "")))
    assert list(load(text).class_networks()) == ["A"]


# --- errors, with their line --------------------------------------------------------------

def line_of(text, needle):
    return next(i for i, line in enumerate(text.splitlines(), 1) if needle in line)


def error_line(text):
    with pytest.raises(ParserException) as e:
        load(text)
    return e.value.line, str(e.value)


def test_a_queue_that_is_not_in_the_network():
    text = (node("GA", "ga", "Generator", '    customer_class: "A"\n') + node("Q1", 1) + node("Q2", 2)
            + links("Network", ("Q1", ""))
            + links('Network%"A"', ("GA", 1), ("Q1", 2), ("Q2", None)))
    line, message = error_line(text)
    assert "Q2" in message and "not in the system" in message
    assert line == len(text.splitlines()) - 1                  # the line of Q2 in <Network%"A">


def test_a_second_network_for_the_same_class():
    text = (TWO_QUEUES + links('Network%"A"', ("GA", 1), ("Q1", None))
            + links('Network%"A"', ("Q2", None)))
    line, message = error_line(text)
    assert "class 'A' already has a network" in message
    headers = [i for i, l in enumerate(text.splitlines(), 1) if l.startswith('<Network%"A">')]
    assert line == headers[1]                                  # the second section's header


def test_a_destination_outside_the_class_network():
    text = TWO_QUEUES + links('Network%"A"', ("GA", 1), ("Q1", 2))
    line, message = error_line(text)
    assert "which is not in this class network" in message
    assert line == len(text.splitlines()) - 1                  # the line of Q1


@pytest.mark.parametrize("entries, message", [
    ((("NOPE", None),), "'NOPE' is not a declared node"),
    ((("Q1", None), ("Q1", None)), "'Q1' is already listed in this class network"),
    ((("Q1", "99"),), "no node has the id 99"),
    ((("GA", "1, 2"),), "takes a single destination"),
])
def test_bad_entries(entries, message):
    with pytest.raises(ParserException, match=message):
        load(TWO_QUEUES + links('Network%"A"', *entries))


def test_an_empty_class_network():
    with pytest.raises(ParserException, match="the network of class 'A' has no node"):
        load(TWO_QUEUES + '<Network%"A">:\n')


def test_a_class_switch_has_no_rejection_destination():
    text = (TWO_QUEUES + node("SW", "sw", "ClassSwitch", '    switches: {"A": {"B": 1.0}}\n')
            + '<Network%"A">:\n    SW:\n        destination: 1\n        rejection_destination: 2\n')
    with pytest.raises(ParserException, match="a ClassSwitch has no rejection_destination"):
        load(text)


def test_bad_switches_are_reported_with_their_line():
    text = TWO_QUEUES + node("SW", "sw", "ClassSwitch", '    switches: {"A": {"B": 0.5}}\n')
    line, message = error_line(text)
    assert "cannot create 'SW'" in message and "add up to 0.5" in message
    assert line == line_of(text, "<SW@ClassSwitch>")


def test_a_class_switch_inside_a_sub_network_class():
    text = (node("GA", "ga", "Generator", '    customer_class: "A"\n') + node("IN", 10)
            + node("SW", 11, "ClassSwitch", '    switches: {"A": {"B": 1.0}}\n')
            + "<Station@@SubNetwork>:\n    IN:\n        destination: 11\n    SW:\n        destination: None\n"
            + '<S1@Station>:\n    id: 1\n    name: "S1"\n'
            + links("Network", ("S1", None), ("GA", 1)))
    qs = load(text)
    qs.run(until=30)
    assert qs.network_summary()["exit_classes"]["B"]["departures"] > 5


# --- the drawing (Mermaid) ----------------------------------------------------------------

def drawing(capsys, model, **kwargs):
    from pyqsys.utilities.pqs_mermaind_diagram import draw_network
    draw_network(model, **kwargs)
    return capsys.readouterr().out


def test_the_drawing_labels_each_link_with_its_classes(capsys):
    qs = QueueSystem()
    qs.load_file(str(PAYMENTS))
    text = drawing(capsys, qs)
    assert text.startswith("```mermaid\nflowchart LR\n")
    assert "(LEDGER) -->|card, transfer, review| End" in text
    assert "(SW) -->|card| " in text and "(SW) -->|review| " in text
    assert "(AML) -->|transfer| " in text
    assert "(FRAUD) -->|card| " in text and "FRAUD) -->|transfer|" not in text


def test_the_drawing_of_one_class(capsys):
    qs = QueueSystem()
    qs.load_file(str(PAYMENTS))
    text = drawing(capsys, qs, customer_class="review")
    assert text == ("```mermaid\nflowchart LR\n\tN0(SW) --> N1(MANUAL)\n\tN1(MANUAL) --> N2(LEDGER)\n"
                    "\tN2(LEDGER) --> End0( )\n```\n\n")
    with pytest.raises(ValueError, match="class 'nope' has no class network"):
        drawing(capsys, qs, customer_class="nope")


def test_the_drawing_of_splitters_and_rejections(capsys):
    text = (node("GA", "ga", "Generator", '    customer_class: "A"\n')
            + node("GB", "gb", "Generator", '    customer_class: "B"\n')
            + node("Q1", 1, extra="    waiting_room_capacity: 1\n") + node("Q2", 2) + node("Q3", 3)
            + '<SP@FlowSplitter>:\n    id: "sp"\n    name: "SP"\n'
            + '    class_probabilities: {"A": [0.3, 0.7], "B": [1, 0]}\n'
            + links("Network", ("Q1", ""), ("Q2", ""), ("Q3", ""))
            + '<Network%"A">:\n    GA:\n        destination: 1\n    Q1:\n        destination: "sp"\n'
            + '        rejection_destination: 3\n    SP:\n        destination: 2, 3\n'
            + '    Q2:\n        destination: None\n    Q3:\n        destination: None\n'
            + links('Network%"B"', ("GB", '"sp"'), ("SP", "2, 3"), ("Q2", None), ("Q3", None)))
    out = drawing(capsys, load(text))
    assert "(SP) -->|A: 0.3| N" in out and "(SP) -->|A: 0.7| N" in out
    assert "(SP) -->|B: 1| N" in out and "(SP) -->|B: 0| N" in out
    assert "(Q1) -.->|A: rejected| " in out


def test_the_drawing_without_class_networks_is_unchanged(capsys):
    text = (node("G", "g", "Generator") + node("Q1", 1) + links("Network", ("Q1", None), ("G", 1)))
    qs = load(text)
    from_list = drawing(capsys, qs.queue_network.queue_network)
    assert drawing(capsys, qs) == from_list
    assert "Node_0(G)--> Node_1(Q1)" in from_list
    with pytest.raises(ValueError, match="has no class networks"):
        drawing(capsys, qs, customer_class="A")
