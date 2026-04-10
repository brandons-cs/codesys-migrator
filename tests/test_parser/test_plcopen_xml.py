"""Tests for PLCopen XML parser."""

from __future__ import annotations

from pathlib import Path

from codesys_migrator.parser.plcopen_xml import parse_plcopen_xml
from codesys_migrator.models.project import POUType, SourceFormat, VarClass


def test_parse_plcopen_xml_basic(sample_xml_path: Path):
    project = parse_plcopen_xml(sample_xml_path)

    assert project.source_format == SourceFormat.PLCOPEN_XML
    assert project.name == "SampleProject"
    assert len(project.pous) == 3


def test_parse_plcopen_xml_pou_types(sample_xml_path: Path):
    project = parse_plcopen_xml(sample_xml_path)

    pou_map = {p.name: p for p in project.pous}
    assert "PLC_PRG" in pou_map
    assert "MotorController" in pou_map
    assert "CalculateAverage" in pou_map

    assert pou_map["PLC_PRG"].pou_type == POUType.PROGRAM
    assert pou_map["MotorController"].pou_type == POUType.FUNCTION_BLOCK
    assert pou_map["CalculateAverage"].pou_type == POUType.FUNCTION


def test_parse_plcopen_xml_variables(sample_xml_path: Path):
    project = parse_plcopen_xml(sample_xml_path)

    plc_prg = project.get_pou("PLC_PRG")
    assert plc_prg is not None
    assert len(plc_prg.variables) == 6

    motor_ctrl = project.get_pou("MotorController")
    assert motor_ctrl is not None
    inputs = motor_ctrl.variables_by_class(VarClass.INPUT)
    outputs = motor_ctrl.variables_by_class(VarClass.OUTPUT)
    assert len(inputs) == 2
    assert len(outputs) == 3


def test_parse_plcopen_xml_function_return_type(sample_xml_path: Path):
    project = parse_plcopen_xml(sample_xml_path)

    calc_avg = project.get_pou("CalculateAverage")
    assert calc_avg is not None
    assert calc_avg.return_type == "REAL"
    assert calc_avg.pou_type == POUType.FUNCTION


def test_parse_plcopen_xml_body(sample_xml_path: Path):
    project = parse_plcopen_xml(sample_xml_path)

    plc_prg = project.get_pou("PLC_PRG")
    assert plc_prg is not None
    assert "Timer1" in plc_prg.body
    assert "Motor1.Running" in plc_prg.body


def test_parse_plcopen_xml_data_types(sample_xml_path: Path):
    project = parse_plcopen_xml(sample_xml_path)

    assert len(project.data_types) == 1
    motor_data = project.data_types[0]
    assert motor_data.name == "MotorData"
    assert motor_data.kind == "STRUCT"
    assert len(motor_data.members) == 3


def test_parse_plcopen_xml_tasks(sample_xml_path: Path):
    project = parse_plcopen_xml(sample_xml_path)

    assert len(project.tasks) == 1
    task = project.tasks[0]
    assert task.name == "MainTask"
    assert task.priority == 1
    assert task.interval == "T#20ms"
    assert "PLC_PRG" in task.pou_refs


def test_parse_plcopen_xml_string_type(sample_xml_path: Path):
    project = parse_plcopen_xml(sample_xml_path)

    plc_prg = project.get_pou("PLC_PRG")
    status_var = next(v for v in plc_prg.variables if v.name == "StatusMessage")
    assert status_var.data_type == "STRING(80)"


def test_parse_plcopen_xml_io_address(sample_xml_path: Path):
    project = parse_plcopen_xml(sample_xml_path)

    plc_prg = project.get_pou("PLC_PRG")
    motor_var = next(v for v in plc_prg.variables if v.name == "Motor1")
    assert motor_var.address == "%QW0"
