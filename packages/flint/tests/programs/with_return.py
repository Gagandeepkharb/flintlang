# flint: native
# A file written in a with block keeps what was written when the block is left early by return.
def save(path, lines):
    with open(path, "w") as f:
        for line in lines:
            if line == "stop":
                return len(lines)
            f.write(line + "\n")
    return 0


print(save("a.txt", ["one", "two", "stop", "three"]))
with open("a.txt") as f:
    print(f.read().split())
