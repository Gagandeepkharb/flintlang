# Same output under CPython and Flint: f() cannot compile (a generator), so its loop is outlined.
# The loop assigns found and tag only on some iterations, so their values from before the loop
# must survive when it runs zero times or never takes the branch.


def evens(n):
    for i in range(n):
        if i % 2 == 0:
            yield i


def f(xs, limit):
    seen = sum(evens(len(xs)))
    tag = None
    found = 0
    for x in xs:
        if x > limit:
            found = x
            tag = "big"
    return seen, found, tag


for xs in ([], [1, 2, 3], [9], [4, 50, 7], list(range(20000))):
    print(f(xs, 5))
