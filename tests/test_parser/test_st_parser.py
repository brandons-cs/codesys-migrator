"""Tests for Structured Text parser."""

from __future__ import annotations

from pathlib import Path

from codesys_migrator.parser.st_parser import (
    parse_st_file,
    extract_referenced_symbols,
    extract_fb_calls,
)
from codesys_migrator.models.project import POUType, SourceFormat


def test_parse_st_basic(sample_st_path: Path):
    project = parse_st_file(sample_st_path)

    assert project.source_format == SourceFormat.STRUCTURED_TEXT
    assert len(project.pous) == 1


def test_parse_st_pou(sample_st_path: Path):
    project = parse_st_file(sample_st_path)

    pou = project.pous[0]
    assert pou.name == "GateControl"
    assert pou.pou_type == POUType.PROGRAM


def test_parse_st_variables(sample_st_path: Path):
    project = parse_st_file(sample_st_path)

    pou = project.pous[0]
    var_names = {v.name for v in pou.variables}
    assert "OpenCmd" in var_names
    assert "CloseCmd" in var_names
    assert "EmergencyStop" in var_names
    assert "GateOpen" in var_names
    assert "Position" in var_names
    assert "Readings" in var_names


def test_parse_st_body(sample_st_path: Path):
    project = parse_st_file(sample_st_path)

    pou = project.pous[0]
    assert "EmergencyStop" in pou.body
    assert "RETURN" in pou.body
    assert "Position" in pou.body


def test_extract_referenced_symbols():
    body = """
    Motor1.Speed := TargetSpeed;
    IF StartButton THEN
        Counter := Counter + 1;
        Timer1(IN := TRUE, PT := T#2s);
    END_IF
    """
    symbols = extract_referenced_symbols(body)
    assert "Motor1" in symbols
    assert "TargetSpeed" in symbols
    assert "StartButton" in symbols
    assert "Counter" in symbols
    assert "Timer1" in symbols
    # Member access — only root is a symbol, not member names
    assert "Speed" not in symbols
    # Named parameters (param := value) are not standalone symbols
    assert "IN" not in symbols
    assert "PT" not in symbols
    # Time literal prefix is not a symbol
    assert "T" not in symbols
    # Keywords should NOT be in symbols
    assert "IF" not in symbols
    assert "THEN" not in symbols
    assert "END_IF" not in symbols


def test_extract_fb_calls():
    body = """
    Timer1(IN := TRUE, PT := T#2s);
    Motor1(Enable := TRUE, Speed := 1500.0);
    result := ABS(value);
    IF StartButton THEN
        x := 5;
    END_IF
    """
    calls = extract_fb_calls(body)
    assert "Timer1" in calls
    assert "Motor1" in calls
    assert "ABS" in calls
    # Not a call
    assert "StartButton" not in calls


def test_parse_st_array_type(sample_st_path: Path):
    project = parse_st_file(sample_st_path)

    pou = project.pous[0]
    readings_var = next(
        (v for v in pou.variables if v.name == "Readings"), None
    )
    assert readings_var is not None
    assert "ARRAY" in readings_var.data_type
    assert "REAL" in readings_var.data_type
