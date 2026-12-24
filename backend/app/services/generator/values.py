"""Seeded, schema-honouring value factory for schema-rule generation (FR6.4).

``ValueFactory(random.Random(seed))`` produces values honouring type, format (date,
date-time, email, uuid, uri), enum, minimum/maximum (incl. exclusive), minLength/maxLength,
simple patterns and object/array structure. ``example`` / ``default`` are preferred when they
are valid against the schema. The same RNG state always yields the same values; no I/O.
"""

import copy
import math
import random
import re
import string
import uuid
from decimal import Decimal
from typing import Any

from jsonschema import Draft4Validator

from app.services.partitions import flatten_schema, is_number, numeric_limits, schema_type

MAX_DEPTH = 4
DEFAULT_SPAN = 100
_LETTERS = string.ascii_lowercase
_DIGITS = string.digits
_WORD = string.ascii_letters + string.digits + "_"


def _valid(schema: dict[str, Any], value: Any) -> bool:
    """Light check of an example/default against the schema (OAS ~ JSON Schema draft 4)."""
    try:
        return bool(Draft4Validator(schema).is_valid(value))
    except Exception:  # noqa: BLE001 - malformed schema keywords: just don't trust the example
        return False


def decimals_of(x: float) -> int:
    """Number of decimal places of a bound (``0.01`` -> 2, ``5`` -> 0)."""
    exponent = Decimal(str(x)).as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def number_step(schema: dict[str, Any], bound: float) -> float:
    """Boundary step: 1 for integers, else ``10 ** -max(2, decimals(bound))``."""
    if schema_type(schema) == "integer":
        return 1
    return 10 ** -max(2, decimals_of(bound))


def _round(schema: dict[str, Any], value: float, bound: float) -> float | int:
    if schema_type(schema) == "integer":
        return int(value)
    return round(value, max(2, decimals_of(bound)))


def numeric_bounds(schema: dict[str, Any]) -> dict[str, float | int]:
    """Boundary values that exist for the schema: at_min/below_min, at_max/above_max."""
    low, low_ex, high, high_ex = numeric_limits(schema)
    integer = schema_type(schema) == "integer"
    result: dict[str, float | int] = {}
    if low is not None:
        step = number_step(schema, low)
        if integer:
            at_min = math.floor(low) + 1 if low_ex else math.ceil(low)
            result["at_min"], result["below_min"] = at_min, at_min - 1
        else:
            result["at_min"] = _round(schema, low + step if low_ex else low, low)
            result["below_min"] = _round(schema, low if low_ex else low - step, low)
    if high is not None:
        step = number_step(schema, high)
        if integer:
            at_max = math.ceil(high) - 1 if high_ex else math.floor(high)
            result["at_max"], result["above_max"] = at_max, at_max + 1
        else:
            result["at_max"] = _round(schema, high - step if high_ex else high, high)
            result["above_max"] = _round(schema, high if high_ex else high + step, high)
    return result


def wrong_type_value(schema: dict[str, Any]) -> Any:
    """A value of the wrong JSON type for the schema."""
    t = schema_type(schema)
    if t in ("integer", "number"):
        return "not-a-number"
    if t == "string":
        return 12345
    if t == "boolean":
        return "not-a-boolean"
    if t == "array":
        return "not-an-array"
    if t == "object":
        return "not-an-object"
    return None


# --- Simple pattern generator -------------------------------------------------------------


def _expand_class(body: str) -> list[str] | None:
    if body.startswith("^"):
        return None
    chars: list[str] = []
    i = 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            chars.extend({"d": _DIGITS, "w": _WORD, "s": " "}.get(nxt, nxt))
            i += 2
        elif i + 2 < len(body) and body[i + 1] == "-":
            chars.extend(chr(o) for o in range(ord(c), ord(body[i + 2]) + 1))
            i += 3
        else:
            chars.append(c)
            i += 1
    return chars or None


def _quantifier(p: str, i: int) -> tuple[int, int, int]:
    """Parse a quantifier at ``p[i]``; returns ``(low, high, next_index)``."""
    if i >= len(p):
        return 1, 1, i
    c = p[i]
    if c == "+":
        return 1, 3, i + 1
    if c == "*":
        return 0, 3, i + 1
    if c == "?":
        return 0, 1, i + 1
    if c == "{":
        end = p.find("}", i)
        if end > i:
            parts = p[i + 1:end].split(",")
            try:
                low = int(parts[0])
                high = low if len(parts) == 1 else (int(parts[1]) if parts[1] else low + 3)
            except ValueError:
                return 1, 1, i
            return low, high, end + 1
    return 1, 1, i


def from_pattern(pattern: str, rng: random.Random) -> str | None:
    """A string matching a *simple* regex, or ``None`` when the pattern is unsupported."""
    p = pattern.removeprefix("^").removesuffix("$")
    out: list[str] = []
    i = 0
    while i < len(p):
        c = p[i]
        chars: list[str] | None
        if c == "[":
            end = p.find("]", i + 1)
            if end < 0:
                return None
            chars = _expand_class(p[i + 1:end])
            i = end + 1
        elif c == "\\" and i + 1 < len(p):
            nxt = p[i + 1]
            chars = list({"d": _DIGITS, "w": _WORD, "s": " "}.get(nxt, nxt))
            i += 2
        elif c in "()|^$":
            return None
        elif c == ".":
            chars = list(_LETTERS)
            i += 1
        else:
            chars = [c]
            i += 1
        if not chars:
            return None
        low, high, i = _quantifier(p, i)
        out.append("".join(rng.choice(chars) for _ in range(rng.randint(low, high))))
    result = "".join(out)
    try:
        return result if re.search(pattern, result) else None
    except re.error:
        return None


# --- Factory ------------------------------------------------------------------------------


class ValueFactory:
    """Produces schema-valid values from a seeded ``random.Random`` (deterministic)."""

    def __init__(self, rng: random.Random) -> None:
        """Wrap the RNG; every value drawn advances it deterministically."""
        self.rng = rng

    def uuid(self) -> str:
        """A seeded random UUID4 string."""
        return str(uuid.UUID(int=self.rng.getrandbits(128), version=4))

    def value(self, schema: Any, depth: int = 0) -> Any:
        """A valid value for ``schema``: example, then default, then enum, then generated."""
        s = flatten_schema(schema)
        for key in ("example", "default"):
            if key in s and s[key] is not None and _valid(s, s[key]):
                return copy.deepcopy(s[key])
        if s.get("enum"):
            return copy.deepcopy(self.rng.choice(s["enum"]))
        t = schema_type(s)
        if t == "object":
            return self._object(s, depth)
        if t == "array":
            items = s.get("items") if isinstance(s.get("items"), dict) else {}
            count = max(int(s.get("minItems") or 0), 1)
            return [self.value(items, depth + 1) for _ in range(count)]
        if t in ("integer", "number"):
            return self._number(s)
        if t == "boolean":
            return self.rng.choice([True, False])
        if t == "string" or t is None:
            return self._string(s)
        return None

    def _object(self, s: dict[str, Any], depth: int) -> dict[str, Any]:
        required = set(s.get("required") or [])
        result: dict[str, Any] = {}
        for name, prop in (s.get("properties") or {}).items():
            prop_s = flatten_schema(prop)
            if prop_s.get("readOnly") or ("$ref" in prop_s and name not in required):
                continue
            if depth >= MAX_DEPTH and name not in required:
                continue
            result[name] = {} if "$ref" in prop_s else self.value(prop_s, depth + 1)
        return result

    def _number(self, s: dict[str, Any]) -> int | float:
        bounds = numeric_bounds(s)
        lo = bounds.get("at_min")
        hi = bounds.get("at_max")
        if lo is None and hi is None:
            lo, hi = 1, DEFAULT_SPAN
        elif lo is None:
            assert hi is not None
            lo = min(1, hi) if hi <= DEFAULT_SPAN else hi - DEFAULT_SPAN
        elif hi is None:
            hi = lo + DEFAULT_SPAN
        if schema_type(s) == "integer":
            lo_i, hi_i = math.ceil(lo), math.floor(hi)
            multiple = s.get("multipleOf")
            if isinstance(multiple, int) and multiple > 0:
                options = [n for n in range(lo_i, hi_i + 1) if n % multiple == 0][:1000]
                if options:
                    return self.rng.choice(options)
            return self.rng.randint(lo_i, hi_i)
        candidate = round(self.rng.uniform(float(lo), float(hi)), 2)
        if not (lo <= candidate <= hi):
            candidate = (float(lo) + float(hi)) / 2
        return candidate

    def _string(self, s: dict[str, Any]) -> str:
        fmt = s.get("format")
        n = self.rng.randint(1, 9999)
        if fmt == "date":
            return f"20{self.rng.randint(20, 29)}-{self.rng.randint(1, 12):02d}-" \
                   f"{self.rng.randint(1, 28):02d}"
        if fmt == "date-time":
            return f"20{self.rng.randint(20, 29)}-{self.rng.randint(1, 12):02d}-" \
                   f"{self.rng.randint(1, 28):02d}T{self.rng.randint(0, 23):02d}:" \
                   f"{self.rng.randint(0, 59):02d}:{self.rng.randint(0, 59):02d}Z"
        if fmt == "email":
            return f"user{n}@example.com"
        if fmt == "uuid":
            return self.uuid()
        if fmt in ("uri", "url"):
            return f"https://example.com/r/{n}"
        if fmt == "byte":
            return "dGVzdA=="
        min_len = int(s.get("minLength") or 0)
        max_len = s.get("maxLength")
        if isinstance(s.get("pattern"), str):
            for _ in range(10):
                candidate = from_pattern(s["pattern"], self.rng)
                if candidate is not None and len(candidate) >= min_len and (
                    max_len is None or len(candidate) <= int(max_len)
                ):
                    return candidate
        hi = int(max_len) if max_len is not None else max(min_len, 12)
        lo = min(max(min_len, 3), hi)
        length = self.rng.randint(lo, max(lo, min(hi, max(min_len, 12))))
        return "".join(self.rng.choice(_LETTERS) for _ in range(length))


def satisfies(schema: Any, value: Any) -> bool:
    """True when ``value`` is valid for ``schema`` (draft-4 semantics; used in self-checks)."""
    return _valid(flatten_schema(schema), value)


__all__ = [
    "ValueFactory", "from_pattern", "is_number", "numeric_bounds", "satisfies",
    "wrong_type_value",
]
