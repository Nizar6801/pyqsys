"""The .pqs format as specified in Documentation/6_pqs_format.md (section numbers below)."""
import json
from pathlib import Path

import pytest

from helpers import ExitSpy, network_structure
from pyqsys import Discipline, FlowSplitter, ParserException, PSQueue, QueueSystem

ROOT = Path(__file__).resolve().parent.parent
PQS_DIR = ROOT / "Test_pqs_files"
REFERENCE = json.loads((Path(__file__).parent / "data" / "pqs_structures.json").read_text(encoding="utf-8"))


def load(text):
    qs = QueueSystem()
    qs.load_string(text)
    return qs


GEN = '<G@Generator>:\n    id: "g"\n    name: "gen"\n    distribution_param: {"scale": 1, "seed": 1}\n'


def queue_rule(name, id_, kind="Queue", extra=""):
    return ('<%s@%s>:\n    id: %r\n    name: "%s"\n    distribution_param: {"scale": 0.1, "seed": 2}\n%s'
            % (name, kind, id_, name.lower(), extra))


# --- every example file builds the reference network ----------------------------

@pytest.mark.parametrize("name", sorted(REFERENCE))
def test_example_files_build_the_reference_network(name):
    """Each example file builds its recorded reference network (tests/data/pqs_structures.json)."""
    qs = QueueSystem()
    qs.load_file(str(PQS_DIR / name))
    built = json.loads(json.dumps(network_structure(qs.queue_network.queue_network)))
    assert built == REFERENCE[name]


def test_reference_covers_every_example_file():
    assert sorted(REFERENCE) == sorted(p.name for p in PQS_DIR.glob("*.pqs"))


# --- section 2: lines, comments, indentation ------------------------------------

def test_comments_tabs_and_optional_colon():
    text = ("# a model\n"
            "<Q@Queue>   # no colon after the header\n"
            "\tid: 1   # a tab is 4 spaces\n"
            "\tname: \"q\"\n"
            "\tdistribution_param: {\"scale\": 1}  # comment after a value\n"
            "<Network>:\n"
            "\tQ:\n"
            "\t\tdestination: None\n")
    assert load(text).get_queue_by_name("q") is not None


def test_bad_indentation_is_reported_with_its_line():
    text = "<Q@Queue>:\n    id: 1\n      name: \"q\"\n"
    with pytest.raises(ParserException) as e:
        load(text)
    assert "line 3" in str(e.value) and 'name: "q"' in str(e.value)


def test_comments_inside_a_continued_value():
    text = ('<Q@Queue>:\n    name: "q#1"   # a # inside quotes is kept\n'
            '    distribution_param: {"scale": 0.5,   # per minute\n'
            '                         "seed": 3}      # fixed seed\n<Network>:\n    Q:\n')
    q = load(text).get_queue_by_name("q#1")
    assert (q.rnd_generator.scale, q.rnd_generator.seed) == (0.5, 3)


def test_value_continued_on_the_next_lines():
    text = ('<Q@Queue>:\n    name: "q"\n    distribution_param:\n'
            '        {"scale": 0.5,\n         "seed": 3}\n<Network>:\n    Q:\n')
    q = load(text).get_queue_by_name("q")
    assert (q.rnd_generator.scale, q.rnd_generator.seed) == (0.5, 3)


# --- section 3.1: node declarations ----------------------------------------------

def test_type_names_are_case_sensitive():
    text = queue_rule("P", 1, "PSQueue", '    service_discipline: "PS"\n') + "<Network>:\n    P:\n"
    assert isinstance(load(text).get_queue_by_name("p"), PSQueue)
    for spelling in ("ps_queue", "Ps_queue", "PS_QUEUE", "psqueue"):
        text = queue_rule("P", 1, spelling, '    service_discipline: "PS"\n') + "<Network>:\n    P:\n"
        with pytest.raises(ParserException, match="write it 'PSQueue'"):
            load(text)


def test_only_process_and_discipline_parameters_are_converted():
    """name: "PS" stays a string: only process and discipline parameters become enums."""
    text = ('<Q@Queue>:\n    name: "PS"\n    service_discipline: "SIRO"\n'
            '    distribution_param: {"scale": 1}\n<Network>:\n    Q:\n')
    q = load(text).get_queue_by_name("PS")
    assert q.queue_name == "PS" and q.service_discipline == Discipline.SIRO


@pytest.mark.parametrize("extra, message", [
    ('    colour: "red"\n', "unknown parameter 'colour' for Queue"),
    ('    service_process: "X"\n', "unknown distribution 'X'"),
])
def test_bad_parameters(extra, message):
    with pytest.raises(ParserException, match=message):
        load(queue_rule("Q", 1, extra=extra))


def test_unknown_type_lists_the_known_ones():
    with pytest.raises(ParserException, match="unknown node type 'Queu'.*Generator, Queue"):
        load(queue_rule("Q", 1, "Queu"))


def test_name_is_required():
    with pytest.raises(ParserException, match="needs a name"):
        load('<Q@Queue>:\n    distribution_param: {"scale": 1}\n')


@pytest.mark.parametrize("text, message", [
    (queue_rule("Q", 1) + queue_rule("Q", 2), "name 'Q' is already used"),
    (queue_rule("A", 1) + queue_rule("B", 1), "id 1 is already used by 'A'"),
    (queue_rule("A", 1) + "<Network>:\n    A:\n    A:\n", "'A' is already listed"),
])
def test_duplicates_are_errors(text, message):
    with pytest.raises(ParserException, match=message):
        load(text)


# --- section 3.2: links ------------------------------------------------------

def test_lowercase_node_names_in_links():
    """A node whose name starts with a lowercase letter can be linked under <Network>."""
    text = queue_rule("first", 1) + "<Network>:\n    first:\n        destination: None\n"
    assert load(text).get_queue_by_name("first") is not None


def test_flow_splitter_with_a_single_destination():
    text = (GEN + queue_rule("Q", 1)
            + '<S@FlowSplitter>:\n    id: "s"\n    name: "split"\n    probability_list: [1.0]\n'
            + '<Network>:\n    Q:\n        destination: None\n    S:\n        destination: 1\n'
            + '    G:\n        destination: "s"\n')
    qs = load(text)
    split = next(n for k, n, *_ in qs.queue_network.queue_network if isinstance(n, FlowSplitter))
    assert [d.queue_name for d in qs.queue_network._routes[split][2]] == ["q"]
    qs.run(50)


def test_rejection_destination():
    text = (GEN + queue_rule("Small", 1, extra="    waiting_room_capacity: 0\n")
            + queue_rule("Overflow", 2, extra="    server_capacity: 100\n")
            + "<Network>:\n    Overflow:\n        destination: None\n"
            + "    Small:\n        destination: None\n        rejection_destination: 2\n"
            + '    G:\n        destination: 1\n')
    qs = load(text)
    spy = ExitSpy(qs.get_queue_by_name("overflow"))
    qs.run(300)
    assert len(spy.records) > 0


@pytest.mark.parametrize("links, message", [
    ("    Q:\n        destination: 99\n", "no node has the id 99"),
    ("    Nope:\n", "'Nope' is not a declared node"),
    ("    Q:\n        destination: 1, 1\n", "takes a single destination"),
    ("    Q:\n        target: 1\n", "unknown key 'target'"),
])
def test_bad_links(links, message):
    with pytest.raises(ParserException, match=message):
        load(queue_rule("Q", 1) + "<Network>:\n" + links)


# --- section 3.3: sub-network classes ----------------------------------------

STATION = (queue_rule("M1", 10) + queue_rule("M2", 11, "PSQueue", '    service_discipline: "PS"\n')
           + "<Station@@SubNetwork>:\n    M1:\n        destination: 11\n    M2:\n        destination: None\n"
           + '<S1@Station>:\n    id: 1\n    name: "S1"\n'
           + '<S2@Station>:\n    id: 2\n    name: "S2"\n')


def test_class_members_stay_inside_the_class_and_can_be_ps_queues():
    text = STATION + "<Network>:\n    S2:\n        destination: None\n    S1:\n        destination: 2\n    G:\n        destination: 1\n"
    qs = load(GEN + text)
    top = [n.queue_name for k, n, *_ in qs.queue_network.queue_network]
    assert top == ["S2", "S1", "gen"]                     # no m1 / m2 at the top level
    s1, s2 = (n for k, n, *_ in qs.queue_network.queue_network if k == "SUBNET")
    assert isinstance(s1.get_queue_by_name("m2"), PSQueue)
    assert s1.get_queue_by_name("m1") is not s2.get_queue_by_name("m1")  # own copies
    spy = ExitSpy(s2.get_queue_by_name("m2"))
    qs.run(300)
    assert len(spy.records) > 0                           # customers went through both stations


@pytest.mark.parametrize("text, message", [
    (queue_rule("M1", 10) + queue_rule("Other", 20)
     + "<Station@@SubNetwork>:\n    M1:\n        destination: 20\n", "not a member of the class"),
    ("<Station@@Queue>:\n", "only SubNetwork can"),
    (GEN + queue_rule("M1", 10) + "<Station@@SubNetwork>:\n    M1:\n        destination: None\n"
     + "    G:\n        destination: 10\n", "a sub-network class cannot contain a generator"),
    (queue_rule("M1", 10) + "<Station@@SubNetwork>:\n    M1:\n<S@Station>:\n    name: \"s\"\n    colour: 1\n",
     "unknown parameter 'colour'"),
])
def test_bad_classes(text, message):
    with pytest.raises(ParserException, match=message):
        load(text)


# --- section 5: errors --------------------------------------------------------

def test_parser_exception_is_a_value_error_with_line_and_source():
    with pytest.raises(ValueError) as e:
        load('<Q@Queue>:\n    name: "q"\n    distribution_param: open("x")\n')
    assert isinstance(e.value, ParserException)
    assert e.value.line == 3 and "open(" in str(e.value)
