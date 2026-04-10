"""Tests for V2→V3 migration transformer."""

from __future__ import annotations

from codesys_migrator.models.project import (
    POU,
    POUType,
    Project,
    SourceFormat,
    Task,
    Variable,
    VarClass,
    LibraryRef,
    LibraryStatus,
    DataType,
)
from codesys_migrator.transformer.v2_to_v3 import migrate_project
from codesys_migrator.transformer.type_mapper import map_type, map_variable
from codesys_migrator.transformer.pou_builder import project_to_plcopen_xml


def test_map_string_type():
    assert map_type("STRING") == "STRING(80)"


def test_map_string_with_length():
    assert map_type("STRING(40)") == "STRING(40)"


def test_map_array_type():
    result = map_type("ARRAY[0..9] OF STRING")
    assert "STRING(80)" in result
    assert "ARRAY" in result


def test_map_pointer_type():
    result = map_type("POINTER TO INT")
    assert result == "POINTER TO INT"


def test_map_simple_types():
    assert map_type("BOOL") == "BOOL"
    assert map_type("INT") == "INT"
    assert map_type("REAL") == "REAL"
    assert map_type("DWORD") == "DWORD"


def test_map_variable():
    var = Variable(name="test", data_type="STRING", var_class=VarClass.LOCAL)
    mapped = map_variable(var)
    assert mapped.data_type == "STRING(80)"
    assert mapped.name == "test"


def test_migrate_project_basic():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        source_version="2.3.9.35",
        pous=[
            POU(
                name="PLC_PRG",
                pou_type=POUType.PROGRAM,
                variables=[
                    Variable(name="msg", data_type="STRING", var_class=VarClass.LOCAL),
                    Variable(name="count", data_type="INT", var_class=VarClass.LOCAL),
                ],
                body="msg := 'hello';\ncount := count + 1;",
            ),
        ],
    )
    migrated = migrate_project(project)

    assert migrated.target_version == "3.5"
    assert migrated.metadata.get("migrated_to") == "V3.5+"

    plc_prg = migrated.get_pou("PLC_PRG")
    assert plc_prg is not None
    msg_var = next(v for v in plc_prg.variables if v.name == "msg")
    assert msg_var.data_type == "STRING(80)"


def test_migrate_adds_task():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        pous=[
            POU(name="PLC_PRG", pou_type=POUType.PROGRAM, body="x := 1;"),
        ],
    )
    migrated = migrate_project(project)

    assert len(migrated.tasks) >= 1
    assert migrated.tasks[0].name == "MainTask"
    assert "PLC_PRG" in migrated.tasks[0].pou_refs


def test_migrate_library_refs():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        libraries=[
            LibraryRef(name="Standard.lib", status=LibraryStatus.MAPPED),
            LibraryRef(name="SysLibTime.lib", status=LibraryStatus.MAPPED),
        ],
        pous=[POU(name="Main", pou_type=POUType.PROGRAM, body="")],
    )
    migrated = migrate_project(project)

    lib_names = {lib.name for lib in migrated.libraries}
    assert "Standard" in lib_names
    assert "SysTime" in lib_names
    assert "Standard.lib" not in lib_names


def test_migrate_deprecated_fb_in_body():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        pous=[
            POU(
                name="Main",
                pou_type=POUType.PROGRAM,
                variables=[Variable(name="t", data_type="DWORD")],
                body="t := SysTimeGetMs();",
            ),
        ],
    )
    migrated = migrate_project(project)

    main_pou = migrated.get_pou("Main")
    assert "SysTimeGetMs" not in main_pou.body
    assert "SysTimeRtcGet" in main_pou.body


def test_project_to_plcopen_xml():
    project = Project(
        name="XMLTest",
        source_format=SourceFormat.EXP_V2,
        target_version="3.5",
        pous=[
            POU(
                name="PLC_PRG",
                pou_type=POUType.PROGRAM,
                variables=[
                    Variable(name="x", data_type="INT", var_class=VarClass.LOCAL),
                ],
                body="x := x + 1;",
            ),
        ],
        data_types=[
            DataType(
                name="MyStruct",
                kind="STRUCT",
                members=[
                    Variable(name="field1", data_type="REAL"),
                    Variable(name="field2", data_type="BOOL"),
                ],
            ),
        ],
        tasks=[
            Task(name="MainTask", priority=1, interval="T#20ms", pou_refs=["PLC_PRG"]),
        ],
    )
    xml_str = project_to_plcopen_xml(project)

    assert '<?xml version=' in xml_str
    assert "plcopen.org" in xml_str
    assert "PLC_PRG" in xml_str
    assert "MyStruct" in xml_str
    assert "MainTask" in xml_str

    # Verify it's valid XML
    from lxml import etree
    root = etree.fromstring(xml_str.encode("utf-8"))
    assert root is not None
