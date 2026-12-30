# Case mapping and character classes of non-ASCII text, natively, exactly as CPython: full mappings
# (ß, ﬁ, İ, ŉ), title case (ǅ), the final sigma of lower(), and Unicode digits, numerals and letters.
# flint: native
# flint: no-rerun
import sys

words = sys.stdin.read().split()
for w in words:
    print(w, w.upper(), w.lower(), w.casefold(), w.title(), w.capitalize(), w.swapcase(), len(w.upper()))
    print(" ", w.isalpha(), w.isdigit(), w.isdecimal(), w.isnumeric(), w.isalnum(), w.isspace(), w.islower(),
          w.isupper(), w.istitle(), w.isidentifier(), w.isprintable(), w.isascii())
s = "ΟΔΥΣΣΕΥΣ ΣΑΣ Σ ΑΣ. ΑΣ' Σα ΑΣ́Β ἈΣ"
print(s.lower(), s.title(), s.capitalize(), s.swapcase(), s.casefold())
print("straße".upper(), "ﬁnance".title(), "İstanbul".lower(), len("İ".lower()), "ŉ".upper(), "ǅungla".lower(),
      "ǆ".title(), "ǆ".capitalize(), "ǅ".istitle(), "ǅ".isupper(), "ꭰꭱ".upper(), "Ꭰ".casefold(), "ﬀ".casefold())
print("ÉCOLE élève".lower() == "école élève", "groß".casefold() == "GROSS".casefold(), "Ⅻ".lower(), "ⓐ".upper())
for c in ["²", "٣", "½", "三", "Ⅻ", "😀", "é", "́", "​", "\xa0", "　", "_", "·", "Ⅸ", "𝟘", "ǅ"]:
    print(repr(c), c.isalpha(), c.isdigit(), c.isdecimal(), c.isnumeric(), c.isalnum(), c.isspace(),
          c.isprintable(), c.isidentifier(), ("a" + c).isidentifier(), c.islower(), c.isupper(), c.istitle())
names = ["Zoë", "ÉMILE", "jürgen", "Ørsted", "łukasz", "μαρία", "日本", "ölçek", "ǅan", "Mc Ñ"]
print(sorted(names, key=str.lower), sorted(names, key=lambda n: n.casefold()), [n.title() for n in names])
print([n for n in names if n.istitle()], [n for n in names if n.islower()], [n for n in names if n.isupper()])
