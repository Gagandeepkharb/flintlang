"""`flint advise`: the program runs as under python3, and the advice names each hot spot that stayed in CPython."""
import json
import re
import subprocess
import sys

from flintlang import advise


def test_each_recipe_matches_its_own_example():
    keys = [k for k, _, _, _ in advise.RECIPES]
    assert len(keys) == len(set(keys))
    for key, _, text, example in advise.RECIPES:
        assert advise.recipe(example) == (key, text), key
        assert advise.recipe("python: line 12: " + example)[0] == key


def test_reasons_as_flint_reports_them():
    assert advise.recipe("native, but a call fell back to python (wrong number of arguments)")[0] == "arity"
    assert advise.recipe("python: line 9: reads global LINES (a list, which native code may not share with Python)")[0] \
        == "global-container"
    assert advise.recipe("python: line 9: reads global FENCE (a Pattern); only int ...")[0] == "global-library"
    assert advise.recipe("python: argument 1 is a defaultdict")[0] == "collection-arg"
    assert advise.recipe("python: line 21: a Python value meets a Flint none")[0] == "none"
    assert advise.recipe("python: something nobody has seen")[0] == "other"


PROGRAM = '''import random


class Grid:
    def __init__(self, n):
        self.cells = list(range(n))

    def total(self):
        t = 0
        for _ in range(60):
            for c in self.cells:
                t += c % 7
        return t


def outer(n):
    def inner(k):
        s = 0
        for i in range(k):
            s += i * i % 13
        return s
    return inner(n)


rng = random.Random(1)
acc = 0
for i in range(400000):
    acc += (i * 31) % 17
print(acc, Grid(20000).total(), outer(1500000), rng.randint(1, 6))
'''


def advise_json(tmp_path, src, args=()):
    (tmp_path / "prog.py").write_text(src)
    want = subprocess.run([sys.executable, "prog.py", *args], capture_output=True, text=True, cwd=tmp_path)
    got = subprocess.run([sys.executable, "-m", "flintlang", "advise", "--json", "-o", "advice.json", "prog.py", *args],
                         capture_output=True, text=True, cwd=tmp_path, timeout=300)
    assert (got.returncode, got.stdout) == (want.returncode, want.stdout)
    return json.loads((tmp_path / "advice.json").read_text()), got


def test_advice_ranks_the_hot_code_that_stayed_in_cpython(tmp_path):
    r, got = advise_json(tmp_path, PROGRAM)
    assert r["whole"]["status"] == "hybrid" and r["whole"]["libraries"] == ["random"]
    by_key = {x["reasons"][0]["key"]: x for x in r["items"]}
    assert {"module-loop", "class-method", "nested-function"} <= set(by_key)
    assert by_key["module-loop"]["location"] == "prog.py:27" and by_key["module-loop"]["unit"] == "module level"
    assert by_key["class-method"]["unit"] == "Grid.total()"
    assert by_key["nested-function"]["unit"] in ("outer.inner()", "outer()")
    secs = [x["seconds"] for x in r["items"]]
    assert secs == sorted(secs, reverse=True)
    assert all(x["share"] >= advise.COLD_SHARE for x in r["items"])


def test_text_advice_goes_to_stderr(tmp_path):
    (tmp_path / "prog.py").write_text(PROGRAM)
    got = subprocess.run([sys.executable, "-m", "flintlang", "advise", "prog.py"], capture_output=True, text=True,
                         cwd=tmp_path, timeout=300)
    assert got.returncode == 0
    assert re.search(r"^1\. prog\.py:\d+ ", got.stderr, re.M)
    assert "fix: Move the module-level code" in got.stderr


def test_a_program_that_compiles_whole_needs_nothing(tmp_path):
    src = "def f(n):\n    t = 0\n    for i in range(n):\n        t += i\n    return t\n\nprint(f(1000))\n"
    r, _ = advise_json(tmp_path, src)
    assert r["whole"]["status"] == "native" and r["items"] == []


def test_exit_status_and_args_pass_through(tmp_path):
    src = "import sys, json\n\nfor a in sys.argv[1:]:\n    print(json.dumps(a))\nsys.exit(3)\n"
    r, _ = advise_json(tmp_path, src, ["x", "y"])
    assert r["args"] == ["x", "y"]


def test_bad_usage(tmp_path):
    got = subprocess.run([sys.executable, "-m", "flintlang", "advise", "--bogus", "prog.py"], capture_output=True, text=True)
    assert got.returncode == 2 and "usage: flint advise" in got.stderr


def test_library_values_recipe_names_the_programs_libraries():
    key, text = advise.recipe("python: line 3: a Python value meets a Flint str", ["csv", "re"])
    assert key == "library-values" and "csv.reader" in text and "m.group(1)" in text and "json" not in text
