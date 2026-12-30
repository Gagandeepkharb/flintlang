# flint: native
# Every read or write of a closed file raises ValueError (worded per mode, as CPython's io classes word
# it), whether it was closed by `with` or by close(): read, readline, readlines, next, iteration, write.


def attempt(f, op):
    try:
        if op == "read":
            f.read()
        elif op == "readline":
            f.readline()
        elif op == "readlines":
            f.readlines()
        elif op == "next":
            next(f)
        elif op == "iter":
            for line in f:
                print("never", line)
        elif op == "flush":
            f.flush()
        print(op, "ok")
    except ValueError as e:
        print(op, "ValueError:", e)


def attempt_b(f, op):
    try:
        if op == "read":
            f.read()
        elif op == "readline":
            f.readline()
        elif op == "readlines":
            f.readlines()
        elif op == "next":
            next(f)
        elif op == "iter":
            for line in f:
                print("never", line)
        elif op == "flush":
            f.flush()
        print(op, "ok")
    except ValueError as e:
        print(op, "ValueError:", e)


def attempt_write(f, data):
    try:
        f.write(data)
        print("write ok")
    except ValueError as e:
        print("write ValueError:", e)


def attempt_write_b(f, data):
    try:
        f.write(data)
        print("write ok")
    except ValueError as e:
        print("write ValueError:", e)


def main():
    with open("a.txt", "w") as w:
        w.write("one\ntwo\nthree\n")
    attempt_write(w, "x")
    attempt(w, "flush")
    attempt(w, "read")
    with open("a.txt") as f:
        print(repr(f.readline()))
    for op in ("read", "readline", "readlines", "next", "iter", "flush"):
        attempt(f, op)
    attempt_write(f, "x")
    g = open("a.txt")
    try:
        for line in g:
            print(repr(line))
            g.close()
    except ValueError as e:
        print("closed while iterating:", e)
    with open("a.txt", "rb") as b:
        print(b.readline())
    for op in ("read", "readline", "readlines", "next", "iter", "flush"):
        attempt_b(b, op)
    with open("b.bin", "wb") as wb:
        wb.write(b"xy")
    attempt_write_b(wb, b"z")
    for op in ("read", "readline", "next", "flush"):
        attempt_b(wb, op)
    with open("b.bin", "rb") as c:
        print(c.read())


main()
