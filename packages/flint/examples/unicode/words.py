# Word statistics over multilingual text: the kind of program real data needs (names, accents, CJK, emoji).
#   python3 make_text.py 200000 > text.txt
#   flint run words.py < text.txt
import sys


def clean(word):
    return word.strip(".,;:!?\"'()«»“”„¿¡—").casefold()


def main():
    counts = {}
    letters = 0
    non_ascii = 0
    longest = ""
    lines = 0
    for line in sys.stdin:
        lines += 1
        for raw in line.split():
            w = clean(raw)
            if not w:
                continue
            counts[w] = counts.get(w, 0) + 1
            if len(w) > len(longest) or (len(w) == len(longest) and w < longest):
                longest = w
            for ch in w:
                if ch.isalpha():
                    letters += 1
                if ord(ch) > 127:
                    non_ascii += 1
    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
    print(f"{lines} lines, {len(counts)} distinct words, {letters} letters, {non_ascii} non-ASCII characters")
    for w, n in top:
        print(f"{w:<14}|{n:>8}|{w.title():^16}|{w.upper()}")
    print("longest:", longest, len(longest), longest[:5], longest[-3:])


main()
