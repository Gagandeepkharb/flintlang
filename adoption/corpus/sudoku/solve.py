#!/usr/bin/env python3
"""Solve sudokus: usage solve.py [puzzles.txt] [solutions.txt]"""
import sys

PEERS = []
for i in range(81):
    r, c = divmod(i, 9)
    s = {j for j in range(81) if j // 9 == r or j % 9 == c or
         (j // 27 == r // 3 and j % 9 // 3 == c // 3)}
    s.discard(i)
    PEERS.append(s)

def solve(g):
    best, cands = None, None
    for i in range(81):
        if g[i] == 0:
            used = {g[p] for p in PEERS[i]}
            c = [d for d in range(1, 10) if d not in used]
            if best is None or len(c) < len(cands):
                best, cands = i, c
                if len(c) <= 1:
                    break
    if best is None:
        return True
    for d in cands:
        g[best] = d
        if solve(g):
            return True
    g[best] = 0
    return False

def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "puzzles.txt"
    dst = sys.argv[2] if len(sys.argv) > 2 else "solutions.txt"
    out = []
    for n, line in enumerate(open(src), 1):
        line = line.strip()
        if not line:
            continue
        g = [int(ch) for ch in line]
        if len(g) != 81 or not solve(g):
            print(f"puzzle {n}: invalid or unsolvable", file=sys.stderr)
            out.append("")
            continue
        out.append("".join(map(str, g)))
    open(dst, "w").write("\n".join(out) + "\n")

main()
