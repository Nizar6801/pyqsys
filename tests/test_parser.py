"""Declarative mode: .pqs model files."""
from pathlib import Path

import pytest

from helpers import make_generator, make_queue, summary
from pyqsys.lang.parse_pqs_2 import ParserException, safe_eval
from pyqsys.pqs_queue_system import queue_system

PQS_DIR = Path(__file__).resolve().parent.parent / "Test_pqs_files"

PQS_FILES = [
    "Sample_MM1_Queue.pqs",
    "Sample5_MM1_Queue with limited waiting room copy.pqs",
    "Sample7_MM1 PS queue.pqs",
    "Sample100_MM1_Queue subnetwork.pqs",
    "Sample100_MM1_Queue subnetwork copy.pqs",
    # These four use destination lists ("destination: 2, None"): bug C15, fixed.
    "Sample2 - network with 1 queue.pqs",
    "Sample3- network with flow splitter.pqs",
    "Sample6- jackson network.pqs",
    "Sample11- Closed queue network.pqs",
]


def test_every_pqs_file_is_covered():
    assert sorted(PQS_FILES) == sorted(p.name for p in PQS_DIR.glob("*.pqs"))


def _load_and_run(name):
    qs = queue_system()
    qs.load_file(str(PQS_DIR / name))
    kinds = [entry[0] for entry in qs.queue_network.queue_network]
    assert kinds, "nothing was built"
    if "GENERATOR" in kinds:
        qs.run(500)
    else:
        qs.run_CQN(3, 50.0)
    return qs


@pytest.mark.parametrize("name", PQS_FILES)
def test_pqs_file_loads_and_runs(name):
    _load_and_run(name)


def test_destination_lists_point_to_the_right_nodes():
    """Sample3: section -> [split, exit]; split -> [queue1, queue2]."""
    qs = queue_system()
    qs.load_file(str(PQS_DIR / "Sample3- network with flow splitter.pqs"))
    routes = {entry[1].queue_name: (entry[0], entry[2]) for entry in qs.queue_network.queue_network}

    kind, dests = routes["split"]
    assert kind == "SPLITTER"
    assert [d.queue_name for d in dests] == ["queue1", "queue2"]

    kind, dests = routes["SECTION_1"]
    assert kind == "SECTION"
    assert dests[0].queue_name == "split" and dests[1] is None


def test_declarative_model_equals_programmatic_model():
    """Same model, same seeds: the .pqs file and the Python API must give identical results."""
    dsl = queue_system()
    dsl.load_file(str(PQS_DIR / "Sample_MM1_Queue.pqs"))
    dsl.run(2000)
    from_file = summary(dsl.get_queue_by_name("queue1"))

    api = queue_system()
    gen = make_generator(2, seed=12347)
    q = make_queue(4, seed=23456, name="queue1")
    api.add_queue(q, None)
    api.add_generator(gen, q)
    api.run(2000)

    assert from_file == summary(q)


def test_load_string_builds_a_model():
    text = (PQS_DIR / "Sample_MM1_Queue.pqs").read_text()
    qs = queue_system()
    qs.load_string(text)
    assert qs.get_queue_by_name("queue1") is not None


# --- security: .pqs values are data, never code (issue S1, fixed) ---------------

@pytest.mark.parametrize("text, expected", [
    ("12", 12),
    ("1/2", 0.5),
    ("-3 + 2*4", 5),
    ('"FIFO"', "FIFO"),
    ("True", True),
    ("None", None),
    ("2, None", (2, None)),
    ('"q2", "q3"', ("q2", "q3")),
    ("0.6, 0.4", (0.6, 0.4)),
    ('{ "scale": 1/4, "seed": 23456}', {"scale": 0.25, "seed": 23456}),
    ("[1, 2]", [1, 2]),
])
def test_safe_eval_accepts_literals_and_arithmetic(text, expected):
    assert safe_eval(text) == expected


@pytest.mark.parametrize("text", [
    "__import__('os').system('echo hacked')",
    "open('/etc/passwd')",
    "os.getpid()",
    "some_name",
    "().__class__",
    "[x for x in range(3)]",
    "lambda: 1",
    "2 ** 10",
    '"a" * 3',
    "{**{}}",
])
def test_safe_eval_refuses_code(text):
    with pytest.raises(ValueError):
        safe_eval(text)


def test_pqs_values_are_not_executed(tmp_path):
    marker = tmp_path / "executed"
    model = (
        "<My_generator@Generator>:\n"
        "    id: 1\n"
        "    name: \"source\"\n"
        "    generation_process: \"M\"\n"
        f"    distribution_param: {{ \"scale\": 1, \"x\": open(r'{marker}', 'w').close() }}\n"
    )
    with pytest.raises(ParserException, match="only literals"):
        queue_system().load_string(model)
    assert not marker.exists(), "code inside the .pqs file was executed"


def test_pqs_node_type_is_not_evaluated():
    model = (
        "<X@__import__('os').getcwd>:\n"
        "    id: 1\n"
        "    name: \"x\"\n"
        "<Network>:\n"
        "    X:\n"
        "        destination:None\n"
    )
    with pytest.raises(ValueError, match="Unknown node type"):
        queue_system().load_string(model)


def test_pqs_class_can_only_extend_sub_network():
    model = (
        "<My_queue@Queue>:\n"
        "    id: 1\n"
        "    name: \"queue1\"\n"
        "    distribution_param: { \"scale\": 1/4, \"seed\": 1}\n"
        "\n"
        "<Station@@os>\n"
        "    My_queue:\n"
        "        destination:None\n"
    )
    with pytest.raises(ParserException, match="cannot be extended"):
        queue_system().load_string(model)


# --- the parser is quiet: debug traces go to logging, real errors raise -----------

def test_loading_a_model_prints_nothing(capsys):
    queue_system().load_file(str(PQS_DIR / "Sample6- jackson network.pqs"))
    assert capsys.readouterr().out == ""


def test_parser_traces_are_available_through_logging(caplog):
    import logging
    with caplog.at_level(logging.DEBUG, logger="pyqsys"):
        queue_system().load_file(str(PQS_DIR / "Sample_MM1_Queue.pqs"))
    assert any("instantiating My_queue" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("model, message", [
    ("<Broken@Queue\n    id: 1\n", "must be inside <>"),
    ("Root1:\n    x: 1\nRoot2:\n    x: 2\n", "Only one root object"),
])
def test_malformed_rules_are_errors(model, message):
    with pytest.raises(ParserException, match=message):
        queue_system().load_string(model)
