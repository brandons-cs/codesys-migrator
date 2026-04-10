"""V2→V3 migration transformer — apply all transforms to produce V3-compatible project."""

from __future__ import annotations

import re

from codesys_migrator.models.project import (
    POU,
    Project,
    Task,
    LibraryRef,
    LibraryStatus,
)
from codesys_migrator.transformer.type_mapper import map_variable, map_data_type, map_type
from codesys_migrator.utils.constants import V2_DEPRECATED_FBS, V2_TO_V3_LIBRARY_MAP


def _transform_pou_body(body: str) -> str:
    """Apply ST syntax transformations for V3 compatibility."""
    transformed = body

    # Replace deprecated FB calls with suggested replacements
    for old_name, info in V2_DEPRECATED_FBS.items():
        if old_name in transformed:
            replacement = info["replacement"].split("/")[0].strip()
            if replacement and replacement != "Event mechanism":
                transformed = re.sub(
                    rf"\b{re.escape(old_name)}\b",
                    replacement,
                    transformed,
                )

    return transformed


def _transform_library_refs(libraries: list[LibraryRef]) -> list[LibraryRef]:
    """Update library references to V3 equivalents."""
    v3_libs = []
    for lib in libraries:
        lib_key = lib.name.lower().strip()
        if lib_key in V2_TO_V3_LIBRARY_MAP:
            mapping = V2_TO_V3_LIBRARY_MAP[lib_key]
            v3_name = mapping["v3_name"]
            if v3_name:
                v3_libs.append(LibraryRef(
                    name=v3_name,
                    version=None,
                    vendor=lib.vendor,
                    status=LibraryStatus.MAPPED,
                    mapped_to=v3_name,
                ))
        else:
            v3_libs.append(lib)
    return v3_libs


def _ensure_main_task(project: Project) -> None:
    """Ensure at least one task exists with a POU reference."""
    if not project.tasks:
        # Find the main program POU
        main_pou = None
        for pou in project.pous:
            if pou.name.upper() in ("PLC_PRG", "MAIN", "PROGRAM"):
                main_pou = pou
                break
        if not main_pou and project.pous:
            main_pou = project.pous[0]

        if main_pou:
            project.tasks.append(Task(
                name="MainTask",
                priority=1,
                interval="T#20ms",
                pou_refs=[main_pou.name],
            ))


def migrate_project(project: Project) -> Project:
    """Transform a V2 project into a V3.5+-compatible structure.

    Applies:
    - Data type mapping (STRING defaults, etc.)
    - Library reference updates
    - POU body syntax transforms
    - Task/configuration restructuring
    """
    # Deep copy via model serialization
    migrated = Project.model_validate(project.model_dump())
    migrated.target_version = "3.5"

    # Transform data types
    migrated.data_types = [map_data_type(dt) for dt in migrated.data_types]

    # Transform POUs
    migrated_pous = []
    for pou in migrated.pous:
        # Map variable types
        mapped_vars = [map_variable(v) for v in pou.variables]

        # Transform body
        mapped_body = _transform_pou_body(pou.body)

        # Map return type
        mapped_return = map_type(pou.return_type) if pou.return_type else None

        migrated_pous.append(POU(
            name=pou.name,
            pou_type=pou.pou_type,
            language=pou.language,
            return_type=mapped_return,
            variables=mapped_vars,
            body=mapped_body,
            comment=pou.comment,
        ))
    migrated.pous = migrated_pous

    # Transform global variables
    migrated.global_vars = [map_variable(gv) for gv in migrated.global_vars]

    # Transform library references
    migrated.libraries = _transform_library_refs(migrated.libraries)

    # Ensure task configuration
    _ensure_main_task(migrated)

    # Update metadata
    migrated.metadata["migrated_from"] = project.source_version or "V2.x"
    migrated.metadata["migrated_to"] = "V3.5+"
    migrated.metadata["migration_tool"] = "codesys-migrator"

    return migrated
