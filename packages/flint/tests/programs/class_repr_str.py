# flint: native
# __repr__ and __str__: print() and str() use __str__ (else __repr__), repr(), !r and containers use
# __repr__, a dataclass's own __repr__ wins over the generated one, and output a __str__ prints
# itself lands where Python puts it.
from dataclasses import dataclass

UNIT = "cm"


class Money:
    def __init__(self, cents):
        self.cents = cents

    def __repr__(self):
        return f"Money({self.cents})"

    def __str__(self):
        return f"${self.cents // 100}.{self.cents % 100:02d}"


class Tag:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return "<" + self.name + ">"


class Loud:
    def __init__(self, n):
        self.n = n

    def __str__(self):
        print("str of", self.n)
        return "loud" + str(self.n)


class Size:
    def __init__(self, v):
        self.v = v

    def __repr__(self):
        return f"{self.v}{UNIT}"


@dataclass
class Box:
    w: int
    h: int

    def __repr__(self):
        return f"Box[{self.w}x{self.h}]"


@dataclass
class Shelf:
    boxes: list
    label: Tag


m = Money(1234)
print(m, str(m), repr(m), [m], f"{m} {m!r} {m!s}", "%s %r" % (m, m))
print(Tag("a"), [Tag("b"), Tag("c")], {"t": Tag("d")}, (Tag("e"), 1), f"{Tag('f')}")
print(Loud(1), Loud(2), sep=" | ")
s = f"[{Loud(3)}]"
print(s)
print(Size(5), [Size(6)])
UNIT = "mm"
print(Size(7))
print(Box(2, 3), [Box(1, 1)], Shelf([Box(4, 5)], Tag("top")))
print("{} and {}".format(m, Tag("g")), str([Money(5), Money(250)]))
