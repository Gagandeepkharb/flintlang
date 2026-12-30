# Widths, alignment and fills count code points, natively: f-strings, str.format, %-formatting,
# ljust/rjust/center/zfill, with any character as the fill.
# flint: native
# flint: no-rerun
import sys

rows = [line.split(";") for line in sys.stdin.read().splitlines()]
for name, city, n in rows:
    print(f"|{name:<10}|{city:^9}|{n:>5}|{name:.3}|{city!r:>12}|")
    print("|{:>10}|{:*^9}|{:é<6}|".format(name, city, n), "%-10s|%8s|%.2s|" % (name, city, name))
    print(name.ljust(8, "·") + "|", city.rjust(7, "日") + "|", n.center(9, "😀") + "|", n.zfill(6), name.center(11))
w = "Zoë"
print(f"{w:日^9}|{w:😀>6}|{w:\u3000<5}|{3:é>4}|{2.5:ü^9.2f}|{-7:ñ=6}|{w:>1}|{w:.0}|{'':^3}|")
print(f"{len(w):03}|{-7:*=6}|{7:+=4}|", "%5s|%-5s|%r" % ("é", "日本", "ü"))
for width in range(0, 8, 3):
    print(w.center(width, "*"), "é".center(width), "日本".ljust(width, "-"), "😀".rjust(width), "-ü".zfill(width))
print(f"{'-ab':05}|{'é':03}|")
try:
    print(f"{'ab':*=5}")
except ValueError as e:
    print("ValueError:", e)
try:
    w.center(5, "ab")
except TypeError as e:
    print("TypeError:", e)
