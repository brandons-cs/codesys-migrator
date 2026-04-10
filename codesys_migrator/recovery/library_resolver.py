"""Library resolver — detect missing libraries, map to V3 equivalents, flag stubs needed."""

from __future__ import annotations

from codesys_migrator.models.project import LibraryRef, LibraryStatus, Project
from codesys_migrator.utils.constants import V2_TO_V3_LIBRARY_MAP


def resolve_libraries(project: Project) -> list[LibraryRef]:
    """Resolve all library references against the known V2→V3 mapping.

    Returns updated library references with status set to:
    - RESOLVED: Standard IEC library, always available
    - MAPPED: Known V3 equivalent exists
    - STUB_NEEDED: No V3 equivalent, stubs must be generated
    - UNKNOWN: Not in knowledge base at all
    """
    resolved_libs = []

    for lib in project.libraries:
        lib_key = lib.name.lower().strip()

        if lib_key in V2_TO_V3_LIBRARY_MAP:
            mapping = V2_TO_V3_LIBRARY_MAP[lib_key]
            status_str = mapping["status"]
            status = LibraryStatus(status_str)

            resolved_libs.append(LibraryRef(
                name=lib.name,
                version=lib.version,
                vendor=lib.vendor,
                status=status,
                mapped_to=mapping["v3_name"] if mapping["v3_name"] else None,
                file_path=lib.file_path,
            ))
        else:
            resolved_libs.append(LibraryRef(
                name=lib.name,
                version=lib.version,
                vendor=lib.vendor,
                status=LibraryStatus.UNKNOWN,
                file_path=lib.file_path,
            ))

    return resolved_libs


def get_resolution_summary(libraries: list[LibraryRef]) -> dict[str, list[str]]:
    """Categorize libraries by resolution status."""
    summary: dict[str, list[str]] = {
        "resolved": [],
        "mapped": [],
        "stub_needed": [],
        "unknown": [],
    }
    for lib in libraries:
        summary[lib.status.value].append(lib.name)
    return summary
