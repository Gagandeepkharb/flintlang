"""`flint run` started from what it remembers (launch.py): the second run behaves exactly like the first."""
import os
import subprocess
import sys

import pytest


def runs(tmp_path, src, args=(), times=3, stdin=None):
    """python3's result, then `flint run`'s on each of `times` runs, with a cache of the test's own."""
    p = tmp_path / "prog.py"
    p.write_text(src)
    env = {**os.environ, "FLINT_CACHE": str(tmp_path / "cache")}
    env.pop("FLINT_REPORT", None)
    env.pop("FLINT_REPORT_JSON", None)

    def one(cmd):
        r = subprocess.run(cmd + [str(p), *args], input=stdin, capture_output=True, text=True, env=env,
                           cwd=tmp_path, timeout=120)
        return r.returncode, r.stdout, r.stderr.replace(str(tmp_path), "TMP")
    want = one([sys.executable])
    return want, [one([sys.executable, "-m", "flintlang", "run"]) for _ in range(times)]


PROGRAMS = [
    "import sys\nprint(sum(range(10)), sys.argv[1:])\n",                             # compiles whole
    "import re\ndef f(n):\n    s = 0\n    for i in range(n):\n        s += i\n    return s\nprint(f(10))\n",
    "import re\nprint(re.sub('a', 'b', 'banana'))\n",                                  # no loops: plain CPython
    "import sys, re\nprint(sys.modules['__main__'].__dict__ is globals(), __name__, __doc__)\n",
    '"""Doc."""\nimport re\nprint(__doc__, __file__.endswith("prog.py"))\n',
    "import re\nraise ValueError('no')\n",
    "import re\nimport sys\nsys.exit(3)\n",
    "import re\nprint(1)\ntry:\n    pass\nexcept:\n    pass\nexcept ValueError:\n    pass\n",  # compile-time SyntaxError
    "import re\nprint(1\n",                                                            # parse error
    "import re, sys\nprint(sys.stdin.read().upper())\n",
]


@pytest.mark.parametrize("src", PROGRAMS)
def test_every_run_is_pythons(tmp_path, src):
    want, got = runs(tmp_path, src, args=["a b"], stdin="some input\n")
    for g in got:
        assert g == want


def test_a_run_that_compiled_nothing_is_plain_cpython_next_time(tmp_path):
    want, got = runs(tmp_path, "import re\ndef f(xs):\n    for x in xs:\n        xs.append(x)\n        break\n"
                     "    return len(xs)\nprint(f([1]))\n", times=2)
    assert got == [want, want]
    assert any(n.startswith("plain-") for n in os.listdir(tmp_path / "cache"))


def test_native_code_keeps_the_hybrid_runner(tmp_path):
    want, got = runs(tmp_path, "import re\ndef f(n):\n    s = 0\n    for i in range(n):\n        s += i * i % 7\n"
                     "    return s\nprint(f(20000000))\n", times=2)
    assert got == [want, want]
    assert not any(n.startswith("plain-") for n in os.listdir(tmp_path / "cache"))


def test_native_code_that_saves_less_than_hybrid_costs_is_skipped_next_time(tmp_path):
    want, got = runs(tmp_path, "import re\ndef f(n):\n    s = 0\n    for i in range(n):\n        s += i\n"
                     "    return s\nprint(f(10))\n", times=2)
    assert got == [want, want]
    assert any(n.startswith("plain-") for n in os.listdir(tmp_path / "cache"))


def test_a_binary_that_restarted_in_python_starts_there_next_time(tmp_path):
    want, got = runs(tmp_path, "x = 2 ** 62\nfor i in range(3):\n    x *= 2\nprint(x)\n")
    assert got == [want] * 3
    assert any(n.startswith("rerun-") for n in os.listdir(tmp_path / "cache"))


def test_editing_the_program_is_seen(tmp_path):
    want, got = runs(tmp_path, "import re\nprint('one')\n", times=2)
    assert got == [want, want]
    want, got = runs(tmp_path, "import re\nprint('two, longer')\n", times=2)
    assert got == [want, want]


ADAPTIVE = [
    # A function that stays in Python, called often: its wrapper steps aside, and nothing can tell.
    "import re\ndef push(xs, x):\n    for _ in range(1):\n        xs.append(x)\n\nxs = []\nfor i in range(200):\n"
    "    push(xs, i)\nprint(len(xs), sum(xs))\n",
    # ... even when the program holds on to the function and compares it later.
    "import re\ndef push(xs, x):\n    for _ in range(1):\n        xs.append(x)\n\nkeep = {push: 1}\nxs = []\n"
    "for i in range(200):\n    push(xs, i)\nprint(keep[push], push in keep, len(xs))\n",
    # A tiny native function called in a hot loop: timed both ways, the faster one kept, same results.
    "import re\ndef at(b, i):\n    s = 0\n    for x in b[i]:\n        s += x\n    return s\n\nb = [[i, i + 1] for i in range(50)]\n"
    "t = 0\nfor k in range(3000):\n    t += at(b, k % 50)\nprint(t)\n",
    # Its loops outlined, and the loops staying in Python: the function gets its loops back.
    "import re\nP = re.compile('a')\ndef f(s):\n    n = 0\n    for c in s:\n        n += 1 if P.match(c) else 0\n"
    "    return n\nprint(sum(f('banana' * k) for k in range(300)))\n",
    # Recursive: never timed both ways.
    "import re\ndef fib(n):\n    for _ in range(1):\n        pass\n    return n if n < 2 else fib(n - 1) + fib(n - 2)\n"
    "print(sum(fib(k) for k in range(18)))\n",
    # Reads stdin natively, called repeatedly.
    "import re, sys\ndef first(k):\n    s = 0\n    for line in sys.stdin:\n        s += len(line) * k\n    return s\n"
    "print([first(k) for k in range(20)])\n",
]


@pytest.mark.parametrize("src", ADAPTIVE)
def test_adapting_to_what_pays_changes_nothing(tmp_path, src):
    want, got = runs(tmp_path, src, stdin="ab\ncd\n")
    for g in got:
        assert g == want
