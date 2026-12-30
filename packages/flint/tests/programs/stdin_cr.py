# sys.stdin keeps a \r as it is: only files in text mode translate \r\n and \r to \n.
# flint: native
# flint: no-rerun
import sys

first = input()
second = sys.stdin.readline()
rest = sys.stdin.read()
print(repr(first), repr(second), repr(rest), rest.splitlines(), len(rest))
