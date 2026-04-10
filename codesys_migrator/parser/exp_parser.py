"""CODESYS V2 .exp file parser — parse IEC 61131-3 text export format."""

from __future__ import annotations

import re
from pathlib import Path

from codesys_migrator.models.project import (
    DataType,
    Language,
    LibraryRef,
    LibraryStatus,
    POU,
    POUType,
    Project,
    SourceFormat,
    Task,
    VarClass,
    Variable,
)

# Regex patterns for V2 export format parsing
_POU_HEADER_RE = re.compile(
    r"^(PROGRAM|FUNCTION_BLOCK|FUNCTION)\s+(\w+)(?:\s*:\s*(\w+))?",
    re.MULTILINE,
)
_VAR_BLOCK_RE = re.compile(
    r"^(VAR_INPUT|VAR_OUTPUT|VAR_IN_OUT|VAR_GLOBAL|VAR_EXTERNAL|VAR_TEMP|VAR(?:\s+RETAIN)?(?:\s+CONSTANT)?)\s*$"
    r"(.*?)"
    r"^END_VAR",
    re.MULTILINE | re.DOTALL,
)
_VAR_DECL_RE = re.compile(
    r"^\s*(\w+)\s*(?:AT\s+(%[IQM][XBWDL]?[\d.]+))?\s*:\s*(.+?)\s*(?::=\s*(.+?))?\s*;"
    r"(?:\s*\(\*\s*(.*?)\s*\*\))?",
    re.MULTILINE,
)
_TYPE_BLOCK_RE = re.compile(
    r"^TYPE\s+(\w+)\s*:\s*$"
    r"(.*?)"
    r"^END_TYPE",
    re.MULTILINE | re.DOTALL,
)
_TASK_CONFIG_RE = re.compile(
    r"TASK\s+(\w+)\s*\("
    r"(?:.*?INTERVAL\s*:=\s*(T#[\w]+))?"
    r"(?:.*?PRIORITY\s*:=\s*(\d+))?"
    r"\)",
    re.MULTILINE | re.DOTALL,
)
_LIBRARY_RE = re.compile(
    r"^\s*\(\*\s*Library\s*:\s*(.+?)\s*\*\)",
    re.MULTILINE,
)

_VAR_CLASS_MAP = {
    "VAR_INPUT": VarClass.INPUT,
    "VAR_OUTPUT": VarClass.OUTPUT,
    "VAR_IN_OUT": VarClass.IN_OUT,
    "VAR_GLOBAL": VarClass.GLOBAL,
    "VAR_EXTERNAL": VarClass.EXTERNAL,
    "VAR_TEMP": VarClass.TEMP,
    "VAR": VarClass.LOCAL,
    "VAR RETAIN": VarClass.RETAIN,
    "VAR CONSTANT": VarClass.CONSTANT,
}


def _parse_var_block(block_type: str, block_body: str) -> list[Variable]:
    """Parse variable declarations from a VAR block body."""
    var_class = _VAR_CLASS_MAP.get(block_type.strip(), VarClass.LOCAL)
    variables = []

    for match in _VAR_DECL_RE.finditer(block_body):
        name = match.group(1)
        address = match.group(2)
        data_type = match.group(3).strip()
        initial_value = match.group(4)
        comment = match.group(5)

        if initial_value:
            initial_value = initial_value.strip()

        variables.append(Variable(
            name=name,
            data_type=data_type,
            initial_value=initial_value,
            var_class=var_class,
            comment=comment,
            address=address,
        ))

    return variables


def _split_pous(content: str) -> list[tuple[str, str, str | None, str]]:
    """Split export content into individual POU sections.

    Returns list of (pou_type, name, return_type, full_body) tuples.
    """
    pous = []
    # Find all POU start positions
    starts = list(_POU_HEADER_RE.finditer(content))

    for i, match in enumerate(starts):
        pou_type_str = match.group(1)
        name = match.group(2)
        return_type = match.group(3)

        # Find the end of this POU
        end_pattern = f"END_{pou_type_str}"
        start_pos = match.start()

        if i + 1 < len(starts):
            search_region = content[start_pos:starts[i + 1].start()]
        else:
            search_region = content[start_pos:]

        end_idx = search_region.find(end_pattern)
        if end_idx >= 0:
            full_body = search_region[:end_idx + len(end_pattern)]
        else:
            full_body = search_region

        pous.append((pou_type_str, name, return_type, full_body))

    return pous


def _extract_body(pou_content: str, pou_type_str: str) -> str:
    """Extract the ST body from a POU section (everything after the last END_VAR)."""
    # Find the last END_VAR
    last_end_var = -1
    for match in re.finditer(r"END_VAR", pou_content):
        last_end_var = match.end()

    if last_end_var < 0:
        # No VAR blocks — body starts after the POU header line
        header_match = _POU_HEADER_RE.search(pou_content)
        if header_match:
            last_end_var = header_match.end()
        else:
            last_end_var = 0

    end_marker = f"END_{pou_type_str}"
    end_pos = pou_content.rfind(end_marker)
    if end_pos < 0:
        end_pos = len(pou_content)

    body = pou_content[last_end_var:end_pos].strip()
    return body


def parse_exp_file(path: Path) -> Project:
    """Parse a CODESYS V2 .exp export file into the internal Project model."""
    content = path.read_text(encoding="utf-8", errors="replace")

    project = Project(
        name=path.stem,
        source_format=SourceFormat.EXP_V2,
    )

    # Detect library references from comments
    for lib_match in _LIBRARY_RE.finditer(content):
        lib_name = lib_match.group(1).strip()
        project.libraries.append(LibraryRef(
            name=lib_name,
            status=LibraryStatus.UNKNOWN,
        ))

    # Parse POUs
    pou_type_map = {
        "PROGRAM": POUType.PROGRAM,
        "FUNCTION_BLOCK": POUType.FUNCTION_BLOCK,
        "FUNCTION": POUType.FUNCTION,
    }

    for pou_type_str, name, return_type, full_body in _split_pous(content):
        pou_type = pou_type_map.get(pou_type_str, POUType.PROGRAM)

        # Parse variable blocks
        variables: list[Variable] = []
        for var_match in _VAR_BLOCK_RE.finditer(full_body):
            block_type = var_match.group(1)
            block_body = var_match.group(2)
            variables.extend(_parse_var_block(block_type, block_body))

        # Extract ST body
        body = _extract_body(full_body, pou_type_str)

        project.pous.append(POU(
            name=name,
            pou_type=pou_type,
            language=Language.ST,
            return_type=return_type,
            variables=variables,
            body=body,
        ))

    # Parse global TYPE blocks
    for type_match in _TYPE_BLOCK_RE.finditer(content):
        type_name = type_match.group(1)
        type_body = type_match.group(2).strip()

        if "STRUCT" in type_body:
            # Parse struct members
            struct_body = re.sub(r"STRUCT\s*", "", type_body)
            struct_body = re.sub(r"END_STRUCT\s*;?\s*", "", struct_body)
            members = _parse_var_block("VAR", struct_body)
            project.data_types.append(DataType(
                name=type_name, kind="STRUCT", members=members,
            ))
        elif "(" in type_body:
            # Enum
            enum_vals = re.findall(r"(\w+)", type_body)
            project.data_types.append(DataType(
                name=type_name, kind="ENUM", enum_values=enum_vals,
            ))
        else:
            # Alias
            project.data_types.append(DataType(
                name=type_name, kind="ALIAS", base_type=type_body.strip().rstrip(";"),
            ))

    # Parse task configurations
    for task_match in _TASK_CONFIG_RE.finditer(content):
        task_name = task_match.group(1)
        interval = task_match.group(2)
        priority = int(task_match.group(3)) if task_match.group(3) else 1
        project.tasks.append(Task(
            name=task_name, priority=priority, interval=interval,
        ))

    return project
