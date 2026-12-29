# flint: native
# Attribute updates in Python's order (v.x += v.bump() reads v.x first), numbers that become floats,
# objects through functions, globals, tuples and unpacking.
class V:
    SCALE = 2

    def __init__(self, x, y=0):
        self.x = x
        self.y = y

    def bump(self):
        self.x += 100
        return 1

    def scaled(self, k=2):
        return V(self.x * k, self.y * k)


def swap(p):
    p.x, p.y = p.y, p.x
    return p


v = V(1)
v.x += v.bump()
print(v.x, v.y)
w = V(0.5, 2)
w.x += 1
u = V(3)
u.x += 0.25
print(w.x, u.x, V(4).x)
s = swap(V(1, 2))
print(s.x, s.y)
g = V(7, 8)


def use_global():
    global g
    g.x += 1
    g = V(g.x, -1)
    return g.x


print(use_global(), g.y)
t = (V(1, 2), 5)
first, n = t
first.y = 9
print(t[0].y, n)
a, b = V(1), V(2)
a, b = b, a
print(a.x, b.x)
print(V(1, 2).scaled().x, V(1, 2).scaled(3).y)
q = V(5)
q.x -= q.x // 2
q.y = q.x ** 2
print(q.x, q.y)
