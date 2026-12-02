"""Customer classes and priority disciplines (PRIO, PRIO_PREEMPTIVE)."""
import pytest

import theory
from helpers import ExitSpy, assert_close, make_generator, make_queue, summary
from pyqsys import Discipline, Generator, Queue, QueueSystem, replicate

LAMS, MU = (1.0, 1.5), 4.0      # class A (priority 0) and class B (priority 1)


def two_class_system(disc, until=40_000, seeds=(1, 2, 3)):
    qs = QueueSystem()
    q = Queue("Q", service_discipline=disc, stat_indicator=True,
              distribution_param={"scale": 1 / MU, "seed": seeds[0]})
    qs.add_queue(q)
    for cls, prio, lam, seed in (("A", 0, LAMS[0], seeds[1]), ("B", 1, LAMS[1], seeds[2])):
        qs.add_generator(Generator("G" + cls, distribution_param={"scale": 1 / lam, "seed": seed},
                                   customer_class=cls, priority=prio), q)
    return qs, q


@pytest.mark.slow
@pytest.mark.parametrize("disc, preemptive", [(Discipline.PRIO, False),
                                              (Discipline.PRIO_PREEMPTIVE, True)])
def test_two_priority_classes_match_theory(disc, preemptive):
    qs, q = two_class_system(disc)
    qs.run(until=40_000)
    s = qs.summary(warmup=200)["Q"]
    expected = theory.mm1_priority(LAMS, MU, preemptive)
    for cls, w in zip("AB", expected):
        assert_close(s["classes"][cls]["W"], w, 0.05, "%s class %s W" % (disc, cls))
        assert_close(s["classes"][cls]["throughput"], LAMS["AB".index(cls)], 0.03, "throughput " + cls)
    # whatever the priorities, the total is an M/M/1 with lambda = 2.5
    assert_close(s["W"], theory.mm1(sum(LAMS), MU)["W"], 0.05, "overall W")


def test_preemption_interrupts_and_resumes():
    qs, q = two_class_system(Discipline.PRIO_PREEMPTIVE)
    spy = ExitSpy(q)
    qs.run(until=500)
    preempted = [c for _, c, _, _ in spy.records
                 if any(e["type"] == "EVENT_PREEMPT" for e in c.events)]
    assert preempted, "no low-priority customer was ever interrupted"
    for c in preempted:
        assert c.priority == 1                       # only class B is interrupted
        assert c.consumed_time > 0                   # it had been served for a while
    # an interrupted customer's waiting time = total time - its whole service demand
    s = summary(q)
    assert s["W"] > s["Wq"] > 0


@pytest.mark.parametrize("disc", [Discipline.PRIO, Discipline.PRIO_PREEMPTIVE])
def test_single_priority_level_is_exactly_fifo(disc):
    """With one priority level, both priority disciplines serve in arrival order:
    the results must be identical to FIFO, number for number."""
    def run(d):
        qs = QueueSystem()
        q = make_queue(4, disc=d, servers=2)
        qs.add_queue(q)
        qs.add_generator(make_generator(6), q)
        qs.run(3000)
        return summary(q)
    assert run(disc) == run(Discipline.FIFO)


def test_classes_without_priorities():
    """Classes are only labels: with FIFO, both classes see the same mean W."""
    qs, q = two_class_system(Discipline.FIFO, until=20_000)
    qs.run(until=20_000)
    s = qs.summary(warmup=200)["Q"]
    assert set(s["classes"]) == {"A", "B"}
    assert_close(s["classes"]["A"]["W"], s["classes"]["B"]["W"], 0.08, "FIFO: same W for A and B")
    assert s["classes"]["A"]["departures"] + s["classes"]["B"]["departures"] == s["departures"]


def test_no_classes_means_an_empty_classes_entry():
    qs = QueueSystem()
    q = make_queue(4)
    qs.add_queue(q)
    qs.add_generator(make_generator(2), q)
    qs.run(200)
    assert qs.summary()["Q"]["classes"] == {}


def test_replicate_reports_each_class():
    def model(seeds):
        qs, q = two_class_system(Discipline.PRIO, seeds=(seeds.next(), seeds.next(), seeds.next()))
        return qs
    r = replicate(model, replications=5, seed=1, until=300)["Q"]
    assert set(r["classes"]) == {"A", "B"}
    assert r["classes"]["A"]["W"].mean < r["classes"]["B"]["W"].mean   # A goes first


def test_generator_priority_validation():
    with pytest.raises(TypeError):
        Generator("G", distribution_param={"scale": 1}, priority="high")


def test_classes_and_priorities_in_a_pqs_file():
    text = ('<GA@Generator>:\n    id: "a"\n    name: "ga"\n    customer_class: "A"\n    priority: 0\n'
            '    distribution_param: {"scale": 1, "seed": 1}\n'
            '<GB@Generator>:\n    id: "b"\n    name: "gb"\n    customer_class: "B"\n    priority: 1\n'
            '    distribution_param: {"scale": 0.7, "seed": 2}\n'
            '<Q@Queue>:\n    id: 1\n    name: "q"\n    service_discipline: "PRIO_PREEMPTIVE"\n'
            '    distribution_param: {"scale": 0.25, "seed": 3}\n    stat_indicator: True\n'
            '<Network>:\n    Q:\n        destination: None\n'
            '    GA:\n        destination: 1\n    GB:\n        destination: 1\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=500)
    classes = qs.summary()["q"]["classes"]
    assert classes["A"]["W"] < classes["B"]["W"]
