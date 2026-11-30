"""Safe expression mini-language for Mesh Studio designs.

The expression engine is the core of the advanced shape creator: users type
math like ``8 + 3*sin(3*theta) + 1.5*cos(7*theta)`` and it becomes a shape.
It NEVER uses eval — a tiny tokenizer + recursive-descent parser + tree-walking
evaluator, with the grammar documented below. The TypeScript mirror in
web/src/lib/geometry/expr.ts implements the identical grammar, identical
limits, and identical error strings.

Grammar (identical in both implementations):

    expr   := term (('+' | '-') term)*
    term   := factor (('*' | '/') factor)*
    factor := unary ('^' factor)?
    unary  := '-' unary | primary
    primary := NUMBER | IDENT '(' expr (',' expr)* ')' | IDENT | '(' expr ')'

Variables:  theta (radians, 0..2*pi, section angle), u (height fraction 0..1),
            t (turn number), z (height in mm)
Constants:  pi, tau, e
Functions:  sin cos tan asin acos atan atan2 abs sqrt exp ln log10 pow min max
            floor ceil round sign mod hypot clamp

Hard limits (validated at parse time, before any evaluation):
  - expression <= 512 characters
  - <= 200 AST nodes
  - <= 24 function calls
  - nesting depth <= 32

All errors are structured, user-readable GeometryError messages — never
raw exceptions leaking to the client. The engine is pure: a deterministic
function of (expression, variables). No randomness, no time, no I/O.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Mapping, Sequence

from .shapes import GeometryError

MAX_CHARS = 512
MAX_NODES = 200
MAX_CALLS = 24
MAX_DEPTH = 32

_CONSTANTS: Mapping[str, float] = {
    "pi": math.pi,
    "tau": 2.0 * math.pi,
    "e": math.e,
}

_VARIABLES = {"theta", "u", "t", "z"}

# --- tokenizer ---------------------------------------------------------------


class _Token:
    __slots__ = ("kind", "value", "column")

    def __init__(self, kind: str, value: str, column: int):
        self.kind = kind  # "number" | "ident" | "op" | "eof"
        self.value = value
        self.column = column

    def __repr__(self):
        return f"<Token {self.kind} {self.value!r} col={self.column}>"


_OPERATORS = {"+", "-", "*", "/", "^", "(", ")", ","}


def _tokenize(source: str) -> List[_Token]:
    if len(source) > MAX_CHARS:
        raise GeometryError(f"expr: expression is too long ({len(source)} chars > {MAX_CHARS})")
    tokens: List[_Token] = []
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        if ch in " \t\r\n":
            i += 1
            continue
        column = i + 1  # 1-based column, for user-facing errors
        if ch.isdigit() or (ch == "." and i + 1 < n and source[i + 1].isdigit()):
            j = i
            while j < n and (source[j].isdigit() or source[j] == "."):
                j += 1
            # optional exponent
            if j < n and source[j] in "eE":
                k = j + 1
                if k < n and source[k] in "+-":
                    k += 1
                if k < n and source[k].isdigit():
                    j = k
                    while j < n and source[j].isdigit():
                        j += 1
            text = source[i:j]
            try:
                value = float(text)
            except ValueError:
                raise GeometryError(f"expr: invalid number '{text}' at column {column}")
            tokens.append(_Token("number", text, column))
            i = j
            continue
        if ch.isalpha() or ch == "_":
            j = i
            while j < n and (source[j].isalnum() or source[j] == "_"):
                j += 1
            tokens.append(_Token("ident", source[i:j], column))
            i = j
            continue
        if ch in _OPERATORS:
            tokens.append(_Token("op", ch, column))
            i += 1
            continue
        raise GeometryError(f"expr: unexpected character '{ch}' at column {column}")
    tokens.append(_Token("eof", "", n + 1))
    return tokens


# --- AST ---------------------------------------------------------------------
# AST nodes are plain dicts (same style as the rest of the geometry core):
#   {"kind": "number", "value": float}
#   {"kind": "ident", "name": str}
#   {"kind": "unary", "op": "-", "operand": node}
#   {"kind": "binary", "op": "+"|"-"|"*"|"/"|"^", "left": node, "right": node}
#   {"kind": "call", "name": str, "args": [node, ...]}


# --- parser ------------------------------------------------------------------


class _Parser:
    def __init__(self, tokens: List[_Token]):
        self.tokens = tokens
        self.pos = 0
        self.nodes = 0
        self.calls = 0
        self.depth = 0
        self.max_depth_seen = 0

    def _peek(self) -> _Token:
        return self.tokens[self.pos]

    def _next(self) -> _Token:
        tok = self.tokens[self.pos]
        if tok.kind != "eof":
            self.pos += 1
        return tok

    def _expect_op(self, op: str) -> _Token:
        tok = self._peek()
        if tok.kind == "eof":
            raise GeometryError(f"expr: expected '{op}', got end of expression at column {tok.column}")
        if tok.kind != "op" or tok.value != op:
            raise GeometryError(f"expr: expected '{op}' at column {tok.column}")
        return self._next()

    def _count(self):
        self.nodes += 1
        if self.nodes > MAX_NODES:
            raise GeometryError(f"expr: too many nodes ({self.nodes} > {MAX_NODES})")

    def _call(self):
        self.calls += 1
        if self.calls > MAX_CALLS:
            raise GeometryError(f"expr: too many function calls ({self.calls} > {MAX_CALLS})")

    def _enter(self):
        self.depth += 1
        self.max_depth_seen = max(self.max_depth_seen, self.depth)
        if self.depth > MAX_DEPTH:
            raise GeometryError(f"expr: nesting too deep ({self.depth} > {MAX_DEPTH})")

    def _leave(self):
        self.depth -= 1

    def parse_expr(self) -> Dict:
        node = self._parse_term()
        while True:
            tok = self._peek()
            if tok.kind == "op" and tok.value in ("+", "-"):
                self._next()
                self._enter()
                right = self._parse_term()
                self._leave()
                self._count()
                node = {"kind": "binary", "op": tok.value, "left": node, "right": right}
            else:
                return node

    def _parse_term(self) -> Dict:
        node = self._parse_factor()
        while True:
            tok = self._peek()
            if tok.kind == "op" and tok.value in ("*", "/"):
                self._next()
                self._enter()
                right = self._parse_factor()
                self._leave()
                self._count()
                node = {"kind": "binary", "op": tok.value, "left": node, "right": right}
            else:
                return node

    def _parse_factor(self) -> Dict:
        node = self._parse_unary()
        tok = self._peek()
        if tok.kind == "op" and tok.value == "^":
            self._next()
            self._enter()
            right = self._parse_factor()  # right-associative
            self._leave()
            self._count()
            node = {"kind": "binary", "op": "^", "left": node, "right": right}
        return node

    def _parse_unary(self) -> Dict:
        tok = self._peek()
        if tok.kind == "op" and tok.value == "-":
            self._next()
            self._enter()
            operand = self._parse_unary()
            self._leave()
            self._count()
            return {"kind": "unary", "op": "-", "operand": operand}
        return self._parse_primary()

    def _parse_primary(self) -> Dict:
        tok = self._peek()
        if tok.kind == "number":
            self._next()
            self._count()
            return {"kind": "number", "value": float(tok.value)}
        if tok.kind == "ident":
            self._next()
            name = tok.value
            nxt = self._peek()
            if nxt.kind == "op" and nxt.value == "(":
                # function call
                self._next()
                self._enter()
                args: List[Dict] = []
                if self._peek().kind != "op" or self._peek().value != ")":
                    args.append(self.parse_expr())
                    while True:
                        tok2 = self._peek()
                        if tok2.kind == "op" and tok2.value == ",":
                            self._next()
                            args.append(self.parse_expr())
                        else:
                            break
                self._expect_op(")")
                self._leave()
                self._count()
                self._call()
                _validate_call(name, len(args), tok.column)
                return {"kind": "call", "name": name, "args": args}
            # bare identifier (variable or constant)
            self._count()
            if name in _VARIABLES:
                return {"kind": "ident", "name": name}
            if name in _CONSTANTS:
                return {"kind": "ident", "name": name}
            raise GeometryError(f"expr: unknown identifier '{name}' at column {tok.column}")
        if tok.kind == "op" and tok.value == "(":
            self._next()
            self._enter()
            node = self.parse_expr()
            self._expect_op(")")
            self._leave()
            self._count()
            return node
        if tok.kind == "eof":
            raise GeometryError(f"expr: unexpected end of expression at column {tok.column}")
        raise GeometryError(f"expr: unexpected token '{tok.value}' at column {tok.column}")


# --- validation of calls ------------------------------------------------------

#: Function name -> (arg count, kind) — "exact" for fixed-arity, "atLeast" for variadic.
_FUNCTIONS = {
    "sin": (1, "exact"), "cos": (1, "exact"), "tan": (1, "exact"),
    "asin": (1, "exact"), "acos": (1, "exact"), "atan": (1, "exact"),
    "atan2": (2, "exact"), "abs": (1, "exact"), "sqrt": (1, "exact"),
    "exp": (1, "exact"), "ln": (1, "exact"), "log10": (1, "exact"),
    "pow": (2, "exact"), "hypot": (2, "exact"),
    "floor": (1, "exact"), "ceil": (1, "exact"), "round": (1, "exact"),
    "sign": (1, "exact"), "mod": (2, "exact"), "clamp": (3, "exact"),
    "min": (2, "atLeast"), "max": (2, "atLeast"),
}


def _validate_call(name: str, arg_count: int, column: int) -> None:
    spec = _FUNCTIONS.get(name)
    if spec is None:
        known = sorted(_FUNCTIONS)
        raise GeometryError(
            f"expr: unknown function '{name}' at column {column} (expected one of {', '.join(known)})"
        )
    expected, kind = spec
    if kind == "exact" and arg_count != expected:
        raise GeometryError(f"expr: '{name}' expects {expected} argument(s), got {arg_count} at column {column}")
    if kind == "atLeast" and arg_count < expected:
        raise GeometryError(f"expr: '{name}' expects at least {expected} arguments, got {arg_count} at column {column}")


def parse(source: str) -> Dict:
    """Parse an expression string into an AST (a plain dict tree).

    Raises GeometryError with a structured, user-readable message on any
    parse error or limit violation.
    """
    if not isinstance(source, str):
        raise GeometryError(f"expr: source must be a string, got {type(source).__name__}")
    if not source.strip():
        raise GeometryError("expr: expression must not be empty")
    tokens = _tokenize(source)
    parser = _Parser(tokens)
    node = parser.parse_expr()
    tok = parser._peek()
    if tok.kind == "eof":
        return node
    raise GeometryError(f"expr: unexpected token '{tok.value}' at column {tok.column}")


# --- evaluation ----------------------------------------------------------------


def _fn_sin(x): return math.sin(x)
def _fn_cos(x): return math.cos(x)
def _fn_tan(x): return math.tan(x)
def _fn_asin(x): return math.asin(x)
def _fn_acos(x): return math.acos(x)
def _fn_atan(x): return math.atan(x)
def _fn_atan2(y, x): return math.atan2(y, x)
def _fn_abs(x): return abs(x)
def _fn_sqrt(x): return math.sqrt(x)
def _fn_exp(x): return math.exp(x)
def _fn_ln(x): return math.log(x)
def _fn_log10(x): return math.log10(x)
def _fn_pow(a, b): return _pow(a, b)
def _fn_floor(x): return float(math.floor(x))
def _fn_ceil(x): return float(math.ceil(x))
def _fn_round(x): return float(math.floor(abs(x) + 0.5) * (1 if x >= 0 else -1))
def _fn_sign(x): return (1.0 if x > 0 else (-1.0 if x < 0 else 0.0))
def _fn_mod(a, b):
    if b == 0:
        raise GeometryError("expr: mod by zero")
    return a - b * math.floor(a / b)
def _fn_hypot(x, y): return math.hypot(x, y)
def _fn_min(*args): return min(args)
def _fn_max(*args): return max(args)
def _fn_clamp(x, lo, hi):
    if lo > hi:
        raise GeometryError("expr: clamp(lo > hi)")
    return min(max(x, lo), hi)


_FUNCTIONS_EVAL: Mapping[str, Callable] = {
    "sin": _fn_sin, "cos": _fn_cos, "tan": _fn_tan,
    "asin": _fn_asin, "acos": _fn_acos, "atan": _fn_atan,
    "atan2": _fn_atan2, "abs": _fn_abs, "sqrt": _fn_sqrt,
    "exp": _fn_exp, "ln": _fn_ln, "log10": _fn_log10,
    "pow": _fn_pow, "hypot": _fn_hypot,
    "floor": _fn_floor, "ceil": _fn_ceil, "round": _fn_round,
    "sign": _fn_sign, "mod": _fn_mod, "clamp": _fn_clamp,
    "min": _fn_min, "max": _fn_max,
}


def _require_finite_env(env: Mapping) -> None:
    for name in ("theta", "u", "t", "z"):
        v = env.get(name)
        if v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise GeometryError(f"expr: variable '{name}' must be a finite number, got {v!r}")


def evaluate(node: Mapping, env: Mapping) -> float:
    """Tree-walking evaluation of a parsed expression.

    `env` maps variable names to numbers (theta/u/t/z; u/t/z default to 0.0).
    Raises GeometryError on non-finite intermediates or domain violations.
    """
    _require_finite_env(env)
    _env = {
        "theta": float(env.get("theta", 0.0)),
        "u": float(env.get("u", 0.0)),
        "t": float(env.get("t", 0.0)),
        "z": float(env.get("z", 0.0)),
    }
    return _eval(node, _env)


def _is_finite(value) -> bool:
    """A real, finite double — complex or non-finite values are not usable."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _pow(left: float, right: float):
    try:
        return pow(left, right)
    except (ValueError, OverflowError, ZeroDivisionError):
        return float("nan")


def _eval(node: Mapping, env: Mapping) -> float:
    kind = node.get("kind")
    if kind == "number":
        return float(node["value"])
    if kind == "ident":
        name = node["name"]
        if name in _CONSTANTS:
            return _CONSTANTS[name]
        if name in _VARIABLES:
            return env[name]
        raise GeometryError(f"expr: unknown identifier '{name}'")
    if kind == "unary":
        v = _eval(node["operand"], env)
        if not _is_finite(v):
            raise GeometryError("expr: non-finite value in expression")
        return -v
    if kind == "binary":
        left = _eval(node["left"], env)
        right = _eval(node["right"], env)
        op = node["op"]
        if op == "+":
            v = left + right
        elif op == "-":
            v = left - right
        elif op == "*":
            v = left * right
        elif op == "/":
            if right == 0.0:
                raise GeometryError("expr: division by zero")
            v = left / right
        elif op == "^":
            v = _pow(left, right)
        else:
            raise GeometryError(f"expr: unknown operator '{op}'")
        if not _is_finite(v):
            raise GeometryError("expr: non-finite value in expression")
        return v
    if kind == "call":
        args = [_eval(a, env) for a in node["args"]]
        fn = _FUNCTIONS_EVAL.get(node["name"])
        if fn is None:
            raise GeometryError(f"expr: unknown function '{node['name']}'")
        try:
            v = fn(*args)
        except GeometryError:
            raise
        except (ValueError, OverflowError):
            v = float("nan")
        if not _is_finite(v):
            raise GeometryError(f"expr: '{node['name']}' produced a non-finite value")
        return v
    raise GeometryError(f"expr: unknown AST node kind '{kind}'")


class Expr:
    """Compiled expression: parse once, evaluate many times."""

    def __init__(self, source: str):
        self.source = source
        self.tree = parse(source)

    def eval(self, env: Mapping) -> float:
        return evaluate(self.tree, env)

    def __repr__(self):
        return f"<Expr {self.source!r}>"
