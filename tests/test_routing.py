"""Flow-splitter routing probabilities are checked when the model is built,
not discovered half-way through a run."""
import pytest

from helpers import make_queue
from pyqsys import FlowSplitter, ParserException, QueueSystem, SubNetwork


@pytest.mark.parametrize("probabilities, message", [
    ([0.5, 0.3], "add up to 0.8 instead of 1"),
    ([0.7, 0.6], "add up to 1.3 instead of 1"),
    ([1.2, -0.2], "number >= 0"),
    ([0.5, "0.5"], "number >= 0"),
    ([], "non-empty"),
])
def test_bad_probabilities(probabilities, message):
    with pytest.raises(ValueError, match=message):
        FlowSplitter("S", probabilities)


def test_rounding_is_tolerated():
    s = FlowSplitter("S", (0.6, 0.3, 0.1))            # 1.0000000000000002 in floating point
    assert s.probability_list == [0.6, 0.3, 0.1]


@pytest.mark.parametrize("destinations", [1, 3])
def test_one_destination_per_probability(destinations):
    qs = QueueSystem()
    queues = [make_queue(5, name="Q%d" % i) for i in range(destinations)]
    for q in queues:
        qs.add_queue(q)
    with pytest.raises(ValueError, match="has 2 probabilities but %d destinations" % destinations):
        qs.add_flow_splitter(FlowSplitter("S", [0.5, 0.5]), queues)


def test_same_check_inside_a_sub_network():
    station = SubNetwork("STATION")
    q = make_queue(5)
    station.add_queue(q)
    with pytest.raises(ValueError, match="has 2 probabilities but 1 destinations"):
        station.add_flow_splitter(FlowSplitter("S", [0.5, 0.5]), [q])


def test_pqs_file_with_wrong_probabilities_points_to_the_line():
    text = ('<Q@Queue>:\n    id: 1\n    name: "q"\n    distribution_param: {"scale": 1}\n'
            '<S@FlowSplitter>:\n    id: 2\n    name: "s"\n    probability_list: 0.5, 0.3\n')
    with pytest.raises(ParserException, match="line 5.*add up to 0.8"):
        QueueSystem().load_string(text)


def test_pqs_file_with_a_missing_destination():
    text = ('<Q@Queue>:\n    id: 1\n    name: "q"\n    distribution_param: {"scale": 1}\n'
            '<S@FlowSplitter>:\n    id: 2\n    name: "s"\n    probability_list: 0.5, 0.5\n'
            '<Network>:\n    Q:\n    S:\n        destination: 1\n')
    with pytest.raises(ParserException, match="line 11.*2 probabilities but 1 destinations"):
        QueueSystem().load_string(text)
