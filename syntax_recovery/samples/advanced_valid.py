import os, sys as system
from collections import OrderedDict as OD, defaultdict
from os.path import *

class Animal(Base, metaclass=Meta):
    """A docstring
    over two lines."""
    count = 0

    def speak(self, loud=False):
        data = {"a": 1, "b": [1, 2, 3], 'c': {}}
        tags = {1, 2, 3}
        squares = [n ** 2 for n in range(10) if n % 2 == 0]
        part = data["b"][1:3]
        rest = squares[:2]
        if "a" in data and 3 not in tags and part is not None:
            print(f"{self.count}", sep="", end="\n")
        return data

try:
    value = int("5")
except ValueError as err:
    print(err)
except (TypeError, KeyError):
    pass
except:
    raise
else:
    assert value > 0, "must be positive"
finally:
    del value

with open("f.txt") as fh:
    text = fh.read()
