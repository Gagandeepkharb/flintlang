# flint: native
# next(f) on an open file reads one line, newline included (the usual way to skip a CSV header), and
# later reads and `for line in f` go on from there; at the end of the file it raises StopIteration.


def load(path):
    with open(path) as f:
        header = next(f)
        return header.strip().split(","), [line.strip() for line in f]


def main():
    with open("d.csv", "w") as f:
        f.write("a,b\n1,2\n3,4")
    print(load("d.csv"))
    with open("d.csv") as f:
        next(f)
        print(repr(next(f)), repr(f.readline()))
        try:
            next(f)
        except StopIteration:
            print("stop")
    with open("d.csv", "rb") as fb:
        print(next(fb), fb.read())
    with open("one.txt", "w") as f:
        f.write("only\n")
    with open("one.txt") as f:
        for line in f:
            print(repr(line))
        try:
            print(next(f))
        except StopIteration:
            print("stop again")


main()
