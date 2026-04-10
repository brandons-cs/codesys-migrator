"""Stub generator — create placeholder function blocks for missing/unmapped libraries."""

from __future__ import annotations

from codesys_migrator.models.project import (
    LibraryRef,
    LibraryStatus,
    POU,
    POUType,
    Language,
    Variable,
    VarClass,
    Project,
)
from codesys_migrator.parser.st_parser import extract_fb_calls


def _infer_interface_from_calls(fb_name: str, project: Project) -> list[Variable]:
    """Try to infer a function block's interface from how it's called in the project.

    Scans all POU bodies for patterns like:
        fb_instance(input1 := val1, input2 := val2);
        result := fb_instance.output1;
    """
    import re

    inputs: dict[str, str] = {}
    outputs: dict[str, str] = {}

    for pou in project.pous:
        body = pou.body

        # Look for named parameter assignments: FB(param := value)
        call_pattern = re.compile(
            rf"{re.escape(fb_name)}\s*\((.*?)\)",
            re.DOTALL | re.IGNORECASE,
        )
        for match in call_pattern.finditer(body):
            params_str = match.group(1)
            for param_match in re.finditer(r"(\w+)\s*:=", params_str):
                param_name = param_match.group(1)
                if param_name not in inputs:
                    inputs[param_name] = "BOOL"  # Default type — can't fully infer

        # Look for member access: instance.member (likely output)
        for var in pou.variables:
            if var.data_type.upper() == fb_name.upper():
                # This is an instance — look for .member access
                instance_name = var.name
                member_pattern = re.compile(
                    rf"{re.escape(instance_name)}\.(\w+)",
                    re.IGNORECASE,
                )
                for m in member_pattern.finditer(body):
                    member = m.group(1)
                    if member not in outputs:
                        outputs[member] = "BOOL"

    variables = []
    for name, dtype in inputs.items():
        variables.append(Variable(
            name=name, data_type=dtype, var_class=VarClass.INPUT,
            comment="inferred from call site",
        ))
    for name, dtype in outputs.items():
        variables.append(Variable(
            name=name, data_type=dtype, var_class=VarClass.OUTPUT,
            comment="inferred from member access",
        ))

    return variables


def generate_stub_fb(
    fb_name: str,
    library_name: str,
    project: Project | None = None,
) -> POU:
    """Generate a stub function block for a missing library FB.

    The stub has:
    - Correct interface (if inferable from call sites)
    - Placeholder body with clear warnings
    - Documentation marking it as auto-generated
    """
    variables = []
    if project:
        variables = _infer_interface_from_calls(fb_name, project)

    # If no interface could be inferred, add a generic enable/done pattern
    if not variables:
        variables = [
            Variable(name="Enable", data_type="BOOL", var_class=VarClass.INPUT),
            Variable(name="Done", data_type="BOOL", var_class=VarClass.OUTPUT),
            Variable(name="Error", data_type="BOOL", var_class=VarClass.OUTPUT),
            Variable(name="ErrorID", data_type="DWORD", var_class=VarClass.OUTPUT,
                     initial_value="0"),
        ]

    body = (
        f"(* ============================================================ *)\n"
        f"(* GENERATED STUB — original library '{library_name}' not available *)\n"
        f"(* Function Block: {fb_name}                                     *)\n"
        f"(* WARNING: This stub provides no real functionality.            *)\n"
        f"(* Replace with the actual implementation or V3 equivalent.      *)\n"
        f"(* ============================================================ *)\n"
        f"\n"
        f"Done := Enable;\n"
        f"Error := FALSE;\n"
        f"ErrorID := 0;"
    )

    return POU(
        name=fb_name,
        pou_type=POUType.FUNCTION_BLOCK,
        language=Language.ST,
        variables=variables,
        body=body,
        comment=f"Auto-generated stub for {library_name}.{fb_name}",
    )


def generate_stubs_for_library(
    library: LibraryRef,
    project: Project,
) -> list[POU]:
    """Generate stubs for all FBs referenced from a missing library.

    Scans the project for function block instances whose type can't be resolved
    to any declared POU or known standard FB.
    """
    from codesys_migrator.utils.constants import IEC_STANDARD_FBS

    known_types = set()
    for pou in project.pous:
        known_types.add(pou.name.upper())
    for dt in project.data_types:
        known_types.add(dt.name.upper())
    known_types.update(name.upper() for name in IEC_STANDARD_FBS)

    # Find all FB types used in variable declarations that aren't resolved
    unresolved_types: set[str] = set()
    for pou in project.pous:
        for var in pou.variables:
            dtype = var.data_type.upper().split("(")[0].strip()
            if (dtype not in known_types
                    and not dtype.startswith("ARRAY")
                    and not dtype.startswith("POINTER")
                    and dtype not in {"BOOL", "BYTE", "WORD", "DWORD", "LWORD",
                                      "SINT", "INT", "DINT", "LINT",
                                      "USINT", "UINT", "UDINT", "ULINT",
                                      "REAL", "LREAL", "STRING", "WSTRING",
                                      "TIME", "DATE", "DT", "TOD"}):
                unresolved_types.add(var.data_type)

    stubs = []
    for fb_type in sorted(unresolved_types):
        stubs.append(generate_stub_fb(fb_type, library.name, project))

    return stubs
