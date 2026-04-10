"""Recovery strategy orchestrator — pipeline for recovering broken CODESYS projects."""

from __future__ import annotations

from rich.console import Console

from codesys_migrator.models.project import (
    Finding,
    LibraryStatus,
    Project,
    Severity,
)
from codesys_migrator.recovery.library_resolver import resolve_libraries, get_resolution_summary
from codesys_migrator.recovery.stub_generator import generate_stubs_for_library

console = Console()


def run_recovery(project: Project, strict: bool = False) -> Project:
    """Run the full recovery pipeline on a project.

    Pipeline:
    1. Resolve library references against known V2→V3 mappings
    2. Generate stubs for unmappable libraries
    3. Report remaining issues

    If strict=True, raises on any unresolved issue.
    If strict=False (best-effort), stubs everything possible and continues.
    """
    # Step 1: Resolve libraries
    console.print("\n[bold]Step 1:[/] Resolving library references...")
    resolved_libs = resolve_libraries(project)
    project.libraries = resolved_libs

    summary = get_resolution_summary(resolved_libs)
    for status, libs in summary.items():
        if libs:
            color = {"resolved": "green", "mapped": "cyan",
                     "stub_needed": "yellow", "unknown": "red"}.get(status, "white")
            for lib in libs:
                console.print(f"  [{color}]{status.upper():>12}[/] {lib}")

    # Step 2: Generate stubs for missing libraries
    stub_libs = [lib for lib in resolved_libs
                 if lib.status in (LibraryStatus.STUB_NEEDED, LibraryStatus.UNKNOWN)]

    if stub_libs:
        console.print(f"\n[bold]Step 2:[/] Generating stubs for {len(stub_libs)} unresolved libraries...")
        for lib in stub_libs:
            stubs = generate_stubs_for_library(lib, project)
            if stubs:
                for stub in stubs:
                    # Don't add duplicates
                    if not any(p.name == stub.name for p in project.pous):
                        project.pous.append(stub)
                        console.print(f"  [yellow]STUB[/] Generated: {stub.name} (from {lib.name})")
            else:
                console.print(f"  [dim]No unresolved FBs found for {lib.name}[/]")

            # Update status
            if lib.status == LibraryStatus.UNKNOWN and not strict:
                lib.status = LibraryStatus.STUB_NEEDED
    else:
        console.print("\n[bold]Step 2:[/] No stubs needed — all libraries resolved or mapped.")

    # Step 3: Binary project guidance
    if project.source_format.value == "pro_binary":
        console.print("\n[bold yellow]Note:[/] Binary .pro file detected.")
        console.print("  Full logic extraction requires manual export from CODESYS V2 IDE:")
        console.print("  [dim]  1. Open project in CODESYS V2.x IDE[/]")
        console.print("  [dim]  2. File → Export → Select all POUs[/]")
        console.print("  [dim]  3. Save as .exp file[/]")
        console.print("  [dim]  4. Run: codesys-migrator extract <file>.exp --out extracted/[/]")

    # Strict mode check
    if strict:
        unresolved = [lib for lib in project.libraries
                      if lib.status in (LibraryStatus.STUB_NEEDED, LibraryStatus.UNKNOWN)]
        if unresolved:
            names = ", ".join(lib.name for lib in unresolved)
            raise RuntimeError(
                f"Strict mode: {len(unresolved)} unresolved libraries: {names}"
            )

    return project
