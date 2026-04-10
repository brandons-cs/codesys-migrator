# codesys-migrator

Recover, analyze, and migrate CODESYS V2.x projects to V3.5+ — targeting Raspberry Pi deployment.

## Overview

`codesys-migrator` is a Python CLI tool for migrating legacy CODESYS PLC projects. It handles:

- **Recovery** — Detect missing libraries, generate stubs, extract usable logic from broken projects
- **Extraction** — Parse V2 exports (`.exp`), Structured Text (`.st`), PLCopen XML, and extract metadata from binary `.pro` files
- **Analysis** — Static analysis for unresolved symbols, deprecated patterns, V2→V3 compatibility issues
- **Migration** — Transform V2 code to V3.5+-compatible structure with type mapping and library updates
- **Targeting** — Adapt migrated projects for CODESYS Control for Raspberry Pi

## Supported Input Formats

| Format | Extension | Support Level |
|--------|-----------|---------------|
| CODESYS V2 Export | `.exp` | Full parsing — primary V2 input |
| Structured Text | `.st` | Full parsing |
| PLCopen XML | `.xml` | Full parsing (TC6 standard) |
| CODESYS V2 Binary | `.pro` | Metadata only (version, libraries, symbols) |

> **Note:** `.pro` files are proprietary binary. Full logic extraction requires exporting from CODESYS V2 IDE first (File → Export → Select All POUs → Save as `.exp`).

## Installation

```bash
cd codesys-migrator
pip install -e .

# With dev dependencies
pip install -e ".[dev]"
```

## CLI Usage

```bash
# Show help
codesys-migrator --help

# Recover a broken project
codesys-migrator recover input.pro
codesys-migrator recover input.exp --mode best-effort --out recovered/

# Extract logic to Structured Text files
codesys-migrator extract input.xml --out extracted/
codesys-migrator extract input.exp --out extracted/ --format xml

# Analyze for migration issues
codesys-migrator analyze extracted/
codesys-migrator analyze extracted/ --output report.json

# Migrate to V3.5+
codesys-migrator migrate extracted/ --out migrated/

# Adapt for Raspberry Pi
codesys-migrator target migrated/ --device raspberrypi --out deploy/
```

### Full Pipeline Example

```bash
# 1. Export from CODESYS V2 IDE (manual step)
#    File → Export → Select All → Save as project.exp

# 2. Recover and extract
codesys-migrator recover project.exp --out recovered/

# 3. Analyze
codesys-migrator analyze recovered/ --output report.json

# 4. Migrate
codesys-migrator migrate recovered/ --out migrated/

# 5. Target Raspberry Pi
codesys-migrator target migrated/ --device raspberrypi --out deploy/

# 6. Import deploy/<project>.xml into CODESYS V3.5+ IDE
```

## Architecture

```
codesys_migrator/
├── cli/main.py              # Typer CLI (5 commands)
├── parser/
│   ├── plcopen_xml.py       # PLCopen XML parser (lxml)
│   ├── exp_parser.py        # V2 .exp text export parser
│   ├── st_parser.py         # ST tokenizer + symbol extraction
│   └── pro_binary.py        # .pro binary metadata extractor
├── recovery/
│   ├── library_resolver.py  # Missing lib detection + V2→V3 mapping
│   ├── stub_generator.py    # Generate stub FBs for missing libs
│   └── strategies.py        # Recovery pipeline orchestrator
├── analyzer/
│   ├── static_analysis.py   # Unresolved symbols, deprecated patterns
│   ├── compatibility.py     # V2→V3 breaking changes detection
│   └── report.py            # JSON + Rich CLI reports
├── transformer/
│   ├── v2_to_v3.py          # Core migration transforms
│   ├── pou_builder.py       # POU reconstruction + PLCopen XML output
│   └── type_mapper.py       # V2→V3 data type mapping
├── targets/
│   └── raspberry_pi.py      # RPi-specific output adapter
├── models/
│   └── project.py           # Pydantic models (Project, POU, Variable, etc.)
├── mcp/
│   └── server.py            # MCP scaffold (analyze_project, migrate_project)
└── utils/
    ├── logging.py            # Rich-based logging
    └── constants.py          # Library mappings, IEC standard FBs
```

## VS Code Integration

This project includes `.vscode/tasks.json` with pre-configured tasks:

1. **Ctrl+Shift+B** → Select a codesys-migrator task
2. Available tasks: Recover, Extract, Analyze, Migrate, Target RPi, Run Tests

You can also run directly:
```bash
python -m codesys_migrator --help
```

## Library Mapping Knowledge Base

The tool includes a built-in mapping of common CODESYS V2 libraries to V3 equivalents:

| V2 Library | V3 Equivalent | Status |
|-----------|---------------|--------|
| Standard.lib | Standard | Mapped |
| Util.lib | Util | Mapped |
| SysLibTime.lib | SysTime | Mapped |
| SysLibCallback.lib | *(deprecated)* | Stub generated |
| oscat_basic_333.lib | OSCAT Basic | Mapped |
| Building_common.lib | *(vendor-specific)* | Stub generated |

## CODESYS V2 Export Guide

If you have a `.pro` binary project file, you need to export it first:

1. Open the project in CODESYS V2.x IDE
2. Go to **File → Export...**
3. Select **all POUs, data types, and global variables**
4. Save as `.exp` file
5. Run `codesys-migrator extract <file>.exp --out extracted/`

## Running Tests

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

## Limitations

- **Binary .pro files**: Cannot extract full program logic — only metadata (version, library names, symbol names). Requires prior export from CODESYS V2 IDE.
- **Graphical languages**: FBD, LD, SFC are detected but not fully parsed. Only ST (Structured Text) bodies are extracted and migrated.
- **Proprietary libraries**: Vendor-specific libraries without V3 equivalents get stub function blocks. These stubs have no real functionality and must be replaced.
- **No CODESYS IDE integration**: This tool works with exported files only. It does not interface with the CODESYS IDE directly.
- **PLCopen XML variations**: Different CODESYS versions produce slightly different XML schemas. The parser handles common namespace variations but may not cover all vendor-specific extensions.

## License

MIT — see [LICENSE](LICENSE).
