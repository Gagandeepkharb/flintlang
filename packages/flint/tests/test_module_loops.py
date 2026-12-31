"""Loops at a program's top level, outlined into functions that hybrid mode can compile (outline.ModuleOutliner).

Each program runs under python3 and twice under `flint run` (compiling, then cached): stdout, stderr and the
exit status must match. The report then says which top-level loops were outlined and how they ran.
"""
import glob
import json
import os
import subprocess
import sys

import pytest


def flint_vs_python(tmp_path, src, stdin=""):
    p = tmp_path / "prog.py"
    p.write_text(src)
    env = {**os.environ, "FLINT_CACHE": str(tmp_path / "cache")}
    env.pop("FLINT_REPORT", None)
    report = tmp_path / "report.jsonl"

    def one(cmd, extra=None):
        r = subprocess.run(cmd + [str(p)], input=stdin, capture_output=True, text=True, cwd=tmp_path, timeout=120,
                           env={**env, **(extra or {})})
        return r.returncode, r.stdout, r.stderr
    want = one([sys.executable])
    assert one([sys.executable, "-m", "flintlang", "run"], {"FLINT_REPORT_JSON": str(report)}) == want
    assert one([sys.executable, "-m", "flintlang", "run"]) == want
    entries = [json.loads(line) for line in report.read_text().splitlines()] if report.exists() else []
    return {e["loop_line"]: e["how"] for r in entries for e in r["functions"] if e["function"] == "<module>"}


def test_a_hot_top_level_loop_runs_natively(tmp_path):
    loops = flint_vs_python(tmp_path, "import re\nwords = 'a bb ccc dddd'.split() * 1000\ntotal = 0\nlongest = w = ''\n"
                            "for w in words:\n    total += len(w)\n    if len(w) > len(longest):\n        longest = w\n"
                            "print(total, longest)\nn = i = 0\nwhile i < 100000:\n    n += i % 7\n    i += 1\n"
                            "print(n, i)\n")
    assert loops == {5: "native", 11: "native"}


def test_loops_under_main_guard_with_break_and_else(tmp_path):
    loops = flint_vs_python(tmp_path, "import re\nif __name__ == '__main__':\n    found = i = -1\n    for i in range(1000):\n"
                            "        if i * i > 500:\n            found = i\n            break\n    else:\n"
                            "        found = -2\n    print(found)\n")
    assert loops == {4: "native"}


SAME_AS_PYTHON = [
    # A function reads what the loop assigns while the loop runs: not outlined.
    "import re\ntotal = 0\ndef show():\n    print(total)\nfor i in range(3):\n    total += i\n    show()\n",
    # A function rebinds, through `global`, what the loop reads.
    "import re\ncount = 0\ndef bump():\n    global count\n    count += 1\nfor i in range(4):\n    bump()\n    print(count)\n",
    # Deleted after the loop, never read.
    "import re\nfor i in range(3):\n    x = i\ndel x\nprint('ok')\n",
    # The loop variable read after the loop, and a loop that runs zero times.
    "import re\ni = -1\nfor i in range(5):\n    pass\nprint(i)\nx = 7\nfor j in range(0):\n    x = j\nprint(x)\n",
    # Rebinding an import or a def in the loop.
    "import re\ndef f():\n    return 1\nfor k in range(2):\n    def f():\n        return 2\nprint(f())\n",
    "import re\nfor k in range(2):\n    re = k\nprint(re)\n",
    # The program reads its globals dynamically.
    "import re\nt = 0\nfor i in range(10):\n    t += i\nprint(sorted(k for k in globals() if not k.startswith('__')))\n",
    # A generator expression made before the loop reads what it assigns.
    "import re\ntotal = 0\ng = (total * k for k in range(2))\nfor i in range(3):\n    total += i\nprint(list(g))\n",
    # The loop mutates a container: it stays in CPython, the container is the same object.
    "import re\nxs = [1, 2, 3]\nalias = xs\nfor i in range(3):\n    xs.append(i)\nprint(alias, xs is alias)\n",
    # An exception in the loop: Python's traceback, Python's exit status.
    "import re\nP = re.compile('x')\nfor s in ['ab', 'xy']:\n    if P.match(s):\n        int(s)\n",
    # The stdin, read only by the loop, or read before it too.
    "import re, sys\ntotal = 0\nfor line in sys.stdin:\n    total += len(line)\nprint(total)\n",
    "import re, sys\nfirst = input()\ntotal = 0\nfor line in sys.stdin:\n    total += len(line)\nprint(first, total)\n",
    # Nested loops, the outer one staying in Python.
    "import re\nP = re.compile('a')\nrows = ['abc', 'aaa']\nn = 0\nfor r in rows:\n    if P.match(r):\n        k = 0\n"
    "        for j in range(1000):\n            k += j\n        n += k\nprint(n)\n",
    # Comprehensions after the loop with variables of the same names, a def after it reading other globals.
    "import re\nfor s in range(3):\n    p = s * 2\nprint(p, [s for s in 'ab'], sum(c * s for s, c in [(1, 2)]))\n"
    "def f():\n    return p\nprint(f())\n",
    # A sorted(key=lambda) and a join of a generator inside the loop.
    "import re\nd = {'b': 2, 'a': 1, 'c': 2}\nout = ''\nfor k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0])):\n"
    "    out += k + ','.join(str(i) for i in range(v))\nprint(out)\n",
    # A lambda kept past the loop sees the variable's later value.
    "import re\nfs = []\nx = 0\nfor i in range(3):\n    x = i\n    fs.append(lambda: x)\nx = 10\nprint([f() for f in fs])\n",
    # A loop at module level inside a class body is the class's, not the module's.
    "import re\nclass C:\n    xs = []\n    for i in range(3):\n        xs.append(i)\nprint(C.xs)\n",
]


@pytest.mark.parametrize("src", SAME_AS_PYTHON)
def test_top_level_loops_change_nothing(tmp_path, src):
    flint_vs_python(tmp_path, src, stdin="first\nab\ncd\n")


def test_loops_that_cannot_move_stay_put(tmp_path):
    assert flint_vs_python(tmp_path, SAME_AS_PYTHON[0]) == {}
    assert flint_vs_python(tmp_path, SAME_AS_PYTHON[1]) == {}
    assert flint_vs_python(tmp_path, SAME_AS_PYTHON[11], stdin="first\nab\n") == {}


def test_an_exception_in_native_code_ends_like_python(tmp_path):
    # As for native functions: the same output and exit status, and Python's last traceback line.
    p = tmp_path / "prog.py"
    p.write_text("import re\nt = 0\nfor i in range(5):\n    t += 10 // (3 - i)\n    print(t)\n")
    env = {**os.environ, "FLINT_CACHE": str(tmp_path / "cache")}
    want = subprocess.run([sys.executable, str(p)], capture_output=True, text=True)
    for _ in range(2):
        got = subprocess.run([sys.executable, "-m", "flintlang", "run", str(p)], capture_output=True, text=True, env=env)
        assert (got.returncode, got.stdout) == (want.returncode, want.stdout) == (1, want.stdout)
        assert got.stderr.splitlines()[-1] == want.stderr.splitlines()[-1]


# #34: a loop assigning globals nothing reads later (a NameError's "Did you mean" still sees them), and
# `x |= ...` on a set another global name also holds.
FUZZ = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "module_loops", "*.py")))


@pytest.mark.parametrize("path", FUZZ, ids=[os.path.basename(p)[:-3] for p in FUZZ])
def test_fuzz_programs_with_top_level_loops(tmp_path, path):
    flint_vs_python(tmp_path, open(path, encoding="utf-8").read())


def test_augmented_assignment_changes_a_container_in_place(tmp_path):
    flint_vs_python(tmp_path, "import re\ns = {1, 2}\nt = s\nxs = [1, 2]\nys = xs\nfor i in range(3):\n"
                    "    s |= {i + 10}\n    xs += [i]\nprint(sorted(t), ys)\ndef f(a, k):\n    for i in range(k):\n"
                    "        a += [i]\n    return len(a)\nzs = [0]\nprint(f(zs, 3), zs)\n")


def test_every_global_the_loop_assigns_is_bound_after_it(tmp_path):
    # `i` and `total` are not bound before the loop, so it stays where it is: a loop that ran zero times
    # would have to leave them unbound.
    assert flint_vs_python(tmp_path, "import re\nfor i in range(3):\n    total = i\nprint(undefined_name)\n") == {}
    # Bound before: outlined, and both come back to the module, read or not.
    assert flint_vs_python(tmp_path, "import re\ni = total = 0\nfor i in range(30000):\n    total += i\n"
                           "print(undefined_name)\n") == {3: "native"}
