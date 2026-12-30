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
    want, got = runs(tmp_path, "import re\ndef f(n):\n    s = 0\n    for i in range(n):\n        s += i * i\n"
                     "    return s\nprint(f(100000))\n", times=2)
    assert got == [want, want]
    assert not any(n.startswith("plain-") for n in os.listdir(tmp_path / "cache"))


def test_editing_the_program_is_seen(tmp_path):
    want, got = runs(tmp_path, "import re\nprint('one')\n", times=2)
    assert got == [want, want]
    want, got = runs(tmp_path, "import re\nprint('two, longer')\n", times=2)
    assert got == [want, want]
