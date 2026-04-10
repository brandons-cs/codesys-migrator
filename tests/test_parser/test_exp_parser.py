"""Tests for CODESYS V2 .exp file parser."""

from __future__ import annotations

from pathlib import Path

from codesys_migrator.parser.exp_parser import parse_exp_file
from codesys_migrator.models.project import POUType, SourceFormat, VarClass


def test_parse_exp_basic(sample_exp_path: Path):
    project = parse_exp_file(sample_exp_path)

    assert project.source_format == SourceFormat.EXP_V2
    assert len(project.pous) == 2


def test_parse_exp_pou_types(sample_exp_path: Path):
    project = parse_exp_file(sample_exp_path)

    pou_map = {p.name: p for p in project.pous}
    assert "MotorDriver" in pou_map
    assert "PLC_PRG" in pou_map
    assert pou_map["MotorDriver"].pou_type == POUType.FUNCTION_BLOCK
    assert pou_map["PLC_PRG"].pou_type == POUType.PROGRAM


def test_parse_exp_variables(sample_exp_path: Path):
    project = parse_exp_file(sample_exp_path)

    motor_driver = next(p for p in project.pous if p.name == "MotorDriver")
    inputs = motor_driver.variables_by_class(VarClass.INPUT)
    outputs = motor_driver.variables_by_class(VarClass.OUTPUT)
    local_vars = motor_driver.variables_by_class(VarClass.LOCAL)

    assert len(inputs) == 3
    assert len(outputs) == 4
    assert len(local_vars) >= 4


def test_parse_exp_body(sample_exp_path: Path):
    project = parse_exp_file(sample_exp_path)

    plc_prg = next(p for p in project.pous if p.name == "PLC_PRG")
    assert "Motor1" in plc_prg.body
    assert "SpeedSetpoint" in plc_prg.body


def test_parse_exp_libraries(sample_exp_path: Path):
    project = parse_exp_file(sample_exp_path)

    lib_names = {lib.name for lib in project.libraries}
    assert "Standard.lib" in lib_names
    assert "Util.lib" in lib_names
    assert "SysLibTime.lib" in lib_names
    assert "MissingVendor.lib" in lib_names


def test_parse_exp_data_types(sample_exp_path: Path):
    project = parse_exp_file(sample_exp_path)

    type_names = {dt.name for dt in project.data_types}
    assert "MotorState" in type_names
    assert "SensorData" in type_names

    motor_state = next(dt for dt in project.data_types if dt.name == "MotorState")
    assert motor_state.kind == "ENUM"
    assert "RUNNING" in motor_state.enum_values

    sensor_data = next(dt for dt in project.data_types if dt.name == "SensorData")
    assert sensor_data.kind == "STRUCT"
    assert len(sensor_data.members) >= 3


def test_parse_exp_initial_values(sample_exp_path: Path):
    project = parse_exp_file(sample_exp_path)

    motor_driver = next(p for p in project.pous if p.name == "MotorDriver")
    accel_var = next(
        (v for v in motor_driver.variables if v.name == "AccelRate"), None
    )
    assert accel_var is not None
    assert accel_var.initial_value == "50.0"
