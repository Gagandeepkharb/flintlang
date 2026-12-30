# flint: native
# A chained comparison evaluates each operand once, left to right, and stops at the first false
# comparison, as Python does: a call in the middle runs once, and the operands after a false one never run.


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
    p = P(9)
    if -24 < p.bump(5) <= -2:
        print("yes")
    print(p.x)
    print(note("a", 1) < note("b", 2) < note("c", 3) < note("d", 4))
    print(note("a", 1) < note("b", 0) < note("c", 3))
    print(note("a", 5) == note("b", 5) != note("c", 6) > note("d", 2) >= note("e", 2))
    s = "hello"
    xs = [3, 1, 4]
    print(0 <= len(xs) - 3 < 1, 1 < xs[1] + 1 < 3 < 4, xs[0] in xs in [xs])
    print(p.x - 10 < p.bump(1) < p.x + 1, p.x)
    print("a" < s[0:1] + "z" < "z", s[1] == "e" == s[1])


main()
