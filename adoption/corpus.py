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


def materialise(name, work):
    """A fresh copy of the task directory at `work`: fixtures unzipped, programs with their saved mtimes."""
    shutil.rmtree(work, ignore_errors=True)
    src = os.path.join(CORPUS, name)
    meta = json.load(open(os.path.join(src, "meta.json")))
    fx = os.path.join(src, "fixtures")
    for root, _, files in os.walk(fx):
        for f in files:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, fx)
            os.makedirs(os.path.join(work, os.path.dirname(rel)), exist_ok=True)
            if f.endswith(".gz"):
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


def replay(name, work, interp, env, timeout):
    """Run the recorded commands in order in a fresh copy. Returns (stdout of each, exit codes, files, seconds)."""
    meta = materialise(name, work)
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
    return NUM.sub(b"N", x)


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


def measure_one(name, py, flint, src, cache, timeout):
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
    row["python_exit"] = p1[1]
    row["flint_exit"] = f1[1]
    row["deterministic"] = deterministic
    row["identical"] = same(p1, f1, not deterministic) and same(p1, f2, not deterministic)
    if not row["identical"]:
        row["diff"] = first_diff(p1, f1 if not same(p1, f1, not deterministic) else f2)
    row["python_s"] = round(min(p1[3], p2[3]), 4)
    row["flint_s"] = round(f2[3], 4)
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
    return row


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a[0], b[0])):
        if x != y:
            xl, yl = x.decode(errors="replace").splitlines(), y.decode(errors="replace").splitlines()
            for j, (u, v) in enumerate(zip(xl, yl)):
                if u != v:
                    return f"run {i}, stdout line {j + 1}: python {u!r} vs flint {v!r}"
            return f"run {i}: stdout lengths differ ({len(xl)} vs {len(yl)} lines)"
    if a[1] != b[1]:
        return f"exit codes: python {a[1]} vs flint {b[1]}"
    for k in sorted(set(a[2]) | set(b[2])):
        if a[2].get(k) != b[2].get(k):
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
        for row in ex.map(lambda n: measure_one(n, py, flint, src, cache, a.timeout), names):
            rows[row["task"]] = row
            sp = row["python_s"] / row["flint_s"] if row["flint_s"] else 0
            print(f"{row['task']:12} {row['mode']:26} same={row['identical']!s:5} py {row['python_s']:7.2f}s "
                  f"flint {row['flint_s']:7.2f}s  x{sp:5.2f}", flush=True)
    py_version = subprocess.run([py, "--version"], capture_output=True, text=True).stdout.strip()
    flint_rev = subprocess.run(["git", "describe", "--always", "--dirty", "--exclude", "*"], cwd=src,
                               capture_output=True, text=True).stdout.strip()
    with open(BOARD, "w") as f:
        json.dump({"python": py_version, "flint_commit": flint_rev, "date": time.strftime("%Y-%m-%d"),
                   "programs": [rows[n] for n in sorted(rows)]}, f, indent=1)
        f.write("\n")
    cmd_table(a)


# ---------- the tables

# Each fallback message goes into the first category whose pattern matches it.
CATEGORIES = [
    ("Python libraries (re, json, csv, datetime, ...)", r"uses Python libraries|module|import|library|imports"),
    ("generators (yield)", r"yield|generator"),
    ("nested functions / closures", r"nested function|closure|def inside"),
    ("functions as values (callbacks, key= functions)", r"is a function|functions as values|passing functions|callable"),
    ("non-ASCII strings", r"non-ASCII|ascii"),
    ("None values / Optional", r"\bNone\b"),
    ("classes: inheritance", r"inherit|base class|super\(\)"),
    ("classes: other unsupported class features", r"class|attribute|dataclass|instance|property|staticmethod|classmethod|method"),
    ("*args / **kwargs / keyword arguments", r"\*args|\*\*kwargs|keyword"),
    ("exceptions (user exception classes, try/finally)", r"exception|try|finally|raise"),
    ("ints beyond 64 bits", r"64 bits|overflow|big int|arbitrary"),
    ("mixed or changing types", r"type|cannot be both|one type|mix"),
    ("shares mutable state with Python (globals, arguments)", r"changes a container|global|shares|mutat"),
    ("internal error / backend", r"internal error|backend|rejected"),
]


def category(msg):
    for cat, pat in CATEGORIES:
        if re.search(pat, msg, re.I):
            return cat
    return "other: " + msg[:60]


def strip_where(msg):
    return re.sub(r"^(line \d+: |\S+\.py:\d+: )", "", msg or "")


def cmd_table(a):
    board = json.load(open(BOARD))
    rows = board["programs"]
    n = len(rows)
    native = [r for r in rows if r["mode"] == "native"]
    rerun = [r for r in rows if r["mode"].startswith("native, reran")]
    same_n = sum(r["identical"] for r in rows)
    speed = [r["python_s"] / r["flint_s"] for r in rows if r["flint_s"] > 0 and r["identical"]]
    timed = [r for r in rows if r["identical"] and r["python_s"] >= 0.5 and r["flint_s"] > 0]
    speed_t = [r["python_s"] / r["flint_s"] for r in timed]
    funcs = function_rows(rows)
    fn_native = sum(1 for f in funcs if f["native"])
    print(f"programs: {n}  (Python {board['python']}, Flint {board['flint_commit']}, {board['date']})")
    print(f"whole program native: {len(native)}/{n} = {100 * len(native) / n:.0f}%")
    print(f"compiled whole but reran in CPython: {len(rerun)}/{n}")
    print(f"hybrid: {n - len(native) - len(rerun)}/{n}")
    print(f"loop-bearing functions native: {fn_native}/{len(funcs)} = {100 * fn_native / max(1, len(funcs)):.0f}%")
    print(f"output identical to python3: {same_n}/{n} = {100 * same_n / n:.0f}%")
    if speed:
        print(f"speedup, all programs: median {statistics.median(speed):.2f}x, geomean {geomean(speed):.2f}x")
    if speed_t:
        print(f"speedup, programs where python3 takes >= 0.5s ({len(timed)}): median {statistics.median(speed_t):.2f}x, "
              f"geomean {geomean(speed_t):.2f}x")
    print()
    print("| fallback reason | programs | functions | example |")
    print("|---|---:|---:|---|")
    progs, fns, ex = defaultdict(set), Counter(), {}
    for f in funcs:
        if f["native"]:
            continue
        c = category(f["why"])
        progs[c].add(f["task"])
        fns[c] += 1
        ex.setdefault(c, f"{f['task']}: {f['why'][:90]}")
    for r in rows:
        if r["mode"] != "native" and r.get("hybrid_why"):
            c = category(strip_where(r["hybrid_why"].split(": ", 1)[-1]))
            progs[c].add(r["task"])
            ex.setdefault(c, f"{r['task']}: {strip_where(r['hybrid_why'].split(': ', 1)[-1])[:90]}")
    for c in sorted(progs, key=lambda c: (-len(progs[c]), -fns[c], c)):
        print(f"| {c} | {len(progs[c])} | {fns[c]} | {ex[c].replace('|', '/')} |")
    print()
    print("| program | mode | why not whole-program native | loop functions native | identical | python3 | flint | speedup |")
    print("|---|---|---|---:|---|---:|---:|---:|")
    by = defaultdict(list)
    for f in funcs:
        by[f["task"]].append(f)
    for r in rows:
        fs = by[r["task"]]
        why = "" if r["mode"] == "native" else ", ".join(r["rerun_why"]) if r["rerun_why"] and not r.get("hybrid_why") \
            else strip_where((r.get("hybrid_why") or "").split(": ", 1)[-1])
        sp = f"{r['python_s'] / r['flint_s']:.2f}x" if r["flint_s"] else ""
        print(f"| {r['task']} | {r['mode']} | {why[:80].replace('|', '/')} | {sum(f['native'] for f in fs)}/{len(fs)} | "
              f"{'yes' if r['identical'] else 'NO'} | {r['python_s']:.2f}s | {r['flint_s']:.2f}s | {sp} |")


def geomean(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


def function_rows(rows):
    """One row per loop-bearing piece of code: native or not, and why not."""
    out = []
    for r in rows:
        if r["mode"] == "native":
            n = sum(1 for _ in r["static"]) + count_top_loops(r)
            out += [{"task": r["task"], "native": True, "why": ""}] * max(1, n)
            continue
        seen = {}
        for rep in r["reports"]:
            for e in rep.get("functions", []):
                key = (e["function"], e.get("loop_line"))
                how = e["how"]
                # a function is native if any signature of it compiled
                if key not in seen or how.startswith("native"):
                    seen[key] = how
        for (fn, line), how in seen.items():
            if line is not None and seen.get((fn, None), "").startswith("native"):
                continue
            out.append({"task": r["task"], "native": how.startswith("native"),
                        "why": "" if how.startswith("native") else strip_where(how.removeprefix("python: "))})
        for kind, name, line in r["static"]:
            why = {"method": "a class method: hybrid mode compiles top-level functions only",
                   "nested": "a nested function: hybrid mode compiles top-level functions only",
                   "async": "an async function", "module": "a module-level loop: only loops inside functions are outlined"}[kind]
            out.append({"task": r["task"], "native": False, "why": why})
    return out


def count_top_loops(r):
    return len({e["function"] for rep in r["reports"] for e in rep.get("functions", []) if e.get("loop_line") is None})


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
    sub.add_parser("table")
    a = ap.parse_args()
    {"generate": cmd_generate, "measure": cmd_measure, "table": cmd_table}[a.cmd](a)
