"""`flint advise`: runs a program as `flint run` does, then says how to rewrite its hot Python code so it compiles.

    flint advise [--json] [-o FILE] app.py [args]

The program runs in hybrid mode under cProfile, with its own stdin, stdout, args and exit status. Afterwards,
each piece of loop-bearing code that stayed in CPython (a top-level function, a loop outlined from one, a class
method, a nested function, the module body) is ranked by the time spent in its own Python code (with the
builtins and loop-free helpers it calls, but not native code or library code reached through other loops).
The cold ones are skipped. For each hot one: where it is, the exact reason Flint gave, and a rewrite recipe
from RECIPES, keyed by that reason. The advice goes to stderr (or FILE), as text, or as one JSON object with
--json, so it is meant for an agent to act on.

Every recipe keeps the program's output identical. Where a rewrite could change it, the recipe says when it
is safe, or says to leave the code alone.
"""
import ast
import os
import re
import sys
from time import perf_counter

HERE = os.path.dirname(os.path.abspath(__file__))
COLD_SHARE = 0.03   # code under this share of the run's time, or COLD_SECONDS, is not worth a rewrite
COLD_SECONDS = 0.002
TOP = 8             # the most items reported

# (key, pattern on the fallback reason, recipe, an example reason). The first match wins, so the order matters:
# tests check that each example reason gets its own key.
RECIPES = [
    ("quick-call", r"costs more than it saves",
     "The function is too small for a native call to pay off; make the loop that calls it native instead "
     "(fix what keeps the caller in CPython), and this function compiles inside it.",
     "a native call costs more than it saves (11.5 us native, 1.2 us in Python)"),
    ("internal-error", r"internal error|backend rejected",
     "A Flint bug, not your code: leave it, and report it at https://github.com/okarin1511/flintlang/issues.",
     "internal error: KeyError: 'x'"),
    ("no-headers", r"development headers",
     "Run with a Python that has Python.h (python.org, Homebrew or uv); the code needs no change.",
     "this Python has no development headers (Python.h)"),
    ("big-int", r"64 bits|outgrew|int too big",
     "Leave it: ints past 64 bits are exact only in CPython.",
     "restarted in CPython: an int outgrew 64 bits"),
    ("non-ascii", r"non-ASCII|surrogate",
     "Leave it: this text is exact only in CPython.",
     "argument 1 is a str with lone surrogates"),
    ("arity", r"wrong number of arguments",
     "Pass every argument at each call of this function, including the ones that have defaults: native "
     "calls do not fill in defaults.",
     "native, but a call fell back to python (wrong number of arguments)"),
    ("container-to-python", r"passed to Python code is a copy",
     "Make the library call that gets the list, set or dict (`rng.shuffle(xs)`, `writer.writerow(row)`, "
     "`json.dumps(d)`, `obj.items = xs`) outside the hot function, in its caller or a loop-free helper, and "
     "pass the hot function what it needs: the shuffled list, the rows to write, as arguments or return values.",
     "a list[int] passed to Python code is a copy there, so a change on either side would be lost; this runs in "
     "CPython"),
    ("kwargs", r"called with keyword arguments",
     "Call it with positional arguments at the hot call sites: `f(a, b)`, not `f(a, b=b)`.",
     "called with keyword arguments"),
    ("open-kwargs", r"open\((encoding|newline|errors)=",
     "Open and read the file in a loop-free helper or in the caller, keeping the same open() arguments, and "
     "pass the text (or `f.read().splitlines()`-style lines, or csv rows as list[list[str]]) to the hot code.",
     "open(encoding=...) is not in Flint v0"),
    ("module-global", r"name __(file|doc|name)__ is not defined",
     "Read it once at module level into a str (`DOC = __doc__`, `HERE = os.path.dirname(os.path.abspath(__file__))`) "
     "and use that name in the function: module-level str globals reach native code.",
     "name __file__ is not defined"),
    ("late-import", r"name (os|re|json|time|random|argparse|pathlib|csv|datetime|itertools|functools) is not defined",
     "Move the import to the top of the module (standard library modules only: same behaviour).",
     "name os is not defined"),
    ("builtin-as-value", r"name (int|float|bool|str|list|dict|set|tuple) is not defined",
     "A builtin type is used as a value (argparse `type=float`, `defaultdict(list)` with another factory, ...). "
     "Move that setup (argument parsing, building the structure) into a loop-free function, and pass its "
     "results to a separate function that holds the loop.",
     "name float is not defined"),
    ("star-args", r"\*args unpacking|unpacking in a call",
     "Write the arguments out: `f(xs[0], xs[1])` for `f(*xs)`, `main(sys.argv[1:])` with main taking the list. "
     "For `zip(*rows)`, index explicitly: "
     "`[[r[i] for r in rows] for i in range(min(len(r) for r in rows))] if rows else []` "
     "(lists, not tuples: wrap each in tuple() if the columns are printed, hashed or compared).",
     "*args unpacking is not in Flint v0"),
    ("nested-function", r"nested function|closure",
     "Lift the nested def to module level and pass the variables it reads from the enclosing function as "
     "extra arguments; if it rebinds them (nonlocal), return the new values and assign them at the call site.",
     "nested functions are not in Flint v0"),
    ("generator", r"\byield\b|YieldFrom|generator",
     "If every caller uses the whole generator right away and its body prints or writes nothing, build and "
     "return a list instead (`out.append(x)` for `yield x`). Otherwise leave it.",
     "YieldFrom expressions are not in Flint v0"),
    ("decorator", r"decorat",
     "For @lru_cache/@cache on a function without side effects: drop the decorator and memoise in a dict that "
     "the hot caller creates and passes down (`memo: dict`), filling it the same way. For other decorators, "
     "move the loop into an undecorated helper that the decorated function calls.",
     "value() is decorated"),
    ("lambda", r"lambda",
     "Write the lambda's expression inline where it is called (or as a top-level def called by name); a "
     "lambda compiles only as the key= of sorted/min/max/.sort() or as map()'s function.",
     "lambda is only allowed as key= or as the function given to map()"),
    ("function-value", r"is a function; |argument \d+ is a (function|builtin_function_or_method|method)\b",
     "Call the function by name in the hot code instead of passing it around; if the caller chooses between "
     "several, pass a str or int that says which and branch on it.",
     "merge_sort is a function; Flint v0 only calls functions, it does not pass them around"),
    ("inheritance", r"inheritance",
     "Leave the classes. Move the hot loop into a top-level function over plain values (the fields it "
     "reads, as arguments) and call it from the method.",
     "class inheritance is not in Flint v0"),
    ("class-method", r"^a class method",
     "Move the loop out of the method into a top-level function that takes the fields it reads (`self.items`, "
     "`self.n`) as arguments and returns what it computes; the method calls it and assigns the results to self.",
     "a class method: hybrid mode compiles top-level functions only"),
    ("module-loop", r"^a module-level loop",
     "Move the module-level code (the loop and the statements around it) into `def main():` and call `main()` "
     "where it was (under `if __name__ == \"__main__\":` if it was there). A variable that other functions read "
     "as a global must stay at module level, or be passed to them as an argument.",
     "a module-level loop that cannot be moved out of the module body"),
    ("collection-arg", r"^argument \d+ is an? (Counter|defaultdict|OrderedDict|deque)\b",
     "Pass plain types: `dict(c)` for a Counter or defaultdict, read with `.get(k, 0)` (or the default) instead "
     "of `c[k]`; for a deque, a list and a head index instead of popleft(). Only when the function does not "
     "print or compare the container itself, and does not change it.",
     "argument 1 is a Counter"),
    ("empty-arg", r"^argument \d+ is an empty",
     "No rewrite: an empty container has no element type, so that call runs in CPython; the calls that get "
     "items compile.",
     "argument 1 is an empty list"),
    ("none", r"\bNone\b|\bnone\b|Optional",
     "Keep None out of the hot code: use a sentinel of the same type that cannot be a real value (-1 for an "
     "index or count, \"\" for a name that is never empty) inside the function, and turn it back into None "
     "before it leaves (is returned, printed or compared with `is None`).",
     "type mismatch: none vs int"),
    ("namespace-arg", r"^argument \d+ is an? Namespace\b",
     "Pass the fields the function uses (`args.n`, `args.path`) as separate arguments instead of the "
     "argparse Namespace.",
     "argument 1 is a Namespace"),
    ("path-arg", r"^argument \d+ is an? \w*Path\b",
     "Pass `str(path)`, or read the file in the caller and pass its text or lines.",
     "argument 2 is a PosixPath"),
    ("random-arg", r"^argument \d+ is an? (Random|Generator|SystemRandom)\b",
     "A random generator stays in CPython. If the loop draws from it, leave that loop; move the work that "
     "draws nothing into its own function over plain values. Drawing the numbers ahead changes the output "
     "unless nothing else draws in between, in the same order.",
     "argument 3 is a Random"),
    ("ndarray-arg", r"^argument \d+ is an? (ndarray|matrix|float64|int64)\b",
     "Pass `arr.tolist()` and return plain lists, then convert back with `np.array(...)` before anything prints "
     "or reuses it: only when the function does scalar arithmetic on float64 or int64 elements.",
     "argument 1 is a ndarray"),
    ("bytearray-arg", r"^argument \d+ is an? bytearray\b",
     "Pass `bytes(buf)` when the function only reads it (indexing a bytes gives the same ints); keep the "
     "bytearray where the code changes it.",
     "argument 3 is a bytearray"),
    ("try", r"\btry\b",
     "Keep the try/except where it is, and move the loop inside it into a new top-level function, called from "
     "inside the same try, that takes the values the loop reads and returns the ones it assigns.",
     "try in a program that calls Python libraries is not in Flint v0"),
    ("global-library", r"reads global \S+ \(an? (?!(list|dict|set|tuple)\b)",
     "Use the library object (a compiled regex, a module-level Random, ...) in the caller or a loop-free "
     "helper and pass plain results (str, list[str], int) into the hot function. Replace a regex with str "
     "methods only if they match exactly the same strings.",
     "reads global TOKEN (a Pattern); only int, float, str and bool globals, and tuple, reach native code"),
    ("global-container", r"reads global",
     "Pass the global as an argument instead of reading it (`def f(xs, table)` called as `f(xs, TABLE)`). "
     "If f is called in a loop, make that loop native too, so the container converts once.",
     "reads global RANKS (a dict, which native code may not share with Python)"),
    ("rebinds-global", r"rebinds a global",
     "Return the new value and assign the global in the caller, instead of `global x` in the function.",
     "solve() rebinds a global"),
    ("mutates-arg", r"changes a container it was given",
     "Work on a copy and return it (`xs = list(xs)` or `d = dict(d)` first, `return xs`), and have the caller "
     "write it back in place, `data[:] = f(data)` (a dict: `d.clear(); d.update(f(d))`), so every other "
     "reference still sees the change.",
     "drop() changes a container it was given"),
    ("library-values", r"a Python value meets|of a Python value|not a py\b|unpack a py|of a py\b|a py\b|"
                       r"calls Python libraries|uses Python libraries",
     "Library results reach the hot code. Convert them to plain types in the caller or a loop-free helper, and "
     "pass those in: the hot function should see only int, float, str, bool and lists, dicts, sets and tuples "
     "of them.",
     "a Python value meets a Flint str"),
    ("mixed-types", r"type mismatch|mixes kinds|one type",
     "Give each variable one type: split a name reused for different kinds of values into two names; use a "
     "list where tuples of different lengths share a variable. Start an int accumulator at 0.0 only when a "
     "float is always added (else it prints 0.0, not 0).",
     "type mismatch: int vs str"),
    ("iter-sentinel", r"iter\(\) with 2 arguments",
     "Write `iter(f, sentinel)` as `while True: x = f()` / `if x == sentinel: break`.",
     "iter() with 2 arguments is not in Flint v0"),
    ("next-list", r"next\(\) of a list",
     "Index the list (`xs[0]`, or an index variable you advance) instead of calling next() on it.",
     "next() of a list[int] is not in Flint v0"),
]
# What "convert library results to plain types" means for the libraries agents use most.
LIBRARY_HINTS = {
    "csv": "csv rows: `rows = [list(r) for r in csv.reader(f)]` (list[list[str]]) before the loop; DictReader "
           "rows: `[dict(r) for r in reader]`",
    "re": "re: call the regex outside the loop, or in a helper, and pass `m.group(1)` / `pattern.findall(s)` "
          "results (str, list[str])",
    "json": "json: pass the lists and dicts json.load gives, not a value that mixes types in one list or dict",
    "pathlib": "pathlib: pass `str(p)` or the file's text, not the Path",
    "argparse": "argparse: pass `args.x` values, not the Namespace",
    "datetime": "datetime: pass ints (`d.toordinal()`, a timestamp) or ISO strings, and convert back after",
    "decimal": "Decimal: leave the money arithmetic in CPython; Decimal results are not floats",
    "fractions": "Fraction: leave it in CPython; it is exact only there",
    "numpy": "numpy: `arr.tolist()` in, `np.array(...)` back out, only for scalar float64/int64 arithmetic",
}
OTHER = ("other", "No recipe for this one yet: rewrite the construct the reason names with plain loops over lists, "
         "dicts and strings of int/float/str, or leave it in CPython.")
_compiled = [(k, re.compile(p, re.I if k != "none" else 0), r) for k, p, r, _ in RECIPES]


def recipe(reason, libraries=()):
    """(key, recipe) for a fallback reason, as Flint reports it ("python: line 12: ..." or bare). `libraries`, the
    CPython-only modules the program imports, adds what converting their values means."""
    why = bare(reason)
    for key, pat, text in _compiled:
        if pat.search(why):
            hints = [LIBRARY_HINTS[m] for m in libraries if m in LIBRARY_HINTS]
            if key == "library-values" and hints:
                text += " For this program: " + "; ".join(hints) + "."
            return key, text
    return OTHER


def bare(reason):
    """The reason without "python: ", "native, but ...(" or "line N: "."""
    why = reason or ""
    why = re.sub(r"^python: ", "", why)
    m = re.match(r"native, but a call fell back to python \((.*)\)$", why)
    if m:
        why = m.group(1)
    return re.sub(r"^(?:\S+\.py:\d+: |line \d+: )", "", why)


# ---------- the program's loop-bearing code

LOOPS = (ast.For, ast.While, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def has_loop(n):
    return any(isinstance(x, LOOPS) for x in ast.walk(n))


def first_line(f):
    return min([f.lineno] + [d.lineno for d in f.decorator_list])


def units(tree):
    """{(code name, first line): unit} for the loop-bearing code hybrid mode could leave in CPython."""
    out = {}
    fdefs = (ast.FunctionDef, ast.AsyncFunctionDef)

    def add(node, kind, name, why=None):
        out[(node.name, first_line(node))] = {"kind": kind, "name": name, "line": node.lineno, "why": why,
                                              "decorated": bool(node.decorator_list)}
    for s in tree.body:
        if isinstance(s, ast.ClassDef):
            for m in s.body:
                if isinstance(m, fdefs) and has_loop(m):
                    add(m, "method", f"{s.name}.{m.name}", "a class method: hybrid mode compiles top-level functions only")
        elif isinstance(s, fdefs):
            if has_loop(s):
                add(s, "function", s.name, "async functions are not in Flint v0" if isinstance(s, ast.AsyncFunctionDef) else None)
            for n in ast.walk(s):
                if n is not s and isinstance(n, fdefs) and has_loop(n):
                    add(n, "nested", f"{s.name}.{n.name}", "nested functions are not compiled in hybrid mode")
    loop_lines = [s.lineno for s in tree.body if not isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                                                                    ast.Import, ast.ImportFrom)) and has_loop(s)]
    if loop_lines:
        out[("<module>", 0)] = {"kind": "module", "name": "module level", "line": loop_lines[0],
                                "why": "a module-level loop that cannot be moved out of the module body"}
    return out


def attribute(stats, path, unit_of):
    """Seconds of each unit's own Python code: its own bytecode plus, split by caller, the time of the builtins,
    loop-free helpers and comprehensions it calls. Frames of Flint itself (the wrappers around native calls,
    the compiler) are attributed to nobody, and neither is code reached only from them."""
    mass = {}

    def owners(fn, seen):
        if fn in mass:
            return mass[fn]
        u = unit_of(fn)
        if u is not None:
            mass[fn] = {u: 1.0}
            return mass[fn]
        if fn[0].startswith(HERE + os.sep) or fn in seen or fn not in stats:
            return {}
        seen = seen | {fn}
        callers = stats[fn][4]
        total = sum(c[2] for c in callers.values()) or sum(c[1] for c in callers.values()) or 1
        out = {}
        for caller, c in callers.items():
            w = (c[2] if any(x[2] for x in callers.values()) else c[1]) / total
            for k, v in owners(caller, seen).items():
                out[k] = out.get(k, 0.0) + w * v
        mass[fn] = out
        return out
    secs = {}
    for fn, st in stats.items():
        for k, v in owners(fn, frozenset()).items():
            secs[k] = secs.get(k, 0.0) + st[2] * v
    return secs


def collect(h, path, tree, stats, libraries=()):
    """The ranked items: [{location, unit, kind, seconds, share, reasons: [{reason, key, recipe}]}]. A share is
    of the time the program's own code took: in CPython plus in native code, leaving out compiling."""
    us = units(tree)
    rel = os.path.relpath(path) if not os.path.relpath(path).startswith("..") else path
    by_fn = {}
    for (name, sig), how in h.report.items():
        by_fn.setdefault(name, []).append(how)

    def unit_of(fn):
        if os.path.abspath(fn[0]) != path:
            return None
        if fn[2] in h.loops:
            return ("loop", fn[2])
        if fn[2] == "<module>":
            return ("unit", ("<module>", 0)) if ("<module>", 0) in us else None
        key = (fn[2], fn[1])
        return ("unit", key) if key in us else None
    secs = attribute(stats, path, unit_of)
    items = []
    for u, s in secs.items():
        if u[0] == "loop":
            parent, line = h.loops[u[1]]
            hows = by_fn.get(u[1], [])
            label = f"{'module level' if parent == '<module>' else parent + '()'}: loop at line {line}"
            item = {"location": f"{rel}:{line}", "line": line, "unit": label, "kind": "loop"}
        else:
            info = us[u[1]]
            if info["kind"] == "function":
                name = info["name"]
                hows = by_fn.get(name, [])
                if not hows:
                    hows = [f"python: {name}() is decorated" if info["decorated"] else "python: called with keyword arguments"]
                if info["why"]:
                    hows = ["python: " + info["why"]]
            else:
                hows = ["python: " + info["why"]]
                if info["kind"] == "module" and by_fn.get("<module>"):
                    hows = by_fn["<module>"] + hows
            label = info["name"] + ("()" if info["kind"] in ("function", "method", "nested") else "")
            item = {"location": f"{rel}:{info['line']}", "line": info["line"], "unit": label, "kind": info["kind"]}
        reasons, seen = [], set()
        for how in hows:
            if how == "native" or bare(how) in seen:
                continue
            seen.add(bare(how))
            key, text = recipe(how, libraries)
            reasons.append({"reason": re.sub(r"^python: ", "", how), "key": key, "recipe": text})
        if not reasons:
            continue  # it ran natively; what Python time it shows is the timing of its trial calls
        item.update(seconds=s, reasons=reasons)
        items.append(item)
    base = sum(x["seconds"] for x in items) + h.native_time
    for x in items:
        x["share"] = round(x["seconds"] / base, 4) if base else 0.0
        x["seconds"] = round(x["seconds"], 4)
    items.sort(key=lambda x: -x["seconds"])
    return items


def whole_program(path, tree):
    """How the program as a whole compiles: {"status": "native" | "hybrid", "why", "libraries", ...}."""
    from flintlang import compiler
    libs = sorted({(a.name if isinstance(n, ast.Import) else n.module).split(".")[0]
                   for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) and not getattr(n, "level", 0)
                   for a in (n.names if isinstance(n, ast.Import) else [n])}
                  - compiler.MODULES - compiler.ANNOTATION_ONLY - {"js", "flintlang"})
    try:
        cpp = compiler.to_cpp(path)
    except compiler.FlintError as e:
        out = {"status": "hybrid", "why": f"line {e.line}: {e.msg}", "libraries": libs}
        if not libs:  # nothing else keeps it in CPython: this one fix could make the whole program native
            out["key"], out["recipe"] = recipe(e.msg)
        return out
    except Exception as e:  # noqa: BLE001 - a compiler bug must not lose the advice on the functions
        return {"status": "hybrid", "why": f"internal error: {type(e).__name__}: {e}", "libraries": libs}
    if cpp.startswith('#include "flint_py.h"'):
        return {"status": "hybrid", "why": "imports " + ", ".join(libs or ["a Python library"]), "libraries": libs}
    return {"status": "native", "why": "", "libraries": []}


def text_report(r):
    out = [f"flint advise: {r['program']} ran {r['wall_s']:.3f}s: {r['python_s']:.3f}s in loop-bearing code that "
           f"stayed in CPython, {r['native_s']:.3f}s in native code (the rest: startup, compiling, libraries)."]
    w = r["whole"]
    if w["status"] == "native":
        out.append("program: compiles whole to one native binary (`flint run` runs it natively). Nothing to rewrite.")
        return "\n".join(out) + "\n"
    if w.get("recipe"):
        out.append(f"program: hybrid, only because of: {w['why']} [{w['key']}]")
        out.append(f"   fix: {w['recipe']}")
    elif w["libraries"]:
        out.append(f"program: hybrid (imports {', '.join(w['libraries'])}): each function compiles on its own when "
                   "library values stay out of it.")
    else:
        out.append(f"program: hybrid ({w['why']})")
    if not r["items"]:
        out.append("hot code: none. Nothing that stayed in CPython costs measurable time; leave the program as it is.")
    for i, it in enumerate(r["items"], 1):
        out.append(f"{i}. {it['location']} {it['unit']}: {it['seconds']:.3f}s ({100 * it['share']:.0f}%)")
        for x in it["reasons"]:
            out.append(f"   why: {x['reason']} [{x['key']}]")
            out.append(f"   fix: {x['recipe']}")
    if r["cold"]:
        out.append(f"cold, skipped: {r['cold']} more ({r['cold_s']:.3f}s together).")
    if r["items"] or w.get("recipe"):
        out.append("Apply the fixes to these spots only, keep the output byte-identical (run before and after and "
                   "compare), then rerun `flint advise` to check.")
    return "\n".join(out) + "\n"


def parse(argv):
    opts = {"json": False, "out": None}
    i = 0
    while i < len(argv) and argv[i].startswith("-"):
        if argv[i] == "--json":
            opts["json"] = True
        elif argv[i] in ("-o", "--out") and i + 1 < len(argv):
            i += 1
            opts["out"] = argv[i]
        else:
            return None, None
        i += 1
    if i >= len(argv):
        return None, None
    return opts, argv[i:]


def main(argv):
    opts, prog = parse(argv)
    if opts is None:
        sys.stderr.write("usage: flint advise [--json] [-o FILE] app.py [args]\n")
        return 2
    import cProfile
    import json
    import pstats
    from flintlang import hybrid
    path = os.path.abspath(prog[0])
    try:
        with open(path, "rb") as f:
            tree = ast.parse(f.read(), filename=path)
    except (OSError, SyntaxError, ValueError):
        from flintlang import launch
        launch.run_plain(path, prog)  # CPython reports it as python3 would
        return 1
    whole = whole_program(path, tree)
    hybrid.EXPLAIN = True
    prof = cProfile.Profile()
    state = {}

    def done(h):
        prof.disable()
        state["h"], state["wall"] = h, perf_counter() - state["t0"]
    code = 0
    try:
        state["t0"] = perf_counter()
        prof.enable()
        hybrid.main(prog, done=done)
    except SystemExit as e:
        code = e.code
    finally:
        prof.disable()
        sys.stdout.flush()
        if "h" in state:
            stats = pstats.Stats(prof).stats
            items = collect(state["h"], path, tree, stats, whole["libraries"])
            hot = [x for x in items if x["share"] >= COLD_SHARE and x["seconds"] >= COLD_SECONDS][:TOP]
            cold = items[len(hot):]
            report = {"program": os.path.relpath(path) if not os.path.relpath(path).startswith("..") else path,
                      "args": prog[1:], "wall_s": round(state["wall"], 4),
                      "python_s": round(sum(x["seconds"] for x in items), 4),
                      "native_s": round(state["h"].native_time, 4), "whole": whole, "items": hot,
                      "cold": len(cold), "cold_s": round(sum(x["seconds"] for x in cold), 4)}
            if whole["status"] == "native":
                report["items"], report["cold"], report["cold_s"] = [], 0, 0.0
            text = json.dumps(report) + "\n" if opts["json"] else text_report(report)
            if opts["out"]:
                with open(opts["out"], "w") as f:
                    f.write(text)
            else:
                sys.stderr.write(text)
    return code
