# Hybrid mode: an error raised in native code reaches Python as Python raises it, after the output
# the call printed: a KeyError holds its key, other errors their message.
import json


def look(d, k):
    for i in range(2):
        print("step", i)
    return d[k]


def nth(xs, i):
    total = 0
    for x in xs:
        total += x
    return xs[i] + total


def read(p):
    n = 0
    for _ in range(2):
        n += 1
    with open(p) as f:
        return f.read()


def parse(s):
    n = 0
    for _ in range(2):
        n += 1
    return int(s) + n


print(json.dumps([1]))
for d, k in [({"a": 1}, "b"), ({3: 4}, 5), ({(1, 2): 0}, (2, 1))]:
    try:
        look(d, k)
    except KeyError as e:
        print("KeyError", repr(e), str(e), e.args)
try:
    nth([1, 2], 5)
except IndexError as e:
    print(repr(e))
try:
    parse("x1")
except ValueError as e:
    print(repr(e), e.args)
for p in ["missing.txt", "."]:
    try:
        read(p)
    except OSError as e:
        print(type(e).__name__, repr(e), str(e), e.errno, e.filename)
print(look({"z": 26}, "z"), nth([1, 2], 1), parse("41"))
