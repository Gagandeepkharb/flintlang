# Loop outlining must leave a function alone when a nested scope shares its variables: a nested def
# called from a loop, a closure that rebinds a variable with nonlocal, and a lambda that reads one the
# loop changes. Each function also has a try, so it cannot compile as a whole and goes to outlining.


def counter():
    pos = 0

    def bump():
        nonlocal pos
        pos += 1

    try:
        pass
    except ValueError:
        pass
    for _ in range(3):
        bump()
    print(pos)


def heapsort(xs):
    def sift_down(a, i, n):
        while 2 * i + 1 < n:
            c = 2 * i + 1
            if c + 1 < n and a[c + 1] > a[c]:
                c += 1
            if a[i] >= a[c]:
                return
            a[i], a[c] = a[c], a[i]
            i = c

    try:
        a = list(xs)
    except TypeError:
        a = []
    n = len(a)
    for i in range(n // 2 - 1, -1, -1):
        sift_down(a, i, n)
    for end in range(n - 1, 0, -1):
        a[0], a[end] = a[end], a[0]
        sift_down(a, 0, end)
    return a


def shared():
    total = 0
    get = lambda: total
    try:
        seen = []
    except ValueError:
        seen = None
    for i in range(4):
        total += i
        seen.append(get())
    print(seen, total)


def deal():
    shoe, pos = [5, 3, 9, 1], 0

    def fresh():
        nonlocal shoe, pos
        shoe, pos = [7, 2, 8], 0

    def draw():
        nonlocal pos
        if pos >= len(shoe):
            fresh()
        pos += 1
        return shoe[pos - 1]

    try:
        hand = []
    except ValueError:
        hand = None
    for _ in range(6):
        hand.append(draw())
    print(hand, pos)


counter()
print(heapsort([5, 2, 9, 1, 5, 6, 0, 3]))
shared()
deal()
