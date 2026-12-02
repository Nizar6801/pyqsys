"""Known bugs from Analysis/1_analysis.md, written as the behaviour we WANT.

Each test is marked xfail(strict=True): it is expected to fail today. When a bug is
fixed, its test starts passing, pytest reports "XPASS(strict)" as a failure, and
the xfail marker must be removed. That way a fix can't go unnoticed, and a bug
can't silently come back.
"""
import pytest

from helpers import make_generator, make_queue, summary
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.pqs_queue_system import queue_system


@pytest.mark.xfail(reason="R2: flow_splitter draws from the global numpy RNG, so seeded runs differ")
def test_r2_seeded_network_runs_are_reproducible():
    def run():
        qs = queue_system()
        qa, qb = make_queue(10, seed=2, name="A"), make_queue(10, seed=3, name="B")
        split = flow_splitter("SPLIT", [0.5, 0.5])
        qs.add_queue(qa, None)
        qs.add_queue(qb, None)
        qs.add_flow_splitter(split, [qa, qb])
        qs.add_generator(make_generator(2, seed=1), split)
        qs.run(500)
        return summary(qa)["served"], summary(qb)["served"]

    assert run() == run()  # no reseeding of the global RNG in between
