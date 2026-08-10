"""Fixtures used in the test suite."""

from pathlib import Path

import pytest

sssp = Path(__file__).parent / "sssp"
pslib = Path(__file__).parent / "pslib"


def _upf_files(directory: Path):
    """Return the ``.upf`` files in a directory, whatever the case of their suffix."""
    return [f for ext in ["upf", "UPF"] for f in directory.glob(f"*.{ext}")]


@pytest.fixture(params=_upf_files(sssp) + _upf_files(pslib), ids=lambda f: f.name)
def upffile(request) -> Path:
    """Return the path to a UPF pseudopotential file."""
    return request.param


@pytest.fixture(params=_upf_files(pslib), ids=lambda f: f.name)
def pslibfile(request) -> Path:
    """Return the path to a UPF file written directly by ``ld1.x``, namelist and all."""
    return request.param
