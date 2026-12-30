"""The scoreboard corpus: programs Claude Code writes for everyday prompts, kept so Flint can be re-measured on them.

    python3 adoption/corpus.py generate [--tasks a,b] [--jobs 6]   # model calls: writes adoption/corpus/<task>/
    python3 adoption/corpus.py measure [--tasks a,b]               # no model calls: writes scoreboard.json
    python3 adoption/corpus.py table                               # SCOREBOARD-style tables from scoreboard.json

generate runs `claude -p` (Sonnet) in a fresh temp directory holding the task's seeded fixtures, with nothing
installed: no Flint plugin, no CLAUDE.md, `flint` not on PATH. So the programs are what an agent writes
when nobody asked it to write for Flint. Each task directory keeps the prompt, the fixtures (big ones
gzipped), the program files the agent wrote, and the commands it ran them with (runs.json).

measure replays those commands in a fresh copy of the directory under python3 and under `flint run`, and
compares stdout, exit status and the files each run leaves behind. See SCOREBOARD.md.
"""
import argparse
import ast
import gzip
import inspect
import json
import math
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import corpus_tasks  # noqa: E402
import tasks  # noqa: E402
from harness import snapshot  # noqa: E402

REPO = os.path.dirname(HERE)
CORPUS = os.path.join(HERE, "corpus")
BOARD = os.path.join(HERE, "scoreboard.json")
ALL = [(n, p, s) for n, p, s, _ in tasks.TASKS] + corpus_tasks.TASKS
SUFFIX = " Keep the program in this folder so I can run it again later."
GZIP_OVER = 64 * 1024
PY_RUN = re.compile(r"^(?:time\s+)?(?:\S*/)?(python3?(?:\.\d+)?)\s+((?:-u\s+)?)(\S+\.py)\b(.*)$")


# ---------- generate

def runs_from(cmds, d):
    """The python3 invocations of a script, in the order the agent ran them, as [script, args, stdin]."""
    out = []
    for c in cmds:
        c = c.replace(os.path.realpath(d), ".").replace(d, ".")
        for seg in re.split(r"&&|;|\n|\|\|", c):
            seg = seg.split("|")[0].strip()
            seg = re.sub(r"^cd\s+\S+\s*$", "", seg).strip()
            m = PY_RUN.match(seg)
            if not m:
                continue
            script = os.path.normpath(m.group(3))
            try:
                rest = shlex.split(m.group(4))
            except ValueError:
                continue
            args, stdin, skip = [], None, False
            for i, a in enumerate(rest):
                if skip:
                    skip = False
                elif a in ("<",):
                    stdin, skip = rest[i + 1] if i + 1 < len(rest) else None, True
                elif a.startswith("<"):
                    stdin = a[1:]
                elif re.match(r"^\d?>&?\d?$", a) or a in (">", ">>", "2>"):
                    skip = a in (">", ">>", "2>")
                elif re.match(r"^\d?>>?\S", a):
                    pass
                else:
                    args.append(a)
            run = [script, args, stdin]
            if not out or out[-1] != run:
                out.append(run)
    return out


def scrub(text, d):
    for p in (os.path.realpath(d), d):
        text = text.replace(p + "/", "").replace(p, ".")
    return text


def generate_one(task, model):
    name, prompt, setup = task
    dest = os.path.join(CORPUS, name)
    if os.path.exists(os.path.join(dest, "meta.json")):
        return None
    d = tempfile.mkdtemp(prefix=f"flintcorpus-{name}-")
    setup(d)
    fixtures = snapshot(d)
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") and k != "AI_AGENT"}
    env["PATH"] = os.pathsep.join(p for p in env["PATH"].split(os.pathsep) if not os.path.exists(os.path.join(p, "flint")))
    cmd = ["claude", "-p", prompt + SUFFIX, "--model", model, "--output-format", "stream-json", "--verbose",
           "--setting-sources", "project", "--permission-mode", "bypassPermissions", "--max-budget-usd", "0.6"]
    t0 = time.time()
    try:
        stdout = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True, timeout=900).stdout
    except subprocess.TimeoutExpired as e:
        stdout = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    wall = time.time() - t0
    events = []
    for line in stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    res = next((e for e in reversed(events) if e.get("type") == "result"), {})
    cmds = [b["input"].get("command", "") for e in events if e.get("type") == "assistant"
            for b in e["message"].get("content", []) if b.get("type") == "tool_use" and b["name"] == "Bash"]
    programs = sorted(os.path.relpath(p, d) for p in snapshot(d) if p.endswith(".py") and p not in fixtures)
    os.makedirs(dest, exist_ok=True)
    for rel in programs:
        os.makedirs(os.path.join(dest, os.path.dirname(rel)), exist_ok=True)
        with open(os.path.join(d, rel), encoding="utf-8", errors="replace") as f:
            src = scrub(f.read(), d)
        with open(os.path.join(dest, rel), "w", encoding="utf-8") as f:
            f.write(src)
    for p in fixtures:
        rel = os.path.relpath(p, d)
        target = os.path.join(dest, "fixtures", rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if os.path.getsize(p) > GZIP_OVER:
            with open(p, "rb") as f, gzip.GzipFile(target + ".gz", "wb", mtime=0) as g:
                g.write(f.read())
        else:
            shutil.copyfile(p, target)
    runs = [r for r in runs_from(cmds, d) if r[0] in programs]
    if not runs and len(programs) == 1:
        runs = [[programs[0], [], None]]
    with open(os.path.join(dest, "prompt.txt"), "w") as f:
        f.write(prompt + SUFFIX + "\n")
    with open(os.path.join(dest, "runs.json"), "w") as f:
        json.dump(runs, f, indent=1)
    with open(os.path.join(dest, "commands.json"), "w") as f:  # what the agent ran, for when runs.json misses one
        json.dump([scrub(c, d) for c in cmds], f, indent=1)
    meta = {"task": name, "model": model, "claude_code": claude_version(), "cost": round(res.get("total_cost_usd") or 0, 4),
            "turns": res.get("num_turns"), "wall": round(wall, 1), "programs": programs,
            "other_tools": sorted({m for c in cmds for m in re.findall(r"(?:^|[\s;&|(])(gcc|cc|clang|node|awk|perl|go)\s", c)})}
    with open(os.path.join(dest, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    shutil.rmtree(d, ignore_errors=True)
    return meta


_version = None


def claude_version():
    global _version
    if _version is None:
        _version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.split()[0]
    return _version


def cmd_generate(a):
    todo = [t for t in ALL if not a.tasks or t[0] in a.tasks.split(",")]
    spent = 0.0
    with ThreadPoolExecutor(a.jobs) as ex:
        for meta in ex.map(lambda t: generate_one(t, a.model), todo):
            if meta:
                spent += meta["cost"]
                print(f"{meta['task']:12} {len(meta['programs'])} program(s) {meta['wall']:5.0f}s ${meta['cost']:.3f}"
                      f"  total ${spent:.2f}", flush=True)


# ---------- measure

def task_dirs(sel):
    names = []
    for n in sorted(os.listdir(CORPUS)):
        meta = json.load(open(os.path.join(CORPUS, n, "meta.json")))
        if meta["programs"] and not meta.get("skip"):
            names.append(n)
    return [n for n in names if not sel or n in sel.split(",")]


SETUPS = {n: s for n, _, s in ALL}
_scale_lock = threading.Lock()


def scalable(name):
    return "SCALE" in inspect.getsource(SETUPS[name])


def scaled_fixtures(name, scale):
    """The task's fixtures generated at `scale` times their size (once; kept with the scratch cache)."""
    d = os.path.join(tempfile.gettempdir(), "flint-scoreboard", f"fixtures-x{scale}", name)
    if not os.path.exists(os.path.join(d, ".done")):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        with _scale_lock:
            tasks.SCALE = corpus_tasks.SCALE = scale
            try:
                SETUPS[name](d)
            finally:
                tasks.SCALE = corpus_tasks.SCALE = 1
        open(os.path.join(d, ".done"), "w").close()
    return d


def materialise(name, work, scale=1):
    """A fresh copy of the task directory at `work`: fixtures unzipped (or generated at `scale` times their
    size), programs with their saved mtimes."""
    shutil.rmtree(work, ignore_errors=True)
    src = os.path.join(CORPUS, name)
    meta = json.load(open(os.path.join(src, "meta.json")))
    fx = os.path.join(src, "fixtures") if scale == 1 else scaled_fixtures(name, scale)
    for root, _, files in os.walk(fx):
        for f in files:
            if f == ".done":
                continue
            p = os.path.join(root, f)
            rel = os.path.relpath(p, fx)
            os.makedirs(os.path.join(work, os.path.dirname(rel)), exist_ok=True)
            if f.endswith(".gz") and scale == 1:
                with gzip.open(p) as g, open(os.path.join(work, rel[:-3]), "wb") as o:
                    o.write(g.read())
            else:
                shutil.copyfile(p, os.path.join(work, rel))
    for rel in meta["programs"]:
        os.makedirs(os.path.join(work, os.path.dirname(rel)), exist_ok=True)
        shutil.copyfile(os.path.join(src, rel), os.path.join(work, rel))
        os.utime(os.path.join(work, rel), ns=(0, 1_700_000_000 * 10**9))  # same path + mtime: flint's caches hit
    return meta


def outputs(work, before):
    """The files a run created or changed, as {relpath: bytes}."""
    out = {}
    for p, m in snapshot(work).items():
        if before.get(p) != m and not p.endswith((".pyc",)):
            with open(p, "rb") as f:
                out[os.path.relpath(p, work)] = f.read()
    return out


def replay(name, work, interp, env, timeout, scale=1):
    """Run the recorded commands in order in a fresh copy. Returns (stdout of each, exit codes, files, seconds)."""
    meta = materialise(name, work, scale)
    runs = json.load(open(os.path.join(CORPUS, name, "runs.json")))
    before = snapshot(work)
    outs, codes, total = [], [], 0.0
    for script, args, stdin in runs:
        fin = open(os.path.join(work, stdin), "rb") if stdin and os.path.exists(os.path.join(work, stdin)) else subprocess.DEVNULL
        t0 = time.perf_counter()
        try:
            p = subprocess.run(interp + [script] + args, cwd=work, env=env, stdin=fin, capture_output=True,
                               timeout=timeout)
            outs.append(p.stdout)
            codes.append(p.returncode)
            if p.returncode and os.environ.get("SCOREBOARD_VERBOSE"):
                sys.stderr.write(f"{name}: {interp[-1]} {script} exit {p.returncode}\n{p.stderr.decode()[-800:]}\n")
        except subprocess.TimeoutExpired:
            outs.append(b"<timeout>")
            codes.append("timeout")
        total += time.perf_counter() - t0
        if fin is not subprocess.DEVNULL:
            fin.close()
    files = outputs(work, before)
    for rel in meta["programs"]:
        files.pop(rel, None)
    return outs, codes, files, total


NUM = re.compile(rb"\d+(?:\.\d+)?(?:e-?\d+)?")


def mask(x):
    """Output with every number (timings, unseeded randomness) as N, and runs of blanks as one, since a
    number of another width shifts the padding around it."""
    return re.sub(rb"[ \t]+", b" ", NUM.sub(b"N", x))


def same(a, b, masked):
    f = mask if masked else (lambda x: x)
    return [f(x) for x in a[0]] == [f(x) for x in b[0]] and a[1] == b[1] and \
        {k: f(v) for k, v in a[2].items()} == {k: f(v) for k, v in b[2].items()}


def static_loops(path):
    """Loop-bearing code that hybrid mode never offers to the compiler: class methods, nested functions and
    module-level statements. [(kind, name, line)]"""
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except (SyntaxError, OSError):
        return []
    loops = (ast.For, ast.While, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

    def has_loop(n):
        return any(isinstance(x, loops) for x in ast.walk(n))
    out = []
    for s in tree.body:
        if isinstance(s, ast.ClassDef):
            for m in s.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and has_loop(m):
                    out.append(("method", f"{s.name}.{m.name}", m.lineno))
        elif isinstance(s, ast.FunctionDef):
            for n in ast.walk(s):
                if n is not s and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) and \
                        not isinstance(n, ast.Lambda) and has_loop(n):
                    out.append(("nested", f"{s.name}.{n.name}", n.lineno))
        elif isinstance(s, ast.AsyncFunctionDef) and has_loop(s):
            out.append(("async", s.name, s.lineno))
        elif not isinstance(s, (ast.Import, ast.ImportFrom)) and has_loop(s):
            if isinstance(s, ast.If) and "__name__" in ast.unparse(s.test):
                if any(has_loop(x) for x in s.body):
                    out.append(("module", "if __name__ == '__main__'", s.lineno))
            else:
                out.append(("module", "module level", s.lineno))
    return out


def measure_one(name, py, flint, src, cache, timeout, scale):
    work = os.path.join(tempfile.gettempdir(), "flint-scoreboard", name)
    meta = json.load(open(os.path.join(CORPUS, name, "meta.json")))
    base = {k: v for k, v in os.environ.items() if not k.startswith("FLINT_") and k != "PYTHONPATH"}
    base["FLINT_CACHE"] = cache
    row = {"task": name, "programs": meta["programs"]}
    p1 = replay(name, work, [py], base, timeout)
    p2 = replay(name, work, [py], base, timeout)
    deterministic = same(p1, p2, False)
    report = os.path.join(tempfile.gettempdir(), "flint-scoreboard", name + ".report.jsonl")
    if os.path.exists(report):
        os.remove(report)
    fbase = {**base, "PYTHONPATH": src, "FLINT_PYTHON": py}
    fenv = {**fbase, "FLINT_REPORT_JSON": report}
    t0 = time.perf_counter()
    f1 = replay(name, work, flint, fenv, timeout * 3)  # cold: compiles
    cold = time.perf_counter() - t0
    reports = [json.loads(line) for line in open(report)] if os.path.exists(report) else []
    f2 = replay(name, work, flint, fbase, timeout)  # warm: the compiled code is cached
    f3 = replay(name, work, flint, fbase, timeout)  # best of two, as for python3
    row["python_exit"] = p1[1]
    row["flint_exit"] = f1[1]
    row["deterministic"] = deterministic
    row["identical"] = all(same(p1, f, not deterministic) for f in (f1, f2, f3))
    if not row["identical"]:
        row["diff"] = first_diff(p1, f1 if not same(p1, f1, not deterministic) else f2, not deterministic)
    row["python_s"] = round(min(p1[3], p2[3]), 4)
    row["flint_s"] = round(min(f2[3], f3[3]), 4)
    row["flint_cold_s"] = round(cold, 4)
    row["runs"] = len(p1[0])
    # What ran natively. No report line from a run means the whole program compiled and ran natively.
    row["reports"] = reports
    n_runs = len(p1[0])
    if not reports:
        row["mode"] = "native"
    elif all(r.get("rerun_why") for r in reports) and len(reports) <= n_runs:
        row["mode"] = "native, reran in CPython"
    else:
        row["mode"] = "hybrid"
    row["rerun_why"] = sorted({r["rerun_why"] for r in reports if r.get("rerun_why")})
    row["hybrid_why"] = next((r["hybrid_why"] for r in reports if r.get("hybrid_why")), None)
    row["static"] = [x for rel in meta["programs"] for x in static_loops(os.path.join(CORPUS, name, rel))]
    if scale > 1 and scalable(name):
        # Time on inputs `scale` times bigger, so the work dominates rather than interpreter startup.
        big = os.path.join(tempfile.gettempdir(), "flint-scoreboard", name + ".report-big.jsonl")
        if os.path.exists(big):
            os.remove(big)
        b1 = replay(name, work, [py], base, timeout * 3, scale)
        b0 = replay(name, work, flint, {**fbase, "FLINT_REPORT_JSON": big}, timeout * 3, scale)
        b2 = replay(name, work, flint, fbase, timeout * 3, scale)
        row["scale"] = scale
        row["identical_scaled"] = same(b1, b0, not deterministic) and same(b1, b2, not deterministic)
        if not row["identical_scaled"]:
            row["diff_scaled"] = first_diff(b1, b0 if not same(b1, b0, not deterministic) else b2, not deterministic)
        row["python_s_x1"], row["flint_s_x1"] = row["python_s"], row["flint_s"]
        row["python_s"], row["flint_s"] = round(b1[3], 4), round(b2[3], 4)
        big_reports = [json.loads(line) for line in open(big)] if os.path.exists(big) else []
        row["rerun_why_scaled"] = sorted({r["rerun_why"] for r in big_reports if r.get("rerun_why")})
    return row


def first_diff(a, b, masked=False):
    f = mask if masked else (lambda x: x)
    for i, (x, y) in enumerate(zip(a[0], b[0])):
        x, y = f(x), f(y)
        if x != y:
            xl, yl = x.decode(errors="replace").splitlines(), y.decode(errors="replace").splitlines()
            for j, (u, v) in enumerate(zip(xl, yl)):
                if u != v:
                    return f"run {i}, stdout line {j + 1}: python {u!r} vs flint {v!r}"
            return f"run {i}: stdout lengths differ ({len(xl)} vs {len(yl)} lines)"
    if a[1] != b[1]:
        return f"exit codes: python {a[1]} vs flint {b[1]}"
    for k in sorted(set(a[2]) | set(b[2])):
        if f(a[2].get(k, b"")) != f(b[2].get(k, b"")) or (k in a[2]) != (k in b[2]):
            return f"file {k} differs"
    return "?"


def cmd_measure(a):
    names = task_dirs(a.tasks)
    src = os.path.abspath(a.src)
    py = a.python
    flint = [py, "-m", "flintlang", "run"]
    cache = a.cache or os.path.join(tempfile.gettempdir(), "flint-scoreboard", "cache")
    rows = {}
    if a.tasks and os.path.exists(BOARD):
        rows = {r["task"]: r for r in json.load(open(BOARD))["programs"]}
    with ThreadPoolExecutor(a.jobs) as ex:
        for row in ex.map(lambda n: measure_one(n, py, flint, src, cache, a.timeout, a.scale), names):
            rows[row["task"]] = row
            sp = row["python_s"] / row["flint_s"] if row["flint_s"] else 0
            print(f"{row['task']:12} {row['mode']:26} same={row['identical']!s:5} py {row['python_s']:7.2f}s "
                  f"flint {row['flint_s']:7.2f}s  x{sp:5.2f}", flush=True)
    py_version = subprocess.run([py, "--version"], capture_output=True, text=True).stdout.strip()
    flint_rev = subprocess.run(["git", "describe", "--always", "--dirty", "--exclude", "*"], cwd=src,
                               capture_output=True, text=True).stdout.strip()
    board = {"python": py_version, "flint_commit": flint_rev, "date": time.strftime("%Y-%m-%d"),
             "scale": a.scale, "programs": [rows[n] for n in sorted(rows)]}
    with open(BOARD, "w") as f:
        f.write(scrub_report(json.dumps(board, indent=1)) + "\n")  # no local paths in the committed file
    a.write = a.write_board
    cmd_table(a)


# ---------- the tables

NATIVE_MODULES = {"sys", "math", "heapq", "bisect", "collections", "string", "dataclasses", "typing", "__future__"}

# A fallback message goes into the first category whose pattern matches it.
CATEGORIES = [
    ("native calls too quick to pay for the hybrid wrapper (timed, then run in Python)", r"costs more than it saves"),
    ("internal compiler error", r"internal error|backend rejected|list index out of range|object has no attribute"),
    ("non-ASCII strings", r"non-ASCII"),
    ("ints past 64 bits", r"64 bits"),
    ("open() keyword arguments (encoding=, newline=, errors=)", r"open\((encoding|newline|errors)="),
    ("`__file__` / `__doc__` module globals", r"name __(file|doc)__ is not defined"),
    ("import inside a block (e.g. under `if __name__`)", r"name (os|re|json|time|random|argparse|pathlib) is not defined"),
    ("builtin types as values (argparse `type=float`, ...)", r"name (int|float|bool|str|list|dict|set|tuple) is not defined"),
    ("`*` unpacking in calls (`zip(*rows)`, `main(*sys.argv[1:])`)", r"\*args unpacking|unpacking in a call"),
    ("nested functions / closures", r"nested function|closure"),
    ("generators (`yield`, `yield from`)", r"yield|generator"),
    ("decorators (`functools.lru_cache`, ...)", r"decorat"),
    ("lambdas outside `key=` / `map()`", r"lambda"),
    ("class inheritance", r"inheritance"),
    ("`None` values / Optional", r"\bnone\b|\bNone\b"),
    ("library values inside compiled code (results of re, json, csv, ...)",
     r"a Python value meets|of a Python value|not a py\b|unpack a py|a py\b|calls Python libraries|uses Python libraries"),
    ("one variable holding different types", r"type mismatch|mixes kinds"),
    ("argument is a library object (argparse Namespace, Random, Path, ndarray, ...)", r"^argument \d+ is an? (?!empty)"),
    ("empty container argument (element type unknown)", r"^argument \d+ is an empty"),
    ("reads a module-level container or library object", r"reads global"),
    ("rebinds a global", r"rebinds a global"),
    ("mutates a list/dict it was given", r"changes a container it was given"),
    ("try/except next to library calls", r"\btry\b"),
    ("class methods (hybrid mode compiles top-level functions only)", r"^a class method"),
    ("module-level loops that cannot be moved out (read by functions, the stdin read twice, ...)",
     r"^a module-level loop"),
    ("falls back at run time", r"^falls back at run time"),
    ("ints past 64 bits", r"restarted in CPython: an int outgrew"),
]
COLLECTIONS = {"Counter", "defaultdict", "deque", "OrderedDict"}


def category(msg, classes=()):
    m = re.match(r"argument \d+ is (?:a|an) (\w+)", msg)
    if m and m.group(1) in COLLECTIONS:
        return "argument is a Counter / defaultdict / deque"
    if m and m.group(1) in classes:
        return "argument is an instance of the program's own class"
    if m and m.group(1) in ("function", "builtin_function_or_method", "method"):
        return "functions passed as values"
    if re.match(r"argument \d+ is .*holding None", msg):
        return "`None` values / Optional"
    for cat, pat in CATEGORIES:
        if re.search(pat, msg, re.I):
            return cat
    return "other: " + re.sub(r"\s+", " ", msg)[:70]


def strip_where(msg):
    return re.sub(r"^(?:\S+\.py:\d+: |line \d+: )", "", msg or "")


def program_info(name):
    """Static facts about a corpus program: CPython-only imports, class names, non-ASCII fixtures."""
    meta = json.load(open(os.path.join(CORPUS, name, "meta.json")))
    mods, classes = set(), set()
    for rel in meta["programs"]:
        tree = ast.parse(open(os.path.join(CORPUS, name, rel), encoding="utf-8").read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                mods.add(n.module.split(".")[0])
            elif isinstance(n, ast.ClassDef):
                classes.add(n.name)
    non_ascii = False
    fx = os.path.join(CORPUS, name, "fixtures")
    for root, _, files in os.walk(fx):
        for f in files:
            p = os.path.join(root, f)
            data = gzip.open(p).read() if f.endswith(".gz") else open(p, "rb").read()
            if any(b > 127 for b in data[:4_000_000]):
                try:
                    data.decode("utf-8")
                    non_ascii = True
                except UnicodeDecodeError:  # binary files (photos) are not text
                    pass
    return {"libraries": sorted(mods - NATIVE_MODULES), "classes": classes, "non_ascii": non_ascii, "meta": meta}


def function_rows(r, info):
    """One row per loop-bearing function: native or not, and why not."""
    if r["mode"] != "native" and r["mode"] != "hybrid":  # compiled whole, but the run finished in CPython
        return [{"native": False, "why": "the run restarted in CPython: " + ", ".join(r["rerun_why"])}]
    if r["mode"] != "hybrid":
        top = {e["function"] for rep in r["reports"] for e in rep.get("functions", []) if e["loop_line"] is None}
        n = len(top) + sum(1 for k, _, _ in r["static"] if k in ("method", "nested")) + \
            any(k == "module" for k, _, _ in r["static"])
        tops = sum(1 for rel in info["meta"]["programs"] for s in ast.parse(open(os.path.join(CORPUS, r["task"], rel),
                   encoding="utf-8").read()).body if isinstance(s, ast.FunctionDef) and has_loop(s))
        return [{"native": True, "why": ""}] * max(n, tops + n, 1)
    best = {}
    for rep in r["reports"]:
        for e in rep.get("functions", []):
            if e["loop_line"] is not None and e["function"] != "<module>":
                continue
            how = e["how"]
            old = best.get(e["function"])
            if old is None or (how == "native" and old != "native") or \
                    (how.startswith("native, but") and not old.startswith("native")):
                best[e["function"]] = how
    out = []
    module = best.pop("<module>", None)  # outlined module-level loops: the module body counts as one function
    for fn, how in best.items():
        if how == "native":
            out.append({"native": True, "why": ""})
        elif how.startswith("native, but"):
            why = re.search(r"\((.*)\)$", how)
            out.append({"native": False, "why": "falls back at run time" + (f" ({why.group(1)})" if why else "")})
        else:
            out.append({"native": False, "why": strip_where(how.removeprefix("python: "))})
    for kind, _, _ in r["static"]:
        if kind == "method":
            out.append({"native": False, "why": "a class method: hybrid mode compiles top-level functions only"})
        elif kind == "nested":
            out.append({"native": False, "why": "nested functions are not compiled in hybrid mode"})
    if module == "native":
        out.append({"native": True, "why": ""})
    elif module is not None:
        out.append({"native": False, "why": strip_where(module.removeprefix("python: "))})
    elif any(k == "module" for k, _, _ in r["static"]):
        out.append({"native": False, "why": "a module-level loop that cannot be moved out of the module body"})
    return out


def loop_rows(r):
    """Loops outlined out of functions that stayed in CPython: (native?, why)."""
    best = {}
    for rep in r["reports"]:
        for e in rep.get("functions", []):
            if e["loop_line"] is None or e["function"] == "<module>":  # module loops: counted as the module body
                continue
            k = (e["function"], e["loop_line"])
            if k not in best or e["how"] == "native":
                best[k] = e["how"]
    return list(best.values())


def has_loop(fn):
    return any(isinstance(n, (ast.For, ast.While, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp))
               for n in ast.walk(fn))


def geomean(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else float("nan")


def speed_line(label, rows):
    sp = [r["python_s"] / r["flint_s"] for r in rows]
    if not sp:
        return f"| {label} | 0 | | |"
    return f"| {label} | {len(sp)} | {statistics.median(sp):.2f}x | {geomean(sp):.2f}x |"


def scrub_report(text):
    return re.sub(r"\(/\S*?(flx_\w+\.cpp)\)", r"(\1)", re.sub(r"/(?:private/)?(?:var|tmp)/\S+/", "", text))


def cmd_table(a):
    board = json.load(open(BOARD))
    rows = board["programs"]
    infos = {r["task"]: program_info(r["task"]) for r in rows}
    skipped = []
    for n in sorted(os.listdir(CORPUS)):
        meta = json.load(open(os.path.join(CORPUS, n, "meta.json")))
        if not meta["programs"]:
            skipped.append(f"{n} (wrote {', '.join(meta['other_tools']) or 'no program'}, not Python)")
        elif meta.get("skip"):
            skipped.append(f"{n} ({meta['skip']})")
    n = len(rows)
    native = [r for r in rows if r["mode"] == "native"]
    rerun = [r for r in rows if r["mode"].startswith("native, reran")]
    hybrid = [r for r in rows if r["mode"] == "hybrid"]
    ok = [r for r in rows if r["identical"] and r.get("identical_scaled", True)]
    funcs = {r["task"]: function_rows(r, infos[r["task"]]) for r in rows}
    allf = [f for fs in funcs.values() for f in fs]
    fn_native = sum(f["native"] for f in allf)
    loops = [h for r in hybrid for h in loop_rows(r)]
    timed = [r for r in ok if r["flint_s"] > 0 and not infos[r["task"]]["meta"].get("timing")]
    na = [r for r in rows if infos[r["task"]]["non_ascii"]]
    pct = lambda k, m: f"{k}/{m} ({100 * k / m:.0f}%)" if m else "0/0"  # noqa: E731
    out = []
    w = out.append
    w(f"Measured {board['date']}: Flint `{board['flint_commit']}`, {board['python']}, {n} programs"
      + (f" (not measured: {'; '.join(skipped)})" if skipped else "") + ".")
    w("")
    w("| | |")
    w("|---|---|")
    w(f"| whole program runs natively | **{pct(len(native), n)}** |")
    w(f"| compiles whole, but the run restarts in CPython | {pct(len(rerun), n)} |")
    w(f"| hybrid (CPython plus native functions and loops) | {pct(len(hybrid), n)} |")
    w(f"| loop-bearing functions that run natively (a module body with loops counts as one) | "
      f"**{pct(fn_native, len(allf))}** |")
    w(f"| loops outlined from hybrid functions that run natively | {pct(sum(h == 'native' for h in loops), len(loops))} |")
    w(f"| output identical to python3 | **{pct(len(ok), n)}** |")
    sp = [r["python_s"] / r["flint_s"] for r in timed]
    w(f"| speedup over python3, median / geomean | **{statistics.median(sp):.2f}x / {geomean(sp):.2f}x** |")
    w(f"| programs with non-ASCII text in their input | {len(na)}: {sum(r['mode'] == 'native' for r in na)} native, "
      f"{sum(r['mode'] != 'hybrid' and any('non-ASCII' in x for x in r['rerun_why'] + r.get('rerun_why_scaled', [])) for r in na)} "
      f"restarted in CPython for it, {sum(r['mode'] == 'hybrid' for r in na)} hybrid |")
    w("")
    w("Speedup is python3 time / `flint run` time with the compiled code already cached, over the recorded commands, "
      f"on fixtures {max([r.get('scale', 1) for r in rows])}x the size the agent saw where the task's fixtures scale "
      "(the rest run as the agent ran them). Programs whose output differs are left out.")
    w("")
    w("| programs | count | median | geomean |")
    w("|---|---:|---:|---:|")
    w(speed_line("all", timed))
    w(speed_line("compiles whole", [r for r in timed if r["mode"] != "hybrid"]))
    w(speed_line("hybrid", [r for r in timed if r["mode"] == "hybrid"]))
    w(speed_line("python3 takes 0.5 s or more", [r for r in timed if r["python_s"] >= 0.5]))
    w(speed_line("python3 takes under 0.5 s (startup-bound)", [r for r in timed if r["python_s"] < 0.5]))
    w("")
    # Why programs are not native: libraries (static) plus the compiler's first error.
    w("### What keeps programs from compiling whole")
    w("")
    w("A program can have several blockers; the compiler reports only the first one it meets, so the counts "
      "below the library row are lower bounds.")
    w("")
    w("| blocker | programs | examples |")
    w("|---|---:|---|")
    blocked = defaultdict(list)
    for r in rows:
        if r["mode"] != "hybrid":
            continue
        info = infos[r["task"]]
        if info["libraries"]:
            blocked["imports a library that runs in CPython"].append(r["task"])
        why = strip_where(r.get("hybrid_why") or "")
        c = category(why, info["classes"])
        if why and why != "uses Python libraries":
            blocked[c].append(f"{r['task']}")
    for c in sorted(blocked, key=lambda c: (-len(blocked[c]), c)):
        w(f"| {c} | {len(blocked[c])} | {', '.join(blocked[c][:8])}{' ...' if len(blocked[c]) > 8 else ''} |")
    w("")
    w("### Why functions stay in CPython in hybrid programs")
    w("")
    w("Each loop-bearing function of a hybrid program, by the reason it did not run natively (outlined loops are "
      "not counted here).")
    w("")
    w("| reason | programs | functions | example |")
    w("|---|---:|---:|---|")
    progs, fns, ex = defaultdict(set), Counter(), {}
    for r in hybrid:
        for f in funcs[r["task"]]:
            if f["native"]:
                continue
            c = category(f["why"], infos[r["task"]]["classes"])
            progs[c].add(r["task"])
            fns[c] += 1
            ex.setdefault(c, f"{r['task']}: {scrub_report(f['why'])[:80]}")
    for c in sorted(progs, key=lambda c: (-len(progs[c]), -fns[c], c)):
        w(f"| {c} | {len(progs[c])} | {fns[c]} | {ex[c].replace('|', '/')} |")
    w("")
    w("### Libraries the programs import")
    w("")
    lib = Counter(m for i in infos.values() for m in i["libraries"])
    w(", ".join(f"`{m}` {k}" for m, k in sorted(lib.items(), key=lambda x: (-x[1], x[0]))) + ".")
    w("")
    w("### Every program")
    w("")
    w("| program | mode | first blocker | functions native | identical | python3 | flint | speedup |")
    w("|---|---|---|---:|---|---:|---:|---:|")
    for r in rows:
        fs = funcs[r["task"]]
        if r["mode"] == "native":
            why = ""
        elif r["mode"] != "hybrid":
            why = "restarts: " + ", ".join(r["rerun_why"])
        else:
            why = scrub_report(strip_where(r.get("hybrid_why") or ""))
            if why == "uses Python libraries":
                why = "imports " + ", ".join(infos[r["task"]]["libraries"])
        same_ = r["identical"] and r.get("identical_scaled", True)
        timing = infos[r["task"]]["meta"].get("timing")
        sp = "" if timing or not same_ or not r["flint_s"] else f"{r['python_s'] / r['flint_s']:.2f}x"
        scale = f" (x{r['scale']})" if r.get("scale") else ""
        w(f"| {r['task']} | {r['mode']} | {why[:70].replace('|', '/')} | {sum(f['native'] for f in fs)}/{len(fs)} | "
          f"{'yes' if same_ else '**NO**'} | {r['python_s']:.2f}s{scale} | {r['flint_s']:.2f}s | {sp} |")
    text = "\n".join(out) + "\n"
    if getattr(a, "write", False):
        path = os.path.join(HERE, "SCOREBOARD.md")
        doc = open(path).read()
        start, end = "<!-- scoreboard:start -->\n", "<!-- scoreboard:end -->"
        i, j = doc.index(start) + len(start), doc.index(end)
        with open(path, "w") as f:
            f.write(doc[:i] + text + doc[j:])
        print(f"updated {path}")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--tasks", default="")
    g.add_argument("--jobs", type=int, default=6)
    g.add_argument("--model", default="sonnet")
    m = sub.add_parser("measure")
    m.add_argument("--tasks", default="")
    m.add_argument("--jobs", type=int, default=1, help="parallel programs (1 gives the steadiest timings)")
    m.add_argument("--python", default=os.path.join(REPO, ".venv", "bin", "python"))
    m.add_argument("--src", default=os.path.join(REPO, "packages", "flint", "src"),
                   help="the flintlang source tree to measure (another checkout's packages/flint/src works)")
    m.add_argument("--cache", default="", help="FLINT_CACHE for the runs (default: a scratch cache)")
    m.add_argument("--timeout", type=int, default=300)
    m.add_argument("--scale", type=int, default=10, help="time programs on fixtures this many times bigger")
    m.add_argument("--write", dest="write_board", action="store_true", help="also rewrite the tables in SCOREBOARD.md")
    t = sub.add_parser("table")
    t.add_argument("--write", action="store_true", help="rewrite the tables in SCOREBOARD.md")
    a = ap.parse_args()
    {"generate": cmd_generate, "measure": cmd_measure, "table": cmd_table}[a.cmd](a)
