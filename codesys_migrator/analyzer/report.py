"""Report generator — JSON and CLI-formatted analysis reports."""

from __future__ import annotations

from rich.console import Console
from rich.table import Table

from codesys_migrator.models.project import AnalysisReport, Severity


def print_report(report: AnalysisReport, console: Console | None = None) -> None:
    """Print a formatted analysis report to the console."""
    if console is None:
        console = Console()

    console.print(f"\n[bold]Analysis Report: {report.project_name}[/]")
    console.print(f"  Source format: {report.source_format.value}")
    console.print(f"  POUs: {report.total_pous}")
    console.print(f"  Variables: {report.total_variables}")
    console.print(f"  Data types: {report.total_data_types}")

    # Library status
    if report.libraries:
        console.print(f"\n[bold]Libraries ({len(report.libraries)}):[/]")
        lib_table = Table(show_header=True, header_style="bold")
        lib_table.add_column("Library")
        lib_table.add_column("Status")
        lib_table.add_column("Mapped To")

        for lib in report.libraries:
            status_color = {
                "resolved": "green",
                "mapped": "cyan",
                "stub_needed": "yellow",
                "unknown": "red",
            }.get(lib.status.value, "white")
            lib_table.add_row(
                lib.name,
                f"[{status_color}]{lib.status.value}[/]",
                lib.mapped_to or "—",
            )
        console.print(lib_table)

    # Findings
    if report.findings:
        console.print(f"\n[bold]Findings ({len(report.findings)}):[/]")

        # Summary counts
        error_count = len(report.errors)
        warn_count = len(report.warnings)
        info_count = len(report.infos)
        console.print(
            f"  [red]{error_count} errors[/]  "
            f"[yellow]{warn_count} warnings[/]  "
            f"[blue]{info_count} info[/]"
        )

        # Findings table
        findings_table = Table(show_header=True, header_style="bold", expand=True)
        findings_table.add_column("Sev", width=4, no_wrap=True)
        findings_table.add_column("Category", width=18)
        findings_table.add_column("Location", width=12)
        findings_table.add_column("Message", ratio=2)
        findings_table.add_column("Suggestion", ratio=3)

        for finding in report.findings:
            sev_color = {
                Severity.ERROR: "red",
                Severity.WARNING: "yellow",
                Severity.INFO: "blue",
            }.get(finding.severity, "white")

            sev_icon = {
                Severity.ERROR: "ERR",
                Severity.WARNING: "WARN",
                Severity.INFO: "INFO",
            }.get(finding.severity, "?")

            findings_table.add_row(
                f"[{sev_color}]{sev_icon}[/]",
                finding.category,
                finding.location or "—",
                finding.message,
                finding.suggestion or "—",
            )

        console.print(findings_table)
    else:
        console.print("\n[bold green]No issues found.[/]")
