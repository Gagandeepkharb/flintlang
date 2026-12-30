# flint: native
# `in` checks identity before ==, as CPython does: a NaN is in a list, tuple, set or dict holding that
# same float object, though NaN != NaN. A NaN never matches a different NaN object or any other value.

def main():
    x = float("nan")
    y = float("nan")
    print(x in [1.0, 2.0], 1.0 in [x, 1.0], x in (1.0, 2.5), 2.0 in {x, 2.0}, x in {1.0: 1})
    print(x == x, [v for v in [x, 1.0] if v == v])
    xs = [1.0, x]
    print(x in xs, y in [y, 3.0], x in (x,), xs[1] in xs)
    s = {x}
    d = {x: "a"}
    print(x in s, x in d, y in s, float("inf") in {float("inf")})

main()
