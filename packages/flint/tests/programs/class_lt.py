# flint: native
# __lt__: a < b and a > b (b.__lt__(a), as Python reflects it), sorted() and list.sort() (stable,
# reverse too), min() and max(), heapq, bisect, and tuples holding objects, which Python orders by
# their first items that differ.
import heapq
from bisect import bisect_left, insort
from dataclasses import dataclass

calls = []


class Task:
    def __init__(self, prio, name):
        self.prio = prio
        self.name = name

    def __lt__(self, other):
        return self.prio < other.prio

    def __repr__(self):
        return f"{self.name}:{self.prio}"


class Noisy:
    def __init__(self, v):
        self.v = v

    def __lt__(self, other):
        calls.append((self.v, other.v))
        return self.v < other.v


@dataclass
class Ver:
    major: int
    minor: int

    def __lt__(self, other):
        return (self.major, self.minor) < (other.major, other.minor)


a, b, c = Task(2, "a"), Task(1, "b"), Task(2, "c")
print(a < b, a > b, b < a, a < c, c < a, a > c)
ts = [a, b, c, Task(0, "d"), Task(1, "e")]
print(sorted(ts), sorted(ts, reverse=True), ts)
ts.sort()
print(ts, min(ts), max(ts), min(a, c), max(a, c), max(c, a))
h = []
for t in [Task(5, "x"), Task(3, "y"), Task(5, "z"), Task(1, "w"), Task(3, "v")]:
    heapq.heappush(h, t)
print(h)
print([heapq.heappop(h) for _ in range(len(h))])
ns = [Noisy(3), Noisy(1), Noisy(2), Noisy(1)]
print(min(ns).v, max(ns).v, calls)
calls.clear()
hn = []
for n in ns:
    heapq.heappush(hn, n)
heapq.heappop(hn)
print(calls)
vs = [Ver(1, 2), Ver(0, 9), Ver(1, 0), Ver(1, 2)]
print(sorted(vs), Ver(1, 2) < Ver(1, 3), Ver(2, 0) > Ver(1, 9), Ver(1, 1) == Ver(1, 1))
lst = sorted(vs)
print(bisect_left(lst, Ver(1, 1)))
insort(lst, Ver(1, 1))
print(lst)
pairs = [(1, Task(9, "p")), (0, Task(9, "q")), (1, Task(3, "r"))]
print(sorted(pairs), (1, a) < (1, b), (1, a) > (1, b), (1, a) < (2, b), (2, a, 1) < (2, c, 0))
pq = [(2, 0, Task(1, "s")), (1, 1, Task(1, "t"))]
heapq.heapify(pq)
print(heapq.heappop(pq)[2], max(pairs)[1], min(pairs)[1])
