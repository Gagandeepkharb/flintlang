# flint: native
# Plain classes: __init__ sets the attributes, methods read and change them, instances are shared
# references (two names, one object), class constants, identity with `is`, instances in lists and dicts.
class Account:
    """A bank account."""
    RATE = 0.02
    BANK = "Flint"
    LIMITS = (100, 1000)

    def __init__(self, owner, balance=0):
        self.owner = owner
        self.balance = balance
        self.history = []

    def deposit(self, amount):
        self.balance += amount
        self.history.append(amount)
        return self.balance

    def interest(self):
        return self.balance * self.RATE

    def big(self):
        return self.balance > self.LIMITS[0]

    def move_to(self, other, amount):
        self.balance -= amount
        other.deposit(amount)


class Counter:
    def __init__(self):
        self.n = 0

    def tick(self):
        self.n += 1
        return self


class Empty:
    pass


class Node:
    def __init__(self, value):
        self.value = value
        self.children = []

    def add(self, value):
        child = Node(value)
        self.children.append(child)
        return child

    def total(self):
        t = self.value
        for c in self.children:
            t += c.total()
        return t

    def depth(self):
        return 1 + self.deepest()

    def deepest(self):
        best = 0
        for c in self.children:
            best = max(best, c.depth())
        return best


def richest(accounts):
    best = accounts[0]
    for a in accounts:
        if a.balance > best.balance:
            best = a
    return best


def drain(acc):
    acc.balance = 0  # changes the caller's object


a = Account("ann", 10)
b = Account("bob", 5)
c = a
c.deposit(7)
print(a.balance, b.balance, c.balance, a is c, a is b, a is not b, a == c, a == b, a != b)
accts = [a, b, Account("cy", 100), Account("dee")]
accts[1].deposit(3)
print(b.balance, b.history, a.history, accts[3].balance)
print(richest(accts).owner, Account.RATE, a.BANK, Account.LIMITS, a.LIMITS[1])
print(a.interest(), round(accts[2].interest(), 6), accts[2].big(), a.big())
a.move_to(b, 4)
print(a.balance, b.balance, b.history)
d = {"x": a, "y": b}
d["x"].balance = 1
drain(d["y"])
print(a.balance, b.balance)
for acc in accts:
    acc.balance -= 1
print([x.balance for x in accts], sorted([x.owner for x in accts], reverse=True))
by_balance = sorted(accts, key=lambda x: x.balance)
print([x.owner for x in by_balance], by_balance[0] is b)
print(max(accts, key=lambda x: x.balance).owner, min(accts, key=lambda x: x.owner).owner)
print(accts.index(b), b in accts, Account("b", 5) in accts, accts.count(a))
k = Counter()
k.tick().tick().tick()
print(k.n, k.tick() is k, k.n)
e1, e2 = Empty(), Empty()
print(e1 is e2, e1 == e1, e1 != e2, bool(e1))
root = Node(1)
x = root.add(2)
x.add(3).add(4)
root.add(5)
print(root.total(), root.depth(), len(root.children), root.children[0].children[0].value)
pairs = [(2, 1, a), (1, 2, b), (1, 1, c)]
pairs.sort(key=lambda t: (t[0], t[1]))
print([p[2].owner for p in pairs])
grid = [[Counter() for _ in range(3)] for _ in range(2)]
grid[1][2].tick()
row = grid[1]
row[2].tick()
print([[g.n for g in r] for r in grid])
