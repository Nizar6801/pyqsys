"""Server breakdowns and repairs, server vacations, batch arrivals."""
import pytest

import theory
from helpers import ExitSpy, assert_close, make_generator, make_queue
from pyqsys import Discipline, Distribution, Generator, Queue, QueueSystem, SubNetwork


def system(queue, generator, until=None, **run):
    qs = QueueSystem()
    qs.add_queue(queue)
    qs.add_generator(generator, queue)
    qs.run(until=until, **run)
    return qs


def unreliable(seed=2, interrupted="resume", **kwargs):
    """Service rate 2, failures every 10 on average, repairs of 2 on average."""
    params = dict(distribution_param={"scale": 0.5, "seed": seed}, stat_indicator=True,
                  breakdown_param={"scale": 10, "seed": 3}, repair_param={"scale": 2, "seed": 4},
                  interrupted=interrupted)
    params.update(kwargs)
    return Queue("Q", **params)


# --- breakdowns -------------------------------------------------------------------

@pytest.mark.slow
def test_breakdowns_match_the_markov_chain():
    s = system(unreliable(), make_generator(1), until=40_000).summary(warmup=200)["Q"]
    th = theory.mm1_breakdowns(1, 2, 0.1, 0.5)
    assert_close(s["L"], th["L"], 0.05, "L")
    assert_close(s["W"], th["W"], 0.05, "W")
    assert_close(s["servers_down"], th["P_down"], 0.05, "fraction of time down")


@pytest.mark.slow
def test_each_server_breaks_independently():
    q = unreliable(server_capacity=3)
    s = system(q, make_generator(2), until=20_000).summary(warmup=200)["Q"]
    assert_close(s["servers_down"], 3 * 0.1 / 0.6, 0.06, "mean broken servers")


def test_interrupted_customers_go_back_and_finish():
    q = unreliable()
    qs = QueueSystem()
    qs.add_queue(q)
    qs.add_generator(make_generator(1), q)
    spy = ExitSpy(q)
    qs.run(customer_number=2000, drain=True)                 # the drain must end
    interrupted = [c for _, c, _, _ in spy.records
                   if any(e["type"] == "EVENT_INTERRUPTED" for e in c.events)]
    assert len(spy.records) == 2000 and interrupted
    for c in interrupted:                                    # back to the waiting room
        types = [e["type"] for e in c.events]
        i = types.index("EVENT_INTERRUPTED")
        assert "EVENT_START_PROC" in types[i:] and types[-1] == "EVENT_END_PROC"


def test_resume_keeps_the_work_done_restart_loses_it():
    """Fixed services of 1: with resume, each customer gets exactly 1 of service
    in total; with restart, an interrupted customer needs a full 1 after its
    last interruption, and waits longer on average."""
    def run(interrupted):
        q = unreliable(interrupted=interrupted, service_process=Distribution.D,
                       distribution_param={"value": 1, "seed": 2},
                       breakdown_param={"scale": 3, "seed": 3}, repair_param={"scale": 0.5, "seed": 4})
        qs = QueueSystem()
        qs.add_queue(q)
        qs.add_generator(make_generator(0.5), q)
        spy = ExitSpy(q)
        qs.run(until=5000)
        return qs.summary(warmup=100)["Q"], spy

    resume, spy = run("resume")
    restart, _ = run("restart")
    assert restart["W"] > resume["W"] * 1.05
    for _, c, _, _ in spy.records:                           # resume: 1 of work in total
        events = [e for e in c.events if e["type"] in ("EVENT_START_PROC", "EVENT_INTERRUPTED",
                                                       "EVENT_END_PROC")]
        served = sum(b["time"] - a["time"] for a, b in zip(events, events[1:])
                     if a["type"] == "EVENT_START_PROC")
        assert served == pytest.approx(1.0)


def test_breakdown_events_reach_listeners_and_work_in_sub_networks():
    qs = QueueSystem()
    station = SubNetwork("S")
    station.add_queue(unreliable())
    qs.add_sub_network(station)
    qs.add_generator(make_generator(1), station)
    seen = []
    qs.add_listener(seen.append, event_types=["EVENT_BREAKDOWN", "EVENT_REPAIR"])
    qs.run(until=500)
    assert {e.type for e in seen} == {"EVENT_BREAKDOWN", "EVENT_REPAIR"}
    assert all(e.customer is None and e.node.get_queue_name() == "Q" for e in seen)
    assert qs.summary()["S/Q"]["servers_down"] > 0


def test_a_broken_server_holding_a_blocked_customer():
    """Q1 breaks down while its customer is blocked by a full Q2: the blocked
    customer stays, and everybody still gets through."""
    qs = QueueSystem()
    q2 = Queue("Q2", waiting_room_capacity=0, block_senders=True,
               distribution_param={"scale": 1.0, "seed": 5}, stat_indicator=True)
    q1 = unreliable()
    qs.add_queue(q2)
    qs.add_queue(q1, q2)
    qs.add_generator(make_generator(0.6), q1)
    end = ExitSpy(q2)
    qs.run(customer_number=1500, drain=True)
    assert len(end.records) == 1500


@pytest.mark.parametrize("kwargs, message", [
    (dict(breakdown_param={"scale": 1}), "both a breakdown"),
    (dict(repair_param={"scale": 1}), "both a breakdown"),
    (dict(breakdown_param={"scale": 1}, repair_param={"scale": 1}, interrupted="later"), "resume"),
    (dict(breakdown_param={"scale": 1}, repair_param={"scale": 1}, vacation_param={"scale": 1}),
     "cannot be combined"),
])
def test_breakdown_validation(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Queue("Q", distribution_param={"scale": 1}, **kwargs)


# --- vacations ----------------------------------------------------------------------

@pytest.mark.slow
@pytest.mark.parametrize("process, param, second_moment", [
    (Distribution.D, {"value": 1}, 1.0),
    (Distribution.M, {"scale": 1, "seed": 6}, 2.0),
])
def test_vacations_match_the_decomposition(process, param, second_moment):
    q = Queue("Q", distribution_param={"scale": 0.5, "seed": 2}, stat_indicator=True,
              vacation_process=process, vacation_param=param)
    s = system(q, make_generator(1), until=40_000).summary(warmup=200)["Q"]
    th = theory.mm1_vacations(1, 2, 1.0, second_moment)
    assert_close(s["W"], th["W"], 0.04, "W")
    assert_close(s["servers_on_vacation"], 0.5, 0.04, "fraction on vacation = 1 - rho")


def test_vacations_drain_and_nobody_waits_for_ever():
    q = Queue("Q", server_capacity=2, distribution_param={"scale": 0.5, "seed": 2},
              stat_indicator=True, vacation_param={"scale": 2, "seed": 6})
    qs = QueueSystem()
    qs.add_queue(q)
    qs.add_generator(make_generator(1), q)
    spy = ExitSpy(q)
    qs.run(customer_number=500, drain=True)
    assert len(spy.records) == 500
    assert not q.list_waiting_customers and not q.list_customers_benning_served


# --- batch arrivals -------------------------------------------------------------------

@pytest.mark.slow
def test_batches_match_mx_m1():
    probabilities = [0.5, 0.3, 0.2]
    gen = Generator("G", distribution_param={"scale": 1, "seed": 1}, batch_size=probabilities)
    q = make_queue(2.5, seed=2)
    s = system(q, gen, until=60_000).summary(warmup=200)["Q"]
    th = theory.mx_m1(1, 2.5, probabilities)
    assert_close(s["L"], th["L"], 0.05, "L")
    assert_close(s["W"], th["W"], 0.05, "W")
    assert_close(s["throughput"], 1.7, 0.02, "throughput = lambda E[X]")


def test_a_batch_takes_one_server_per_customer():
    """Batches of 2 every 10, fixed services of 1, one server: the first is
    served at once, the second waits 1."""
    gen = Generator("G", Distribution.D, {"value": 10}, batch_size=2)
    q = Queue("Q", service_process=Distribution.D, distribution_param={"value": 1},
              stat_indicator=True)
    s = system(q, gen, until=1000).summary()["Q"]
    assert s["Wq"] == pytest.approx(0.5) and s["W"] == pytest.approx(1.5)
    assert s["L"] == pytest.approx(0.3, abs=0.01)             # 2 + 1 per 10 time units


def test_customer_number_counts_customers_not_batches():
    gen = Generator("G", distribution_param={"scale": 1, "seed": 1}, batch_size=3)
    q = make_queue(10, servers=5)
    qs = system(q, gen, customer_number=30, drain=True)
    assert qs.summary()["Q"]["departures"] == 30


@pytest.mark.parametrize("batch_size", [0, -1, 1.5, [], [0.5, 0.4], "2", True])
def test_batch_validation(batch_size):
    with pytest.raises(ValueError):
        Generator("G", distribution_param={"scale": 1}, batch_size=batch_size)


# --- .pqs files -----------------------------------------------------------------------

def test_breakdowns_vacations_and_batches_in_a_pqs_file():
    text = ('<G@Generator>:\n    id: "g"\n    name: "gen"\n    batch_size: [0.5, 0.5]\n'
            '    distribution_param: {"scale": 1, "seed": 1}\n'
            '<Q1@Queue>:\n    id: 1\n    name: "q1"\n    distribution_param: {"scale": 0.3, "seed": 2}\n'
            '    breakdown_param: {"scale": 10, "seed": 3}\n    repair_process: "D"\n'
            '    repair_param: {"value": 1}\n    interrupted: "restart"\n    stat_indicator: True\n'
            '<Q2@Queue>:\n    id: 2\n    name: "q2"\n    distribution_param: {"scale": 0.3, "seed": 4}\n'
            '    vacation_process: "D"\n    vacation_param: {"value": 0.5}\n'
            '    patience_process: "D"\n    patience_param: {"value": 2}\n    stat_indicator: True\n'
            '<Network>:\n    Q2:\n    Q1:\n        destination: 2\n    G:\n        destination: 1\n')
    qs = QueueSystem()
    qs.load_string(text)
    qs.run(until=2000)
    s = qs.summary()
    assert s["q1"]["servers_down"] > 0 and s["q2"]["servers_on_vacation"] > 0
    assert s["q1"]["throughput"] == pytest.approx(1.5, rel=0.1)
