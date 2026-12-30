# flint: native
# str.format evaluates each argument once, in order, before formatting, as Python does: a field used
# twice shows the same value, a field never used still evaluates its argument.


class P:
    def __init__(self, x):
        self.x = x

    def bump(self, k):
        self.x += k
        return self.x


def note(tag, v):
    print("eval", tag)
    return v


def main():
    p = P(2)
    print("{0}-{1}-{0}".format(p.bump(1), "a"), p.x)
    print("{1}{0}".format(note("first", 1), note("second", 2)))
    print("{0}".format(note("used", 1), note("unused", 2)))
    print("{} {}".format(p.bump(10), p.bump(100)), p.x)


main()
