"""Raspberry Pi target adapter — adapt migrated projects for CODESYS Control for RPi."""

from __future__ import annotations

import re

from codesys_migrator.models.project import (
    POU,
    POUType,
    Project,
    Task,
    Variable,
    VarClass,
    Language,
)
from codesys_migrator.utils.constants import RPI_TARGET_CONFIG


def _replace_hardware_io(project: Project) -> None:
    """Replace hardware-specific I/O addresses with RPi-compatible abstractions."""
    for pou in project.pous:
        for var in pou.variables:
            if var.address:
                original = var.address
                var.comment = f"Original address: {original}"
                # Clear hardware-specific address — RPi uses different I/O mapping
                var.address = None

    for gv in project.global_vars:
        if gv.address:
            original = gv.address
            gv.comment = f"Original address: {original}"
            gv.address = None


def _adjust_task_timing(project: Project) -> None:
    """Adjust task intervals for RPi performance characteristics."""
    min_interval_ms = int(RPI_TARGET_CONFIG["min_task_interval"].replace("T#", "").replace("ms", ""))

    for task in project.tasks:
        if task.interval:
            # Parse interval
            match = re.match(r"T#(\d+)(ms|s|us)", task.interval, re.IGNORECASE)
            if match:
                value = int(match.group(1))
                unit = match.group(2).lower()

                # Convert to ms
                if unit == "us":
                    ms = value / 1000
                elif unit == "s":
                    ms = value * 1000
                else:
                    ms = value

                # Enforce minimum for RPi
                if ms < min_interval_ms:
                    task.interval = RPI_TARGET_CONFIG["min_task_interval"]


def _add_rpi_metadata(project: Project) -> None:
    """Add Raspberry Pi target metadata."""
    project.metadata["target_device"] = RPI_TARGET_CONFIG["device_name"]
    project.metadata["target_device_id"] = RPI_TARGET_CONFIG["device_id"]
    project.metadata["gpio_module"] = RPI_TARGET_CONFIG["gpio_module"]


def _add_gpio_helper(project: Project) -> None:
    """Add a GPIO helper function block for RPi I/O access."""
    # Check if any POU uses direct I/O
    has_io = any(
        var.comment and "Original address" in var.comment
        for pou in project.pous
        for var in pou.variables
    ) or any(
        gv.comment and "Original address" in gv.comment
        for gv in project.global_vars
    )

    if not has_io:
        return

    # Don't add if already present
    if any(p.name == "GPIO_Adapter" for p in project.pous):
        return

    project.pous.append(POU(
        name="GPIO_Adapter",
        pou_type=POUType.FUNCTION_BLOCK,
        language=Language.ST,
        variables=[
            Variable(name="GPIO_Pin", data_type="BYTE", var_class=VarClass.INPUT,
                     comment="RPi GPIO pin number (BCM)"),
            Variable(name="Direction", data_type="BOOL", var_class=VarClass.INPUT,
                     comment="TRUE=Output, FALSE=Input"),
            Variable(name="WriteValue", data_type="BOOL", var_class=VarClass.INPUT),
            Variable(name="ReadValue", data_type="BOOL", var_class=VarClass.OUTPUT),
            Variable(name="Ready", data_type="BOOL", var_class=VarClass.OUTPUT),
        ],
        body=(
            "(* GPIO Adapter for Raspberry Pi *)\n"
            "(* Maps original PLC I/O to RPi GPIO pins *)\n"
            "(* Configure GPIO mapping in CODESYS device configuration *)\n"
            "\n"
            "Ready := TRUE;\n"
            "IF Direction THEN\n"
            "    (* Output mode — write value to GPIO *)\n"
            "    ReadValue := WriteValue;\n"
            "ELSE\n"
            "    (* Input mode — read from GPIO *)\n"
            "    (* ReadValue is updated by the I/O driver *)\n"
            "    ;\n"
            "END_IF"
        ),
        comment="Auto-generated GPIO adapter for Raspberry Pi target",
    ))


def adapt_for_rpi(project: Project) -> Project:
    """Adapt a migrated project for deployment on CODESYS Control for Raspberry Pi."""
    adapted = Project.model_validate(project.model_dump())

    _replace_hardware_io(adapted)
    _adjust_task_timing(adapted)
    _add_gpio_helper(adapted)
    _add_rpi_metadata(adapted)

    return adapted
