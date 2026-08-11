"""Testing the UPF v1 reader, in particular the type line of its header."""

import pytest

from upf_tools import UPFDict, read_header
from upf_tools.v1 import TYPE_LINE_WIDTH, pseudo_type_flags

from .fixtures import sssp

#: A file whose header the fixtures hold verbatim, and which declares ``US``.
V1_SOURCE = sssp / "Zn_pbe_v1.uspp.F.UPF"

#: What each spelling of the type line says about the pseudopotential. Quantum
#: ESPRESSO reads the same four in ``upflib/read_upf_v1.f90``.
TYPE_LINE_FLAGS = [
    ("US", {"is_ultrasoft": True, "is_paw": False, "is_coulomb": False}),
    ("PAW", {"is_ultrasoft": True, "is_paw": True, "is_coulomb": False}),
    ("NC", {"is_ultrasoft": False, "is_paw": False, "is_coulomb": False}),
    ("1/r", {"is_ultrasoft": False, "is_paw": False, "is_coulomb": True}),
]

EXPECTED_FLAGS = dict(TYPE_LINE_FLAGS)

#: Type lines that do not simply begin with the type they declare. Quantum
#: ESPRESSO finds the declaration anywhere in the line, so both are legal to it.
AWKWARD_TYPE_LINES = [
    ("Vanderbilt US pseudopotential", "US"),
    ("Norm - Conserving NC pseudopotential", "NC"),
]


def _header_with_type_line(line: str) -> str:
    """Build a UPF v1 file out of the fixture's header block, replacing its type line.

    Every other positional field is the one in the fixture, so the block's
    layout is a real file's; only the type line is this test's.

    :param line: the type line the header should carry
    :returns: the contents of a UPF v1 file holding just that header
    """
    lines = V1_SOURCE.read_text().split("\n")
    start = next(i for i, line_ in enumerate(lines) if "<PP_HEADER" in line_)
    end = next(i for i, line_ in enumerate(lines) if "</PP_HEADER" in line_)
    block = lines[start : end + 1]
    assert block[3].split()[0] == "US", "the fixture's type line has moved"
    block[3] = line
    return "\n".join(block) + "\n"


def _header_declaring(spelling: str) -> str:
    """Build a UPF v1 file whose header declares *spelling* as its type.

    :param spelling: the type the header should declare
    :returns: the contents of a UPF v1 file holding just that header
    """
    return _header_with_type_line(f"   {spelling:<20}Pseudopotential type")


@pytest.fixture(params=[UPFDict.from_upf, read_header], ids=["from_upf", "read_header"])
def header_of(request):
    """Return a way of getting at a file's header, one per entry point."""
    reader = request.param

    def read(path):
        """Read the header of the file at *path*."""
        header = reader(path)
        return header["header"] if isinstance(header, UPFDict) else header

    return read


@pytest.mark.parametrize("spelling, flags", TYPE_LINE_FLAGS)
def test_type_line_sets_the_flags(spelling, flags, header_of, tmp_path):
    """Report ultrasoft, PAW and Coulomb from the type line, whichever it declares."""
    path = tmp_path / "v1.upf"
    path.write_text(_header_declaring(spelling))
    assert {k: header_of(path)[k] for k in flags} == flags


def test_paw_is_ultrasoft_too(header_of, tmp_path):
    """Report a PAW dataset as ultrasoft, as both Quantum ESPRESSO and v2 headers do."""
    path = tmp_path / "paw.upf"
    path.write_text(_header_declaring("PAW"))
    assert header_of(path)["is_paw"] is True
    assert header_of(path)["is_ultrasoft"] is True


def test_real_ultrasoft_file_keeps_its_flags(header_of):
    """Read the flags of an unmodified v1 file."""
    header = header_of(V1_SOURCE)
    assert header["is_ultrasoft"] is True
    assert header["is_paw"] is False
    assert header["is_coulomb"] is False


def test_respelt_header_is_otherwise_the_real_one(header_of, tmp_path):
    """Read the same header out of the respelt block as out of the file it came from."""
    # This keeps the respelt headers honest: every field but the type line is the
    # fixture's, so a test that varies that line varies nothing else.
    path = tmp_path / "respelt.upf"
    path.write_text(_header_declaring("US"))
    assert header_of(path) == header_of(V1_SOURCE)


def test_v2_paw_file_agrees(header_of):
    """Agree with the v2 header of a PAW file, which states the same three flags."""
    header = header_of(sssp / "Al.pbe-n-kjpaw_psl.1.0.0.UPF")
    assert header["is_ultrasoft"] is True
    assert header["is_paw"] is True
    assert header["is_coulomb"] is False


def test_unrecognised_type_raises(header_of, tmp_path):
    """Refuse a type line Quantum ESPRESSO would refuse, rather than call it norm-conserving."""
    path = tmp_path / "unknown.upf"
    path.write_text(_header_declaring("RRKJ"))
    with pytest.raises(ValueError, match="RRKJ"):
        header_of(path)


@pytest.mark.parametrize("line, pseudo_type", AWKWARD_TYPE_LINES, ids=lambda v: v)
def test_type_is_found_anywhere_in_the_line(line, pseudo_type, header_of, tmp_path):
    """Find the declaration wherever it sits in the line, as Quantum ESPRESSO does."""
    path = tmp_path / "awkward.upf"
    path.write_text(_header_with_type_line(f"   {line}"))
    assert header_of(path) == {**header_of(V1_SOURCE), **EXPECTED_FLAGS[pseudo_type]}


def test_us_is_tested_before_paw(header_of, tmp_path):
    """Call a PAW line that also contains ``US`` ultrasoft, not PAW."""
    # Quantum ESPRESSO tests US first and stops at the first hit, so this is its
    # answer for such a line, and therefore ours. Reordering the table to "fix"
    # it would quietly disagree with the code that loads the file.
    path = tmp_path / "paw_saying_us.upf"
    path.write_text(_header_with_type_line("   PAW dataset with US augmentation"))
    assert header_of(path)["is_ultrasoft"] is True
    assert header_of(path)["is_paw"] is False


def test_declaration_past_the_field_width_is_not_read():
    """Ignore a declaration beyond the 80 characters Quantum ESPRESSO reads."""
    assert pseudo_type_flags(" " * (TYPE_LINE_WIDTH - 2) + "US") == EXPECTED_FLAGS["US"]
    with pytest.raises(ValueError):
        pseudo_type_flags(" " * TYPE_LINE_WIDTH + "US")


def test_declaration_is_case_sensitive():
    """Refuse a lower-case declaration, which Quantum ESPRESSO does not match either."""
    with pytest.raises(ValueError):
        pseudo_type_flags("   us                  Ultrasoft pseudopotential")


def test_flags_are_not_shared_between_calls():
    """Hand out a fresh mapping each time, so a caller cannot corrupt the table."""
    flags = pseudo_type_flags("   US    Ultrasoft pseudopotential")
    flags["is_paw"] = True
    assert pseudo_type_flags("   US    Ultrasoft pseudopotential")["is_paw"] is False
