from enum import Enum

class Discipline(str,Enum):
    FIFO = 1 # first in first out 
    FILO = 2 # first in last out
    SIRO = 3 # random choice 
    SPT  = 4 # Shortest Processing Time first
    BIFS = 5 # Biggest-In-First-Served
    PS = 10  # Time share
    def __str__(self):
        return self.name
    def __repr__(self):
        return self.__class__.__name__+'.'+self.name


# Old name, kept so that existing code and .pqs files keep working
discipline = Discipline