"""V2→V3 compatibility checker — detect breaking changes between CODESYS versions."""

from __future__ import annotations

import re

from codesys_migrator.models.project import Finding, Project, Severity


def check_v2_v3_compatibility(project: Project) -> list[Finding]:
    """Check for V2→V3 compatibility issues."""
    findings: list[Finding] = []

    findings.extend(_check_string_lengths(project))
    findings.extend(_check_implicit_conversions(project))
    findings.extend(_check_namespace_conflicts(project))
    findings.extend(_check_array_indexing(project))

    return findings


def _check_string_lengths(project: Project) -> list[Finding]:
    """V2 default STRING = STRING(80), V3 default = STRING(255).

    This can cause issues if code relies on the 80-char default.
    """
    findings = []

    for pou in project.pous:
        for var in pou.variables:
            if var.data_type.upper() == "STRING":
                findings.append(Finding(
                    severity=Severity.INFO,
                    category="string_length",
                    message=f"Unqualified STRING type: '{var.name}'",
                    location=f"{pou.name}",
                    suggestion=(
                        "V2 default is STRING(80), V3 default is STRING(255). "
                        "Consider specifying explicit length: STRING(80)."
                    ),
                ))

    for gv in project.global_vars:
        if gv.data_type.upper() == "STRING":
            findings.append(Finding(
                severity=Severity.INFO,
                category="string_length",
                message=f"Unqualified global STRING: '{gv.name}'",
                location="GLOBAL",
                suggestion="Specify explicit length to maintain V2 behavior: STRING(80).",
            ))

    return findings


# Pre-compiled patterns for implicit conversion detection
_CONVERSION_PATTERNS = [
    (re.compile(r"\bINT\s*:=\s*\w+\s*\*\s*\w+", re.IGNORECASE), "INT overflow risk — multiplication result may exceed INT range"),
    (re.compile(r"\bREAL\s*:=\s*\d+\s*/\s*\d+", re.IGNORECASE), "Integer division assigned to REAL — use REAL literals"),
]


def _check_implicit_conversions(project: Project) -> list[Finding]:
    """V3 is stricter about implicit type conversions."""
    from codesys_migrator.parser.st_parser import _strip_comments

    findings = []

    for pou in project.pous:
        if not pou.body:
            continue
        cleaned = _strip_comments(pou.body)
        for pattern, message in _CONVERSION_PATTERNS:
            if pattern.search(cleaned):
                findings.append(Finding(
                    severity=Severity.WARNING,
                    category="implicit_conversion",
                    message=message,
                    location=f"{pou.name}",
                    suggestion="V3 may require explicit type conversion functions.",
                ))

    return findings


def _check_namespace_conflicts(project: Project) -> list[Finding]:
    """V3 introduces namespaces — check for potential conflicts."""
    findings = []

    # V3 reserved namespace prefixes
    reserved_prefixes = {"SYS", "CMP", "CM", "PLCHandler", "IoMgr"}

    for pou in project.pous:
        for prefix in reserved_prefixes:
            if pou.name.upper().startswith(prefix.upper()):
                findings.append(Finding(
                    severity=Severity.WARNING,
                    category="namespace_conflict",
                    message=f"POU name '{pou.name}' starts with reserved V3 prefix '{prefix}'",
                    location=f"{pou.name}",
                    suggestion=f"Rename to avoid conflicts with CODESYS V3 system namespace.",
                ))

    return findings


def _check_array_indexing(project: Project) -> list[Finding]:
    """Check for array declarations that might have indexing issues in V3."""
    findings = []

    for pou in project.pous:
        for var in pou.variables:
            if "ARRAY" in var.data_type.upper():
                # Check for 0-based arrays (common in V2, sometimes problematic)
                match = re.search(r"ARRAY\s*\[\s*0\s*\.\.", var.data_type, re.IGNORECASE)
                if match:
                    findings.append(Finding(
                        severity=Severity.INFO,
                        category="array_indexing",
                        message=f"Zero-based array: '{var.name}' ({var.data_type})",
                        location=f"{pou.name}",
                        suggestion="Verify array bounds behavior matches V3 expectations.",
                    ))

    return findings
