"""Tests for the safe expression mini-language (services/api/app/geometry/expr.py)."""

import math

import pytest

from app.geometry.expr import Expr, evaluate, parse
from app.geometry.shapes import GeometryError


def test_precedence_and_parens():
    assert Expr("2 + 3 * 4").eval({}) == pytest.approx(14.0)
    assert Expr("(2 + 3) * 4").eval({}) == pytest.approx(20.0)
    assert Expr("2 * 3 + 4 * 5").eval({}) == pytest.approx(26.0)


def test_power_is_right_associative():
    assert Expr("2^3^2").eval({}) == pytest.approx(512.0)  # 2^(3^2)


def test_unary_binds_tighter_than_power_per_grammar():
    # The documented grammar is factor := unary ('^' factor)? — so -2^2 is (-2)^2.
    assert Expr("-2^2").eval({}) == pytest.approx(4.0)


def test_variables_and_constants():
    assert Expr("theta").eval({"theta": 0.5}) == pytest.approx(0.5)
    assert Expr("u").eval({"u": 0.5}) == pytest.approx(0.5)
    assert Expr("t").eval({"t": 2.0}) == pytest.approx(2.0)
    assert Expr("z").eval({"z": 10.0}) == pytest.approx(10.0)
    assert Expr("pi").eval({}) == pytest.approx(math.pi)
    assert Expr("tau").eval({}) == pytest.approx(2.0 * math.pi)
    assert Expr("e").eval({}) == pytest.approx(math.e)


def test_function_whitelist_and_arity():
    assert Expr("sin(pi / 2)").eval({}) == pytest.approx(1.0)
    assert Expr("cos(0)").eval({}) == pytest.approx(1.0)
    assert Expr("tan(0)").eval({}) == pytest.approx(0.0)
    assert Expr("asin(1)").eval({}) == pytest.approx(math.pi / 2)
    assert Expr("acos(1)").eval({}) == pytest.approx(0.0)
    assert Expr("atan(1)").eval({}) == pytest.approx(math.pi / 4)
    assert Expr("atan2(1, 1)").eval({}) == pytest.approx(math.pi / 4)
    assert Expr("abs(-3)").eval({}) == pytest.approx(3.0)
    assert Expr("sqrt(9)").eval({}) == pytest.approx(3.0)
    assert Expr("exp(0)").eval({}) == pytest.approx(1.0)
    assert Expr("ln(e)").eval({}) == pytest.approx(1.0)
    assert Expr("log10(10)").eval({}) == pytest.approx(1.0)
    assert Expr("pow(2, 10)").eval({}) == pytest.approx(1024.0)
    assert Expr("floor(2.7)").eval({}) == pytest.approx(2.0)
    assert Expr("ceil(2.3)").eval({}) == pytest.approx(3.0)
    assert Expr("round(2.5)").eval({}) == pytest.approx(3.0)
    assert Expr("round(-2.5)").eval({}) == pytest.approx(-3.0)
    assert Expr("sign(5)").eval({}) == pytest.approx(1.0)
    assert Expr("sign(-5)").eval({}) == pytest.approx(-1.0)
    assert Expr("sign(0)").eval({}) == pytest.approx(0.0)
    assert Expr("mod(7, 3)").eval({}) == pytest.approx(1.0)
    assert Expr("mod(-7, 3)").eval({}) == pytest.approx(2.0)
    assert Expr("hypot(3, 4)").eval({}) == pytest.approx(5.0)
    assert Expr("min(3, 1, 2)").eval({}) == pytest.approx(1.0)
    assert Expr("max(3, 1, 2)").eval({}) == pytest.approx(3.0)
    assert Expr("clamp(5, 0, 1)").eval({}) == pytest.approx(1.0)
    assert Expr("clamp(-5, 0, 1)").eval({}) == pytest.approx(0.0)


def test_mod_uses_python_semantics():
    # Result has the sign of the divisor.
    assert Expr("mod(-1, 3)").eval({}) == pytest.approx(2.0)
    assert Expr("mod(1, -3)").eval({}) == pytest.approx(-2.0)


def test_nested_calls_and_expressions():
    assert Expr("sqrt(abs(sin(1.0) - 0.5))").eval({}) == pytest.approx(
        math.sqrt(abs(math.sin(1.0) - 0.5))
    )
    assert Expr("min(max(0.1, 0.2), 0.15)").eval({}) == pytest.approx(0.15)


def test_parse_error_messages_are_structured():
    with pytest.raises(GeometryError, match="unknown identifier 'bogus'"):
        parse("bogus")
    with pytest.raises(GeometryError, match="unknown function 'nope'"):
        parse("nope(1)")
    with pytest.raises(GeometryError, match="invalid number"):
        parse("2.5.5")
    with pytest.raises(GeometryError, match="expected '\\)'"):
        parse("sin(1")
    with pytest.raises(GeometryError, match="unexpected end of expression"):
        parse("2 + ")
    with pytest.raises(GeometryError, match="too long"):
        parse("1" * 513)
    with pytest.raises(GeometryError, match="must not be empty"):
        parse("   ")


def test_limits_are_enforced():
    # too many nesting levels (32 allowed)
    deep = "(" * 40 + "1" + ")" * 40
    with pytest.raises(GeometryError, match="nesting too deep"):
        parse(deep)
    # too many calls
    expr = " + ".join(["sin(1)"] * 30)
    with pytest.raises(GeometryError, match="too many function calls"):
        parse(expr)


def test_eval_time_errors():
    with pytest.raises(GeometryError, match="division by zero"):
        Expr("1/0").eval({})
    with pytest.raises(GeometryError, match="non-finite"):
        Expr("sqrt(-1)").eval({})
    with pytest.raises(GeometryError, match="mod by zero"):
        Expr("mod(1, 0)").eval({})
    with pytest.raises(GeometryError, match="clamp\\(lo > hi\\)"):
        Expr("clamp(1, 2, 0)").eval({})


def test_parse_once_evaluate_many():
    e = Expr("2 + 0.5*sin(3*theta)")
    for i in range(16):
        theta = 2.0 * math.pi * i / 16
        assert e.eval({"theta": theta}) == pytest.approx(2.0 + 0.5 * math.sin(3 * theta))


def test_non_finite_env_rejected():
    with pytest.raises(GeometryError, match="must be a finite number"):
        Expr("theta").eval({"theta": math.nan})
    with pytest.raises(GeometryError, match="must be a finite number"):
        Expr("u").eval({"u": float("inf")})
