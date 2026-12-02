import random

import numpy as np
import pytest


@pytest.fixture(autouse=True)
def seed_global_rngs():
    """Some parts of PyQSys still draw from the *global* random generators
    (SIRO, flow_splitter, run_CQN: issues R1-R3). Seed them so that the suite is
    deterministic. Remove this fixture once all draws use seeded generators.
    """
    random.seed(0)
    np.random.seed(0)
