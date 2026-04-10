"""Constants — library mappings, known patterns, and V2→V3 migration knowledge base."""

from __future__ import annotations

# ---------------------------------------------------------------------------
# CODESYS V2 → V3 Library Mappings
# Maps V2 library filenames to their V3 equivalents (or status)
# ---------------------------------------------------------------------------
V2_TO_V3_LIBRARY_MAP: dict[str, dict[str, str]] = {
    # Standard CODESYS libraries
    "standard.lib": {
        "v3_name": "Standard",
        "v3_namespace": "Standard",
        "status": "mapped",
        "notes": "Core IEC 61131-3 standard library — direct equivalent in V3",
    },
    "util.lib": {
        "v3_name": "Util",
        "v3_namespace": "Util",
        "status": "mapped",
        "notes": "Utility functions — direct equivalent in V3",
    },
    # System libraries
    "syslibtime.lib": {
        "v3_name": "SysTime",
        "v3_namespace": "SysTime",
        "status": "mapped",
        "notes": "V3 splits into SysTime / CmpSysTime. Most functions map directly.",
    },
    "syslibcallback.lib": {
        "v3_name": "",
        "v3_namespace": "",
        "status": "stub_needed",
        "notes": "SysLibCallback is deprecated in V3. Callback mechanism replaced by events.",
    },
    "syslibcom.lib": {
        "v3_name": "SysCom",
        "v3_namespace": "SysCom",
        "status": "mapped",
        "notes": "Serial COM port library — SysCom in V3.",
    },
    "syslibfile.lib": {
        "v3_name": "SysFile",
        "v3_namespace": "SysFile",
        "status": "mapped",
        "notes": "File system access — SysFile in V3.",
    },
    "syslibsocket.lib": {
        "v3_name": "SysSocket",
        "v3_namespace": "SysSocket",
        "status": "mapped",
        "notes": "TCP/UDP socket access — SysSocket in V3.",
    },
    "syslibmem.lib": {
        "v3_name": "SysMem",
        "v3_namespace": "SysMem",
        "status": "mapped",
        "notes": "Memory management — SysMem in V3.",
    },
    # Third-party / open source
    "oscat_basic_333.lib": {
        "v3_name": "OSCAT Basic",
        "v3_namespace": "OSCAT",
        "status": "mapped",
        "notes": "Open-source OSCAT library. V3 version available from oscat.de",
    },
    "oscat_basic.lib": {
        "v3_name": "OSCAT Basic",
        "v3_namespace": "OSCAT",
        "status": "mapped",
        "notes": "OSCAT Basic (unversioned filename variant)",
    },
    "oscat_building.lib": {
        "v3_name": "OSCAT Building",
        "v3_namespace": "OSCAT",
        "status": "mapped",
        "notes": "OSCAT Building library",
    },
    # Vendor-specific (typically need stubs)
    "building_common.lib": {
        "v3_name": "",
        "v3_namespace": "",
        "status": "stub_needed",
        "notes": "Vendor-specific building automation library. No standard V3 equivalent.",
    },
    # WAGO-specific libraries
    "wagosyscom.lib": {
        "v3_name": "",
        "v3_namespace": "",
        "status": "stub_needed",
        "notes": "WAGO-specific serial communication. Replace with SysCom or vendor V3 lib.",
    },
    "wagoappplcmodbus.lib": {
        "v3_name": "",
        "v3_namespace": "",
        "status": "stub_needed",
        "notes": "WAGO Modbus library. Use CODESYS Modbus library for V3.",
    },
}

# ---------------------------------------------------------------------------
# CODESYS V2 → V3 Data Type Mappings
# ---------------------------------------------------------------------------
V2_TO_V3_TYPE_MAP: dict[str, str] = {
    # No major changes for standard IEC types, but note these defaults:
    # STRING default length: V2 = STRING(80), V3 = STRING(255)
    "BOOL": "BOOL",
    "BYTE": "BYTE",
    "WORD": "WORD",
    "DWORD": "DWORD",
    "LWORD": "LWORD",
    "SINT": "SINT",
    "INT": "INT",
    "DINT": "DINT",
    "LINT": "LINT",
    "USINT": "USINT",
    "UINT": "UINT",
    "UDINT": "UDINT",
    "ULINT": "ULINT",
    "REAL": "REAL",
    "LREAL": "LREAL",
    "STRING": "STRING(80)",
    "WSTRING": "WSTRING",
    "TIME": "TIME",
    "DATE": "DATE",
    "DATE_AND_TIME": "DATE_AND_TIME",
    "DT": "DT",
    "TIME_OF_DAY": "TIME_OF_DAY",
    "TOD": "TOD",
    "POINTER": "POINTER",
}

# Types that exist in V2 but are changed/deprecated in V3
V2_DEPRECATED_TYPES: dict[str, str] = {
    "LTIME": "LTIME",  # Available in V3 but with different resolution semantics
}

# ---------------------------------------------------------------------------
# Deprecated / Replaced Function Blocks
# ---------------------------------------------------------------------------
V2_DEPRECATED_FBS: dict[str, dict[str, str]] = {
    "SysTimeGetMs": {
        "replacement": "SysTimeRtcGet / SysTimeGetUs",
        "library": "SysTime",
        "notes": "SysTimeGetMs removed in some V3 targets. Use SysTimeRtcGet.",
    },
    "SysTaskGetInterval": {
        "replacement": "CmpSysTask.SysTaskGetInterval",
        "library": "CmpSysTask",
        "notes": "Moved to CmpSysTask component library.",
    },
    "SysCallbackRegister": {
        "replacement": "Event mechanism",
        "library": "",
        "notes": "Callback mechanism replaced by V3 event system.",
    },
}

# ---------------------------------------------------------------------------
# Known CODESYS V2 Binary Signatures
# ---------------------------------------------------------------------------
# Magic bytes / strings that identify V2 project file sections
V2_PRO_SIGNATURES: dict[str, bytes] = {
    "header_magic": b"CoDeSys",
    "version_prefix": b"V2.",
}

# Common strings to scan for in binary .pro files
V2_PRO_SCAN_PATTERNS: list[str] = [
    ".lib",       # Library references
    "PROGRAM",    # POU declarations
    "FUNCTION_BLOCK",
    "FUNCTION",
    "VAR_GLOBAL",
    "VAR_CONFIG",
    "TASK",
]

# ---------------------------------------------------------------------------
# Raspberry Pi Target Defaults
# ---------------------------------------------------------------------------
RPI_TARGET_CONFIG = {
    "device_name": "CODESYS Control for Raspberry Pi SL",
    "device_id": "0000 0004",
    "default_task_interval": "T#20ms",
    "min_task_interval": "T#4ms",
    "max_tasks": 16,
    "gpio_module": "GPIOs_A_B",
    "supported_fieldbus": ["Modbus TCP", "EtherCAT", "CANopen"],
}

# ---------------------------------------------------------------------------
# Standard IEC 61131-3 Function Blocks (always available)
# ---------------------------------------------------------------------------
IEC_STANDARD_FBS: set[str] = {
    # Timers
    "TON", "TOF", "TP", "RTC",
    # Counters
    "CTU", "CTD", "CTUD",
    # Edge detection
    "R_TRIG", "F_TRIG",
    # Bistable
    "SR", "RS",
    # Type conversions (selection)
    "BOOL_TO_INT", "INT_TO_REAL", "REAL_TO_INT",
    "DINT_TO_REAL", "REAL_TO_DINT",
    "INT_TO_STRING", "STRING_TO_INT",
    "WORD_TO_BOOL", "BOOL_TO_WORD",
}

# Standard IEC functions
IEC_STANDARD_FUNCTIONS: set[str] = {
    "ABS", "SQRT", "LN", "LOG", "EXP", "EXPT",
    "SIN", "COS", "TAN", "ASIN", "ACOS", "ATAN",
    "ADD", "SUB", "MUL", "DIV", "MOD",
    "GT", "GE", "EQ", "LE", "LT", "NE",
    "AND", "OR", "XOR", "NOT",
    "SHL", "SHR", "ROL", "ROR",
    "SEL", "MUX", "MIN", "MAX", "LIMIT",
    "LEN", "LEFT", "RIGHT", "MID", "CONCAT",
    "INSERT", "DELETE", "REPLACE", "FIND",
    "MOVE", "SIZEOF",
}
