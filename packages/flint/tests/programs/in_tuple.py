# args: x/a/copies/b/c
# flint: native
# `x in (...)` and `not in` on tuples of str or int compile natively and agree with Python, including
# inside a generator, on an empty tuple, with bools among ints, and with the left side evaluated first.
import sys


def note(tag, v):
    print("eval", tag)
    return v


def main():
    parts = sys.argv[1].split("/")
    n = 0
    for p in parts:
        if p in ("a", "b"):
            n += 1
        if p not in ("a", "c"):
            n += 10
    print(n, any(p in ("copies", "backup") for p in parts), any(p in ("zz",) for p in parts))
    print(3 in (1, 2, 3), 4 in (1, 2, 3), True in (0, 1), 0 in (False,), 1 in (), "" in ("",), "a" in ())
    pair = (len(parts), 7)
    print(5 in pair, 7 not in pair, note("left", 7) in (note("first", 1), note("second", 7)))


main()
