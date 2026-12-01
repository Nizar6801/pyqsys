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


class distribution(str,Enum):
    M = 1  # M for a Poisson arrival distribution
    Ek = 2  # erlang distribution with shape = k
    G = 3  # G for a general distribution (mean and variance)
    def __str__(self):
        return self.name
    def __repr__(self):
        return self.__class__.__name__+'.'+self.name

_REQUIRED_PARAMETERS = {
    "M": ("scale",),             # exponential, mean = scale
    "Ek": ("scale", "shape"),    # Erlang-k (gamma), mean = shape * scale
    "G": ("mean", "variance"),   # general: gamma with the given mean and variance
}


class random_generator ():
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

        else:  # distribution.G
            mean, variance = kwargs["mean"], kwargs["variance"]
            if mean <= 0 or variance <= 0:
                raise ValueError("Distribution G needs mean > 0 and variance > 0")
            # A gamma distribution has mean = shape * scale and
            # variance = shape * scale**2.
            self.shape = mean * mean / variance
            self.scale = variance / mean

    def get_random(self):
        if self.distribution == distribution.M :
            return self.rng.exponential(self.scale)
        else:  # Ek and G are both drawn from a gamma distribution
            return self.rng.gamma(self.shape, self.scale)

if __name__ == '__main__':
    # GEN_EXP = generator_exponential(scale= 2)
    # for i in range(0,10):
    #     print(i," : ", GEN_EXP.get_random())
    argEXP = {"scale": 2, "seed": 12347}
    argEk = {"scale": 2, "seed": 12347, "shape":1}
    
    #GEN_EXP = random_generator(distribution = "H", scale= 2, seed = 12347)
    print("Poisson")
    GEN_EXP = random_generator(distribution.M, **argEXP)
    for i in range(0,10):
        print(i," : ", GEN_EXP.get_random())
    print("Erlang")
    GEN_ERLANG = random_generator(distribution.Ek, **argEk)
    for i in range(0,10):
        print(i," : ", GEN_ERLANG.get_random())

    print( type(distribution.M))

    dist_value = distribution.M
    if type(dist_value) == distribution:
        print ("ouuuuuuui")
    else:
        print("falsse")

    dist_value = 3
    if type(dist_value) == distribution:
        print ("ouuuuuuui")
    else:
        print("false")


