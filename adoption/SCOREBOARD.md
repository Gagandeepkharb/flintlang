# Scoreboard: Flint on the Python agents actually write

Flint's claim is zero code changes, so the number that matters is how it does on code nobody wrote for it.
This corpus is 60 everyday prompts (the 20 from [RESULTS.md](RESULTS.md) plus 40 more: text processing with
real-world non-ASCII data, data wrangling with classes and dataclasses, simulations, parsers, graph search,
games, CLI tools, algorithms). Each prompt went to `claude -p` (Sonnet, Claude Code 2.1.311) in a fresh temp
directory holding seeded fixtures, with **nothing installed**: no Flint plugin, no CLAUDE.md, `flint` not on
PATH. The prompts never mention Flint, Python or speed. What came back is kept in [corpus/](corpus), one
directory per prompt: the prompt, the program, the fixtures, and the commands the agent ran it with.

`make scoreboard` replays every program under python3 and under `flint run` (no model calls) and rewrites the
tables below, so they can be rerun after each compiler change. Per program it records:

- **mode**: the whole program compiled and ran natively, or compiled but restarted in CPython (an int past
  64 bits, non-ASCII input), or ran hybrid (CPython, with loop-heavy functions and loops compiled natively).
- **why not**: the compiler's reason for keeping the program hybrid, and for each loop-bearing function
  that stayed in CPython, its reason (from `FLINT_REPORT_JSON`).
- **identical**: stdout, exit status and every file the run writes, compared byte for byte with python3,
  on the agent's fixtures and on fixtures 10x bigger. Programs whose python3 output changes from run to run
  (timings, unseeded randomness) are compared with numbers masked.
- **time**: python3 against `flint run` with its compiled code cached, on the 10x fixtures where the task's
  fixtures scale.

The corpus cost $3.92 in model calls (58 Python programs; for `primes` and `collatz` Sonnet wrote C).

## Results

<!-- scoreboard:start -->
Measured 2026-12-30: Flint `5250c1d-dirty`, Python 3.13.18, 57 programs (not measured: collatz (wrote cc, not Python); http (a server that runs until it is stopped: nothing to replay); primes (wrote cc, not Python)).

| | |
|---|---|
| whole program runs natively | **5/57 (9%)** |
| compiles whole, but the run restarts in CPython | 1/57 (2%) |
| hybrid (CPython plus native functions and loops) | 51/57 (89%) |
| loop-bearing functions that run natively (a module body with loops counts as one) | **18/119 (15%)** |
| loops outlined from hybrid functions that run natively | 5/42 (12%) |
| output identical to python3 | **57/57 (100%)** |
| speedup over python3, median / geomean | **0.99x / 1.12x** |
| programs with non-ASCII text in their input | 15: 0 native, 0 restarted in CPython for it, 15 hybrid |

Speedup is python3 time / `flint run` time with the compiled code already cached, over the recorded commands, on fixtures 10x the size the agent saw where the task's fixtures scale (the rest run as the agent ran them). Programs whose output differs are left out.

| programs | count | median | geomean |
|---|---:|---:|---:|
| all | 56 | 0.99x | 1.12x |
| compiles whole | 6 | 2.12x | 1.93x |
| hybrid | 50 | 0.98x | 1.05x |
| python3 takes 0.5 s or more | 14 | 1.03x | 1.51x |
| python3 takes under 0.5 s (startup-bound) | 42 | 0.97x | 1.02x |

### What keeps programs from compiling whole

A program can have several blockers; the compiler reports only the first one it meets, so the counts below the library row are lower bounds.

| blocker | programs | examples |
|---|---:|---|
| imports a library that runs in CPython | 42 | backtest, bank, blackjack, calc, connect4, contacts, csv, customers ... |
| `__file__` / `__doc__` module globals | 11 | csv, customers, du, expenses, flights, photos, roman, sorts ... |
| open() keyword arguments (encoding=, newline=, errors=) | 8 | cipher, contacts, friends, logs, meetings, payroll, slugs, tour |
| library values inside compiled code (results of re, json, csv, ...) | 7 | bank, dice, events, grades, lcs, library, links |
| `*` unpacking in calls (`zip(*rows)`, `main(*sys.argv[1:])`) | 5 | connect4, forest, life, matmul, orbits |
| `None` values / Optional | 3 | ladder, sudoku, toc |
| builtin types as values (argparse `type=float`, ...) | 3 | backtest, latency, ratelimit |
| lambdas outside `key=` / `map()` | 3 | invoices, maze, reconcile |
| nested functions / closures | 2 | blackjack, queens |
| class inheritance | 1 | jsonparse |
| decorators (`functools.lru_cache`, ...) | 1 | tictactoe |
| import inside a block (e.g. under `if __name__`) | 1 | poker |
| one variable holding different types | 1 | deps |
| other: bytes.join needs bytes | 1 | huffman |
| other: defaultdict factory must be int, float, str, list or set | 1 | reviews |
| other: next() of a list[int] is not in Flint v0 | 1 | monty |
| other: this runs before class Parser is defined | 1 | calc |

### Why functions stay in CPython in hybrid programs

Each loop-bearing function of a hybrid program, by the reason it did not run natively (outlined loops are not counted here).

| reason | programs | functions | example |
|---|---:|---:|---|
| reads a module-level container or library object | 11 | 14 | calc: reads global TOKEN (a Pattern); only int, float, str and bool globals, and tuple |
| library values inside compiled code (results of re, json, csv, ...) | 10 | 13 | calc: try in a program that calls Python libraries is not in Flint v0 |
| argument is a library object (argparse Namespace, Random, Path, ndarray, ...) | 9 | 12 | bank: argument 7 is a Random |
| argument is a Counter / defaultdict / deque | 8 | 9 | customers: argument 1 is a Counter |
| nested functions / closures | 5 | 9 | blackjack: nested functions are not in Flint v0 |
| builtin types as values (argparse `type=float`, ...) | 5 | 5 | backtest: name float is not defined |
| mutates a list/dict it was given | 3 | 4 | connect4: drop() changes a container it was given |
| native calls too quick to pay for the hybrid wrapper (timed, then run in Python) | 3 | 4 | connect4: a native call costs more than it saves (8.0 us native, 1.5 us in Python) |
| empty container argument (element type unknown) | 3 | 3 | flights: argument 2 is an empty dict |
| module-level loops that cannot be moved out (read by functions, the stdin read twice, ...) | 3 | 3 | contacts: a module-level loop that cannot be moved out of the module body |
| open() keyword arguments (encoding=, newline=, errors=) | 3 | 3 | logs: open(errors=...) is not in Flint v0 |
| class methods (hybrid mode compiles top-level functions only) | 2 | 7 | calc: a class method: hybrid mode compiles top-level functions only |
| `*` unpacking in calls (`zip(*rows)`, `main(*sys.argv[1:])`) | 2 | 2 | connect4: *args unpacking is not in Flint v0 |
| falls back at run time | 2 | 2 | forest: falls back at run time (wrong number of arguments) |
| generators (`yield`, `yield from`) | 2 | 2 | logs: YieldFrom expressions are not in Flint v0 |
| decorators (`functools.lru_cache`, ...) | 1 | 1 | tictactoe: value() is decorated |
| functions passed as values | 1 | 1 | connect4: argument 1 is a function |
| lambdas outside `key=` / `map()` | 1 | 1 | maze: lambda is only allowed as key= or as the function given to map() |
| other: Slice expressions are not in Flint v0 | 1 | 1 | orbits: Slice expressions are not in Flint v0 |
| other: bytes.join needs bytes | 1 | 1 | huffman: bytes.join needs bytes |
| other: cannot loop over a int | 1 | 1 | todo: cannot loop over a int |
| other: iter() with 2 arguments is not in Flint v0 | 1 | 1 | photos: iter() with 2 arguments is not in Flint v0 |
| other: next() of a list[int] is not in Flint v0 | 1 | 1 | monty: next() of a list[int] is not in Flint v0 |

### Libraries the programs import

`csv` 12, `pathlib` 11, `argparse` 10, `re` 10, `os` 7, `random` 5, `datetime` 4, `decimal` 4, `json` 4, `numpy` 3, `unicodedata` 3, `fractions` 2, `hashlib` 2, `itertools` 2, `time` 2, `functools` 1, `shlex` 1, `struct` 1, `urllib` 1.

### Every program

| program | mode | first blocker | functions native | identical | python3 | flint | speedup |
|---|---|---|---:|---|---:|---:|---:|
| anagrams | native |  | 1/1 | yes | 0.47s (x10) | 0.23s | 2.04x |
| backtest | hybrid | name float is not defined | 0/1 | yes | 0.03s (x10) | 0.03s | 0.90x |
| bank | hybrid | a Python value meets a Flint float | 0/1 | yes | 0.10s | 0.11s | 0.97x |
| blackjack | hybrid | nested functions are not in Flint v0 | 0/1 | yes | 1.25s | 1.43s | 0.87x |
| calc | hybrid | this runs before class Parser is defined | 0/4 | yes | 18.57s (x10) | 18.62s | 1.00x |
| cipher | hybrid | open(encoding=...) is not in Flint v0 | 1/2 | yes | 0.29s (x10) | 0.16s | 1.83x |
| coins | native |  | 1/1 | yes | 0.02s | 0.03s | 0.86x |
| connect4 | hybrid | *args unpacking is not in Flint v0 | 1/8 | yes | 1.14s | 1.11s | 1.02x |
| contacts | hybrid | open(newline=...) is not in Flint v0 | 1/2 | yes | 0.03s (x10) | 0.03s | 0.95x |
| csv | hybrid | name __file__ is not defined | 0/1 | yes | 0.12s (x10) | 0.12s | 0.95x |
| customers | hybrid | name __file__ is not defined | 0/1 | yes | 0.30s (x10) | 0.31s | 0.98x |
| deps | hybrid | type mismatch: int vs str | 1/2 | yes | 0.01s | 0.02s | 0.78x |
| dice | hybrid | sorted() of a Python value is not in Flint v0 | 0/1 | yes | 0.03s | 0.03s | 0.94x |
| du | hybrid | name __doc__ is not defined | 0/4 | yes | 0.09s (x10) | 0.08s | 1.06x |
| epidemic | hybrid | imports numpy | 0/1 | yes | 0.31s | 0.31s | 1.01x |
| events | hybrid | a Python value meets a Flint str | 0/1 | yes | 0.24s (x10) | 0.25s | 0.97x |
| expenses | hybrid | name __file__ is not defined | 0/2 | yes | 0.13s | 0.15s | 0.88x |
| flights | hybrid | name __file__ is not defined | 0/2 | yes | 0.04s (x10) | 0.05s | 0.93x |
| forest | hybrid | *args unpacking is not in Flint v0 | 0/1 | yes | 0.02s | 0.02s | 0.91x |
| friends | hybrid | open(encoding=...) is not in Flint v0 | 0/1 | yes | 0.02s (x10) | 0.03s | 0.93x |
| grades | hybrid | a Python value meets a Flint str | 0/2 | yes | 0.04s (x10) | 0.05s | 0.94x |
| huffman | hybrid | bytes.join needs bytes | 0/4 | yes | 3.80s (x10) | 3.80s | 1.00x |
| invoices | hybrid | lambda is only allowed as key= or as the function given to map() | 0/1 | yes | 0.97s (x10) | 1.03s | 0.95x |
| islands | native |  | 2/2 | yes | 0.05s | 0.02s | 2.21x |
| jsonparse | hybrid | class inheritance is not in Flint v0 | 0/6 | yes | 0.40s (x10) | 0.39s | 1.02x |
| ladder | hybrid | type mismatch: none vs str | 1/1 | yes | 0.03s | 0.04s | 0.79x |
| latency | hybrid | name int is not defined | 0/1 | yes | 1.05s (x10) | 1.11s | 0.95x |
| lcs | hybrid | cannot unpack a py | 2/3 | yes | 18.71s | 1.29s | 14.49x |
| library | hybrid | a Python value meets a Flint str | 0/1 | yes | 0.47s (x10) | 0.47s | 1.00x |
| life | hybrid | *args unpacking is not in Flint v0 | 0/1 | yes | 0.11s | 0.06s | 1.77x |
| links | hybrid | sorted() of a Python value is not in Flint v0 | 0/1 | yes | 0.02s | 0.03s | 0.91x |
| logs | hybrid | open(errors=...) is not in Flint v0 | 0/2 | yes | 0.39s (x10) | 0.38s | 1.04x |
| matmul | hybrid | *args unpacking is not in Flint v0 | 1/3 | yes | 0.46s | 0.47s | 0.97x |
| maze | hybrid | lambda is only allowed as key= or as the function given to map() | 0/1 | yes | 0.02s | 0.02s | 0.92x |
| median | native |  | 1/1 | yes | 0.74s (x10) | 0.19s | 3.85x |
| meetings | hybrid | open(encoding=...) is not in Flint v0 | 0/1 | yes | 0.02s | 0.02s | 0.94x |
| monty | hybrid | next() of a list[int] is not in Flint v0 | 0/2 | yes | 0.77s | 0.75s | 1.04x |
| orbits | hybrid | *args unpacking is not in Flint v0 | 1/2 | yes | 1.63s | 1.60s | 1.02x |
| payroll | hybrid | open(encoding=...) is not in Flint v0 | 0/1 | yes | 0.47s (x10) | 0.46s | 1.03x |
| photos | hybrid | name __doc__ is not defined | 0/4 | yes | 0.02s | 0.02s | 1.01x |
| poker | hybrid | name os is not defined | 0/3 | yes | 0.71s (x10) | 0.68s | 1.04x |
| queens | hybrid | nested functions are not in Flint v0 | 0/3 | yes | 0.17s | 0.17s | 0.99x |
| ratelimit | hybrid | name float is not defined | 0/1 | yes | 0.33s (x10) | 0.32s | 1.05x |
| reconcile | hybrid | map() takes int, float, str, a lambda or a top-level def | 1/3 | yes | 0.03s (x10) | 0.03s | 0.94x |
| reviews | hybrid | defaultdict factory must be int, float, str, list or set | 0/1 | yes | 0.29s (x10) | 0.29s | 1.00x |
| roman | hybrid | name __file__ is not defined | 0/2 | yes | 0.74s (x10) | 0.70s | 1.06x |
| slugs | hybrid | open(encoding=...) is not in Flint v0 | 0/2 | yes | 0.22s (x10) | 0.23s | 0.96x |
| sorts | hybrid | name __file__ is not defined | 1/5 | yes | 13.14s (x10) | 10.26s | 1.28x |
| spell | native |  | 2/2 | yes | 12.40s | 2.58s | 4.80x |
| stairs | native, reran in CPython | restarts: an int outgrew 64 bits | 0/1 | yes | 0.01s | 0.02s | 0.73x |
| sudoku | hybrid | type mismatch: none vs int | 0/3 | yes | 0.34s (x10) | 0.34s | 1.00x |
| tictactoe | hybrid | the only decorator is @export (from js import export) | 0/4 | yes | 0.32s | 0.32s | 0.99x |
| toc | hybrid | a Python value meets a Flint none | 0/2 | yes | 0.06s (x10) | 0.07s | 0.94x |
| todo | hybrid | name __file__ is not defined | 0/2 | yes | 0.16s | 0.17s | 0.92x |
| tour | hybrid | open(encoding=...) is not in Flint v0 | 0/5 | yes | 6.45s | 6.22s |  |
| wc | hybrid | name __file__ is not defined | 0/1 | yes | 0.10s (x10) | 0.10s | 0.99x |
| words | hybrid | name __doc__ is not defined | 0/1 | yes | 0.40s (x10) | 0.40s | 0.99x |
<!-- scoreboard:end -->

## What to attack first

Ranked by how many of the 57 programs each limit keeps from running natively.

1. **Library imports (42 programs).** Any import outside `sys`, `math`, `heapq`, `bisect`, `collections`,
   `string` and `dataclasses` sends the whole program to hybrid mode. The imports are mundane: `csv` 12,
   `pathlib` 11, `argparse` 10, `re` 10, `os` 7, `random` 5. Native `csv` reading, `argparse`, `os.path` /
   `pathlib` basics and `random` would cover most of them; without that, whole-program native stays near 10%
   however good the core language gets.
2. **What the loops at module level touch (22 programs).** Top-level loops are now outlined like a
   function's loops (19 of the 22 programs get at least one outlined; the other 3 have loops that functions
   read mid-loop or that sit in a `with`), but only `deps` and `ladder` get one native: the rest pass a
   `Counter` / `defaultdict` (8 programs), a library object (`Random`, `Namespace`, `Path`, a numpy array)
   or an empty container into the loop. Native `Counter` / `defaultdict` arguments are the next win here.
3. **Small, cheap language gaps**, each the first blocker in several programs: `__file__` / `__doc__` (11),
   `open(..., encoding="utf-8")` and `newline=` (7), `*` unpacking in calls such as `zip(*rows)` and
   `main(*sys.argv[1:])` (5), builtin types as values such as argparse's `type=float` (3 programs, 5 functions),
   lambdas outside `key=` (3), `None` values (3).
4. **Library values inside compiled functions (11 programs) and module-level containers or library objects
   read by a function (10).** Hybrid functions that call `re`, `csv` or `json`, or read a global dict or a
   compiled regex, stay in CPython. Letting hybrid functions call back into CPython for those values would
   free them.
5. **Arguments with no native type**: argparse `Namespace`, `random.Random`, `Path`, numpy arrays, empty
   lists, `Counter` / `defaultdict` / `deque` (8 programs between them).

Generators, nested functions, inheritance and decorators, the usual suspects, each block one or two programs.

**Speed.** The six programs that compile whole run a median 2.1x faster (up to 5x for `spell`); `lcs`, a
hybrid program with a hot native function, 14x. Hybrid mode went from a median 0.82x of python3 to 0.98x:
a run starts without importing the compiler when it is cached (launch.py), a run with the same arguments as
one whose native code saved less than hybrid's setup cost is plain CPython, wrappers of functions that keep
running in Python step aside, and native calls too quick to pay for the wrapper are timed against Python and
dropped (`connect4` 0.27x to 1.02x, `roman` 0.42x to 1.06x; `photos` 0.06x to 1.01x with #27). What is left
below 0.95x are programs that finish in 10-40 ms, where `flint run` still costs about 1-2 ms more than
python3 to start (`python -m flintlang`, the launcher's stat() calls), or a few ms for a hybrid run that keeps
a native loop (`deps` and `ladder`, 0.78x).

**Correctness.** All 57 programs print exactly what python3 prints, on the agent's fixtures and on the 10x
ones. The NameErrors from outlining a function with a nested function (#26) and the hidden internal errors
(#27, #28) are fixed. Programs that print their own timings (`sorts`) are compared with numbers masked.

**Non-ASCII text.** 15 programs read non-ASCII input (names like Zoë and Łukasz, French and German reviews,
cities like Zürich). None of them compiled whole, for other reasons first, so the CPython restart on
non-ASCII input never fired; non-ASCII text is the first blocker only for `slugs`, and keeps 2 hybrid
functions in CPython. Once the blockers above are gone, it becomes the next one for all 15.

## Caveats

- One model, one run per prompt. The programs are what Sonnet wrote on 30 Dec 2026; another run would give
  other programs.
- The compiler reports only its first error, so every count except the library row is a lower bound.
- "Functions" are loop-bearing top-level functions that were called, class methods and nested functions with
  loops, and a module body with loops counted as one.
- Timings are best of two runs on a laptop for both python3 and `flint run` (single runs on the 10x fixtures). Programs under 0.5 s are dominated by
  interpreter startup; the table splits them out.
- `http` (a server) is not replayed. `todo`'s demo commands were not recoverable from the agent's run, so its
  runs.json was written by hand; `tour` runs a fixed-time search and is replayed with a 5 s budget instead of
  60 s, and has no speedup to measure.

## Reproduce

```bash
make scoreboard                                  # re-measure the saved corpus: no model calls
python3 adoption/corpus.py table                 # print the tables from scoreboard.json
python3 adoption/corpus.py generate --tasks name # regenerate one program (model call, ~$0.07)
```
