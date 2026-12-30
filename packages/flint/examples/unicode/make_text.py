# Deterministic multilingual text for words.py: python3 make_text.py LINES
import random
import sys

WORDS = ("naïve café crème brûlée façade déjà Ärger Übermut Straße größer Ωmega αλήθεια ΟΔΥΣΣΕΥΣ σοφία "
         "москва Привет мир 日本語 東京 こんにちは 漢字 한국어 서울 😀 👍🏽 🇯🇵 ñandú añejo jalapeño São Paulo "
         "Dvořák Łódź İstanbul ǅemal ﬁnance étude the and of to in data model text value").split()
PUNCT = ["", "", "", ",", ".", "!", "?", "«", "»", "“", "”"]
r = random.Random(7)
out = []
for _ in range(int(sys.argv[1])):
    n = r.randint(4, 16)
    out.append(" ".join(r.choice(WORDS) + r.choice(PUNCT) for _ in range(n)))
sys.stdout.write("\n".join(out) + "\n")
