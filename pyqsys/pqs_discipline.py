from enum import Enum

class discipline(Enum):
    FIFO = 1 # first in first out 
    FILO = 2 # first in last out
    SIRO = 3 # random choice 
    SPT  = 4 # Shortest Processing Time first
    BIFS = 5 # Biggest-In-First-Served
    PS = 10  # Time share
