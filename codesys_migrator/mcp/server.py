"""MCP (Model Context Protocol) server scaffold.

Exposes analyze_project and migrate_project as MCP tools.
This is a scaffold only — full implementation deferred.
"""

from __future__ import annotations

import json
from pathlib import Path


# MCP tool definitions (for future integration with mcp SDK)
MCP_TOOLS = [
    {
        "name": "analyze_project",
        "description": (
            "Analyze a CODESYS project for migration issues. "
            "Detects unresolved symbols, deprecated patterns, and V2/V3 compatibility problems."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {
                    "type": "string",
                    "description": "Path to the CODESYS project file or extracted directory",
                },
                "format": {
                    "type": "string",
                    "enum": ["auto", "xml", "exp", "st", "pro"],
                    "description": "Input format (auto-detected if not specified)",
                    "default": "auto",
                },
            },
            "required": ["project_path"],
        },
    },
    {
        "name": "migrate_project",
        "description": (
            "Migrate a CODESYS V2.x project to V3.5+ compatible format. "
            "Handles type mapping, library resolution, and syntax transformation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {
                    "type": "string",
                    "description": "Path to the CODESYS project file or extracted directory",
                },
                "target_version": {
                    "type": "string",
                    "description": "Target CODESYS version",
                    "default": "v3.5",
                },
                "target_device": {
                    "type": "string",
                    "enum": ["generic", "raspberrypi"],
                    "description": "Target device platform",
                    "default": "generic",
                },
                "output_path": {
                    "type": "string",
                    "description": "Output directory for migrated project",
                },
            },
            "required": ["project_path"],
        },
    },
]


def handle_analyze_project(project_path: str, format: str = "auto") -> dict:
    """Handle analyze_project MCP tool call.

    Returns structured analysis report as JSON-serializable dict.
    """
    from codesys_migrator.cli.main import _detect_format, _parse_project
    from codesys_migrator.analyzer.static_analysis import analyze_project
    from codesys_migrator.models.project import SourceFormat

    path = Path(project_path)
    if not path.exists():
        return {"error": f"File not found: {project_path}"}

    if path.is_dir():
        meta_file = path / "project.json"
        if meta_file.exists():
            from codesys_migrator.models.project import Project
            project = Project.model_validate_json(meta_file.read_text(encoding="utf-8"))
        else:
            return {"error": "No project.json found in directory. Run extract first."}
    else:
        source_format = _detect_format(path)
        project = _parse_project(path, source_format)

    report = analyze_project(project)
    return report.model_dump()


def handle_migrate_project(
    project_path: str,
    target_version: str = "v3.5",
    target_device: str = "generic",
    output_path: str | None = None,
) -> dict:
    """Handle migrate_project MCP tool call.

    Returns migration result summary as JSON-serializable dict.
    """
    from codesys_migrator.cli.main import _detect_format, _parse_project
    from codesys_migrator.transformer.v2_to_v3 import migrate_project

    path = Path(project_path)
    if not path.exists():
        return {"error": f"File not found: {project_path}"}

    if path.is_dir():
        meta_file = path / "project.json"
        if meta_file.exists():
            from codesys_migrator.models.project import Project
            project = Project.model_validate_json(meta_file.read_text(encoding="utf-8"))
        else:
            return {"error": "No project.json found in directory."}
    else:
        source_format = _detect_format(path)
        project = _parse_project(path, source_format)

    migrated = migrate_project(project)

    if target_device == "raspberrypi":
        from codesys_migrator.targets.raspberry_pi import adapt_for_rpi
        migrated = adapt_for_rpi(migrated)

    # Write output if path specified
    if output_path:
        out = Path(output_path)
        out.mkdir(parents=True, exist_ok=True)
        for pou in migrated.pous:
            pou_file = out / f"{pou.name}.st"
            pou_file.write_text(pou.to_st(), encoding="utf-8")
        meta_file = out / "project.json"
        meta_file.write_text(migrated.model_dump_json(indent=2), encoding="utf-8")

    return {
        "status": "success",
        "project_name": migrated.name,
        "pous_migrated": len(migrated.pous),
        "data_types_migrated": len(migrated.data_types),
        "target_version": migrated.target_version,
        "target_device": target_device,
        "output_path": output_path,
    }


def get_tool_definitions() -> list[dict]:
    """Return MCP tool definitions for registration."""
    return MCP_TOOLS
