"""Structured Text parser — tokenize and extract symbols from .st files."""

from __future__ import annotations

import re
from pathlib import Path

from codesys_migrator.models.project import (
    Language,
    POU,
    POUType,
    Project,
    SourceFormat,
    VarClass,
    Variable,
)

# Tokenization patterns
_COMMENT_BLOCK = re.compile(r"\(\*.*?\*\)", re.DOTALL)
_COMMENT_LINE = re.compile(r"//.*$", re.MULTILINE)
_STRING_LITERAL = re.compile(r"'[^']*'")

_POU_HEADER_RE = re.compile(
    r"^(PROGRAM|FUNCTION_BLOCK|FUNCTION)\s+(\w+)(?:\s*:\s*(\w+))?",
    re.MULTILINE | re.IGNORECASE,
)
_END_POU_RE = re.compile(
    r"^END_(PROGRAM|FUNCTION_BLOCK|FUNCTION)",
    re.MULTILINE | re.IGNORECASE,
)
_VAR_BLOCK_RE = re.compile(
    r"^(VAR_INPUT|VAR_OUTPUT|VAR_IN_OUT|VAR_GLOBAL|VAR_EXTERNAL|VAR_TEMP|VAR(?:\s+RETAIN)?(?:\s+CONSTANT)?)\s*$"
    r"(.*?)"
    r"^END_VAR",
    re.MULTILINE | re.DOTALL | re.IGNORECASE,
)
_VAR_DECL_RE = re.compile(
    r"^\s*(\w+)\s*(?:AT\s+(%[IQM][XBWDL]?[\d.]+))?\s*:\s*(.+?)\s*(?::=\s*(.+?))?\s*;",
    re.MULTILINE,
)

# Symbol extraction patterns (for analysis)
_FB_CALL_RE = re.compile(r"(\w+)\s*\(", re.MULTILINE)
_ASSIGNMENT_RE = re.compile(r"(\w+)\s*:=", re.MULTILINE)
_DOTTED_IDENT_RE = re.compile(r"\b([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\b")
_IDENTIFIER_RE = re.compile(r"\b([A-Za-z_]\w*)\b")

_VAR_CLASS_MAP = {
    "VAR_INPUT": VarClass.INPUT,
    "VAR_OUTPUT": VarClass.OUTPUT,
    "VAR_IN_OUT": VarClass.IN_OUT,
    "VAR_GLOBAL": VarClass.GLOBAL,
    "VAR_EXTERNAL": VarClass.EXTERNAL,
    "VAR_TEMP": VarClass.TEMP,
    "VAR": VarClass.LOCAL,
}

# ST keywords (not symbols)
_ST_KEYWORDS = {
    "IF", "THEN", "ELSE", "ELSIF", "END_IF",
    "CASE", "OF", "END_CASE",
    "FOR", "TO", "BY", "DO", "END_FOR",
    "WHILE", "END_WHILE",
    "REPEAT", "UNTIL", "END_REPEAT",
    "RETURN", "EXIT", "CONTINUE",
    "TRUE", "FALSE",
    "AND", "OR", "XOR", "NOT", "MOD",
    "VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT",
    "VAR_GLOBAL", "VAR_EXTERNAL", "VAR_TEMP",
    "END_VAR", "CONSTANT", "RETAIN",
    "PROGRAM", "END_PROGRAM",
    "FUNCTION_BLOCK", "END_FUNCTION_BLOCK",
    "FUNCTION", "END_FUNCTION",
    "TYPE", "END_TYPE", "STRUCT", "END_STRUCT",
    "ARRAY", "OF", "STRING", "WSTRING",
    "BOOL", "BYTE", "WORD", "DWORD", "LWORD",
    "SINT", "INT", "DINT", "LINT",
    "USINT", "UINT", "UDINT", "ULINT",
    "REAL", "LREAL", "TIME", "DATE",
    "AT", "POINTER",
}


def _strip_comments(content: str) -> str:
    """Remove all comments from ST source, preserving line numbers."""
    content = _COMMENT_BLOCK.sub(lambda m: "\n" * m.group().count("\n"), content)
    content = _COMMENT_LINE.sub("", content)
    return content


def _parse_variables_from_block(block_type: str, block_body: str) -> list[Variable]:
    """Parse variable declarations from a VAR block."""
    var_class_key = block_type.strip().upper()
    # Normalize multi-word var class
    if "RETAIN" in var_class_key:
        var_class = VarClass.RETAIN
    elif "CONSTANT" in var_class_key:
        var_class = VarClass.CONSTANT
    else:
        var_class = _VAR_CLASS_MAP.get(var_class_key, VarClass.LOCAL)

    variables = []
    for match in _VAR_DECL_RE.finditer(block_body):
        name = match.group(1)
        address = match.group(2)
        data_type = match.group(3).strip()
        initial_value = match.group(4)
        if initial_value:
            initial_value = initial_value.strip()

        variables.append(Variable(
            name=name,
            data_type=data_type,
            initial_value=initial_value,
            var_class=var_class,
            address=address,
        ))
    return variables


# Named parameter patterns inside FB calls: FB(ParamName := value, ...)
_FB_CALL_PARAMS_RE = re.compile(
    r"(\w+)\s*\(\s*(.*?)\s*\)",
    re.DOTALL,
)
_PARAM_NAME_RE = re.compile(r"(\w+)\s*:=")

# Time/numeric literal prefixes: T#, TIME#, D#, DATE#, DT#, TOD#, INT#, etc.
_LITERAL_PREFIX_RE = re.compile(
    r"\b(T|TIME|D|DATE|DT|TOD|LTIME|INT|UINT|DINT|UDINT|REAL|LREAL|BOOL"
    r"|BYTE|WORD|DWORD|LWORD|SINT|USINT|LINT|ULINT)#",
    re.IGNORECASE,
)


def _extract_fb_call_param_names(body: str) -> set[str]:
    """Extract named parameter names from inside function block calls.

    In Motor1(Enable := TRUE, SpeedRef := 1500.0), extracts {Enable, SpeedRef}.
    These are FB interface members, not standalone symbols.
    """
    params = set()
    for m in _FB_CALL_PARAMS_RE.finditer(body):
        args_str = m.group(2)
        for pm in _PARAM_NAME_RE.finditer(args_str):
            params.add(pm.group(1))
    return params


def extract_referenced_symbols(st_body: str) -> set[str]:
    """Extract all identifiers referenced in an ST body (for analysis).

    Handles:
    - Dotted member access (Timer1.Q → only Timer1 is a symbol)
    - Named params in FB calls (FB(IN := x) → IN is not an independent symbol)
    - Literal prefixes (T#3s → T is not a symbol)
    """
    cleaned = _strip_comments(st_body)
    cleaned = _STRING_LITERAL.sub("", cleaned)

    # Collect named parameter names from FB calls — these are not standalone symbols
    fb_param_names = _extract_fb_call_param_names(cleaned)

    # Collect literal prefix identifiers — these are not symbols
    literal_prefixes = set()
    for m in _LITERAL_PREFIX_RE.finditer(cleaned):
        literal_prefixes.add(m.group(1))

    symbols = set()
    for match in _DOTTED_IDENT_RE.finditer(cleaned):
        full = match.group(1)
        root = full.split(".")[0]
        if root.upper() not in _ST_KEYWORDS and not root[0].isdigit():
            # Skip literal prefixes (T from T#3s)
            if root in literal_prefixes:
                continue
            symbols.add(root)

    # Remove FB call parameter names that only appear as named params
    # (e.g., 'IN', 'PT', 'Enable', 'SpeedRef' when used as FB(IN := x))
    symbols -= fb_param_names

    return symbols


def extract_fb_calls(st_body: str) -> set[str]:
    """Extract function block / function call names from ST body."""
    cleaned = _strip_comments(st_body)
    cleaned = _STRING_LITERAL.sub("", cleaned)

    calls = set()
    for match in _FB_CALL_RE.finditer(cleaned):
        name = match.group(1)
        if name.upper() not in _ST_KEYWORDS:
            calls.add(name)
    return calls


def parse_st_file(path: Path) -> Project:
    """Parse a Structured Text file into the internal Project model."""
    content = path.read_text(encoding="utf-8", errors="replace")
    cleaned = _strip_comments(content)

    project = Project(
        name=path.stem,
        source_format=SourceFormat.STRUCTURED_TEXT,
    )

    # Find POUs
    pou_headers = list(_POU_HEADER_RE.finditer(cleaned))

    if pou_headers:
        for i, match in enumerate(pou_headers):
            pou_type_str = match.group(1).upper()
            name = match.group(2)
            return_type = match.group(3)

            pou_type_map = {
                "PROGRAM": POUType.PROGRAM,
                "FUNCTION_BLOCK": POUType.FUNCTION_BLOCK,
                "FUNCTION": POUType.FUNCTION,
            }
            pou_type = pou_type_map.get(pou_type_str, POUType.PROGRAM)

            # Find end of POU
            if i + 1 < len(pou_headers):
                pou_section = cleaned[match.start():pou_headers[i + 1].start()]
            else:
                pou_section = cleaned[match.start():]

            # Search for proper END_ marker
            end_match = re.search(rf"END_{pou_type_str}", pou_section, re.IGNORECASE)
            if end_match:
                pou_section = pou_section[:end_match.end()]

            # Parse variables
            variables: list[Variable] = []
            for var_match in _VAR_BLOCK_RE.finditer(pou_section):
                block_type = var_match.group(1)
                block_body = var_match.group(2)
                variables.extend(_parse_variables_from_block(block_type, block_body))

            # Extract body (after last END_VAR, before END_<POU>)
            body = ""
            last_end_var = -1
            for ev_match in re.finditer(r"END_VAR", pou_section, re.IGNORECASE):
                last_end_var = ev_match.end()

            if last_end_var >= 0 and end_match:
                body = pou_section[last_end_var:end_match.start()].strip()
            elif last_end_var < 0 and end_match:
                header_end = match.end() - match.start()
                body = pou_section[header_end:end_match.start()].strip()

            project.pous.append(POU(
                name=name,
                pou_type=pou_type,
                language=Language.ST,
                return_type=return_type,
                variables=variables,
                body=body,
            ))
    else:
        # No POU header — treat entire file as a standalone program
        variables: list[Variable] = []
        for var_match in _VAR_BLOCK_RE.finditer(cleaned):
            block_type = var_match.group(1)
            block_body = var_match.group(2)
            variables.extend(_parse_variables_from_block(block_type, block_body))

        # Separate global vars from local vars
        global_vars = [v for v in variables if v.var_class == VarClass.GLOBAL]
        variables = [v for v in variables if v.var_class != VarClass.GLOBAL]
        project.global_vars.extend(global_vars)

        # Remaining content as body
        body = cleaned.strip()
        for var_match in _VAR_BLOCK_RE.finditer(cleaned):
            body = body.replace(var_match.group(0), "").strip()

        if body or variables:
            project.pous.append(POU(
                name=path.stem,
                pou_type=POUType.PROGRAM,
                language=Language.ST,
                variables=variables,
                body=body,
            ))

    return project
