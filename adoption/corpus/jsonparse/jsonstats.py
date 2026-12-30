#!/usr/bin/env python3
"""Hand-written JSON parser; reports value counts per type and max nesting depth.

Usage: python3 jsonstats.py [file.json]   (default: config.json next to this script)

Depth: each open object/array adds 1; scalars at top level have depth 0,
a top-level array/object has depth 1. Object keys are not counted as values.
The parser is iterative, so deep nesting cannot hit Python's recursion limit.
"""
import os
import sys

WS = " \t\n\r"
ESC = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


class JSONError(Exception):
    pass


class Parser:
    def __init__(self, text):
        self.s = text
        self.i = 0
        self.counts = {t: 0 for t in ("object", "array", "string", "number", "boolean", "null")}
        self.max_depth = 0

    def err(self, msg):
        line = self.s.count("\n", 0, self.i) + 1
        col = self.i - (self.s.rfind("\n", 0, self.i) + 1) + 1
        raise JSONError(f"{msg} at line {line}, column {col}")

    def ws(self):
        s, n = self.s, len(self.s)
        while self.i < n and s[self.i] in WS:
            self.i += 1

    def string(self):
        s = self.s
        self.i += 1  # opening quote
        out = []
        while True:
            if self.i >= len(s):
                self.err("unterminated string")
            c = s[self.i]
            if c == '"':
                self.i += 1
                return "".join(out)
            if c == "\\":
                self.i += 1
                e = s[self.i] if self.i < len(s) else ""
                if e in ESC:
                    out.append(ESC[e])
                    self.i += 1
                elif e == "u":
                    h = s[self.i + 1:self.i + 5]
                    if len(h) != 4 or any(x not in "0123456789abcdefABCDEF" for x in h):
                        self.err("bad \\u escape")
                    cp = int(h, 16)
                    self.i += 5
                    # combine surrogate pairs
                    if 0xD800 <= cp < 0xDC00 and s[self.i:self.i + 2] == "\\u":
                        h2 = s[self.i + 2:self.i + 6]
                        if len(h2) == 4 and all(x in "0123456789abcdefABCDEF" for x in h2):
                            lo = int(h2, 16)
                            if 0xDC00 <= lo < 0xE000:
                                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00)
                                self.i += 6
                    out.append(chr(cp))
                else:
                    self.err("bad escape")
            elif c < " ":
                self.err("control character in string")
            else:
                out.append(c)
                self.i += 1

    def number(self):
        s, n, start = self.s, len(self.s), self.i
        if self.i < n and s[self.i] == "-":
            self.i += 1
        if self.i < n and s[self.i] == "0":
            self.i += 1
        elif self.i < n and s[self.i] in "123456789":
            while self.i < n and s[self.i].isdigit():
                self.i += 1
        else:
            self.err("invalid number")
        if self.i < n and s[self.i] == ".":
            self.i += 1
            d = self.i
            while self.i < n and s[self.i] in "0123456789":
                self.i += 1
            if self.i == d:
                self.err("invalid number fraction")
        if self.i < n and s[self.i] in "eE":
            self.i += 1
            if self.i < n and s[self.i] in "+-":
                self.i += 1
            d = self.i
            while self.i < n and s[self.i] in "0123456789":
                self.i += 1
            if self.i == d:
                self.err("invalid number exponent")
        return float(s[start:self.i])

    def parse(self):
        s = self.s
        stack = []  # entries: ["array"] or ["object"]
        counts = self.counts
        while True:
            # ---- parse one value (or open a container) ----
            self.ws()
            if self.i >= len(s):
                self.err("unexpected end of input")
            c = s[self.i]
            if c == "{":
                self.i += 1
                counts["object"] += 1
                stack.append("object")
                self.max_depth = max(self.max_depth, len(stack))
                self.ws()
                if self.i < len(s) and s[self.i] == "}":
                    self.i += 1
                    stack.pop()
                else:
                    self.key()
                    continue
            elif c == "[":
                self.i += 1
                counts["array"] += 1
                stack.append("array")
                self.max_depth = max(self.max_depth, len(stack))
                self.ws()
                if self.i < len(s) and s[self.i] == "]":
                    self.i += 1
                    stack.pop()
                else:
                    continue
            elif c == '"':
                self.string()
                counts["string"] += 1
            elif c == "-" or c.isdigit():
                self.number()
                counts["number"] += 1
            elif s.startswith("true", self.i):
                self.i += 4
                counts["boolean"] += 1
            elif s.startswith("false", self.i):
                self.i += 5
                counts["boolean"] += 1
            elif s.startswith("null", self.i):
                self.i += 4
                counts["null"] += 1
            else:
                self.err(f"unexpected character {c!r}")

            # ---- a value just completed: close containers / move to next ----
            while True:
                if not stack:
                    self.ws()
                    if self.i != len(s):
                        self.err("trailing data")
                    return
                self.ws()
                if self.i >= len(s):
                    self.err("unexpected end of input")
                c = s[self.i]
                close = "]" if stack[-1] == "array" else "}"
                if c == ",":
                    self.i += 1
                    if stack[-1] == "object":
                        self.ws()
                        self.key()
                    break  # parse next value
                if c == close:
                    self.i += 1
                    stack.pop()
                    continue  # container completed -> it is itself a finished value
                self.err(f"expected ',' or '{close}'")

    def key(self):
        self.ws()
        if self.i >= len(self.s) or self.s[self.i] != '"':
            self.err("expected string key")
        self.string()
        self.ws()
        if self.i >= len(self.s) or self.s[self.i] != ":":
            self.err("expected ':'")
        self.i += 1


def main():
    default = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    path = sys.argv[1] if len(sys.argv) > 1 else default
    with open(path, encoding="utf-8") as f:
        text = f.read()
    p = Parser(text)
    try:
        p.parse()
    except JSONError as e:
        sys.exit(f"parse error: {e}")
    total = sum(p.counts.values())
    for t, n in p.counts.items():
        print(f"{t:8} {n}")
    print(f"{'total':8} {total}")
    print(f"max nesting depth: {p.max_depth}")


if __name__ == "__main__":
    main()
