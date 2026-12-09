"""Deterministic offline capabilities: arithmetic, unit conversion, date math.

These tools never touch the network and never run user text as code: the
expression evaluator walks a strict AST whitelist, so a model (or the user)
cannot smuggle an import, attribute access or callable into a calculation.
"""

from __future__ import annotations

import ast
import math
import re
from datetime import date, datetime, timedelta
from typing import Any

MAX_EXPRESSION_CHARS = 256
MAX_EXPONENT = 1000
MAX_DATE_SPAN_DAYS = 36_500

_WEEKDAYS = (
    "понедельник",
    "вторник",
    "среда",
    "четверг",
    "пятница",
    "суббота",
    "воскресенье",
)

_FUNCTIONS: dict[str, Any] = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "floor": math.floor,
    "ceil": math.ceil,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "exp": math.exp,
}

_CONSTANTS: dict[str, float] = {"pi": math.pi, "e": math.e}

_BINARY = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
_UNARY = (ast.UAdd, ast.USub)


class CalcError(ValueError):
    """The expression or the unit request is not something we can answer."""


# --------------------------------------------------------------------------- arithmetic
def _eval_node(node: ast.AST, depth: int = 0) -> float:
    if depth > 16:
        raise CalcError("Слишком сложное выражение.")
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, depth + 1)
    if isinstance(node, ast.Constant):
        value = node.value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise CalcError("Разрешены только числа.")
        return float(value)
    if isinstance(node, ast.Name):
        if node.id in _CONSTANTS:
            return float(_CONSTANTS[node.id])
        raise CalcError(f"Неизвестное имя «{node.id}».")
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, _UNARY):
            raise CalcError("Недопустимая операция.")
        operand = _eval_node(node.operand, depth + 1)
        return operand if isinstance(node.op, ast.UAdd) else -operand
    if isinstance(node, ast.BinOp):
        if not isinstance(node.op, _BINARY):
            raise CalcError("Недопустимая операция.")
        left = _eval_node(node.left, depth + 1)
        right = _eval_node(node.right, depth + 1)
        try:
            if isinstance(node.op, ast.Add):
                result = left + right
            elif isinstance(node.op, ast.Sub):
                result = left - right
            elif isinstance(node.op, ast.Mult):
                result = left * right
            elif isinstance(node.op, ast.Div):
                result = left / right
            elif isinstance(node.op, ast.FloorDiv):
                result = left // right
            elif isinstance(node.op, ast.Mod):
                result = left % right
            else:
                if abs(right) > MAX_EXPONENT or abs(left) > 1e12:
                    raise CalcError("Слишком большая степень.")
                result = left ** right
        except ZeroDivisionError as exc:
            raise CalcError("Деление на ноль.") from exc
        except OverflowError as exc:
            raise CalcError("Результат слишком большой.") from exc
        if not math.isfinite(result):
            raise CalcError("Результат не является конечным числом.")
        return float(result)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
            raise CalcError("Можно вызывать только sqrt, abs, round, min, max, floor, ceil, "
                            "sin, cos, tan, log, exp.")
        if node.keywords:
            raise CalcError("Именованные аргументы не поддерживаются.")
        args = [_eval_node(arg, depth + 1) for arg in node.args]
        if not args or len(args) > 3:
            raise CalcError("Неподходящее число аргументов.")
        try:
            result = float(_FUNCTIONS[node.func.id](*args))
        except (ValueError, TypeError, OverflowError) as exc:
            raise CalcError(f"Функция {node.func.id} не смогла посчитать: {exc}") from exc
        if not math.isfinite(result):
            raise CalcError("Результат не является конечным числом.")
        return result
    raise CalcError("Выражение содержит недопустимый элемент.")


def format_number(value: float) -> str:
    """Readable number: integers without .0, fractions to 10 significant digits."""
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    text = f"{value:.10g}"
    return text


def evaluate(expression: str) -> float:
    text = str(expression or "").strip()
    # Only a comma *between digits* is a decimal separator: "1,5" is 1.5, while
    # the commas in "max(1, 5, 3)" separate arguments.
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    if not text:
        raise CalcError("Пустое выражение.")
    if len(text) > MAX_EXPRESSION_CHARS:
        raise CalcError("Выражение слишком длинное.")
    if "__" in text or "import" in text.casefold():
        raise CalcError("Выражение содержит недопустимый элемент.")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise CalcError(f"Не удалось разобрать выражение: {exc.msg}") from exc
    return _eval_node(tree)


# --------------------------------------------------------------------------- units
def _normalise(unit: str) -> str:
    text = str(unit or "").strip().casefold().replace("ё", "е")
    text = text.replace("°", "").replace(" ", "")
    return text


_LENGTH = {
    "мм": 0.001, "миллиметр": 0.001, "миллиметры": 0.001, "mm": 0.001,
    "см": 0.01, "сантиметр": 0.01, "сантиметры": 0.01, "cm": 0.01,
    "м": 1.0, "метр": 1.0, "метры": 1.0, "m": 1.0,
    "км": 1000.0, "километр": 1000.0, "километры": 1000.0, "km": 1000.0,
    "дюйм": 0.0254, "дюймы": 0.0254, "in": 0.0254, "inch": 0.0254,
    "фут": 0.3048, "футы": 0.3048, "ft": 0.3048, "foot": 0.3048,
    "ярд": 0.9144, "ярды": 0.9144, "yd": 0.9144,
    "миля": 1609.344, "мили": 1609.344, "mi": 1609.344, "mile": 1609.344,
}
_MASS = {
    "мг": 0.001, "mg": 0.001,
    "г": 1.0, "грамм": 1.0, "граммы": 1.0, "g": 1.0,
    "кг": 1000.0, "килограмм": 1000.0, "килограммы": 1000.0, "kg": 1000.0,
    "т": 1_000_000.0, "тонна": 1_000_000.0, "тонны": 1_000_000.0, "t": 1_000_000.0,
    "унция": 28.349523125, "унции": 28.349523125, "oz": 28.349523125,
    "фунт": 453.59237, "фунты": 453.59237, "lb": 453.59237,
}
_VOLUME = {
    "мл": 0.001, "ml": 0.001,
    "л": 1.0, "литр": 1.0, "литры": 1.0, "l": 1.0,
    "галлон": 3.785411784, "галлоны": 3.785411784, "gal": 3.785411784,
}
_SPEED = {
    "м/с": 1.0, "mps": 1.0,
    "км/ч": 1 / 3.6, "kmh": 1 / 3.6, "kph": 1 / 3.6,
    "миль/ч": 0.44704, "mph": 0.44704,
    "узел": 0.514444, "узлы": 0.514444, "knot": 0.514444, "kt": 0.514444,
}
_DATA = {
    "б": 1.0, "байт": 1.0, "байты": 1.0, "b": 1.0, "byte": 1.0,
    "кб": 1024.0, "килобайт": 1024.0, "kb": 1024.0,
    "мб": 1024.0 ** 2, "мегабайт": 1024.0 ** 2, "mb": 1024.0 ** 2,
    "гб": 1024.0 ** 3, "гигабайт": 1024.0 ** 3, "gb": 1024.0 ** 3,
    "тб": 1024.0 ** 4, "терабайт": 1024.0 ** 4, "tb": 1024.0 ** 4,
}
_TIME = {
    "с": 1.0, "сек": 1.0, "секунда": 1.0, "секунды": 1.0, "s": 1.0,
    "мин": 60.0, "минута": 60.0, "минуты": 60.0, "min": 60.0,
    "ч": 3600.0, "час": 3600.0, "часы": 3600.0, "h": 3600.0,
    "д": 86400.0, "день": 86400.0, "дни": 86400.0, "сутки": 86400.0, "d": 86400.0,
}
_TEMPERATURE_UNITS = {"c", "ц", "цельсий", "f", "ф", "фаренгейт", "k", "к", "кельвин"}
_FAMILIES = (
    ("длина", _LENGTH),
    ("масса", _MASS),
    ("объём", _VOLUME),
    ("скорость", _SPEED),
    ("данные", _DATA),
    ("время", _TIME),
)


def _family_for(unit: str) -> tuple[str, dict[str, float]] | None:
    for name, table in _FAMILIES:
        if unit in table:
            return name, table
    return None


def _to_celsius(value: float, unit: str) -> float:
    if unit in {"f", "ф", "фаренгейт"}:
        return (value - 32.0) * 5.0 / 9.0
    if unit in {"k", "к", "кельвин"}:
        return value - 273.15
    return value


def _from_celsius(value: float, unit: str) -> float:
    if unit in {"f", "ф", "фаренгейт"}:
        return value * 9.0 / 5.0 + 32.0
    if unit in {"k", "к", "кельвин"}:
        return value + 273.15
    return value


def convert(value: float, from_unit: str, to_unit: str) -> tuple[float, str]:
    """Convert between units of one family; returns (result, family label)."""
    source = _normalise(from_unit)
    target = _normalise(to_unit)
    if source == target:
        return float(value), "та же единица"
    if source in _TEMPERATURE_UNITS and target in _TEMPERATURE_UNITS:
        celsius = _to_celsius(float(value), source)
        return _from_celsius(celsius, target), "температура"
    source_family = _family_for(source)
    target_family = _family_for(target)
    if source_family is None or target_family is None:
        raise CalcError(f"Неизвестная единица: «{from_unit if source_family is None else to_unit}».")
    if source_family[0] != target_family[0]:
        raise CalcError(
            f"«{from_unit}» и «{to_unit}» — разные величины, перевести нельзя."
        )
    base = float(value) * source_family[1][source]
    return base / target_family[1][target], source_family[0]


# --------------------------------------------------------------------------- dates
_DATE_FORMATS = ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y", "%d/%m/%Y", "%Y.%m.%d")


def parse_date(value: str) -> date:
    text = str(value or "").strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise CalcError(f"Не понял дату «{value}». Форматы: 31.12.2026 или 2026-12-31.")


def _weekday(value: date) -> str:
    return _WEEKDAYS[value.weekday()]


def shift_date(value: date, days: int = 0, weeks: int = 0, months: int = 0) -> date:
    total_days = int(days) + int(weeks) * 7
    result = value + timedelta(days=total_days)
    if months:
        month_index = result.month - 1 + int(months)
        year = result.year + month_index // 12
        month = month_index % 12 + 1
        day = min(result.day, [31, 29 if _leap(year) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
        result = date(year, month, day)
    return result


def _leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def date_summary(span_days: int) -> str:
    if span_days == 0:
        return "0 дней"
    weeks, days = divmod(abs(span_days), 7)
    parts = []
    if weeks:
        parts.append(f"{weeks} нед.")
    if days:
        parts.append(f"{days} дн.")
    return " ".join(parts)


def date_math(
    start: str,
    *,
    to_date: str = "",
    days: int = 0,
    weeks: int = 0,
    months: int = 0,
) -> str:
    begin = parse_date(start)
    if to_date:
        end = parse_date(to_date)
        delta = (end - begin).days
        if abs(delta) > MAX_DATE_SPAN_DAYS:
            raise CalcError("Слишком большой интервал.")
        direction = "через" if delta > 0 else ("назад" if delta < 0 else "")
        return (
            f"От {begin.strftime('%d.%m.%Y')} ({_weekday(begin)}) до "
            f"{end.strftime('%d.%m.%Y')} ({_weekday(end)}): {abs(delta)} дн. "
            f"({date_summary(delta)}){f', {direction}' if direction else ''}."
        )
    result = shift_date(begin, days=days, weeks=weeks, months=months)
    return (
        f"{result.strftime('%d.%m.%Y')} — {_weekday(result)}"
        f" (сдвиг от {begin.strftime('%d.%m.%Y')})."
    )


# --------------------------------------------------------------------------- tools
def register_calc_tools(registry) -> None:
    from hellsaiz_pc_ai.core.models import RiskLevel, ToolResult
    from hellsaiz_pc_ai.core.registry import ToolSpec

    def calculate_handler(arguments: dict[str, Any]) -> ToolResult:
        try:
            value = evaluate(str(arguments["expression"]))
        except CalcError as exc:
            return ToolResult(False, str(exc))
        return ToolResult(
            True,
            f"{arguments['expression']} = {format_number(value)}",
            {"value": value},
        )

    def convert_handler(arguments: dict[str, Any]) -> ToolResult:
        try:
            value = float(arguments["value"])
            result, family = convert(value, str(arguments["from_unit"]), str(arguments["to_unit"]))
        except (CalcError, KeyError, TypeError, ValueError) as exc:
            return ToolResult(False, str(exc) if str(exc) else "Не удалось перевести величину.")
        return ToolResult(
            True,
            f"{format_number(value)} {arguments['from_unit']} = "
            f"{format_number(result)} {arguments['to_unit']} ({family})",
            {"value": result, "family": family},
        )

    def date_handler(arguments: dict[str, Any]) -> ToolResult:
        try:
            text = date_math(
                str(arguments["start"]),
                to_date=str(arguments.get("to_date") or ""),
                days=int(arguments.get("days") or 0),
                weeks=int(arguments.get("weeks") or 0),
                months=int(arguments.get("months") or 0),
            )
        except (CalcError, KeyError, TypeError, ValueError) as exc:
            return ToolResult(False, str(exc) if str(exc) else "Не удалось посчитать даты.")
        return ToolResult(True, text)

    registry.register(
        ToolSpec(
            name="calculate",
            description=(
                "Точно посчитать арифметическое выражение (+, -, *, /, //, %, **, "
                "скобки, sqrt/abs/round/min/max/floor/ceil/sin/cos/tan/log/exp, pi, e). "
                "Используй для любых вычислений вместо счёта в уме."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Выражение, например (12.5 * 4) / 3 или sqrt(144)+2**10",
                    }
                },
                "required": ["expression"],
                "additionalProperties": False,
            },
            risk=RiskLevel.SAFE,
            handler=calculate_handler,
        )
    )
    registry.register(
        ToolSpec(
            name="convert_units",
            description=(
                "Перевести величину: длина, масса, объём, скорость, объём данных, время "
                "и температура. Понимает русские и английские единицы (км, мили, кг, "
                "фунты, °C, °F, л, галлоны, МБ, часы и т.д.)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "value": {"type": "number", "description": "Числовое значение"},
                    "from_unit": {"type": "string", "description": "Исходная единица, например км"},
                    "to_unit": {"type": "string", "description": "Целевая единица, например мили"},
                },
                "required": ["value", "from_unit", "to_unit"],
                "additionalProperties": False,
            },
            risk=RiskLevel.SAFE,
            handler=convert_handler,
        )
    )
    registry.register(
        ToolSpec(
            name="date_math",
            description=(
                "Посчитать дату: сколько дней между двумя датами или какая дата будет "
                "через N дней/недель/месяцев. Даты в формате 31.12.2026 или 2026-12-31."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "start": {"type": "string", "description": "Начальная дата"},
                    "to_date": {"type": "string", "description": "Конечная дата (для разницы)"},
                    "days": {"type": "integer", "description": "Сдвиг в днях"},
                    "weeks": {"type": "integer", "description": "Сдвиг в неделях"},
                    "months": {"type": "integer", "description": "Сдвиг в месяцах"},
                },
                "required": ["start"],
                "additionalProperties": False,
            },
            risk=RiskLevel.SAFE,
            handler=date_handler,
        )
    )
