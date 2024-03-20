from enum import Enum
from numpy import random
import numpy as np

class distribution(str,Enum):
    M = 1  # M for a Poisson arrival distribution
    Ek = 2  # erlang distribution with shape = k
    G = 3  # G for a general distribution (mean and variance)
    def __str__(self):
        return self.name
    def __repr__(self):
        return self.__class__.__name__+'.'+self.name

class random_generator ():
    def __init__(self, dist :distribution="M", **kwargs):

        if type(dist) != distribution :
            raise TypeError ("dist variable is not of type distribution")
        else:
            self.distribution = dist

        if "seed" in kwargs:
            self.rng = random.default_rng(kwargs["seed"])
        else:
            self.rng = random.default_rng()

        if dist == distribution.M and "scale" in kwargs:
            self.scale = kwargs["scale"]

        elif dist == distribution.Ek and "scale" in kwargs and "shape" in kwargs:
            self.scale = kwargs["scale"]
            self.shape = kwargs["shape"]
        else:
            raise ValueError
        
    def get_random(self):
        if self.distribution == distribution.M :
            return self.rng.exponential(self.scale)
        elif self.distribution == distribution.Ek :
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


