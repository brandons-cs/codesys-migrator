"""MCP (Model Context Protocol) server for codesys-migrator.

Exposes analyze_project, migrate_project, and recover_project as MCP tools.
Connect from VS Code, Claude Desktop, or any MCP-compatible client.

Usage:
    # stdio transport (VS Code / Claude Desktop)
    python -m codesys_migrator.mcp.server

    # Or via the installed script
    codesys-migrator-mcp
"""

from __future__ import annotations

import json
from pathlib import Path

from mcp.server import FastMCP

mcp = FastMCP(
    name="codesys-migrator",
    instructions=(
        "CODESYS PLC migration assistant. "
        "Recovers, analyzes, and migrates CODESYS V2.x projects to V3.5+. "
        "Accepts .exp, .st, .xml, and .pro files."
    ),
)


def _load_project(project_path: str) -> "Project":
    """Load a project from file or directory."""
    from codesys_migrator.cli.main import _detect_format, _parse_project
    from codesys_migrator.models.project import Project

    path = Path(project_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Path not found: {project_path}")

    if path.is_dir():
        meta_file = path / "project.json"
        if meta_file.exists():
            try:
                return Project.model_validate_json(meta_file.read_text(encoding="utf-8"))
            except Exception as exc:
                raise ValueError(
                    f"Failed to load project.json: {exc}. "
                    f"File may be corrupted — try regenerating with 'extract'."
                ) from exc
        # Parse all .st files
        project = Project(name=path.name)
        from codesys_migrator.parser.st_parser import parse_st_file
        for st_file in sorted(path.glob("*.st")):
            sub = parse_st_file(st_file)
            project.pous.extend(sub.pous)
            project.data_types.extend(sub.data_types)
            project.global_vars.extend(sub.global_vars)
        if not project.pous:
            raise FileNotFoundError(
                "No project.json or .st files found in directory."
            )
        return project
    else:
        fmt = _detect_format(path)
        return _parse_project(path, fmt)


@mcp.tool(
    name="analyze_project",
    description=(
        "Analyze a CODESYS project for migration issues. "
        "Detects unresolved symbols, deprecated patterns, "
        "V2/V3 compatibility problems, and unsafe code patterns. "
        "Accepts a path to a project file (.exp, .st, .xml, .pro) "
        "or a directory containing extracted .st files."
    ),
)
def analyze_project(project_path: str) -> str:
    """Analyze a CODESYS project and return a JSON report."""
    from codesys_migrator.analyzer.static_analysis import analyze_project as _analyze

    project = _load_project(project_path)
    report = _analyze(project)
    return json.dumps(report.model_dump(), indent=2)


@mcp.tool(
    name="migrate_project",
    description=(
        "Migrate a CODESYS V2.x project to V3.5+ compatible format. "
        "Handles type mapping, library resolution, deprecated FB replacement, "
        "and syntax transformation. Optionally adapts for Raspberry Pi. "
        "Returns a summary and writes output files to output_path."
    ),
)
def migrate_project(
    project_path: str,
    output_path: str = "migrated",
    target_device: str = "generic",
) -> str:
    """Migrate a V2 project to V3.5+ and write output files."""
    from codesys_migrator.transformer.v2_to_v3 import migrate_project as _migrate
    from codesys_migrator.transformer.pou_builder import project_to_plcopen_xml

    project = _load_project(project_path)
    migrated = _migrate(project)

    if target_device == "raspberrypi":
        from codesys_migrator.targets.raspberry_pi import adapt_for_rpi
        migrated = adapt_for_rpi(migrated)

    out = Path(output_path).resolve()
    out.mkdir(parents=True, exist_ok=True)

    for pou in migrated.pous:
        (out / f"{pou.name}.st").write_text(pou.to_st(), encoding="utf-8")
    for dt in migrated.data_types:
        (out / f"{dt.name}.st").write_text(dt.to_st(), encoding="utf-8")

    xml_content = project_to_plcopen_xml(migrated)
    (out / f"{migrated.name}.xml").write_text(xml_content, encoding="utf-8")
    (out / "project.json").write_text(
        migrated.model_dump_json(indent=2), encoding="utf-8"
    )

    return json.dumps({
        "status": "success",
        "project_name": migrated.name,
        "pous_migrated": len(migrated.pous),
        "data_types_migrated": len(migrated.data_types),
        "target_version": migrated.target_version,
        "target_device": target_device,
        "output_path": str(out),
    }, indent=2)


@mcp.tool(
    name="recover_project",
    description=(
        "Recover a broken CODESYS V2.x project. "
        "Resolves library references, generates stub function blocks "
        "for missing libraries, and extracts usable logic. "
        "Returns a summary of resolved/unresolved items."
    ),
)
def recover_project(project_path: str, output_path: str = "recovered") -> str:
    """Recover a broken project and write extracted files."""
    from codesys_migrator.recovery.library_resolver import (
        resolve_libraries,
        get_resolution_summary,
    )
    from codesys_migrator.recovery.stub_generator import generate_stubs_for_library
    from codesys_migrator.models.project import LibraryStatus

    project = _load_project(project_path)

    # Resolve libraries
    project.libraries = resolve_libraries(project)
    summary = get_resolution_summary(project.libraries)

    # Generate stubs for unresolved
    stub_libs = [
        lib for lib in project.libraries
        if lib.status in (LibraryStatus.STUB_NEEDED, LibraryStatus.UNKNOWN)
    ]
    stubs_generated = []
    for lib in stub_libs:
        stubs = generate_stubs_for_library(lib, project)
        for stub in stubs:
            if not any(p.name == stub.name for p in project.pous):
                project.pous.append(stub)
                stubs_generated.append(stub.name)

    # Write output
    out = Path(output_path).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for pou in project.pous:
        (out / f"{pou.name}.st").write_text(pou.to_st(), encoding="utf-8")
    (out / "project.json").write_text(
        project.model_dump_json(indent=2), encoding="utf-8"
    )

    return json.dumps({
        "status": "success",
        "pous_recovered": len(project.pous),
        "libraries": summary,
        "stubs_generated": stubs_generated,
        "output_path": str(out),
    }, indent=2)


@mcp.tool(
    name="extract_project",
    description=(
        "Extract logic from a CODESYS project file into individual "
        "Structured Text files. Accepts .exp, .xml, .st, or .pro files."
    ),
)
def extract_project(
    project_path: str,
    output_path: str = "extracted",
) -> str:
    """Extract POUs from a project file and write to output directory."""
    project = _load_project(project_path)

    out = Path(output_path).resolve()
    out.mkdir(parents=True, exist_ok=True)

    files_written = []
    for pou in project.pous:
        f = out / f"{pou.name}.st"
        f.write_text(pou.to_st(), encoding="utf-8")
        files_written.append(pou.name)

    for dt in project.data_types:
        f = out / f"{dt.name}.st"
        f.write_text(dt.to_st(), encoding="utf-8")
        files_written.append(dt.name)

    (out / "project.json").write_text(
        project.model_dump_json(indent=2), encoding="utf-8"
    )

    return json.dumps({
        "status": "success",
        "project_name": project.name,
        "files_extracted": files_written,
        "output_path": str(out),
    }, indent=2)


def main() -> None:
    """Run the MCP server via stdio transport."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
