# Searching and splitting non-ASCII text natively: positions and bounds count code points, and
# whitespace and line breaks are Unicode's (U+00A0, U+3000, U+2028, U+0085 ...).
# flint: native
# flint: no-rerun
import sys

text = sys.stdin.read()
print(text.split(), len(text.split()), text.split(None, 2), text.rsplit(None, 2), text.rsplit(maxsplit=1))
print(text.splitlines(), text.splitlines(True)[:4], len(text.splitlines()))
s = "naïve café, 日本語 😀 café ñandú"
for sub in ["café", "日", "😀", "ñ", "", "x", "é,", "語 😀"]:
    print(repr(sub), s.find(sub), s.rfind(sub), s.count(sub), s.find(sub, 7), s.rfind(sub, 0, 12),
          s.count(sub, 3, -2), s.find(sub, -5), s.find(sub, 40), s.count(sub, 30), sub in s)
print(s.index("日本"), s.rindex("é"), s.index("é", 9), s.startswith("café", 6), s.startswith("日本", 12, 14),
      s.endswith("ñandú"), s.endswith("café", 0, 10), s.startswith(("x", "naï")), s.endswith(("ú", "z"), -3))
try:
    s.index("中")
except ValueError as e:
    print("ValueError:", e)
for w in ["  ünï  ", "　日本　", "\xa0x\xa0", " a ", "ééa", "aéé", "\u0085z\u0085"]:
    print(repr(w.strip()), repr(w.lstrip()), repr(w.rstrip()), repr(w.strip("é")), repr(w.strip("aé")),
          repr(w.lstrip("　日")), repr(w.split()), w.split(None, 1))
print(s.replace("", "|"), s.replace("", "-", 3), "".replace("", "x"), s.replace("é", "e", 1), s.replace("😀", ""))
print(repr("a\tñ\tb\n日\t|".expandtabs()), repr("é\t".expandtabs(4)), s.partition("😀"), s.rpartition("é"))
print("Ünïcode text, ünïcode".split(","), "a—b—c".split("—"), "a—b—c".rsplit("—", 1), "日,本".split(",", 0))
words = {}
for line in text.splitlines():
    for w in line.split():
        words[w] = words.get(w, 0) + 1
print(sorted(words.items()))
