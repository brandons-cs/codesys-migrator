"""CLI entrypoint for codesys-migrator — Typer-based with 5 commands."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from codesys_migrator.models.project import SourceFormat

app = typer.Typer(
    name="codesys-migrator",
    help="Recover, analyze, and migrate CODESYS V2.x projects to V3.5+",
    add_completion=False,
)
console = Console()


def _detect_format(path: Path) -> SourceFormat:
    """Detect input file format from extension."""
    suffix = path.suffix.lower()
    if suffix == ".xml":
        return SourceFormat.PLCOPEN_XML
    elif suffix == ".exp":
        return SourceFormat.EXP_V2
    elif suffix in (".st", ".txt"):
        return SourceFormat.STRUCTURED_TEXT
    elif suffix == ".pro":
        return SourceFormat.PRO_BINARY
    else:
        console.print(f"[yellow]Unknown file extension '{suffix}', treating as Structured Text[/]")
        return SourceFormat.STRUCTURED_TEXT


def _parse_project(path: Path, source_format: SourceFormat):
    """Parse a project file into the internal model."""
    from codesys_migrator.parser.plcopen_xml import parse_plcopen_xml
    from codesys_migrator.parser.exp_parser import parse_exp_file
    from codesys_migrator.parser.st_parser import parse_st_file
    from codesys_migrator.parser.pro_binary import parse_pro_binary

    parsers = {
        SourceFormat.PLCOPEN_XML: parse_plcopen_xml,
        SourceFormat.EXP_V2: parse_exp_file,
        SourceFormat.STRUCTURED_TEXT: parse_st_file,
        SourceFormat.PRO_BINARY: parse_pro_binary,
    }
    parser_fn = parsers[source_format]
    return parser_fn(path)


@app.command()
def recover(
    input_path: Path = typer.Argument(..., help="Path to CODESYS project file (.pro, .exp, .xml)"),
    mode: str = typer.Option("best-effort", help="Recovery mode: 'strict' or 'best-effort'"),
    out: Optional[Path] = typer.Option(None, help="Output directory for recovered project"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose output"),
):
    """Recover a broken CODESYS V2.x project — detect issues and attempt fixes."""
    from codesys_migrator.recovery.strategies import run_recovery

    if not input_path.exists():
        console.print(f"[red]Error: File not found: {input_path}[/]")
        raise typer.Exit(1)

    console.print(f"[bold]Recovering project:[/] {input_path}")
    source_format = _detect_format(input_path)
    project = _parse_project(input_path, source_format)

    strict = mode == "strict"
    result = run_recovery(project, strict=strict)

    # Print summary
    console.print(f"\n[bold green]Recovery complete[/]")
    console.print(f"  POUs found: {len(result.pous)}")
    console.print(f"  Libraries: {len(result.libraries)}")

    resolved = sum(1 for lib in result.libraries if lib.status.value in ("resolved", "mapped"))
    unresolved = len(result.libraries) - resolved
    console.print(f"  Libraries resolved: {resolved}")
    if unresolved > 0:
        console.print(f"  [yellow]Libraries unresolved: {unresolved}[/]")

    # Write output if requested
    if out:
        out.mkdir(parents=True, exist_ok=True)
        for pou in result.pous:
            pou_file = out / f"{pou.name}.st"
            pou_file.write_text(pou.to_st(), encoding="utf-8")
        # Write project metadata
        meta_file = out / "project.json"
        meta_file.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"\n[bold]Output written to:[/] {out}")


@app.command()
def extract(
    input_path: Path = typer.Argument(..., help="Path to CODESYS project file"),
    out: Path = typer.Option("extracted", "--out", "-o", help="Output directory"),
    format: str = typer.Option("st", help="Output format: 'st' or 'xml'"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
):
    """Extract logic from a CODESYS project into Structured Text or PLCopen XML."""
    if not input_path.exists():
        console.print(f"[red]Error: File not found: {input_path}[/]")
        raise typer.Exit(1)

    console.print(f"[bold]Extracting from:[/] {input_path}")
    source_format = _detect_format(input_path)
    project = _parse_project(input_path, source_format)

    out.mkdir(parents=True, exist_ok=True)

    if format == "st":
        for pou in project.pous:
            pou_file = out / f"{pou.name}.st"
            pou_file.write_text(pou.to_st(), encoding="utf-8")
            console.print(f"  [green]✓[/] {pou_file.name}")
        for dt in project.data_types:
            dt_file = out / f"{dt.name}.st"
            dt_file.write_text(dt.to_st(), encoding="utf-8")
            console.print(f"  [green]✓[/] {dt_file.name}")
        if project.global_vars:
            gv_lines = ["VAR_GLOBAL"]
            for gv in project.global_vars:
                gv_lines.append(gv.to_declaration())
            gv_lines.append("END_VAR")
            gv_file = out / "GlobalVars.st"
            gv_file.write_text("\n".join(gv_lines), encoding="utf-8")
            console.print(f"  [green]✓[/] {gv_file.name}")
    elif format == "xml":
        from codesys_migrator.transformer.pou_builder import project_to_plcopen_xml
        xml_content = project_to_plcopen_xml(project)
        xml_file = out / f"{project.name}.xml"
        xml_file.write_text(xml_content, encoding="utf-8")
        console.print(f"  [green]✓[/] {xml_file.name}")

    # Always write project metadata
    meta_file = out / "project.json"
    meta_file.write_text(project.model_dump_json(indent=2), encoding="utf-8")
    console.print(f"  [green]✓[/] project.json")

    console.print(f"\n[bold green]Extraction complete:[/] {len(project.pous)} POUs, "
                  f"{len(project.data_types)} types → {out}")


@app.command()
def analyze(
    input_path: Path = typer.Argument(..., help="Path to extracted project dir or file"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="JSON report output path"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
):
    """Analyze extracted project for migration issues — unresolved symbols, deprecated patterns."""
    from codesys_migrator.analyzer.static_analysis import analyze_project
    from codesys_migrator.analyzer.report import print_report

    if not input_path.exists():
        console.print(f"[red]Error: Path not found: {input_path}[/]")
        raise typer.Exit(1)

    # If a directory, look for project.json or parse all .st files
    if input_path.is_dir():
        meta_file = input_path / "project.json"
        if meta_file.exists():
            from codesys_migrator.models.project import Project
            project = Project.model_validate_json(meta_file.read_text(encoding="utf-8"))
        else:
            # Parse all .st files in directory
            from codesys_migrator.models.project import Project
            project = Project(name=input_path.name)
            for st_file in sorted(input_path.glob("*.st")):
                from codesys_migrator.parser.st_parser import parse_st_file
                sub_project = parse_st_file(st_file)
                project.pous.extend(sub_project.pous)
                project.data_types.extend(sub_project.data_types)
                project.global_vars.extend(sub_project.global_vars)
    else:
        source_format = _detect_format(input_path)
        project = _parse_project(input_path, source_format)

    report = analyze_project(project)
    print_report(report, console)

    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"\n[bold]Report written to:[/] {output}")


@app.command()
def migrate(
    input_path: Path = typer.Argument(..., help="Path to extracted project dir or file"),
    target: str = typer.Option("v3", help="Target version: 'v3'"),
    out: Path = typer.Option("migrated", "--out", "-o", help="Output directory"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
):
    """Migrate extracted V2 project to V3.5+ compatible structure."""
    from codesys_migrator.transformer.v2_to_v3 import migrate_project

    if not input_path.exists():
        console.print(f"[red]Error: Path not found: {input_path}[/]")
        raise typer.Exit(1)

    # Load project
    if input_path.is_dir():
        meta_file = input_path / "project.json"
        if meta_file.exists():
            from codesys_migrator.models.project import Project
            project = Project.model_validate_json(meta_file.read_text(encoding="utf-8"))
        else:
            console.print("[red]Error: No project.json found. Run 'extract' first.[/]")
            raise typer.Exit(1)
    else:
        source_format = _detect_format(input_path)
        project = _parse_project(input_path, source_format)

    console.print(f"[bold]Migrating:[/] {project.name} → CODESYS V3.5+")
    migrated = migrate_project(project)

    out.mkdir(parents=True, exist_ok=True)
    for pou in migrated.pous:
        pou_file = out / f"{pou.name}.st"
        pou_file.write_text(pou.to_st(), encoding="utf-8")
        console.print(f"  [green]✓[/] {pou_file.name}")

    for dt in migrated.data_types:
        dt_file = out / f"{dt.name}.st"
        dt_file.write_text(dt.to_st(), encoding="utf-8")
        console.print(f"  [green]✓[/] {dt_file.name}")

    # Write PLCopen XML
    from codesys_migrator.transformer.pou_builder import project_to_plcopen_xml
    xml_content = project_to_plcopen_xml(migrated)
    xml_file = out / f"{migrated.name}.xml"
    xml_file.write_text(xml_content, encoding="utf-8")
    console.print(f"  [green]✓[/] {xml_file.name}")

    # Write project metadata
    meta_file = out / "project.json"
    meta_file.write_text(migrated.model_dump_json(indent=2), encoding="utf-8")
    console.print(f"  [green]✓[/] project.json")

    console.print(f"\n[bold green]Migration complete:[/] {len(migrated.pous)} POUs → {out}")


@app.command()
def target(
    input_path: Path = typer.Argument(
        "migrated", help="Path to migrated project directory"
    ),
    device: str = typer.Option("raspberrypi", help="Target device: 'raspberrypi'"),
    out: Path = typer.Option("deploy", "--out", "-o", help="Output directory"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
):
    """Adapt migrated project for a target device (e.g., Raspberry Pi)."""
    from codesys_migrator.targets.raspberry_pi import adapt_for_rpi

    if not input_path.exists():
        console.print(f"[red]Error: Path not found: {input_path}[/]")
        raise typer.Exit(1)

    if device != "raspberrypi":
        console.print(f"[red]Error: Unsupported device '{device}'. Supported: raspberrypi[/]")
        raise typer.Exit(1)

    # Load project
    meta_file = input_path / "project.json"
    if not meta_file.exists():
        console.print("[red]Error: No project.json found. Run 'migrate' first.[/]")
        raise typer.Exit(1)

    from codesys_migrator.models.project import Project
    project = Project.model_validate_json(meta_file.read_text(encoding="utf-8"))

    console.print(f"[bold]Targeting:[/] {project.name} → Raspberry Pi")
    adapted = adapt_for_rpi(project)

    out.mkdir(parents=True, exist_ok=True)
    for pou in adapted.pous:
        pou_file = out / f"{pou.name}.st"
        pou_file.write_text(pou.to_st(), encoding="utf-8")

    from codesys_migrator.transformer.pou_builder import project_to_plcopen_xml
    xml_content = project_to_plcopen_xml(adapted)
    xml_file = out / f"{adapted.name}.xml"
    xml_file.write_text(xml_content, encoding="utf-8")

    meta_out = out / "project.json"
    meta_out.write_text(adapted.model_dump_json(indent=2), encoding="utf-8")

    console.print(f"\n[bold green]Target adaptation complete:[/] → {out}")
    console.print(f"  Device: CODESYS Control for Raspberry Pi SL")
    console.print(f"  Import {adapted.name}.xml into CODESYS V3.5+ IDE")


if __name__ == "__main__":
    app()
