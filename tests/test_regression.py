"""Regression ("golden") tests: exact outputs of short seeded runs, recorded on
commit 4caf49d.

Purpose: a pure refactor (heap scheduler, new dispatcher, routing table, ...) must
not change a single number. If one of these fails:
  * after a refactor that should not change behaviour -> the refactor has a bug;
  * after an intentional fix (e.g. C14 changes the M/M/1/K "L", R1 changes SIRO,
    a single seeded RNG changes everything) -> check that the theory tests still
    pass, then re-record the values and say so in the commit message.

The values include today's known bugs on purpose (e.g. "mm1k" L is affected by C14).
"""
import pytest

from helpers import make_generator, make_queue, single_queue, summary
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_discipline import discipline
from pyqsys.pqs_distribution import distribution
from pyqsys.pqs_queue_system import queue_system

CUSTOMERS = 2000

CASES = {
    "mm1": (dict(lam=2, mu=4),
            {'T': 989.8392016471878, 'rejected': 0, 'served': 1998, 'L': 0.9311428549117615, 'Lq': 0.4369485536749115, 'W': 0.46129153848226523, 'Wq': 0.21646026090725354}),
    "mm2": (dict(lam=3, mu=2, servers=2),
            {'T': 659.9409552439927, 'rejected': 0, 'served': 1996, 'L': 2.807311974811396, 'Lq': 1.3268969233886123, 'W': 0.9271015624490803, 'Wq': 0.43783076892882256}),
    "me31": (dict(lam=2, mu=4, dist=distribution.Ek, k=3),
             {'T': 989.8179954094126, 'rejected': 0, 'served': 1998, 'L': 0.8348959744755619, 'Lq': 0.3383523408899452, 'W': 0.4136111410564508, 'Wq': 0.16762123914002391}),
    "mm1k": (dict(lam=3, mu=4, waiting_room=2),
             {'T': 659.9758832332517, 'rejected': 289, 'served': 1710, 'L': 1.237276725529832, 'Lq': 0.5532794773767025, 'W': 0.4357568097187235, 'Wq': 0.1926530901744337}),
    "spt": (dict(lam=3, mu=4, disc=discipline.SPT),
            {'T': 659.9653618618206, 'rejected': 0, 'served': 1997, 'L': 1.7055174843477003, 'Lq': 0.9651936922408165, 'W': 0.5633617004866603, 'Wq': 0.3187006792784788}),
    "siro": (dict(lam=3, mu=4, disc=discipline.SIRO),
             {'T': 659.9151077706932, 'rejected': 0, 'served': 1996, 'L': 2.380289968720085, 'Lq': 1.6399859515685864, 'W': 0.7848510162442056, 'Wq': 0.5400925967744612}),
}


@pytest.mark.parametrize("name", CASES)
def test_single_queue_golden(name):
    kwargs, expected = CASES[name]
    kwargs = dict(kwargs)
    lam, mu = kwargs.pop("lam"), kwargs.pop("mu")
    assert summary(single_queue(lam, mu, CUSTOMERS, **kwargs)[1]) == pytest.approx(expected, rel=1e-12)


def test_jackson_with_section_golden():
    qs = queue_system()
    section = section_edge("SECTION", stat_indicator=True)
    q1 = make_queue(6, name="Q1")
    split = flow_splitter("SPLIT", [0.25, 0.75])
    qs.add_generator(make_generator(2), section)
    qs.add_queue(q1, split)
    qs.add_section_edge(section, [q1, None])
    qs.add_flow_splitter(split, [q1, section])
    qs.run(CUSTOMERS)

    assert summary(q1) == pytest.approx(
        {'T': 989.8179954094126, 'rejected': 0, 'served': 2636, 'L': 0.7708859900025221, 'Lq': 0.33547330513532464, 'W': 0.289467687903451, 'Wq': 0.12597022549408848},
        rel=1e-12)
    assert section.get_metrics("Full")[1][-1][2] == pytest.approx(0.38190031296971816, rel=1e-12)
