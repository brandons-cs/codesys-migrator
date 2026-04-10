"""Tests for library resolver and stub generator."""

from __future__ import annotations

from codesys_migrator.models.project import (
    LibraryRef,
    LibraryStatus,
    POU,
    POUType,
    Project,
    SourceFormat,
    Variable,
    VarClass,
)
from codesys_migrator.recovery.library_resolver import resolve_libraries, get_resolution_summary
from codesys_migrator.recovery.stub_generator import generate_stub_fb, generate_stubs_for_library


def _make_project_with_libs(lib_names: list[str]) -> Project:
    return Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        libraries=[LibraryRef(name=n) for n in lib_names],
    )


def test_resolve_known_libraries():
    project = _make_project_with_libs(["Standard.lib", "Util.lib", "SysLibTime.lib"])
    resolved = resolve_libraries(project)

    assert len(resolved) == 3
    assert resolved[0].status == LibraryStatus.MAPPED
    assert resolved[0].mapped_to == "Standard"
    assert resolved[1].status == LibraryStatus.MAPPED
    assert resolved[2].status == LibraryStatus.MAPPED


def test_resolve_unknown_library():
    project = _make_project_with_libs(["SomeVendor.lib"])
    resolved = resolve_libraries(project)

    assert len(resolved) == 1
    assert resolved[0].status == LibraryStatus.UNKNOWN


def test_resolve_stub_needed():
    project = _make_project_with_libs(["SysLibCallback.lib"])
    resolved = resolve_libraries(project)

    assert len(resolved) == 1
    assert resolved[0].status == LibraryStatus.STUB_NEEDED


def test_resolve_oscat():
    project = _make_project_with_libs(["oscat_basic_333.lib"])
    resolved = resolve_libraries(project)

    assert len(resolved) == 1
    assert resolved[0].status == LibraryStatus.MAPPED
    assert resolved[0].mapped_to == "OSCAT Basic"


def test_resolution_summary():
    project = _make_project_with_libs([
        "Standard.lib", "SysLibCallback.lib", "SomeVendor.lib",
    ])
    resolved = resolve_libraries(project)
    summary = get_resolution_summary(resolved)

    assert len(summary["mapped"]) == 1
    assert len(summary["stub_needed"]) == 1
    assert len(summary["unknown"]) == 1


def test_generate_stub_fb():
    stub = generate_stub_fb("VendorBlock", "Vendor.lib")

    assert stub.name == "VendorBlock"
    assert stub.pou_type == POUType.FUNCTION_BLOCK
    assert "GENERATED STUB" in stub.body
    assert len(stub.variables) > 0


def test_generate_stubs_for_library_with_unresolved_types():
    project = Project(
        name="TestProject",
        source_format=SourceFormat.EXP_V2,
        pous=[
            POU(
                name="Main",
                pou_type=POUType.PROGRAM,
                variables=[
                    Variable(name="fb1", data_type="VendorFB", var_class=VarClass.LOCAL),
                    Variable(name="timer", data_type="TON", var_class=VarClass.LOCAL),
                    Variable(name="count", data_type="INT", var_class=VarClass.LOCAL),
                ],
                body="fb1(Enable := TRUE);\ntimer(IN := TRUE, PT := T#1s);",
            ),
        ],
    )
    lib = LibraryRef(name="Vendor.lib", status=LibraryStatus.STUB_NEEDED)
    stubs = generate_stubs_for_library(lib, project)

    assert len(stubs) == 1
    assert stubs[0].name == "VendorFB"
