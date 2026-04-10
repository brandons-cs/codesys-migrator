"""V2→V3 data type mapper — handle type differences between CODESYS versions."""

from __future__ import annotations

import re

from codesys_migrator.models.project import DataType, Variable
from codesys_migrator.utils.constants import V2_TO_V3_TYPE_MAP


def map_type(v2_type: str) -> str:
    """Map a V2 data type to its V3 equivalent."""
    # Handle simple types
    base = v2_type.strip().upper()

    # Direct mapping
    if base in V2_TO_V3_TYPE_MAP:
        return V2_TO_V3_TYPE_MAP[base]

    # STRING without explicit length → STRING(80) to preserve V2 behavior
    if base == "STRING":
        return "STRING(80)"

    # STRING(n) — keep as-is
    string_match = re.match(r"STRING\s*\(\s*(\d+)\s*\)", v2_type, re.IGNORECASE)
    if string_match:
        return v2_type

    # ARRAY types — recurse on base type
    array_match = re.match(
        r"(ARRAY\s*\[.*?\]\s*OF\s+)(.*)", v2_type, re.IGNORECASE | re.DOTALL
    )
    if array_match:
        prefix = array_match.group(1)
        element_type = array_match.group(2).strip()
        mapped_element = map_type(element_type)
        return f"{prefix}{mapped_element}"

    # POINTER TO — recurse
    pointer_match = re.match(r"(POINTER\s+TO\s+)(.*)", v2_type, re.IGNORECASE)
    if pointer_match:
        prefix = pointer_match.group(1)
        target_type = pointer_match.group(2).strip()
        mapped_target = map_type(target_type)
        return f"{prefix}{mapped_target}"

    # User-defined type or unrecognized — pass through
    return v2_type


def map_variable(var: Variable) -> Variable:
    """Create a V3-compatible copy of a variable with mapped type."""
    return Variable(
        name=var.name,
        data_type=map_type(var.data_type),
        initial_value=var.initial_value,
        var_class=var.var_class,
        comment=var.comment,
        address=var.address,
    )


def map_data_type(dt: DataType) -> DataType:
    """Create a V3-compatible copy of a data type."""
    mapped_members = [map_variable(m) for m in dt.members]
    return DataType(
        name=dt.name,
        base_type=map_type(dt.base_type) if dt.base_type else None,
        kind=dt.kind,
        members=mapped_members,
        enum_values=dt.enum_values,
        comment=dt.comment,
    )
