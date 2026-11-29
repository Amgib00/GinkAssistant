"""
Exact arithmetic for agents (0.1.169): the `calculate` tool. The AI writes expressions -- "1250 * 1.075 ** 3",
"sqrt(2) / 2", "a = 4500; b = a * 0.16; a + b" -- and gets the numbers worked out here, exactly, instead of guessing
them in its head (where language models make mistakes).

Only arithmetic: numbers, + - * / // % **, brackets, a list of maths functions (sqrt, log, sin, round, min, max,
factorial...), the constants pi, e and tau, and names it assigns. Nothing else -- no attributes, no imports, no
strings, no calls to anything that isn't in FUNCTIONS -- and sizes are capped (an expression's length, its steps,
how big a number may grow), so a calculation can't hang or exhaust the server.

No dependencies: the server image copies it as it is; the apps' task agent uses it too.
"""
from __future__ import annotations

import ast
import math
import re
from typing import List

MAX_CHARS = 2000
MAX_NODES = 600
MAX_DIGITS = 10_000
MAX_VARS = 60


_PCT_OF = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*of\b\s*")
_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%(?=\s*(?:$|[)+\-*/,;\]\n]))")


class MathError(ValueError):
    pass


def _fact(n):
    n = _int(n, "factorial")
    if n < 0 or n > 1000:
        raise MathError("factorial takes a whole number from 0 to 1000")
    return math.factorial(n)


def _int(v, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not v.is_integer()):
        raise MathError(f"{what} needs whole numbers")
    return int(v)


def _comb(n, k):
    n, k = _int(n, "comb"), _int(k, "comb")
    if not 0 <= n <= 10_000:
        raise MathError("comb takes n from 0 to 10000")
    return math.comb(n, k)


def _perm(n, k=None):
    n = _int(n, "perm")
    if not 0 <= n <= 10_000:
        raise MathError("perm takes n from 0 to 10000")
    return math.perm(n, None if k is None else _int(k, "perm"))


def _log(x, base=None):
    return math.log(x) if base is None else math.log(x, base)


def _round(x, nd=None):
    return round(x) if nd is None else round(x, _int(nd, "round"))


def _many(fn, name):
    def call(*args):
        items = list(args[0]) if len(args) == 1 and isinstance(args[0], (list, tuple)) else list(args)
        if not items:
            raise MathError(f"{name} needs at least one number")
        return fn(items)
    return call


def _mean(items):
    return sum(items) / len(items)


def _median(items):
    s = sorted(items)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def _stdev(items):                                          # the sample standard deviation
    if len(items) < 2:
        raise MathError("stdev needs at least two numbers")
    mu = _mean(items)
    return math.sqrt(sum((x - mu) ** 2 for x in items) / (len(items) - 1))


FUNCTIONS = {
    "sqrt": math.sqrt, "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x), "exp": math.exp, "log": _log,
    "ln": math.log, "log10": math.log10, "log2": math.log2, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan, "atan2": math.atan2, "sinh": math.sinh,
    "cosh": math.cosh, "tanh": math.tanh, "degrees": math.degrees, "radians": math.radians, "hypot": math.hypot,
    "floor": math.floor, "ceil": math.ceil, "trunc": math.trunc, "round": _round, "abs": abs,
    "factorial": _fact, "comb": _comb, "perm": _perm, "gcd": math.gcd, "lcm": math.lcm,
    "min": _many(min, "min"), "max": _many(max, "max"), "sum": _many(sum, "sum"), "mean": _many(_mean, "mean"),
    "avg": _many(_mean, "avg"), "median": _many(_median, "median"), "stdev": _many(_stdev, "stdev"),
}
CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau}
_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b, ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b}


def _check_size(v):
    if isinstance(v, int) and not isinstance(v, bool) and v.bit_length() > MAX_DIGITS * 3.33:
        raise MathError(f"that number is too big (more than {MAX_DIGITS:,} digits)")
    return v


def _pow(a, b):
    if isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool):
        if b < 0:
            return float(a) ** b
        if abs(a) > 1 and b * math.log10(abs(a)) > MAX_DIGITS:
            raise MathError(f"that number is too big (more than {MAX_DIGITS:,} digits)")
        return a ** b
    r = a ** b
    if isinstance(r, complex):
        raise MathError("that has no real answer")
    return r


class _Eval:
    def __init__(self):
        self.vars = {}

    def run(self, node):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise MathError("only numbers are allowed")
            return node.value
        if isinstance(node, ast.Name):
            if node.id in self.vars:
                return self.vars[node.id]
            if node.id in CONSTANTS:
                return CONSTANTS[node.id]
            raise MathError(f"unknown name: {node.id}")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = self.run(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp):
            a, b = self.run(node.left), self.run(node.right)
            if isinstance(node.op, ast.Pow):
                return _check_size(_pow(a, b))
            op = _BIN.get(type(node.op))
            if op is None:
                raise MathError("only + - * / // % ** are allowed")
            return _check_size(op(a, b))
        if isinstance(node, (ast.List, ast.Tuple)):
            return [self.run(x) for x in node.elts]
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS or node.keywords:
                name = node.func.id if isinstance(node.func, ast.Name) else "that"
                raise MathError(f"{name} isn't one of the functions here: " + ", ".join(sorted(FUNCTIONS)))
            return _check_size(FUNCTIONS[node.func.id](*[self.run(a) for a in node.args]))
        raise MathError("only arithmetic is allowed here")


def _fmt_int(v: int) -> str:
    if v.bit_length() <= 196:                                # up to about 59 digits: all of them
        return str(v)
    if v.bit_length() < 14_000:                              # (Python writes out up to 4,300 digits)
        s, sign = str(abs(v)), "-" if v < 0 else ""
        return f"{sign}{s[0]}.{s[1:11]}e+{len(s) - 1} ({len(s):,} digits)"
    return f"a number with about {int(v.bit_length() * 0.30103) + 1:,} digits"


def _fmt(v) -> str:
    if isinstance(v, list):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    if isinstance(v, int):
        return _fmt_int(v)
    if isinstance(v, float):
        if math.isinf(v) or math.isnan(v):
            return str(v)
        return f"{v:.15g}"
    return str(v)


def calculate(text: str) -> List[dict]:
    """Every line or ;-separated statement worked out -> [{"expr", "value"}] (assignments: "name = value").
    Raises MathError with a plain reason when it can't."""
    text = str(text or "").strip()
    if not text:
        raise MathError("give an expression, like 12 * (3 + 4)")
    if len(text) > MAX_CHARS:
        raise MathError(f"that's too long (at most {MAX_CHARS} characters)")
    text = text.replace("\u00d7", "*").replace("\u00f7", "/").replace("^", "**").replace("\u2212", "-")
    # percentages as people write them: "15% of 80" -> (15/100)*80, "80 * 15%" -> 80 * (15/100) ("10 % 3" stays modulo)
    text = _PCT_OF.sub(r"(\1/100)*", text)
    text = _PCT.sub(r"(\1/100)", text)
    try:
        tree = ast.parse(text, mode="exec")
    except SyntaxError:
        raise MathError("that isn't an expression (write it like: 12 * (3 + 4), sqrt(2), a = 5; a * 2)")
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise MathError("that's too long to work out in one go -- split it up")
    ev, out = _Eval(), []
    for stmt in tree.body:
        seg = ast.get_source_segment(text, stmt) or ""
        try:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                name = stmt.targets[0].id
                if name in FUNCTIONS or name in CONSTANTS:
                    raise MathError(f"{name} is a built-in name: choose another")
                if name not in ev.vars and len(ev.vars) >= MAX_VARS:
                    raise MathError("too many names")
                ev.vars[name] = ev.run(stmt.value)
                out.append({"expr": seg, "value": _fmt(ev.vars[name]), "name": name})
            elif isinstance(stmt, ast.Expr):
                out.append({"expr": seg, "value": _fmt(ev.run(stmt.value))})
            else:
                raise MathError("only expressions and simple assignments (name = ...) are allowed")
        except MathError:
            raise
        except ZeroDivisionError:
            raise MathError(f"division by zero in: {seg}")
        except OverflowError:
            raise MathError(f"the result is too big in: {seg}")
        except (ValueError, TypeError) as exc:
            raise MathError(f"can't work out {seg} ({exc})")
    return out


def tool_result(text: str) -> str:
    """calculate() as the agent's tool answer: one line each, or why it couldn't."""
    try:
        rows = calculate(text)
    except MathError as exc:
        return f"Error: {exc}."
    return "\n".join((f"{r['name']} = {r['value']}" if r.get("name") else f"{r['expr']} = {r['value']}") for r in rows)


CALCULATE_TOOL = {"type": "function", "function": {"name": "calculate", "description": (
    "Work out arithmetic exactly -- use it for EVERY calculation instead of doing it in your head: totals, "
    "percentages (15% of 80 = 0.15 * 80), interest (1000 * 1.05 ** 3), unit conversions, statistics. Expressions "
    "with + - * / // % ** and brackets; functions: " + ", ".join(sorted(FUNCTIONS)) + "; constants pi, e, tau. "
    "Several steps at once with names: 'price = 4500; tax = price * 0.16; price + tax'."),
    "parameters": {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}}}
