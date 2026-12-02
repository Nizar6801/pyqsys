import math
from enum import Enum
from numpy import random
import numpy as np

def derived_rng(seed, stream):
    """Return a numpy Generator for an extra random stream of a seeded object.

    Each stream number gives an independent sequence that depends only on `seed`,
    so a node can make several kinds of random choices (service times, SIRO
    selection, ...) without one shifting the other. With seed=None the
    generator is unseeded, like the other generators.
    """
    if seed is None:
        return random.default_rng()
    return random.default_rng(np.random.SeedSequence(seed, spawn_key=(stream,)))


class Distribution(str,Enum):
    M = 1  # M for a Poisson arrival distribution
    Ek = 2  # erlang distribution with shape = k
    G = 3  # G for a general distribution (mean and variance)
    D = 4  # deterministic: always the same value
    U = 5  # uniform between low and high
    H2 = 6  # hyper-exponential (2 phases): more variable than exponential
    Empirical = 7  # drawn from a list of observed values
    def __str__(self):
        return self.name
    def __repr__(self):
        return self.__class__.__name__+'.'+self.name


# Old name, kept so that existing code and .pqs files keep working
distribution = Distribution

_REQUIRED_PARAMETERS = {
    "M": ("scale",),             # exponential, mean = scale
    "Ek": ("scale", "shape"),    # Erlang-k (gamma), mean = shape * scale
    "G": ("mean", "variance"),   # general: gamma with the given mean and variance
    "D": ("value",),             # deterministic: always `value`
    "U": ("low", "high"),        # uniform on [low, high]
    "H2": ("mean", "scv"),       # hyper-exponential with this mean and squared coefficient of variation
    "Empirical": ("values",),    # one of the observed values, each equally likely
}


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _positive(value):
    return _number(value) and value > 0


class RandomGenerator ():
    def __init__(self, dist :distribution=distribution.M, **kwargs):

        # Accept the distribution's name ("M", "Ek", "G") as well as the enum value.
        if isinstance(dist, str) and not isinstance(dist, distribution):
            if dist not in distribution.__members__:
                raise ValueError("Unknown distribution %r: use one of %s"
                                 % (dist, ", ".join(distribution.__members__)))
            dist = distribution[dist]
        if not isinstance(dist, distribution):
            raise TypeError("dist must be a distribution (or its name), got %r" % (dist,))
        self.distribution = dist

        # Kept so that nodes can derive other seeded streams from it (derived_rng).
        self.seed = kwargs.get("seed")
        self.rng = random.default_rng(self.seed)

        missing = [p for p in _REQUIRED_PARAMETERS[dist.name] if p not in kwargs]
        if missing:
            raise ValueError("Distribution %s needs the parameter(s): %s"
                             % (dist.name, ", ".join(missing)))

        if dist == distribution.M:
            self.scale = kwargs["scale"]

        elif dist == distribution.Ek:
            self.scale = kwargs["scale"]
            self.shape = kwargs["shape"]

        elif dist == distribution.G:
            mean, variance = kwargs["mean"], kwargs["variance"]
            if mean <= 0 or variance <= 0:
                raise ValueError("Distribution G needs mean > 0 and variance > 0")
            # A gamma distribution has mean = shape * scale and
            # variance = shape * scale**2.
            self.shape = mean * mean / variance
            self.scale = variance / mean

        elif dist == distribution.D:
            if not _positive(kwargs["value"]):
                raise ValueError("Distribution D needs value > 0, got %r" % (kwargs["value"],))
            self.value = float(kwargs["value"])

        elif dist == distribution.U:
            low, high = kwargs["low"], kwargs["high"]
            if not (_number(low) and _number(high)) or low < 0 or high <= low:
                raise ValueError("Distribution U needs 0 <= low < high, got low=%r, high=%r" % (low, high))
            self.low, self.high = float(low), float(high)

        elif dist == distribution.H2:
            mean, scv = kwargs["mean"], kwargs["scv"]
            if not _positive(mean) or not _number(scv) or scv < 1:
                raise ValueError("Distribution H2 needs mean > 0 and scv >= 1, got mean=%r, scv=%r"
                                 % (mean, scv))
            # balanced means: p / mu1 = (1 - p) / mu2. This gives the requested
            # mean and squared coefficient of variation (scv = variance / mean^2).
            self.p = (1 + math.sqrt((scv - 1) / (scv + 1))) / 2
            self.mean1 = mean / (2 * self.p)
            self.mean2 = mean / (2 * (1 - self.p))

        else:  # distribution.Empirical
            values = kwargs["values"]
            if isinstance(values, (str, bytes)) or not hasattr(values, "__len__") or len(values) == 0 \
                    or not all(_number(v) and v >= 0 for v in values):
                raise ValueError("Distribution Empirical needs a non-empty list of numbers >= 0")
            self.values = [float(v) for v in values]

    def get_random(self):
        d = self.distribution
        if d == distribution.M :
            return self.rng.exponential(self.scale)
        if d in (distribution.Ek, distribution.G):  # both are gamma distributions
            return self.rng.gamma(self.shape, self.scale)
        if d == distribution.D:
            return self.value
        if d == distribution.U:
            return self.rng.uniform(self.low, self.high)
        if d == distribution.H2:
            mean = self.mean1 if self.rng.random() < self.p else self.mean2
            return self.rng.exponential(mean)
        return self.values[int(self.rng.integers(len(self.values)))]   # Empirical


# Old name, kept so that existing code and .pqs files keep working
random_generator = RandomGenerator
