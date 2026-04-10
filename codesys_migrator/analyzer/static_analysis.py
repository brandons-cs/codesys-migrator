"""Static analysis engine — detect unresolved symbols, deprecated patterns, unsafe code."""

from __future__ import annotations

import re

from codesys_migrator.models.project import (
    AnalysisReport,
    Finding,
    LibraryStatus,
    Project,
    Severity,
)
from codesys_migrator.analyzer.compatibility import check_v2_v3_compatibility
from codesys_migrator.parser.st_parser import extract_referenced_symbols, extract_fb_calls
from codesys_migrator.utils.constants import (
    IEC_STANDARD_FBS,
    IEC_STANDARD_FUNCTIONS,
    V2_DEPRECATED_FBS,
    V2_TO_V3_TYPE_MAP,
)


def _check_unresolved_symbols(project: Project) -> list[Finding]:
    """Detect symbols referenced in POU bodies but not declared anywhere."""
    findings = []

    # Build declared symbol table
    declared = project.all_symbols()
    declared.update(name.upper() for name in IEC_STANDARD_FBS)
    declared.update(name.upper() for name in IEC_STANDARD_FUNCTIONS)
    declared.update(V2_TO_V3_TYPE_MAP.keys())

    # Add enum values as declared symbols
    for dt in project.data_types:
        for val in dt.enum_values:
            declared.add(val.upper())

    for pou in project.pous:
        if not pou.body:
            continue

        # Add local variable names
        local_declared = set(declared)
        for v in pou.variables:
            local_declared.add(v.name.upper())
            local_declared.add(v.data_type.upper().split("(")[0].strip())

        referenced = extract_referenced_symbols(pou.body)
        for symbol in sorted(referenced):
            if symbol.upper() not in local_declared:
                findings.append(Finding(
                    severity=Severity.WARNING,
                    category="unresolved_symbol",
                    message=f"Unresolved symbol: '{symbol}'",
                    location=f"{pou.name}",
                    suggestion="Check if this is from a missing library or a typo.",
                ))

    return findings


def _check_deprecated_fbs(project: Project) -> list[Finding]:
    """Detect deprecated function blocks being used."""
    findings = []

    for pou in project.pous:
        if not pou.body:
            continue

        calls = extract_fb_calls(pou.body)
        for call_name in calls:
            if call_name in V2_DEPRECATED_FBS:
                info = V2_DEPRECATED_FBS[call_name]
                findings.append(Finding(
                    severity=Severity.WARNING,
                    category="deprecated_fb",
                    message=f"Deprecated function block: '{call_name}'",
                    location=f"{pou.name}",
                    suggestion=f"Replace with: {info['replacement']} ({info['notes']})",
                ))

    return findings


def _check_unused_variables(project: Project) -> list[Finding]:
    """Detect variables declared but never referenced in the POU body."""
    findings = []

    for pou in project.pous:
        if not pou.body:
            continue

        referenced = extract_referenced_symbols(pou.body)
        referenced_upper = {s.upper() for s in referenced}

        for var in pou.variables:
            if var.name.upper() not in referenced_upper:
                findings.append(Finding(
                    severity=Severity.INFO,
                    category="unused_variable",
                    message=f"Unused variable: '{var.name}' ({var.data_type})",
                    location=f"{pou.name}",
                    suggestion="Remove if not needed, or check for typos.",
                ))

    return findings


def _check_direct_io(project: Project) -> list[Finding]:
    """Flag direct I/O addresses that may need remapping for target device."""
    findings = []

    for pou in project.pous:
        for var in pou.variables:
            if var.address:
                findings.append(Finding(
                    severity=Severity.INFO,
                    category="direct_io",
                    message=f"Direct I/O address: {var.name} AT {var.address}",
                    location=f"{pou.name}",
                    suggestion="I/O addresses will need remapping for the target device.",
                ))

    for gv in project.global_vars:
        if gv.address:
            findings.append(Finding(
                severity=Severity.INFO,
                category="direct_io",
                message=f"Global direct I/O: {gv.name} AT {gv.address}",
                location="GLOBAL",
                suggestion="Remap to target device I/O configuration.",
            ))

    return findings


# Pre-compiled patterns for unsafe code detection
_POINTER_RE = re.compile(r"POINTER\s+TO", re.IGNORECASE)
_ADR_RE = re.compile(r"\bADR\s*\(", re.IGNORECASE)
_MEMMOVE_RE = re.compile(r"\b(MEMCPY|MEMSET|MEMMOVE)\s*\(", re.IGNORECASE)


def _check_unsafe_patterns(project: Project) -> list[Finding]:
    """Detect unsafe coding patterns."""
    findings = []

    for pou in project.pous:
        if not pou.body:
            continue

        # Pointer arithmetic
        if _POINTER_RE.search(pou.body):
            findings.append(Finding(
                severity=Severity.WARNING,
                category="unsafe_pattern",
                message="Pointer usage detected",
                location=f"{pou.name}",
                suggestion="Pointers may behave differently in V3. Review carefully.",
            ))

        # ADR() function (address-of)
        if _ADR_RE.search(pou.body):
            findings.append(Finding(
                severity=Severity.WARNING,
                category="unsafe_pattern",
                message="ADR() (address-of) usage detected",
                location=f"{pou.name}",
                suggestion="ADR behavior differs between V2 and V3. Verify memory layout.",
            ))

        # MEMCPY / MEMSET
        if _MEMMOVE_RE.search(pou.body):
            findings.append(Finding(
                severity=Severity.WARNING,
                category="unsafe_pattern",
                message="Direct memory manipulation detected",
                location=f"{pou.name}",
                suggestion="Use SysMem library functions in V3.",
            ))

    return findings


def analyze_project(project: Project) -> AnalysisReport:
    """Run full static analysis on a project."""
    # Auto-resolve libraries if they haven't been resolved yet
    if project.libraries and all(
        lib.status == LibraryStatus.UNKNOWN for lib in project.libraries
    ):
        from codesys_migrator.recovery.library_resolver import resolve_libraries
        project.libraries = resolve_libraries(project)

    findings: list[Finding] = []

    findings.extend(_check_unresolved_symbols(project))
    findings.extend(_check_deprecated_fbs(project))
    findings.extend(_check_unused_variables(project))
    findings.extend(_check_direct_io(project))
    findings.extend(_check_unsafe_patterns(project))
    findings.extend(check_v2_v3_compatibility(project))

    # Sort by severity
    severity_order = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
    findings.sort(key=lambda f: severity_order.get(f.severity, 3))

    return AnalysisReport(
        project_name=project.name,
        source_format=project.source_format,
        total_pous=len(project.pous),
        total_variables=sum(len(p.variables) for p in project.pous),
        total_data_types=len(project.data_types),
        libraries=project.libraries,
        findings=findings,
    )
