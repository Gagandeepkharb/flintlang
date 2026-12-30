# A position or width that may be a float (a num) is Python's TypeError to raise or not, so the program
# runs in CPython instead of failing to compile.
xs = [1, 2.5]
n = xs[0] + 1
print("abcabc".find("c", n), "abcabc".count("b", n), "abc".startswith("b", n), "abc".rjust(n + 2, "é"))
