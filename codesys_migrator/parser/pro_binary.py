"""CODESYS V2 .pro binary metadata extractor.

CODESYS V2 .pro files are proprietary binary format. We cannot extract
full logic without the CODESYS IDE, but we can extract useful metadata:
- Project version information
- Library references (embedded as strings)
- POU names and symbol names
- Task configuration hints

This parser clearly communicates what it can and cannot extract.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

from codesys_migrator.models.project import (
    LibraryRef,
    LibraryStatus,
    POU,
    POUType,
    Project,
    SourceFormat,
    Finding,
    Severity,
)


def _scan_for_strings(data: bytes, min_length: int = 4) -> list[str]:
    """Extract printable ASCII strings from binary data."""
    strings = []
    current = []

    for byte in data:
        if 0x20 <= byte < 0x7F:
            current.append(chr(byte))
        else:
            if len(current) >= min_length:
                strings.append("".join(current))
            current = []

    if len(current) >= min_length:
        strings.append("".join(current))

    return strings


def _detect_version(strings: list[str]) -> str | None:
    """Detect CODESYS version from embedded strings."""
    version_patterns = [
        re.compile(r"V?(\d+\.\d+\.\d+\.\d+)"),
        re.compile(r"CoDeSys\s+V(\d+\.\d+)"),
        re.compile(r"CODESYS\s+V?(\d+\.\d+)"),
    ]
    for s in strings:
        for pattern in version_patterns:
            match = pattern.search(s)
            if match:
                return match.group(1)
    return None


def _find_libraries(strings: list[str]) -> list[str]:
    """Find library references from embedded strings."""
    libs = set()
    lib_pattern = re.compile(r"(\w+\.lib)", re.IGNORECASE)

    for s in strings:
        for match in lib_pattern.finditer(s):
            lib_name = match.group(1)
            # Filter out false positives
            if len(lib_name) > 4:
                libs.add(lib_name)

    return sorted(libs)


def _find_pou_names(strings: list[str]) -> list[str]:
    """Find potential POU names from embedded strings."""
    pou_indicators = {"PROGRAM", "FUNCTION_BLOCK", "FUNCTION", "PLC_PRG"}
    names = []
    seen = set()

    for i, s in enumerate(strings):
        s_upper = s.strip().upper()
        if s_upper in pou_indicators:
            # Next meaningful string might be the POU name
            for j in range(i + 1, min(i + 5, len(strings))):
                candidate = strings[j].strip()
                if (re.match(r"^[A-Za-z_]\w*$", candidate)
                        and candidate.upper() not in pou_indicators
                        and len(candidate) > 1
                        and candidate not in seen):
                    names.append(candidate)
                    seen.add(candidate)
                    break
        elif s_upper == "PLC_PRG" and "PLC_PRG" not in seen:
            names.append("PLC_PRG")
            seen.add("PLC_PRG")

    # Also look for common POU naming patterns
    pou_name_pattern = re.compile(r"^(PLC_PRG|Main|MainTask)\b", re.IGNORECASE)
    for s in strings:
        candidate = s.strip()
        if pou_name_pattern.match(candidate) and candidate not in seen:
            names.append(candidate)
            seen.add(candidate)

    return names


def _read_header(data: bytes) -> dict[str, str]:
    """Read what we can from the binary file header."""
    metadata = {}

    # Look for "CoDeSys" magic string
    codesys_idx = data.find(b"CoDeSys")
    if codesys_idx >= 0:
        metadata["format"] = "CoDeSys V2"
        # Try to read nearby version info
        region = data[codesys_idx:codesys_idx + 100]
        region_str = region.decode("ascii", errors="ignore")
        ver_match = re.search(r"V(\d+\.\d+)", region_str)
        if ver_match:
            metadata["ide_version"] = ver_match.group(1)

    # Check for WAGO identifier
    if b"WAGO" in data[:2048] or b"wago" in data[:2048]:
        metadata["vendor"] = "WAGO"

    # File size
    metadata["file_size"] = str(len(data))

    return metadata


def parse_pro_binary(path: Path) -> Project:
    """Extract metadata from a CODESYS V2 .pro binary project file.

    This parser extracts what metadata is possible without proprietary
    format documentation. It CANNOT extract full program logic — that
    requires exporting from the CODESYS V2 IDE (File → Export).
    """
    # Guard against unreasonably large files (DoS prevention)
    file_size = path.stat().st_size
    max_size = 500 * 1024 * 1024  # 500 MB
    if file_size > max_size:
        raise ValueError(
            f"File too large ({file_size / 1024 / 1024:.0f} MB). "
            f"Maximum supported size is {max_size / 1024 / 1024:.0f} MB."
        )

    data = path.read_bytes()

    project = Project(
        name=path.stem,
        source_format=SourceFormat.PRO_BINARY,
    )

    # Read header metadata
    header_meta = _read_header(data)
    project.metadata.update(header_meta)

    # Extract all embedded strings
    strings = _scan_for_strings(data, min_length=3)

    # Detect version
    version = _detect_version(strings)
    if version:
        project.source_version = version
        project.metadata["detected_version"] = version

    # Find libraries
    lib_names = _find_libraries(strings)
    for lib_name in lib_names:
        project.libraries.append(LibraryRef(
            name=lib_name,
            status=LibraryStatus.UNKNOWN,
            file_path=lib_name,
        ))

    # Find POU names (we can detect names but not extract their logic)
    pou_names = _find_pou_names(strings)
    for pou_name in pou_names:
        project.pous.append(POU(
            name=pou_name,
            pou_type=POUType.PROGRAM,  # Best guess — can't determine from binary
            body=f"(* Logic could not be extracted from binary .pro file.\n"
                 f"   Export from CODESYS V2 IDE: File > Export > Select All POUs > Save as .exp\n"
                 f"   Then run: codesys-migrator extract {path.name.replace('.pro', '.exp')} *)",
        ))

    # Add metadata about what we found vs what we couldn't
    project.metadata["extraction_note"] = (
        "Binary .pro file — metadata only. "
        "Full logic extraction requires manual export from CODESYS V2 IDE."
    )
    project.metadata["pou_names_detected"] = str(len(pou_names))
    project.metadata["libraries_detected"] = str(len(lib_names))

    # Scan for additional useful strings
    useful_patterns = {
        "task_config": re.compile(r"(MainTask|Task\d+|CycleTask)", re.IGNORECASE),
        "io_config": re.compile(r"(%[IQM][XBWDL]?\d+[\.\d]*)", re.IGNORECASE),
    }

    for key, pattern in useful_patterns.items():
        matches = set()
        for s in strings:
            for m in pattern.finditer(s):
                matches.add(m.group(1))
        if matches:
            project.metadata[key] = ", ".join(sorted(matches))

    return project
