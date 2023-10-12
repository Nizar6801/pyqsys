from collections import namedtuple
from operator import attrgetter
from bisect import bisect, insort
from pprint import pprint


import traceback



# Movie = namedtuple('Movie', ('name', 'released', 'director'))

# movies = [
#     Movie('Jaws', 1975, 'Spielberg'),
#     Movie('Titanic', 1997, 'Cameron'),
#     Movie('The Birds', 1963, 'Hitchcock'),
#     Movie('Aliens', 1986, 'Cameron')
# ]

# # Find the first movie released after 1960
# by_year = attrgetter('released')
# movies.sort(key=by_year)
# movies[bisect(movies, 1960, key=by_year)]
# Movie(name='The Birds', released=1963, director='Hitchcock')

# # Insert a movie while maintaining sort order
# romance = Movie('Love Story', 1970, 'Hiller')
# insort(movies, romance, key=by_year)
# pprint(movies)


from os import listdir
from os.path import isfile, join
import pyqsys.node
import importlib
import inspect

import os
mypath = os.path.dirname(pyqsys.node.__file__)
onlyfiles = [f for f in listdir(mypath) if isfile(join(mypath, f))]

modules = {}

for x in onlyfiles :
    tab = x.split('.') 
    if tab[0][0] != '_' :
        monule_name = tab[0][4:]
        #print ("File name :", tab[0], "module name :", tab[0][4:])
        module = importlib.import_module("pyqsys.node."+tab[0])
        for name, obj in inspect.getmembers(module):
            if name[0]!='_' and inspect.isclass(obj) and obj.__module__.split(".")[-1] == tab[0]:
                modules[name] = obj.__module__
        
print(modules)

