"""Offline capabilities: safe arithmetic, unit conversion and date math."""

from __future__ import annotations

import pytest

from hellsaiz_pc_ai.core.registry import ToolRegistry
from hellsaiz_pc_ai.tools.calc import (
    CalcError,
    convert,
    date_math,
    evaluate,
    format_number,
    parse_date,
    register_calc_tools,
)


# --------------------------------------------------------------------------- arithmetic
def test_basic_arithmetic_and_precedence():
    assert evaluate("2 + 3 * 4") == 14
    assert evaluate("(2 + 3) * 4") == 20
    assert evaluate("10 / 4") == 2.5
    assert evaluate("7 // 2") == 3
    assert evaluate("7 % 4") == 3
    assert evaluate("2 ** 10") == 1024


def test_functions_and_constants():
    assert evaluate("sqrt(144)") == 12
    assert evaluate("round(2.7)") == 3
    assert evaluate("max(1, 5, 3)") == 5
    assert evaluate("pi") == pytest.approx(3.141592653589793)
    assert evaluate("2 * pi") == pytest.approx(6.283185307179586)


def test_comma_is_accepted_as_a_decimal_separator():
    assert evaluate("1,5 + 2") == 3.5


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os')",
        "open('/etc/passwd')",
        "().__class__",
        "sqrt",
        "nope + 1",
        "1 / 0",
        "2 ** 100000",
        "",
        "   ",
        "import os",
        "lambda: 1",
    ],
)
def test_dangerous_or_invalid_expressions_are_refused(expression):
    with pytest.raises(CalcError):
        evaluate(expression)


def test_expression_length_is_bounded():
    with pytest.raises(CalcError):
        evaluate("1+" * 200 + "1")


def test_format_number_is_readable():
    assert format_number(4.0) == "4"
    assert format_number(-2.5) == "-2.5"
    assert format_number(1 / 3) == "0.3333333333"


# --------------------------------------------------------------------------- units
def test_length_conversion():
    result, family = convert(10, "км", "мили")
    assert result == pytest.approx(6.2137119223733395)
    assert family == "длина"
    assert convert(1, "м", "см")[0] == pytest.approx(100)


def test_mass_and_data_conversion():
    assert convert(1, "кг", "фунт")[0] == pytest.approx(2.2046226218487757)
    assert convert(1, "гб", "мб")[0] == pytest.approx(1024)


def test_temperature_conversion():
    celsius, family = convert(212, "F", "C")
    assert celsius == pytest.approx(100)
    assert family == "температура"
    assert convert(0, "c", "f")[0] == pytest.approx(32)
    assert convert(0, "C", "K")[0] == pytest.approx(273.15)


def test_same_unit_is_a_no_op():
    assert convert(12, "км", "км") == (12.0, "та же единица")
    # Different spellings of the same unit still convert through the family.
    value, family = convert(12, "км", "km")
    assert value == pytest.approx(12.0)
    assert family == "длина"


def test_incompatible_or_unknown_units_are_refused():
    with pytest.raises(CalcError):
        convert(1, "км", "кг")
    with pytest.raises(CalcError):
        convert(1, "парсек", "м")


# --------------------------------------------------------------------------- dates
def test_date_difference_counts_days_and_weekdays():
    text = date_math("01.05.2026", to_date="01.06.2026")

    assert "31 дн." in text
    assert "пятница" in text  # 1 May 2026
    assert "понедельник" in text  # 1 June 2026


def test_date_shift_in_days_weeks_months():
    assert "18.12.2026" in date_math("08.12.2026", days=10)
    assert "15.12.2026" in date_math("08.12.2026", weeks=1)
    assert "08.01.2027" in date_math("08.12.2026", months=1)


def test_month_shift_clamps_the_day():
    # 31 January + 1 month must not overflow into March.
    assert "28.02.2027" in date_math("31.01.2027", months=1)
    assert "29.02.2028" in date_math("31.01.2028", months=1)


def test_iso_dates_are_accepted():
    assert parse_date("2026-12-31").strftime("%d.%m.%Y") == "31.12.2026"


def test_bad_date_is_refused():
    with pytest.raises(CalcError):
        parse_date("32.13.2026")
    with pytest.raises(CalcError):
        parse_date("")


# --------------------------------------------------------------------------- registration
def test_three_safe_tools_are_registered():
    registry = ToolRegistry()
    register_calc_tools(registry)

    names = [schema["function"]["name"] for schema in registry.openai_schemas()]
    assert {"calculate", "convert_units", "date_math"} <= set(names)
    for name in ("calculate", "convert_units", "date_math"):
        spec = registry.get_spec(name)
        assert spec is not None
        assert spec.risk.value == "safe"
        assert spec.parameters["type"] == "object"


def test_registered_calculate_handler_answers():
    registry = ToolRegistry()
    register_calc_tools(registry)
    spec = registry.get_spec("calculate")
    result = spec.handler({"expression": "(12.5 * 4) / 3"})

    assert result.ok is True
    assert "16.66666667" in result.output


def test_registered_convert_handler_reports_errors():
    registry = ToolRegistry()
    register_calc_tools(registry)
    spec = registry.get_spec("convert_units")

    good = spec.handler({"value": 2, "from_unit": "кг", "to_unit": "фунт"})
    bad = spec.handler({"value": 2, "from_unit": "кг", "to_unit": "км"})

    assert good.ok is True and "4.4092" in good.output
    assert bad.ok is False and "разные величины" in bad.output
