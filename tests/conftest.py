"""Shared pytest fixtures for codesys-migrator tests."""

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture
def sample_xml_path() -> Path:
    return FIXTURES_DIR / "sample_plcopen.xml"


@pytest.fixture
def sample_exp_path() -> Path:
    return FIXTURES_DIR / "sample_v2_export.exp"


@pytest.fixture
def sample_st_path() -> Path:
    return FIXTURES_DIR / "sample_program.st"
