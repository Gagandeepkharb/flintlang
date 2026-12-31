"""Loop outlining for hybrid mode: hot loops of a function that cannot compile as a whole.

For such a function, each outermost `for`/`while` loop that can be moved out without changing what the
program does becomes a synthetic top-level function, `__flint_<fn>_L<line>(inputs) -> outputs`, and the
loop is replaced by a call that rebinds the outputs. The synthetic functions then go through hybrid mode
like any other function: compiled for the argument types they get, or run in CPython.

A loop qualifies only when the move is exact (see `Outliner.qualifies`): no return/yield/global/del
inside, not inside a `try`, every input bound when the loop starts, and every output bound before the
loop too (so a loop that runs zero times leaves it as Python would). A function that defines a nested
scope (def, lambda, class) or declares nonlocal keeps all its loops: the nested scope can share the
function's variables as cells, which an outlined loop would see only as copies. Containers it mutates are caught
later by hybrid's mutation check, which keeps such a loop in CPython.

A program's own top-level loops (also inside `if __name__ == "__main__":`) are outlined the same way, with
the module's variables as inputs and outputs, under the stricter rules of `ModuleOutliner`: module
variables are globals that functions can read or rebind while the loop runs.
"""
import ast

FORBIDDEN = (ast.Return, ast.Yield, ast.YieldFrom, ast.Await, ast.Global, ast.Nonlocal, ast.Delete, ast.NamedExpr,
             ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef, ast.Try, ast.With, ast.Import,
             ast.ImportFrom)
if hasattr(ast, "TryStar"):
    FORBIDDEN = FORBIDDEN + (ast.TryStar,)
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
DYNAMIC = {"locals", "vars", "exec", "eval", "globals", "dir", "super"}


def stored(node):
    """Names a statement or expression binds in the current scope (not inside comprehensions)."""
    out = set()

    def walk(n):
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            for g in n.generators:
                walk(g.iter)
            return
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        for c in ast.iter_child_nodes(n):
            walk(c)
    walk(node)
    return out


COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def loaded(node):
    """Names a statement or expression reads from its scope when it runs: not a comprehension's own
    variables inside it, a lambda's parameters inside the lambda, or anything in the body of a def."""
    out = set()

    def walk(n, hidden):
        if isinstance(n, COMPREHENSIONS):
            for g in n.generators:
                walk(g.iter, hidden)
                hidden = hidden | targets(g.target)
                for c in g.ifs:
                    walk(c, hidden)
            for part in (n.key, n.value) if isinstance(n, ast.DictComp) else (n.elt,):
                walk(part, hidden)
            return
        if isinstance(n, ast.Lambda):
            a = n.args
            for d in a.defaults + [d for d in a.kw_defaults if d is not None]:
                walk(d, hidden)
            walk(n.body, hidden | {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg]
                                   if x is not None})
            return
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):  # the body runs later, when it is called
            a = n.args
            for x in n.decorator_list + a.defaults + [n.returns] + [x.annotation for x in
                     a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg] if x is not None]:
                if x is not None:
                    walk(x, hidden)
            for d in a.kw_defaults:
                if d is not None:
                    walk(d, hidden)
            return
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in hidden:
            out.add(n.id)
        for c in ast.iter_child_nodes(n):
            walk(c, hidden)
    walk(node, frozenset())
    return out


def targets(t):
    return {n.id for n in ast.walk(t) if isinstance(n, ast.Name)}


def definitely_assigned(stmts, bound):
    """Names certainly bound after running `stmts`, given those bound before."""
    bound = set(bound)
    for s in stmts:
        if isinstance(s, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            if not isinstance(s, ast.AnnAssign) or s.value is not None:
                for t in (s.targets if isinstance(s, ast.Assign) else [s.target]):
                    bound |= targets(t) if isinstance(t, (ast.Name, ast.Tuple, ast.List)) else set()
        elif isinstance(s, ast.If):
            bound |= definitely_assigned(s.body, bound) & definitely_assigned(s.orelse, bound)
        elif isinstance(s, ast.With):
            for item in s.items:
                if item.optional_vars is not None:
                    bound |= targets(item.optional_vars)
            bound = definitely_assigned(s.body, bound)
        elif isinstance(s, (ast.Import, ast.ImportFrom)):
            bound |= {(a.asname or a.name).split(".")[0] for a in s.names}
        elif isinstance(s, (ast.FunctionDef, ast.ClassDef)):
            bound.add(s.name)
        elif isinstance(s, ast.Try):
            # Reaching the end: the body (then else) ran to completion, or a handler did.
            done = definitely_assigned(s.body + s.orelse, bound)
            for h in s.handlers:
                done &= definitely_assigned(h.body, bound | ({h.name} if h.name else set())) - {h.name}
            bound = definitely_assigned(s.finalbody, done)
        elif isinstance(s, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
            break
        # loops (may run zero times) and try (may stop anywhere) bind nothing for certain
    return bound


def maybe_read(stmts, names, bound=frozenset()):
    """Which of `names` running `stmts` may read before certainly assigning them."""
    found, bound = set(), set(bound)
    for s in stmts:
        if isinstance(s, ast.If):
            found |= (loaded(s.test) & names) - bound
            found |= maybe_read(s.body, names, bound) | maybe_read(s.orelse, names, bound)
        elif isinstance(s, (ast.For, ast.AsyncFor)):
            found |= (loaded(s.iter) & names) - bound
            found |= maybe_read(s.body, names, bound | targets(s.target)) | maybe_read(s.orelse, names, bound)
        elif isinstance(s, ast.While):
            found |= (loaded(s.test) & names) - bound
            found |= maybe_read(s.body, names, bound) | maybe_read(s.orelse, names, bound)
        else:
            reads = loaded(s)
            if isinstance(s, ast.AugAssign):
                reads |= targets(s.target)
            found |= (reads & names) - bound
        bound = definitely_assigned([s], bound)
        if isinstance(s, (ast.Return, ast.Raise)):
            break
    return found


class Outliner:
    def __init__(self, fn):
        self.fn = fn
        args = fn.args
        self.params = {a.arg for a in args.posonlyargs + args.args + args.kwonlyargs}
        self.params |= {a.arg for a in (args.vararg, args.kwarg) if a is not None}
        self.locals = self.params | stored(fn)
        for n in ast.walk(fn):
            if isinstance(n, (ast.Global, ast.Nonlocal)):
                self.locals -= set(n.names)
        self.declared = {name for n in ast.walk(fn) if isinstance(n, (ast.Global, ast.Nonlocal)) for name in n.names}
        self.dynamic = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in DYNAMIC
                           for n in ast.walk(fn))
        # Nested scopes may read or rebind this function's variables through cells (and nonlocal means
        # this function is itself nested): an outlined loop would get copies instead, or miss the names.
        self.cells = any(isinstance(n, SCOPES + (ast.Nonlocal,)) for n in ast.walk(fn) if n is not fn)
        self.loops = []  # (synthetic FunctionDef, call statement, loop node)

    def run(self):
        """Rewrites self.fn in place; returns the synthetic functions to add to the module."""
        if not self.dynamic and not self.cells:
            self.block(self.fn.body, set(self.params), [])
        return self.loops

    def block(self, stmts, bound, after):
        """Outlines loops in `stmts`; `after` is what may run later (statement lists), for liveness."""
        for i, s in enumerate(stmts):
            rest = [stmts[i + 1:]] + after
            if isinstance(s, (ast.For, ast.While)):
                call = self.outline(s, bound, rest)
                if call is not None:
                    stmts[i] = call
                else:
                    inner_after = [[s]] + rest  # the next iteration runs after the body
                    body_bound = bound | (targets(s.target) if isinstance(s, ast.For) else set())
                    self.block(s.body, body_bound, inner_after)
            elif isinstance(s, ast.If):
                self.block(s.body, bound, rest)
                self.block(s.orelse, bound, rest)
            bound = definitely_assigned([s], bound)

    def forbidden(self, node):
        """Whether `node`, inside a loop, keeps the loop where it is."""
        return isinstance(node, FORBIDDEN)

    def qualifies(self, loop, bound, after):
        """(inputs, outputs) if moving `loop` into its own function changes nothing, else None."""
        for n in ast.walk(loop):
            if self.forbidden(n):
                return None
        assigned = stored(loop) & self.locals
        if assigned & self.declared:
            return None
        inputs = maybe_read([loop], self.locals) | (loaded(loop) & self.locals - assigned)
        inputs &= self.locals
        if not inputs <= bound:
            return None
        live = set()
        for stmts in after:
            live |= maybe_read(stmts, assigned)
        outputs = assigned & live
        if not outputs <= bound:
            return None
        # The loop may run zero times or never take the branch that assigns an output, so the
        # output's value from before the loop has to go in too.
        inputs |= outputs
        return sorted(inputs), sorted(outputs)

    def outline(self, loop, bound, after):
        q = self.qualifies(loop, bound, after)
        if q is None:
            return None
        inputs, outputs = q
        name = f"__flint_{self.fn.name}_L{loop.lineno}"
        body = [loop]
        if outputs:
            ret = ast.Return(value=ast.Tuple(elts=[ast.Name(id=o, ctx=ast.Load()) for o in outputs], ctx=ast.Load()))
            body.append(ast.copy_location(ret, loop))
        extra = {"type_params": []} if "type_params" in ast.FunctionDef._fields else {}
        fn = ast.FunctionDef(name=name, args=ast.arguments(posonlyargs=[], args=[ast.arg(arg=a) for a in inputs],
                                                           vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None,
                                                           defaults=[]),
                             body=body, decorator_list=[], returns=None, **extra)
        ast.copy_location(fn, loop)
        call = ast.Call(func=ast.Name(id=name, ctx=ast.Load()), args=[ast.Name(id=a, ctx=ast.Load()) for a in inputs],
                        keywords=[])
        if outputs:
            target = ast.Tuple(elts=[ast.Name(id=o, ctx=ast.Store()) for o in outputs], ctx=ast.Store())
            stmt = ast.Assign(targets=[target], value=call)
        else:
            stmt = ast.Expr(value=call)
        ast.copy_location(stmt, loop)
        ast.fix_missing_locations(fn)
        ast.fix_missing_locations(stmt)
        self.loops.append((fn, stmt, loop))
        return stmt


def outline(fn):
    """Rewrites FunctionDef `fn` in place; returns [(synthetic FunctionDef, loop line)]."""
    return [(f, loop.lineno) for f, _, loop in Outliner(fn).run()]


CONSUMERS = {"sum", "any", "all", "min", "max", "sorted", "list", "tuple", "set", "frozenset", "dict"}


def free_names(scope):
    """The names a function, lambda, class body or comprehension reads or rebinds from outside itself."""
    if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        a = scope.args
        local = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg] if x is not None}
        body = scope.body if isinstance(scope.body, list) else [scope.body]
    elif isinstance(scope, ast.ClassDef):
        local, body = set(), scope.body
    else:  # a comprehension
        local, body = set(), [scope]
    inner, nested, declared = [], [], set()
    todo = list(body) if not isinstance(scope, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)) else \
        list(ast.iter_child_nodes(scope))
    while todo:
        n = todo.pop()
        if isinstance(n, SCOPES + (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            nested.append(n)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                local.add(n.name)
            continue
        if isinstance(n, (ast.Global, ast.Nonlocal)):
            declared |= set(n.names)
        if isinstance(n, ast.comprehension):
            local |= targets(n.target)
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            local.add(n.id)
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            local |= {(x.asname or x.name).split(".")[0] for x in n.names}
        inner.append(n)
        todo += list(ast.iter_child_nodes(n))
    local -= declared
    free = {n.id for n in inner if isinstance(n, ast.Name) and n.id not in local} | declared
    for n in nested:
        # A class body's names are not visible to the functions inside it.
        free |= free_names(n) - (set() if isinstance(scope, ast.ClassDef) else local)
    return free


def module_scope(stmts):
    """The statements and expressions that run in the module's own scope: everything but the bodies of
    functions, lambdas and classes (whose decorators, defaults and bases do run there)."""
    out = []
    todo = list(stmts)
    while todo:
        n = todo.pop()
        out.append(n)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            todo += n.decorator_list + n.args.defaults + [d for d in n.args.kw_defaults if d is not None]
        elif isinstance(n, ast.ClassDef):
            todo += n.decorator_list + n.bases + [k.value for k in n.keywords]
        elif isinstance(n, ast.Lambda):
            todo += n.args.defaults + [d for d in n.args.kw_defaults if d is not None]
        else:
            todo += list(ast.iter_child_nodes(n))
    return out


class ModuleOutliner(Outliner):
    """Loops at the top level of a program, and in its top-level ifs (`if __name__ == "__main__":`).

    The module's variables are globals, which other code can see while the loop runs, so on top of the rules for
    a function's loops: no function, lambda, class or generator expression outside the loop reads a name the
    loop assigns as a global (called mid-loop, it would see the old value); no name the loop reads or assigns is
    declared global anywhere (a function could rebind it mid-loop); the loop rebinds no import, def or class;
    the program never reaches its globals dynamically (globals(), vars(), sys.modules, a __dict__); every
    variable it assigns is an output, so it must be bound before the loop; a loop may read the stdin only if
    nothing else in the program does and it runs once. Inside the loop, a lambda may only be the key= of
    sorted(), min(), max() or .sort(), and a generator expression only the argument of a builtin that uses it up
    (sum(), any(), "".join(), ...): nothing that could run after the loop, seeing its variables.
    """

    def __init__(self, tree):
        self.fn = type("Module", (), {"name": "module", "body": tree.body})
        self.params = set()
        scope = module_scope(tree.body)
        self.defined = {n.name for n in scope if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        self.defined |= {(a.asname or a.name).split(".")[0] for n in scope
                         if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        own = {id(t) for n in scope if isinstance(n, ast.comprehension) for t in ast.walk(n.target)}
        stores = {n.id for n in scope if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))
                  and id(n) not in own}  # a comprehension's variables are its own
        self.locals = stores - self.defined
        self.global_names = {name for n in ast.walk(tree) if isinstance(n, ast.Global) for name in n.names}
        # Functions, lambdas, classes and generator expressions run later, and read module variables then.
        self.scopes = [n for n in scope if isinstance(n, SCOPES + (ast.GeneratorExp,))]
        self.declared = self.global_names
        self.immediate = set()  # lambdas and generator expressions that a builtin uses up on the spot
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and self.consumes(n):
                self.immediate |= {id(a) for a in n.args if isinstance(a, ast.GeneratorExp)}
                self.immediate |= {id(k.value) for k in n.keywords if k.arg == "key" and isinstance(k.value, ast.Lambda)}
        self.dynamic = any(isinstance(n, ast.Name) and n.id in DYNAMIC or
                           isinstance(n, ast.Attribute) and n.attr in ("modules", "__dict__") for n in ast.walk(tree))
        self.cells = False
        self.stdin = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "stdin" or
                      isinstance(n, ast.Name) and n.id in ("input", "stdin")]
        # Loops inside other loops (which then stayed in Python) may run many times.
        self.nested = {id(n) for s in ast.walk(tree) if isinstance(s, (ast.For, ast.While))
                       for n in ast.walk(s) if n is not s and isinstance(n, (ast.For, ast.While))}
        self.loops = []

    def consumes(self, call):
        """A call of a builtin that uses up a generator argument and its key= function before returning."""
        f = call.func
        if isinstance(f, ast.Attribute):
            return f.attr in ("join", "sort")
        return isinstance(f, ast.Name) and f.id in CONSUMERS and f.id not in self.locals | self.defined

    def forbidden(self, node):
        if isinstance(node, (ast.Lambda, ast.GeneratorExp)):
            return id(node) not in self.immediate  # one that could be kept and run after the loop
        return super().forbidden(node)

    def qualifies(self, loop, bound, after):
        names = stored(loop)
        inside = {id(n) for n in ast.walk(loop)}
        if names & set().union(*[free_names(s) for s in self.scopes if id(s) not in inside | self.immediate]):
            return None  # code that may run while the loop runs reads what it assigns
        if names & self.defined or (names | loaded(loop)) & self.global_names:
            return None
        reads_stdin = [n for n in self.stdin if id(n) in inside]
        if reads_stdin and (len(reads_stdin) != len(self.stdin) or id(loop) in self.nested):
            return None
        q = super().qualifies(loop, bound, after)
        if q is None:
            return None
        # Every module variable the loop assigns goes back to the module, not only those read later: any
        # code can see the module's globals (a NameError's "Did you mean" suggestion, for one). So each
        # must be bound before the loop, or a loop that runs zero times would bind it.
        assigned = names & self.locals
        if not assigned <= bound:
            return None
        return sorted(set(q[0]) | assigned), sorted(assigned)


def outline_module(tree):
    """Rewrites Module `tree` in place (its loops become calls); returns [(synthetic FunctionDef, loop line)]."""
    return [(f, loop.lineno) for f, _, loop in ModuleOutliner(tree).run()]
