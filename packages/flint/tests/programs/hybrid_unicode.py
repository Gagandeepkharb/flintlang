# Hybrid mode (json keeps the program in CPython): non-ASCII strings cross into natively compiled
# functions and back, and those functions use non-ASCII literals.
import json


def tally(words):
    counts = {}
    for w in words:
        k = w.strip("«»!?.,").casefold()
        counts[k] = counts.get(k, 0) + len(k)
    return counts


def shout(text, n):
    out = []
    for i in range(n):
        out.append(f"{text.upper():·^14}|{text[i % len(text)]}|{len(text)}|é")
    return out


def lone(text):
    total = 0
    for ch in text:
        total += ord(ch)
    return total


words = json.loads('["Grüße", "«ΟΔΥΣΣΕΥΣ»", "日本語!", "ñandú", "Grüße", "😀", "straße"]')
print(sorted(tally(words).items()))
print(shout("Zoë 日本", 4), shout("abc", 2))
print(lone("naïve 😀"), lone("\ud800x"), lone("plain"))
