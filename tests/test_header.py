"""Testing header-only reading via :func:`upf_tools.read_header`."""

from pathlib import Path
from xml.etree import ElementTree  # noqa

import pytest

from upf_tools import UPFDict, read_header

from .fixtures import pslib, sssp

V1 = sssp / "Zn_pbe_v1.uspp.F.UPF"
V2_NC = sssp / "Ag_ONCV_PBE-1.0.oncvpsp.upf"
V2_US = sssp / "Si.pbe-n-rrkjus_psl.1.0.0.UPF"
V2_PAW = sssp / "Al.pbe-n-kjpaw_psl.1.0.0.UPF"
PSLIB = pslib / "O.pbesol-n-rrkjus_psl.0.1-tested-pslib030.UPF"


def _truncate_after_header(text: str) -> str:
    """Cut a UPF v2 file off at the end of its self-closing ``PP_HEADER``."""
    return text[: text.index("/>", text.index("<PP_HEADER")) + 2] + "\n"


def _mismatch_mesh_tag(text: str) -> str:
    """Close the ``PP_MESH`` block of a UPF v2 file with the wrong tag."""
    return text.replace("</PP_MESH>", "</PP_MSEH>", 1)


def _scramble_mesh(text: str) -> str:
    """Replace the first radial-mesh line of a UPF v1 file with non-numeric text."""
    start = text.index("\n", text.index("<PP_R>")) + 1
    return text[:start] + "not a number at all" + text[text.index("\n", start) :]


@pytest.mark.parametrize(
    "path, pseudo_type",
    [(V2_NC, "NC"), (V2_US, "USPP"), (V2_PAW, "PAW"), (PSLIB, "USPP")],
    ids=lambda p: p.name if isinstance(p, Path) else p,
)
def test_pseudo_type_v2(path, pseudo_type):
    """Read ``pseudo_type`` out of a v2 header, norm-conserving through to PAW."""
    assert read_header(path)["pseudo_type"] == pseudo_type


def test_v1_header():
    """Read a v1 header, whose fields are positional rather than XML attributes."""
    header = read_header(V1)
    assert header["element"] == "Zn"
    assert header["is_ultrasoft"] is True
    assert header["z_valence"] == 20.0


def test_pslib_namelist_does_not_break_the_parse():
    """A file whose ``PP_INFO`` quotes an ``ld1.x`` namelist still yields a header.

    The bare ``&`` that opens the namelist is not valid XML, and it sits ahead
    of the header in the file.
    """
    contents = PSLIB.read_text()
    assert "&input" in contents[: contents.index("<PP_HEADER")]
    # The element is padded in this file, and read_header leaves it as it found it.
    assert read_header(PSLIB)["element"].strip() == "O"


def test_header_matches_full_parse(upffile):
    """Report the same header the full parser does, for every readable fixture."""
    assert read_header(upffile) == UPFDict.from_upf(upffile)["header"]


@pytest.mark.parametrize(
    "source, corrupt",
    [(V2_US, _truncate_after_header), (V2_US, _mismatch_mesh_tag), (V1, _scramble_mesh)],
    ids=["truncated-v2", "mismatched-tag-v2", "scrambled-mesh-v1"],
)
def test_header_survives_a_corrupted_body(source, corrupt, tmp_path):
    """Read the header of a file whose body defeats the full parser."""
    path = tmp_path / "corrupted.upf"
    path.write_text(corrupt(source.read_text()))

    # Both halves are asserted, so the corruption cannot quietly stop being one:
    # the full parser must fail on the file, and the header read out of it must
    # be the header the uncorrupted file gives.
    with pytest.raises((ElementTree.ParseError, ValueError)):
        UPFDict.from_upf(path)

    assert read_header(path) == read_header(source)


def test_reads_only_the_start_of_the_file():
    """Stop reading a multi-megabyte file once the header is in hand."""

    class CountingReader:
        """A read-only stream that records how many characters it has handed out."""

        def __init__(self, stream):
            self.stream = stream
            self.count = 0

        def read(self, size=-1):
            """Read from the wrapped stream, counting the characters returned."""
            chunk = self.stream.read(size)
            self.count += len(chunk)
            return chunk

    with open(V2_PAW, "r") as fd:
        reader = CountingReader(fd)
        assert read_header(reader)["element"] == "Al"
    assert reader.count < V2_PAW.stat().st_size / 10


def test_accepts_a_str_path():
    """Accept a path given as a string, not only as a :class:`Path`."""
    assert read_header(str(V2_NC)) == read_header(V2_NC)


@pytest.mark.parametrize("mode", ["r", "rb"])
def test_accepts_an_open_stream(mode):
    """Accept an open stream in either text or binary mode, and leave it open."""
    with open(V2_NC, mode) as fd:
        assert read_header(fd) == read_header(V2_NC)
        assert not fd.closed


def test_missing_header_raises(tmp_path):
    """Raise rather than guess when the file holds no header at all."""
    path = tmp_path / "no_header.upf"
    path.write_text('<UPF version="2.0.1">\n  <PP_INFO>nothing here</PP_INFO>\n</UPF>\n')
    with pytest.raises(ValueError, match="PP_HEADER"):
        read_header(path)


def test_header_cut_short_raises(tmp_path):
    """Raise rather than report the attributes read so far from a half-written header."""
    contents = V2_US.read_text()
    path = tmp_path / "half_header.upf"
    path.write_text(contents[: contents.index('element="Si"')])
    with pytest.raises(ValueError, match="PP_HEADER"):
        read_header(path)


def test_v1_header_missing_fields_raises(tmp_path):
    """Raise rather than guess when a v1 header stops short of its numeric fields."""
    path = tmp_path / "short_header.upf"
    path.write_text("<PP_HEADER>\n   0   Version Number\n  Zn   Element\n</PP_HEADER>\n")
    with pytest.raises(ValueError, match="PP_HEADER"):
        read_header(path)
