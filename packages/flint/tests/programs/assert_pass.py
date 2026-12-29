# flint: native
# A passing assert never evaluates its message.
def f(xs):
    assert len(xs) > 0, xs[10]
    assert xs, 1 // 0
    return xs[0]


assert f([4]) == 4, "f is wrong"
print(f([7, 8]))
