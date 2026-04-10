"""Tests for static analysis engine."""

from __future__ import annotations

from pathlib import Path

from codesys_migrator.analyzer.static_analysis import analyze_project
from codesys_migrator.models.project import (
    POU,
    POUType,
    Project,
    Severity,
    SourceFormat,
    Variable,
    VarClass,
)


def test_analyze_detects_deprecated_fb():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        pous=[
            POU(
                name="Main",
                pou_type=POUType.PROGRAM,
                variables=[
                    Variable(name="t", data_type="DWORD", var_class=VarClass.LOCAL),
                ],
                body="t := SysTimeGetMs();",
            ),
        ],
    )
    report = analyze_project(project)

    deprecated = [f for f in report.findings if f.category == "deprecated_fb"]
    assert len(deprecated) >= 1
    assert "SysTimeGetMs" in deprecated[0].message


def test_analyze_detects_unused_variables():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        pous=[
            POU(
                name="Main",
                pou_type=POUType.PROGRAM,
                variables=[
                    Variable(name="UsedVar", data_type="INT", var_class=VarClass.LOCAL),
                    Variable(name="UnusedVar", data_type="REAL", var_class=VarClass.LOCAL),
                ],
                body="UsedVar := 42;",
            ),
        ],
    )
    report = analyze_project(project)

    unused = [f for f in report.findings if f.category == "unused_variable"]
    unused_names = [f.message for f in unused]
    assert any("UnusedVar" in m for m in unused_names)


def test_analyze_detects_direct_io():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        pous=[
            POU(
                name="Main",
                pou_type=POUType.PROGRAM,
                variables=[
                    Variable(name="Sensor", data_type="BOOL", var_class=VarClass.INPUT,
                             address="%IX0.0"),
                ],
                body="IF Sensor THEN\n  ;\nEND_IF",
            ),
        ],
    )
    report = analyze_project(project)

    io_findings = [f for f in report.findings if f.category == "direct_io"]
    assert len(io_findings) >= 1


def test_analyze_string_compatibility():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        pous=[
            POU(
                name="Main",
                pou_type=POUType.PROGRAM,
                variables=[
                    Variable(name="Msg", data_type="STRING", var_class=VarClass.LOCAL),
                ],
                body="Msg := 'Hello';",
            ),
        ],
    )
    report = analyze_project(project)

    string_findings = [f for f in report.findings if f.category == "string_length"]
    assert len(string_findings) >= 1


def test_analyze_unsafe_pointer():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        pous=[
            POU(
                name="Main",
                pou_type=POUType.PROGRAM,
                variables=[
                    Variable(name="p", data_type="POINTER TO INT", var_class=VarClass.LOCAL),
                ],
                body="p := ADR(someVar);\nPOINTER TO something;",
            ),
        ],
    )
    report = analyze_project(project)

    unsafe = [f for f in report.findings if f.category == "unsafe_pattern"]
    assert len(unsafe) >= 1


def test_analyze_report_structure():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        pous=[
            POU(name="POU1", pou_type=POUType.PROGRAM,
                variables=[Variable(name="x", data_type="INT")],
                body="x := 1;"),
        ],
    )
    report = analyze_project(project)

    assert report.project_name == "TestProject"
    assert report.total_pous == 1
    assert report.total_variables == 1

    # Test JSON serialization
    json_str = report.model_dump_json()
    assert "TestProject" in json_str


def test_analyze_sample_xml(sample_xml_path: Path):
    from codesys_migrator.parser.plcopen_xml import parse_plcopen_xml

    project = parse_plcopen_xml(sample_xml_path)
    report = analyze_project(project)

    assert report.total_pous == 3
    assert isinstance(report.findings, list)
