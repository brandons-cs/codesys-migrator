"""POU builder — reconstruct POUs in V3 structure and generate PLCopen XML output."""

from __future__ import annotations

from datetime import datetime, timezone

from lxml import etree

from codesys_migrator.models.project import (
    POU,
    POUType,
    Project,
    VarClass,
    Variable,
)

PLCOPEN_NS = "http://www.plcopen.org/xml/tc6_0201"


def _var_class_to_xml_tag(var_class: VarClass) -> str:
    """Map VarClass enum to PLCopen XML element name."""
    mapping = {
        VarClass.INPUT: "inputVars",
        VarClass.OUTPUT: "outputVars",
        VarClass.IN_OUT: "inOutVars",
        VarClass.LOCAL: "localVars",
        VarClass.GLOBAL: "globalVars",
        VarClass.EXTERNAL: "externalVars",
        VarClass.TEMP: "tempVars",
        VarClass.CONSTANT: "localVars",
        VarClass.RETAIN: "localVars",
    }
    return mapping.get(var_class, "localVars")


def _pou_type_to_xml(pou_type: POUType) -> str:
    """Map POUType to PLCopen XML pouType attribute."""
    mapping = {
        POUType.PROGRAM: "program",
        POUType.FUNCTION_BLOCK: "functionBlock",
        POUType.FUNCTION: "function",
    }
    return mapping.get(pou_type, "program")


def _type_to_xml(parent: etree._Element, data_type: str, ns: str) -> None:
    """Create a type element from a data type string."""
    dt_upper = data_type.upper().strip()

    # Simple IEC types
    simple_types = {
        "BOOL", "BYTE", "WORD", "DWORD", "LWORD",
        "SINT", "INT", "DINT", "LINT",
        "USINT", "UINT", "UDINT", "ULINT",
        "REAL", "LREAL", "TIME", "DATE",
        "DATE_AND_TIME", "DT", "TOD", "TIME_OF_DAY",
    }

    if dt_upper in simple_types:
        etree.SubElement(parent, f"{{{ns}}}{dt_upper}")
    elif dt_upper.startswith("STRING"):
        import re
        match = re.match(r"STRING\s*\(\s*(\d+)\s*\)", data_type, re.IGNORECASE)
        if match:
            elem = etree.SubElement(parent, f"{{{ns}}}string")
            elem.set("length", match.group(1))
        else:
            etree.SubElement(parent, f"{{{ns}}}string")
    elif dt_upper.startswith("ARRAY"):
        import re
        match = re.match(
            r"ARRAY\s*\[\s*(\d+)\s*\.\.\s*(\d+)\s*\]\s*OF\s+(.*)",
            data_type, re.IGNORECASE,
        )
        if match:
            arr_elem = etree.SubElement(parent, f"{{{ns}}}array")
            dim_elem = etree.SubElement(arr_elem, f"{{{ns}}}dimension")
            dim_elem.set("lower", match.group(1))
            dim_elem.set("upper", match.group(2))
            base_type_elem = etree.SubElement(arr_elem, f"{{{ns}}}baseType")
            _type_to_xml(base_type_elem, match.group(3).strip(), ns)
        else:
            derived = etree.SubElement(parent, f"{{{ns}}}derived")
            derived.set("name", data_type)
    else:
        # Derived / user-defined type
        derived = etree.SubElement(parent, f"{{{ns}}}derived")
        derived.set("name", data_type)


def _build_variable_xml(var: Variable, ns: str) -> etree._Element:
    """Build a PLCopen XML variable element."""
    var_elem = etree.Element(f"{{{ns}}}variable")
    var_elem.set("name", var.name)
    if var.address:
        var_elem.set("address", var.address)

    type_elem = etree.SubElement(var_elem, f"{{{ns}}}type")
    _type_to_xml(type_elem, var.data_type, ns)

    if var.initial_value:
        init_elem = etree.SubElement(var_elem, f"{{{ns}}}initialValue")
        simple = etree.SubElement(init_elem, f"{{{ns}}}simpleValue")
        simple.set("value", var.initial_value)

    if var.comment:
        doc_elem = etree.SubElement(var_elem, f"{{{ns}}}documentation")
        doc_elem.text = var.comment

    return var_elem


def _build_pou_xml(pou: POU, ns: str) -> etree._Element:
    """Build a PLCopen XML pou element."""
    pou_elem = etree.Element(f"{{{ns}}}pou")
    pou_elem.set("name", pou.name)
    pou_elem.set("pouType", _pou_type_to_xml(pou.pou_type))

    # Interface
    interface_elem = etree.SubElement(pou_elem, f"{{{ns}}}interface")

    # Return type for functions (default to BOOL if missing)
    if pou.pou_type == POUType.FUNCTION:
        ret_type = pou.return_type or "BOOL"
        ret_elem = etree.SubElement(interface_elem, f"{{{ns}}}returnType")
        _type_to_xml(ret_elem, ret_type, ns)

    # Group variables by class
    var_groups: dict[str, list[Variable]] = {}
    for var in pou.variables:
        tag = _var_class_to_xml_tag(var.var_class)
        if tag not in var_groups:
            var_groups[tag] = []
        var_groups[tag].append(var)

    for tag, vars_list in var_groups.items():
        group_elem = etree.SubElement(interface_elem, f"{{{ns}}}{tag}")
        for var in vars_list:
            group_elem.append(_build_variable_xml(var, ns))

    # Body (Structured Text)
    body_elem = etree.SubElement(pou_elem, f"{{{ns}}}body")
    st_elem = etree.SubElement(body_elem, f"{{{ns}}}ST")
    xhtml_elem = etree.SubElement(st_elem, f"{{{ns}}}xhtml")
    xhtml_elem.text = pou.body

    # Documentation
    if pou.comment:
        doc_elem = etree.SubElement(pou_elem, f"{{{ns}}}documentation")
        doc_elem.text = pou.comment

    return pou_elem


def project_to_plcopen_xml(project: Project) -> str:
    """Convert a Project model to PLCopen XML string."""
    ns = PLCOPEN_NS
    nsmap = {None: ns}

    root = etree.Element(f"{{{ns}}}project", nsmap=nsmap)

    # File header
    file_header = etree.SubElement(root, f"{{{ns}}}fileHeader")
    file_header.set("companyName", project.metadata.get("company", "codesys-migrator"))
    file_header.set("productName", project.name)
    file_header.set("productVersion", project.target_version or "3.5")
    file_header.set("creationDateTime", datetime.now(timezone.utc).isoformat())

    # Content header
    content_header = etree.SubElement(root, f"{{{ns}}}contentHeader")
    content_header.set("name", project.name)
    content_header.set("modificationDateTime", datetime.now(timezone.utc).isoformat())

    # Types
    types_elem = etree.SubElement(root, f"{{{ns}}}types")

    # Data types
    data_types_elem = etree.SubElement(types_elem, f"{{{ns}}}dataTypes")
    for dt in project.data_types:
        dt_elem = etree.SubElement(data_types_elem, f"{{{ns}}}dataType")
        dt_elem.set("name", dt.name)
        base_type_elem = etree.SubElement(dt_elem, f"{{{ns}}}baseType")
        if dt.kind == "STRUCT":
            struct_elem = etree.SubElement(base_type_elem, f"{{{ns}}}struct")
            for member in dt.members:
                struct_elem.append(_build_variable_xml(member, ns))
        elif dt.kind == "ENUM":
            enum_elem = etree.SubElement(base_type_elem, f"{{{ns}}}enum")
            values_elem = etree.SubElement(enum_elem, f"{{{ns}}}values")
            for val in dt.enum_values:
                val_elem = etree.SubElement(values_elem, f"{{{ns}}}value")
                val_elem.set("name", val)
        elif dt.base_type:
            _type_to_xml(base_type_elem, dt.base_type, ns)

    # POUs
    pous_elem = etree.SubElement(types_elem, f"{{{ns}}}pous")
    for pou in project.pous:
        pous_elem.append(_build_pou_xml(pou, ns))

    # Instances
    instances_elem = etree.SubElement(root, f"{{{ns}}}instances")
    configs_elem = etree.SubElement(instances_elem, f"{{{ns}}}configurations")
    config_elem = etree.SubElement(configs_elem, f"{{{ns}}}configuration")
    config_elem.set("name", "DefaultConfig")
    resource_elem = etree.SubElement(config_elem, f"{{{ns}}}resource")
    resource_elem.set("name", "DefaultResource")

    # Tasks
    for task in project.tasks:
        task_elem = etree.SubElement(resource_elem, f"{{{ns}}}task")
        task_elem.set("name", task.name)
        task_elem.set("priority", str(task.priority))
        if task.interval:
            task_elem.set("interval", task.interval)
        for pou_ref in task.pou_refs:
            pou_inst = etree.SubElement(task_elem, f"{{{ns}}}pouInstance")
            pou_inst.set("name", pou_ref)
            pou_inst.set("typeName", pou_ref)

    # Global variables
    if project.global_vars:
        gv_elem = etree.SubElement(resource_elem, f"{{{ns}}}globalVars")
        for gv in project.global_vars:
            gv_elem.append(_build_variable_xml(gv, ns))

    # Serialize to string with pretty printing
    tree = etree.ElementTree(root)
    return etree.tostring(
        tree,
        pretty_print=True,
        xml_declaration=True,
        encoding="UTF-8",
    ).decode("utf-8")
