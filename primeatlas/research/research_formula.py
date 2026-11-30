"""
research_formula.py -- compile_formula(), the reader of the Research formula fields (f(n) in
Polynomials, a(n) and b(n) in Squares): text in n -> a function n -> int.

Accepted: n, whole numbers, + - * / // % ** and ^ (both a power), unary + and -, parentheses.
Anything else (other names, calls, attributes, floats, comparisons, bit operators) is refused
before any value is computed. "/" divides exactly; a result that is not whole is refused
naming n. A power or product past number_text.MAX_DIGITS digits is refused before it is
computed, so 9**9**9 answers at once instead of hanging. Every refusal is a FormulaError;
formula_message() is its text in the app's language.

The checked expression is compiled once into a Python function whose powers, products and
divisions go through the guarded helpers below, so a value costs about as much as eval().
"""
import ast
import math
from fractions import Fraction

from ..core.number_text import MAX_DIGITS

KINDS = ("empty", "syntax", "name", "not_whole", "too_large", "zero_division")

_MAX_BITS = MAX_DIGITS * math.log2(10)
_TOO_LARGE_FROM = 10 ** MAX_DIGITS
_OPERATORS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
_UNARY = (ast.UAdd, ast.USub)
_GUARDED = {ast.Pow: "_pow", ast.Mult: "_mul", ast.Div: "_div"}


class FormulaError(ValueError):
    """kind: one of KINDS; n: the n the value was computed for, None when the text itself is
    refused; formula: the text, set by compile_formula()."""

    def __init__(self, kind, n=None, formula=""):
        super().__init__(f"formula {kind}" + ("" if n is None else f" at n = {n}"))
        self.kind = kind
        self.n = n
        self.formula = formula


class _ValueError(Exception):
    """A refusal raised while computing, before the n is known to the helper."""

    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def formula_message(T, error, formula=None):
    """The refusal text of a FormulaError (locale key research.formula_<kind>), naming
    `formula` or else the error's own text."""
    n = "" if error.n is None else str(error.n)
    formula = error.formula if formula is None else formula
    return T(f"research.formula_{error.kind}", formula=formula.strip(), n=n)


def _bits(value):
    """log2 of |value| (a whole number or a Fraction's numerator), 0 for 0."""
    value = abs(value)
    return math.log2(value) if value else 0.0


def _checked(value):
    if isinstance(value, Fraction):
        if abs(value.numerator) >= _TOO_LARGE_FROM or value.denominator >= _TOO_LARGE_FROM:
            raise _ValueError("too_large")
        return value.numerator if value.denominator == 1 else value
    if abs(value) >= _TOO_LARGE_FROM:
        raise _ValueError("too_large")
    return value


def _pow(base, exponent):
    if isinstance(exponent, Fraction):
        raise _ValueError("not_whole")
    if base in (0, 1, -1):
        if base == 0 and exponent < 0:
            raise _ValueError("zero_division")
        return base ** exponent if exponent >= 0 else Fraction(1, base ** -exponent)
    if isinstance(base, Fraction):
        size = max(_bits(base.numerator), _bits(base.denominator))
    else:
        size = _bits(base)
    if abs(exponent) * size > _MAX_BITS + 1:
        raise _ValueError("too_large")
    if exponent < 0:
        return _checked(1 / Fraction(base) ** -exponent)
    return _checked(base ** exponent)


def _mul(left, right):
    if left and right and _bits_of(left) + _bits_of(right) > _MAX_BITS + 2:
        raise _ValueError("too_large")
    return _checked(left * right)


def _bits_of(value):
    if isinstance(value, Fraction):
        return max(_bits(value.numerator), _bits(value.denominator))
    return _bits(value)


def _div(left, right):
    if right == 0:
        raise _ValueError("zero_division")
    return _checked(Fraction(left) / Fraction(right))


class _Guard(ast.NodeTransformer):
    """Turns every **, * and / into a call of its guarded helper."""

    def visit_BinOp(self, node):
        self.generic_visit(node)
        helper = _GUARDED.get(type(node.op))
        if helper is None:
            return node
        return ast.copy_location(
            ast.Call(func=ast.Name(id=helper, ctx=ast.Load()), args=[node.left, node.right],
                     keywords=[]), node)


def _check_tree(tree):
    """Raises FormulaError when the parsed text holds anything but the accepted forms."""
    for node in ast.walk(tree.body):
        if isinstance(node, ast.BinOp):
            if not isinstance(node.op, _OPERATORS):
                raise FormulaError("syntax")
        elif isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, _UNARY):
                raise FormulaError("syntax")
        elif isinstance(node, ast.Constant):
            if type(node.value) is not int:
                raise FormulaError("syntax")
        elif isinstance(node, ast.Name):
            if node.id != "n":
                raise FormulaError("name")
        elif not isinstance(node, (ast.Load, ast.operator, ast.unaryop)):
            raise FormulaError("syntax")


def compile_formula(text):
    """A function n -> int computing the formula `text`, raising FormulaError for a value that
    is not whole, too large or a division by zero. Raises FormulaError("empty", "syntax",
    "name") at once for text that is not an accepted formula."""
    text = (text or "").strip()
    if not text:
        raise FormulaError("empty")
    try:
        tree = ast.parse(text.replace("^", "**"), mode="eval")
    except (SyntaxError, ValueError):
        raise FormulaError("syntax", formula=text) from None
    try:
        _check_tree(tree)
    except FormulaError as e:
        e.formula = text
        raise
    body = _Guard().visit(tree).body
    function = ast.Expression(ast.Lambda(
        args=ast.arguments(posonlyargs=[], args=[ast.arg(arg="n")], kwonlyargs=[],
                           kw_defaults=[], defaults=[]),
        body=body))
    ast.fix_missing_locations(function)
    compute = eval(compile(function, "<formula>", "eval"),
                   {"__builtins__": {}, "_pow": _pow, "_mul": _mul, "_div": _div})

    def formula(n):
        try:
            value = compute(n)
        except _ValueError as e:
            raise FormulaError(e.kind, n, text) from None
        except ZeroDivisionError:
            raise FormulaError("zero_division", n, text) from None
        if isinstance(value, Fraction):
            if value.denominator != 1:
                raise FormulaError("not_whole", n, text)
            value = value.numerator
        return value

    return formula
