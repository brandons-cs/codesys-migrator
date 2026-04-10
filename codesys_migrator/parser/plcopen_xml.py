"""PLCopen XML parser — parse TC6-compliant XML into the internal project model."""

from __future__ import annotations

from pathlib import Path

from lxml import etree

from codesys_migrator.models.project import (
    DataType,
    Language,
    LibraryRef,
    LibraryStatus,
    POU,
    POUType,
    Project,
    SourceFormat,
    Task,
    VarClass,
    Variable,
)

# PLCopen XML namespaces (multiple versions in the wild)
PLCOPEN_NAMESPACES = [
    "http://www.plcopen.org/xml/tc6_0201",
    "http://www.plcopen.org/xml/tc6_0200",
    "http://www.plcopen.org/xml/tc6.0.1",
    "http://www.plcopen.org/xml/tc6_0100",
]

_POU_TYPE_MAP = {
    "program": POUType.PROGRAM,
    "functionBlock": POUType.FUNCTION_BLOCK,
    "function": POUType.FUNCTION,
}

_VAR_CLASS_MAP = {
    "inputVars": VarClass.INPUT,
    "outputVars": VarClass.OUTPUT,
    "inOutVars": VarClass.IN_OUT,
    "localVars": VarClass.LOCAL,
    "globalVars": VarClass.GLOBAL,
    "externalVars": VarClass.EXTERNAL,
    "tempVars": VarClass.TEMP,
}


def _find_namespace(root: etree._Element) -> str | None:
    """Detect the PLCopen namespace used in this document."""
    # Check explicit namespace
    for ns_uri in PLCOPEN_NAMESPACES:
        if root.tag.startswith(f"{{{ns_uri}}}"):
            return ns_uri
    # Check default namespace via nsmap
    default_ns = root.nsmap.get(None, "")
    if default_ns:
        return default_ns
    return None


def _ns(namespace: str | None, tag: str) -> str:
    """Build a namespaced tag string."""
    if namespace:
        return f"{{{namespace}}}{tag}"
    return tag


def _get_text(element: etree._Element | None) -> str:
    """Safely extract text content from an element."""
    if element is None:
        return ""
    return (element.text or "").strip()


def _parse_type(type_elem: etree._Element, ns: str | None) -> str:
    """Parse a variable type element and return the type name."""
    if type_elem is None:
        return "UNKNOWN"

    # Simple types: <type><BOOL/></type>
    for child in type_elem:
        local_tag = etree.QName(child.tag).localname
        if local_tag in ("BOOL", "BYTE", "WORD", "DWORD", "LWORD",
                         "SINT", "INT", "DINT", "LINT",
                         "USINT", "UINT", "UDINT", "ULINT",
                         "REAL", "LREAL", "TIME", "DATE",
                         "DATE_AND_TIME", "DT", "TOD", "TIME_OF_DAY"):
            return local_tag
        elif local_tag == "string":
            length = child.get("length", "255")
            return f"STRING({length})"
        elif local_tag == "wstring":
            length = child.get("length", "255")
            return f"WSTRING({length})"
        elif local_tag == "derived":
            return child.get("name", "UNKNOWN")
        elif local_tag == "array":
            # Parse array dimensions
            dims = []
            for dim in child.findall(_ns(ns, "dimension")):
                lower = dim.get("lower", "0")
                upper = dim.get("upper", "0")
                dims.append(f"{lower}..{upper}")
            base_type_elem = child.find(_ns(ns, "baseType"))
            base = _parse_type(base_type_elem, ns) if base_type_elem is not None else "UNKNOWN"
            dim_str = ", ".join(dims)
            return f"ARRAY[{dim_str}] OF {base}"
        elif local_tag == "pointer":
            base_type_elem = child.find(_ns(ns, "baseType"))
            base = _parse_type(base_type_elem, ns) if base_type_elem is not None else "UNKNOWN"
            return f"POINTER TO {base}"

    return "UNKNOWN"


def _parse_variables(var_list_elem: etree._Element, ns: str | None,
                     var_class: VarClass) -> list[Variable]:
    """Parse a variable list element into Variable objects."""
    variables = []
    for var_elem in var_list_elem.findall(_ns(ns, "variable")):
        name = var_elem.get("name", "")
        address = var_elem.get("address")

        type_elem = var_elem.find(_ns(ns, "type"))
        data_type = _parse_type(type_elem, ns)

        initial_value = None
        init_elem = var_elem.find(_ns(ns, "initialValue"))
        if init_elem is not None:
            simple = init_elem.find(_ns(ns, "simpleValue"))
            if simple is not None:
                initial_value = simple.get("value")

        doc_elem = var_elem.find(_ns(ns, "documentation"))
        comment = _get_text(doc_elem) if doc_elem is not None else None

        variables.append(Variable(
            name=name,
            data_type=data_type,
            initial_value=initial_value,
            var_class=var_class,
            comment=comment if comment else None,
            address=address,
        ))
    return variables


def _parse_pou(pou_elem: etree._Element, ns: str | None) -> POU:
    """Parse a single POU element."""
    name = pou_elem.get("name", "Unnamed")
    pou_type_str = pou_elem.get("pouType", "program")
    pou_type = _POU_TYPE_MAP.get(pou_type_str, POUType.PROGRAM)

    # Interface (variables)
    variables: list[Variable] = []
    interface_elem = pou_elem.find(_ns(ns, "interface"))
    if interface_elem is not None:
        for var_list in interface_elem:
            local_tag = etree.QName(var_list.tag).localname
            var_class = _VAR_CLASS_MAP.get(local_tag, VarClass.LOCAL)
            variables.extend(_parse_variables(var_list, ns, var_class))

    # Return type for functions
    return_type = None
    if interface_elem is not None:
        ret_elem = interface_elem.find(_ns(ns, "returnType"))
        if ret_elem is not None:
            return_type = _parse_type(ret_elem, ns)

    # Body (Structured Text)
    body = ""
    body_elem = pou_elem.find(_ns(ns, "body"))
    if body_elem is not None:
        st_elem = body_elem.find(_ns(ns, "ST"))
        if st_elem is not None:
            xhtml_elem = st_elem.find(_ns(ns, "xhtml"))
            if xhtml_elem is not None:
                body = _get_text(xhtml_elem)
            else:
                body = _get_text(st_elem)

    # Detect language
    language = Language.ST
    if body_elem is not None:
        for child in body_elem:
            local_tag = etree.QName(child.tag).localname
            if local_tag == "ST":
                language = Language.ST
            elif local_tag == "IL":
                language = Language.IL
            elif local_tag == "FBD":
                language = Language.FBD
            elif local_tag == "LD":
                language = Language.LD
            elif local_tag == "SFC":
                language = Language.SFC
            break

    # Documentation
    doc_elem = pou_elem.find(_ns(ns, "documentation"))
    comment = _get_text(doc_elem) if doc_elem is not None else None

    return POU(
        name=name,
        pou_type=pou_type,
        language=language,
        return_type=return_type,
        variables=variables,
        body=body,
        comment=comment if comment else None,
    )


def parse_plcopen_xml(path: Path) -> Project:
    """Parse a PLCopen XML file into the internal Project model."""
    # Secure parser: disable DTD, external entities, and network access (XXE prevention)
    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        dtd_validation=False,
        load_dtd=False,
    )
    tree = etree.parse(str(path), parser)
    root = tree.getroot()
    ns = _find_namespace(root)

    project = Project(
        name=path.stem,
        source_format=SourceFormat.PLCOPEN_XML,
    )

    # File header metadata
    file_header = root.find(_ns(ns, "fileHeader"))
    if file_header is not None:
        project.name = file_header.get("companyName", "") + "_" + file_header.get("productName", project.name)
        project.metadata["company"] = file_header.get("companyName", "")
        project.metadata["product"] = file_header.get("productName", "")
        project.metadata["version"] = file_header.get("productVersion", "")
        project.metadata["creation_date"] = file_header.get("creationDateTime", "")

    content_header = root.find(_ns(ns, "contentHeader"))
    if content_header is not None:
        name = content_header.get("name")
        if name:
            project.name = name

    # Types section — POUs and data types
    types_elem = root.find(_ns(ns, "types"))
    if types_elem is not None:
        # POUs
        pous_elem = types_elem.find(_ns(ns, "pous"))
        if pous_elem is not None:
            for pou_elem in pous_elem.findall(_ns(ns, "pou")):
                project.pous.append(_parse_pou(pou_elem, ns))

        # Data types
        data_types_elem = types_elem.find(_ns(ns, "dataTypes"))
        if data_types_elem is not None:
            for dt_elem in data_types_elem.findall(_ns(ns, "dataType")):
                dt_name = dt_elem.get("name", "")
                # Parse struct/enum/alias
                base_type_elem = dt_elem.find(_ns(ns, "baseType"))
                if base_type_elem is not None:
                    struct_elem = base_type_elem.find(_ns(ns, "struct"))
                    if struct_elem is not None:
                        members = _parse_variables(struct_elem, ns, VarClass.LOCAL)
                        project.data_types.append(DataType(
                            name=dt_name, kind="STRUCT", members=members
                        ))
                    else:
                        base = _parse_type(base_type_elem, ns)
                        project.data_types.append(DataType(
                            name=dt_name, kind="ALIAS", base_type=base
                        ))

    # Instances — tasks and configurations
    instances_elem = root.find(_ns(ns, "instances"))
    if instances_elem is not None:
        configs = instances_elem.find(_ns(ns, "configurations"))
        if configs is not None:
            for config in configs.findall(_ns(ns, "configuration")):
                for resource in config.findall(_ns(ns, "resource")):
                    for task_elem in resource.findall(_ns(ns, "task")):
                        task_name = task_elem.get("name", "")
                        priority = int(task_elem.get("priority", "1"))
                        interval = task_elem.get("interval")
                        pou_refs = []
                        for pou_inst in task_elem.findall(_ns(ns, "pouInstance")):
                            ref = pou_inst.get("name") or pou_inst.get("typeName", "")
                            if ref:
                                pou_refs.append(ref)
                        project.tasks.append(Task(
                            name=task_name, priority=priority,
                            interval=interval, pou_refs=pou_refs,
                        ))

        # Global variables
        for gv_elem in instances_elem.findall(f".//{_ns(ns, 'globalVars')}"):
            project.global_vars.extend(
                _parse_variables(gv_elem, ns, VarClass.GLOBAL)
            )

    return project
