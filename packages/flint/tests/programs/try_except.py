# flint: native
# try/except/else/finally: the common shapes, the builtin hierarchy (LookupError catches KeyError,
# Exception catches all but SystemExit), raising builtin exceptions, re-raising, exceptions crossing
# function calls, `as e` with str() and repr(), and finally on every way out.
import sys


def parse(s):
    try:
        return int(s)
    except ValueError:
        return -1


def ratio(a, b):
    try:
        r = a / b
    except ZeroDivisionError as e:
        print("error:", e, repr(e))
        r = 0.0
    else:
        print("ok", r)
    finally:
        print("done", a, b)
    return r


def check(age):
    if age < 0:
        raise ValueError(f"age must be >= 0, not {age}")
    if age > 150:
        raise ValueError
    return age


def first_word(lines, i):
    try:
        return lines[i].split()[0]
    except (IndexError, KeyError) as e:
        return "none: " + str(e)


def layered(k):
    d = {"a": 1}
    try:
        try:
            return d[k] * 10
        except KeyError:
            print("inner caught", k)
            raise
    except LookupError as e:
        print("outer caught", repr(e))
        return -1


def reraise(x):
    try:
        check(x)
    except ValueError as e:
        print("checked", e)
        raise e


print([parse(x) for x in ["1", "x", " 7 ", "3.5", "-2", ""]])
print(ratio(7, 2), ratio(1, 0))
for a in [5, -3, 200]:
    try:
        print(check(a))
    except ValueError as e:
        print("invalid:", e, repr(e), str(e) == "")
print(first_word(["hello world", ""], 0), "|", first_word(["x"], 3), "|", first_word(["", "y"], 0))
print(layered("a"), layered("b"))
try:
    reraise(-1)
except Exception as e:
    print("again", e)
for err in ["key", "idx", "zero", "val", "type", "ok"]:
    try:
        if err == "key":
            raise KeyError("k")
        elif err == "idx":
            [1][2]
        elif err == "zero":
            print(1 % 0)
        elif err == "val":
            int("nope")
        elif err == "type":
            raise TypeError("wrong type")
        print("no error")
    except LookupError as e:
        print("lookup", repr(e), e)
    except ArithmeticError as e:
        print("arith", e)
    except Exception as e:
        print("other", repr(e))
    else:
        print("else ran")
    finally:
        print("finally", err)
total = 0
for s in ["1", "2", "x", "4", "stop", "5"]:
    try:
        if s == "stop":
            break
        total += int(s)
    except ValueError:
        continue
print("total", total)
try:
    sys.exit(3)
except Exception:
    print("not reached")
except SystemExit as e:
    print("exit code", e)
try:
    try:
        sys.exit("bye")
    finally:
        print("cleanup runs")
except BaseException as e:
    print("base", repr(e))
try:
    with open("out.txt", "w") as f:
        f.write("written before the error\n")
        raise RuntimeError("in with")
except RuntimeError as e:
    print(e)
with open("out.txt") as f:
    print(f.read().strip())
try:
    x = 1
    y = int("2")
except ValueError:
    y = 0
print(x + y)
try:
    pass
except:
    print("no")
else:
    print("bare except, else")
