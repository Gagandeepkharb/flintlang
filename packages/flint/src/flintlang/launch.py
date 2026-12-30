"""The `flint` command. `flint run` of a program it has run before starts without importing the compiler.

The compiler remembers, per version of a source file, whether the program compiles whole (and where the
binary is) or runs hybrid (a "run memo", see compiler.run_memo). Finding that memo takes the compiler's
version hash, which means importing the compiler and hashing its sources: more than python3 needs to
start a small script. So this module keeps an index from what the memo depends on, read off stat() alone
(the program's path, mtime and size, the mtimes and sizes of Flint's own sources, the Python, FLINT_CXX
and PATH, which pick the C++ compiler) to the memo's path. With the memo known, a native program starts
straight away, and a hybrid one whose last run with the same arguments compiled nothing natively runs
in plain CPython, without even the hybrid runner's analysis ("plain" markers, written by hybrid.main).

Anything unexpected (no index entry, no memo, a binary gone) takes the compiler's own path, which is
always right; this one only skips work.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
CACHE = os.environ.get("FLINT_CACHE", os.path.join(os.path.expanduser("~"), ".cache", "flint"))
MEMO = MEMO_FOR = VERSION = None  # this run's memo path, for which program, and compiler.version_hash()
SOURCES = ("compiler.py", "hybrid.py", "outline.py", "unidata.py", "launch.py",
           os.path.join("runtime", "flint.h"), os.path.join("runtime", "flint_py.h"))


def _sha1(s):
    try:
        from _sha1 import sha1  # the builtin module: loads in microseconds, unlike OpenSSL's hashlib
    except ImportError:
        from hashlib import sha1
    return sha1(s.encode("utf-8", "surrogateescape")).hexdigest()[:16]


def _write(path, text):
    try:
        os.makedirs(CACHE, exist_ok=True)
        tmp = f"{path}.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        pass


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            return f.read()
    except OSError:
        return None


def index_key(path):
    """Everything compiler.run_memo(path) depends on, from stat() and the environment; None if unreadable."""
    try:
        st = os.stat(path)
        parts = [os.path.abspath(path), st.st_mtime_ns, st.st_size]
        for f in SOURCES:
            s = os.stat(os.path.join(HERE, f))
            parts += [f, s.st_mtime_ns, s.st_size]
    except OSError:
        return None
    parts += [sys.version, sys.executable, sys.platform, os.environ.get("FLINT_CXX", ""), os.environ.get("PATH", "")]
    return "\0".join(map(str, parts))


def plain_marker(memo, args):
    """The file whose presence says: this program, run with these arguments, compiled nothing natively last time."""
    return os.path.join(CACHE, "plain-" + _sha1(memo + "\0" + "\0".join(args)))


def main_module(path):
    """A fresh __main__ module for the program, as CPython makes for a script, installed in sys.modules."""
    mod = type(sys)("__main__")
    mod.__file__ = path
    mod.__builtins__ = __builtins__ if isinstance(__builtins__, dict) else __builtins__.__dict__
    sys.modules["__main__"] = mod
    return mod


def print_exception(e):
    """Prints an uncaught exception as python3 would: without the frames of Flint's own code (the hybrid
    runner, the wrappers of native functions), anywhere in the traceback or in chained exceptions."""
    import traceback
    te = traceback.TracebackException(type(e), e, e.__traceback__)
    todo, seen = [te], set()
    while todo:
        t = todo.pop()
        if t is None or id(t) in seen:
            continue
        seen.add(id(t))
        frames = []
        for f in t.stack:
            if os.path.abspath(f.filename).startswith(HERE + os.sep):
                continue
            if f.name.startswith("__flint_") and frames and frames[-1].filename == f.filename:
                # A loop outlined into its own function: one frame, the function's, at the loop's line.
                f.name = frames.pop().name
            frames.append(f)
        t.stack = traceback.StackSummary.from_list(frames)
        todo += [t.__cause__, t.__context__] + list(getattr(t, "exceptions", None) or [])
    sys.stderr.write("".join(te.format()))


def exec_main(make_code, mod):
    """Runs the program in `mod` as python3 runs a script, down to the exit status of an error: `make_code()`
    gives its code object, so a SyntaxError from compiling it is printed as Python prints one too."""
    try:
        exec(make_code(), mod.__dict__)
    except (SystemExit, KeyboardInterrupt):
        raise
    except BaseException as e:  # noqa: BLE001 - print it as Python would, without Flint's own frames
        print_exception(e)
        sys.exit(1)
    finally:
        sys.stdout.flush()


def run_plain(path, argv):
    """The program in plain CPython, in this interpreter: what python3 path args would do."""
    with open(path, "rb") as f:
        src = f.read()
    mod = main_module(path)
    sys.argv = list(argv)
    sys.path.insert(0, os.path.dirname(path))
    exec_main(lambda: compile(src, path, "exec", dont_inherit=True), mod)


def fast_run(argv):
    """Starts `flint run` from remembered decisions and returns True, or returns False to take the compiler's path."""
    path = argv[1]
    key = index_key(path)
    if key is None:
        return False
    index = os.path.join(CACHE, "launch-" + _sha1(key))
    entry = _read(index)
    lines = (entry or "").split("\n")
    if len(lines) != 3 or lines[0] != key:  # first run, or a hash collision
        from flintlang import compiler
        _write(index, "\n".join([key, compiler.run_memo(path), compiler.version_hash()]))
        return False
    global MEMO, MEMO_FOR, VERSION
    memo = lines[1]
    known = _read(memo)
    if known is None:
        return False
    how, _, what = known.partition("\t")
    py = os.environ.get("FLINT_PYTHON", sys.executable)
    if how == "native" and os.path.exists(what):
        # As compiler.main: if the native run meets something only CPython does exactly, it starts over in CPython.
        os.environ["FLINT_RERUN"] = f"{py}\n{os.path.abspath(path)}\n{SRC}"
        os.execv(what, [what] + argv[2:])
    if how != "hybrid" or os.path.realpath(py) != os.path.realpath(sys.executable):
        return False
    MEMO, MEMO_FOR, VERSION = memo, os.path.abspath(path), lines[2]
    report = os.environ.get("FLINT_REPORT") == "1"
    if report:
        sys.stderr.write(f"flint: whole program stays hybrid ({what})\n")
    path = os.path.abspath(path)  # CPython runs a script under its absolute path (tracebacks, __file__)
    if not report and not os.environ.get("FLINT_REPORT_JSON") and os.path.exists(plain_marker(memo, argv[2:])):
        run_plain(path, [argv[1]] + argv[2:])
    else:
        from flintlang.hybrid import main as hybrid_main
        hybrid_main([argv[1]] + argv[2:])
    return True


def main(argv):
    if len(argv) >= 2 and argv[0] == "run" and fast_run(argv):
        return 0
    from flintlang import compiler
    return compiler.main(argv)


def cli():
    sys.exit(main(sys.argv[1:]))
