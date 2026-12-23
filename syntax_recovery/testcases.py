"""Test programs. Each case: (name, source, set of line numbers that contain a seeded error)."""

VALID = [
    ("valid: functions and loops", """def add(a, b):
    return a + b

total = 0
for i in range(3):
    total += add(i, 1)
while total > 0 and not False:
    total -= 1
    if total == 2:
        pass
    elif total == 1:
        break
    else:
        continue
items = [1, 2, [3, 4]]
print(items[2][0], "ok")
""", set()),
    ("valid: multi-line brackets", """data = [1,
        2,
        3
]
x = add(1,
        2)
""", set()),
    ("valid: advanced constructs", 'import os, sys as system\nfrom collections import OrderedDict as OD, defaultdict\nfrom os.path import *\n\nclass Animal(Base, metaclass=Meta):\n    """A docstring\n    over two lines."""\n    count = 0\n\n    def speak(self, loud=False):\n        data = {"a": 1, "b": [1, 2, 3], \'c\': {}}\n        tags = {1, 2, 3}\n        squares = [n ** 2 for n in range(10) if n % 2 == 0]\n        part = data["b"][1:3]\n        rest = squares[:2]\n        if "a" in data and 3 not in tags and part is not None:\n            print(f"{self.count}", sep="", end="\\n")\n        return data\n\ntry:\n    value = int("5")\nexcept ValueError as err:\n    print(err)\nexcept (TypeError, KeyError):\n    pass\nexcept:\n    raise\nelse:\n    assert value > 0, "must be positive"\nfinally:\n    del value\n\nwith open("f.txt") as fh:\n    text = fh.read()\n', set()),
    ("valid: tuples and defaults", "x, y = 1, 2\ndef f(a, b=2):\n    return a, b\nfor k, v in d.items():\n    print(k, v)\nt = ()\n", set()),
    ("valid: one-line bodies", "if x > 1: y = 2\nwhile x: x -= 1\n", set()),
]

INVALID = [
    ("missing colon (if)", "x = 5\nif x > 3\n    print(x)\n", {2}),
    ("missing colon (while / def / for)",
     "while x < 3\n    x += 1\ndef f(a):\n    return a\nfor i in range(3)\n    f(i)\ndef g()\n    pass\n", {1, 5, 7}),
    ("misspelled keyword while", "x = 1\nwhlie x < 3:\n    x += 1\n", {2}),
    ("misspelled keyword else", "if x:\n    y = 1\nesle:\n    y = 2\n", {3}),
    ("misspelled keyword return / def", "dfe f(a):\n    retrun a\n", {1, 2}),
    ("= instead of == (if)", "if x = 3:\n    print(x)\n", {1}),
    ("= instead of == (while, nested)", "while (a > 1 and b = 2):\n    a -= 1\n", {1}),
    ("unclosed parenthesis", "y = (1 + 2\nz = 3\n", {1}),
    ("unclosed bracket in call", "print(foo(1, 2)\nx = 1\n", {1}),
    ("extra closing parenthesis", "x = (1 + 2))\ny = 1\n", {1}),
    ("mismatched brackets", "x = [1, 2)\ny = 1\n", {1}),
    ("unterminated string (no cascade)", "print(\"hello)\nx = 1\n", {1}),
    ("invalid character", "x = 3 $ 4\ny = 1\n", {1}),
    ("missing operand", "z = 3 +\nw = 1\n", {1}),
    ("missing operator", "w = 4 5\n", {1}),
    ("missing comma in call", "print(1 2)\n", {1}),
    ("missing indented block", "if x:\nprint(x)\n", {2}),
    ("unexpected indent", "x = 1\n    y = 2\nz = 3\n", {2}),
    ("inconsistent dedent", "def f():\n        a = 1\n    b = 2\n", {3}),
    ("else without if", "x = 1\nelse:\n    y = 2\nz = 3\n", {2}),
    ("garbage line (panic mode)", "x = 1\n) ) ] ]\ny = 2\n", {2}),
    ("missing parameter comma", "def f(a b):\n    return a\n", {1}),
    ("missing loop keyword in", "for i inn range(3):\n    pass\n", {1}),
    ("two independent errors", "if a\n    x = 1\nwhile b\n    y = 2\n", {1, 3}),
    ("multiple mixed errors", """x = 10
if x > 5
    print("big")
whlie x < 20:
    x = x + 1
if x = 3:
    print("eq")
y = (1 + 2
z = 3 +
w = 4 5
""", {2, 4, 6, 8, 9, 10}),

    # ---- extended language constructs
    ("missing colon (class)", "class A\n    x = 1\n", {1}),
    ("missing colon (try / except / finally)",
     "try\n    x = 1\nexcept ValueError\n    pass\nfinally\n    pass\n", {1, 3, 5}),
    ("missing colon (with)", "with open(f) as g\n    pass\n", {1}),
    ("misspelled import / from", "improt os\nform os import path\n", {1, 2}),
    ("misspelled class / raise", "clss A:\n    raize ValueError\n", {1, 2}),
    ("misspelled except / finally", "try:\n    x = 1\nexept E:\n    pass\nfinaly:\n    pass\n", {3, 5}),
    ("try without except/finally", "try:\n    x = 1\ny = 2\n", {1}),
    ("unclosed brace (dict)", "d = {1: 2, 3: 4\ny = 1\n", {1}),
    ("dict missing comma", "d = {1: 2 3: 4}\n", {1}),
    ("unterminated triple-quoted string", 'x = 1\ns = """oops\nmore\n', {2}),
    ("except without try", "x = 1\nexcept E:\n    pass\n", {2}),
    ("import missing name", "import\n", {1}),
    ("from-import missing keyword", "from os path\n", {1}),
    ("comprehension missing in", "y = [a for a range(3)]\n", {1}),
    ("= in condition with kwarg call", "if f(a=1) and b = 2:\n    pass\n", {1}),
    ("unclosed slice bracket", "a = b[1:2\nc = 1\n", {1}),
    ("unclosed tuple", "t = (1, 2\nu = 3\n", {1}),
    ("assert missing expression", "assert\n", {1}),
    ("many new-construct errors",
     "import os\nimprot sys\nclass A\n    def f(self)\n        return {1: 2\n"
     "try:\n    x = 1\nexept E:\n    pass\nwith open(f) as g\n    pass\n", {2, 3, 4, 5, 8, 10}),
]
