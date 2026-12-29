# flint: native
# @dataclass: the generated __init__ (with defaults), __repr__ (Python's exact text, "..." for an
# object that reaches itself again) and __eq__ (field by field, objects of one class only).
import dataclasses
from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int = 0

    def norm1(self):
        return abs(self.x) + abs(self.y)


@dataclass()
class Item:
    name: str
    price: float
    tags: list
    point: Point
    ok: bool = True
    pair: tuple = (1, "a")


@dataclasses.dataclass
class Empty:
    pass


@dataclass
class Tree:
    label: str
    kids: list


p = Point(1, 2)
q = Point(1, 2)
r = p
print(p, Point(3), Point(x=4, y=-5), Point(y=6, x=7))
print(p == q, p is q, p == r, p != q, p == Point(2, 1), [p] == [q], p in [Point(0), q])
q.y = 3
print(p == q, p, q, p.norm1(), q.norm1())
it = Item("pen's", 2, ["a", "b"], p)
it.price += 0.5
print(it)
print([it.point, Point(-1)], {"k": Point(9)}, (Point(8),))
print(repr(it.name), f"{p} and {p!r}", str(Point(5, 5)), "%s|%r" % (p, q))
print(Empty(), Empty() == Empty(), Item("a", 1.5, [], Point(0), False, (2, "b")))
t = Tree("root", [])
t.kids.append(Tree("leaf", []))
t.kids.append(t)
print(t)
pts = [Point(3, 1), Point(1, 2), Point(2, 0)]
pts.sort(key=lambda a: a.x)
print(pts, sorted(pts, key=lambda a: (a.y, a.x)), max(pts, key=lambda a: a.y))
print(pts.index(Point(2, 0)), pts.count(Point(1, 2)), Point(1, 2) in pts)
