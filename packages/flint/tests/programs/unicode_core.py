# Non-ASCII str natively: length, indexing, slicing, iteration, ord/chr, repr, order, dict and set keys.
# args: zoë 日本 😀
# flint: native
# flint: no-rerun
import sys

text = sys.stdin.read()
lines = text.splitlines() if text.isascii() else text.split("\n")
for line in lines:
    print(len(line), repr(line), line[:3], line[-2:], line[::-1], line[1::3])
    if line:
        print(line[0], line[-1], ord(line[0]), ord(line[-1]), [c for c in line[:5]])

s = "naïve café 日本語 😀👍🏽 é Σίσυφος"
print(len(s), s[2], s[-1], s[11:14], s[-7:], s[::-2], s[100:], s[3:1], s[-100:2])
for i in range(len(s)):
    if ord(s[i]) > 127:
        print(i, s[i], ord(s[i]), end=" | ")
print()
print([s[i] == "é" for i in range(8, 11)], "é" in s, "日本" in s, "🏽" in s, s.count("é"), s.startswith("naï"))
print(repr("tab\t, nbsp\xa0, zwsp​, nel\x85, bom﻿, private, tag\U000e0041, ok ü"))
print(repr("it's ünïcode"), repr('say "ö"'), ["é", "ß", "́"], ("日",), {"ключ": "значение"})
print(chr(233), chr(0x65E5), chr(0x1F600), chr(0x10FFFF) == "\U0010ffff", ord("\U0010ffff"), [ord(c) for c in "aé日😀"])

words = sorted(set("zoë zoe Zoë ångström apple Äpfel 日本 中国 😀 émile eve".split(" ")))
print(words, min(words), max(words), sorted("bäaü"), "é" < "f", "z" < "é", "😀" > "日")
counts = {}
for ch in "abracadabra ü ü 日日日":
    counts[ch] = counts.get(ch, 0) + 1
print(counts, sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
print(sys.argv[1:], [len(a) for a in sys.argv[1:]], "|".join(sys.argv[1:]))
pieces = s.split(" ")
print(pieces, [len(p) for p in pieces], " + ".join(reversed(pieces)), s.partition("日本語"), s.rpartition(" "))
print(s.replace("é", "e").replace("😀", ":)"), s.removeprefix("naï"), s.removesuffix("φος"), s * 2 == s + s, list("añ😀"))
print("ä".encode(), "日本".encode("utf-8"), b"caf\xc3\xa9".decode(), "Ä".encode("latin-1"), b"\xe4\xff".decode("latin-1"))
enc = "😀 é".encode()
print(enc, len(enc), enc[0], enc[1:3], enc.decode() == "😀 é", list(enc[:2]))
try:
    ord("ab😀")
except TypeError as e:
    print("TypeError:", e)
try:
    print(s[len(s)])
except IndexError as e:
    print("IndexError:", e)
print(f"{s[:5]}|{s[11:14]!r}|", "%s and %r" % ("ü", "ü"), "{} {}".format("é", ["é"]))
