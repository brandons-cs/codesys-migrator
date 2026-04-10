"""Internal project model — canonical representation for all parsed CODESYS projects."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class SourceFormat(str, Enum):
    PLCOPEN_XML = "plcopen_xml"
    EXP_V2 = "exp_v2"
    STRUCTURED_TEXT = "structured_text"
    PRO_BINARY = "pro_binary"


class POUType(str, Enum):
    PROGRAM = "PROGRAM"
    FUNCTION_BLOCK = "FUNCTION_BLOCK"
    FUNCTION = "FUNCTION"


class VarClass(str, Enum):
    INPUT = "VAR_INPUT"
    OUTPUT = "VAR_OUTPUT"
    IN_OUT = "VAR_IN_OUT"
    LOCAL = "VAR"
    GLOBAL = "VAR_GLOBAL"
    EXTERNAL = "VAR_EXTERNAL"
    TEMP = "VAR_TEMP"
    CONSTANT = "VAR CONSTANT"
    RETAIN = "VAR RETAIN"


class Language(str, Enum):
    ST = "ST"
    IL = "IL"
    FBD = "FBD"
    LD = "LD"
    SFC = "SFC"
    UNKNOWN = "UNKNOWN"


class LibraryStatus(str, Enum):
    RESOLVED = "resolved"
    MAPPED = "mapped"
    STUB_NEEDED = "stub_needed"
    UNKNOWN = "unknown"


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class Variable(BaseModel):
    """A variable declaration within a POU or global scope."""
    name: str
    data_type: str
    initial_value: Optional[str] = None
    var_class: VarClass = VarClass.LOCAL
    comment: Optional[str] = None
    address: Optional[str] = None  # e.g., %IX0.0 for direct I/O

    def to_declaration(self) -> str:
        decl = f"    {self.name} : {self.data_type}"
        if self.initial_value:
            decl += f" := {self.initial_value}"
        decl += ";"
        if self.comment:
            decl += f" (* {self.comment} *)"
        return decl


class DataType(BaseModel):
    """A user-defined data type (struct, enum, alias)."""
    name: str
    base_type: Optional[str] = None
    kind: str = "STRUCT"  # STRUCT, ENUM, ALIAS, ARRAY, SUBRANGE
    members: list[Variable] = Field(default_factory=list)
    enum_values: list[str] = Field(default_factory=list)
    comment: Optional[str] = None

    def to_st(self) -> str:
        lines = [f"TYPE {self.name} :"]
        if self.kind == "STRUCT":
            lines.append("STRUCT")
            for m in self.members:
                lines.append(m.to_declaration())
            lines.append("END_STRUCT")
        elif self.kind == "ENUM":
            lines.append("(")
            lines.append(",\n".join(f"    {v}" for v in self.enum_values))
            lines.append(")")
        elif self.kind == "ALIAS":
            lines[0] = f"TYPE {self.name} : {self.base_type}"
        lines.append(";")
        lines.append("END_TYPE")
        return "\n".join(lines)


class POU(BaseModel):
    """A Program Organization Unit — PROGRAM, FUNCTION_BLOCK, or FUNCTION."""
    name: str
    pou_type: POUType
    language: Language = Language.ST
    return_type: Optional[str] = None  # For FUNCTION only
    variables: list[Variable] = Field(default_factory=list)
    body: str = ""
    comment: Optional[str] = None

    def variables_by_class(self, var_class: VarClass) -> list[Variable]:
        return [v for v in self.variables if v.var_class == var_class]

    def to_st(self) -> str:
        lines = []
        if self.pou_type == POUType.FUNCTION and self.return_type:
            lines.append(f"{self.pou_type.value} {self.name} : {self.return_type}")
        else:
            lines.append(f"{self.pou_type.value} {self.name}")

        # Group variables by class
        for vc in VarClass:
            vars_in_class = self.variables_by_class(vc)
            if vars_in_class:
                lines.append(vc.value)
                for v in vars_in_class:
                    lines.append(v.to_declaration())
                lines.append("END_VAR")

        lines.append("")
        lines.append(self.body.strip())
        lines.append("")
        lines.append(f"END_{self.pou_type.value}")
        return "\n".join(lines)


class Task(BaseModel):
    """A PLC task configuration."""
    name: str
    priority: int = 1
    interval: Optional[str] = None  # e.g., "T#20ms"
    pou_refs: list[str] = Field(default_factory=list)


class LibraryRef(BaseModel):
    """A library reference found in the project."""
    name: str
    version: Optional[str] = None
    vendor: Optional[str] = None
    status: LibraryStatus = LibraryStatus.UNKNOWN
    mapped_to: Optional[str] = None
    file_path: Optional[str] = None


class Finding(BaseModel):
    """A single analysis finding."""
    severity: Severity
    category: str
    message: str
    location: Optional[str] = None
    suggestion: Optional[str] = None


class AnalysisReport(BaseModel):
    """Full analysis report for a project."""
    project_name: str
    source_format: SourceFormat
    total_pous: int = 0
    total_variables: int = 0
    total_data_types: int = 0
    libraries: list[LibraryRef] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == Severity.ERROR]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == Severity.WARNING]

    @property
    def infos(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == Severity.INFO]


class Project(BaseModel):
    """Top-level project model — all parsers emit this."""
    name: str = "Untitled"
    source_format: SourceFormat = SourceFormat.STRUCTURED_TEXT
    source_version: Optional[str] = None  # e.g., "2.3.9.35"
    target_version: Optional[str] = None  # e.g., "3.5.19.0"
    pous: list[POU] = Field(default_factory=list)
    data_types: list[DataType] = Field(default_factory=list)
    global_vars: list[Variable] = Field(default_factory=list)
    tasks: list[Task] = Field(default_factory=list)
    libraries: list[LibraryRef] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)

    def get_pou(self, name: str) -> Optional[POU]:
        for pou in self.pous:
            if pou.name == name:
                return pou
        return None

    def all_symbols(self) -> set[str]:
        symbols: set[str] = set()
        for pou in self.pous:
            symbols.add(pou.name)
            for v in pou.variables:
                symbols.add(v.name)
        for dt in self.data_types:
            symbols.add(dt.name)
        for gv in self.global_vars:
            symbols.add(gv.name)
        return symbols
