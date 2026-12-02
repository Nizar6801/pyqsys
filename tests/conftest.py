import random

import numpy as np
import pytest


def _same_numpy_state(a, b):
    return a[0] == b[0] and np.array_equal(a[1], b[1]) and a[2:] == b[2:]


@pytest.fixture(autouse=True)
def library_never_uses_global_rngs():
    """Every random draw in PyQSys must come from a node's own seeded generator
    (issues R1-R3). Check, around every test, that the *global* generators of
    Python and NumPy were left untouched.
    """
    py_state, np_state = random.getstate(), np.random.get_state()
    yield
    assert random.getstate() == py_state, "something drew from Python's global random module"
    assert _same_numpy_state(np.random.get_state(), np_state), \
        "something drew from numpy's global random generator"
