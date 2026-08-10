"""Testing the UPF v2 reader, in particular its handling of ``PP_INFO``."""

import re

import pytest
from defusedxml.ElementTree import ParseError, fromstring

from upf_tools import UPFDict
from upf_tools.v2 import _escape_pp_info

NAMELIST_UPF = """<UPF version="2.0.1">
  <PP_INFO>
    Generated using "atomic" code by A. Dal Corso
<PP_INPUTFILE>
 &input
   title='O',
   config='[He] 2s2 2p4 3d-2'
 /
</PP_INPUTFILE>
  </PP_INFO>
  <PP_HEADER element=" O" pseudo_type="USPP" is_ultrasoft="T" comment="tested at 1 &amp; 2 &lt; 3"/>
</UPF>
"""


def test_pslib_file_parses(pslibfile):
    """A file written directly by ``ld1.x`` is read, namelist and all."""
    psp = UPFDict.from_upf(pslibfile)
    header = psp["header"]
    assert header["is_ultrasoft"]
    assert header["pseudo_type"] == re.search(
        r'pseudo_type="([^"]*)"', pslibfile.read_text()
    ).group(1)
    assert psp["info"]["inputfile"].startswith("&input")


def test_pslib_file_is_not_well_formed_xml(pslibfile):
    """Without the ``PP_INFO`` repair the same file is rejected outright.

    This is the control for :func:`test_pslib_file_parses`: it fails if the
    fixture stops being the sort of file that motivated the repair.

    :param pslibfile: the file under test
    """
    with pytest.raises(ParseError):
        fromstring(pslibfile.read_text())


def test_escape_pp_info_leaves_valid_files_alone(upffile):
    """Escaping is a no-op on every file that was already well-formed."""
    contents = upffile.read_text()
    if _escape_pp_info(contents) != contents:
        with pytest.raises(ParseError):
            fromstring(contents)


def test_escaping_preserves_entities():
    """Entities elsewhere in the document survive a file whose ``PP_INFO`` needs repair."""
    psp = UPFDict.from_str(NAMELIST_UPF)
    assert psp["header"]["comment"] == "tested at 1 & 2 < 3"


@pytest.mark.parametrize(
    "entity, character",
    [("&amp;", "&"), ("&lt;", "<"), ("&#38;", "&"), ("&#x26;", "&"), ("&#X26;", "&#X26;")],
    # "&#X26;" is not a character reference (XML hex references take a lowercase
    # x), so its ampersand is bare and must be escaped like any other.

)
def test_entities_within_pp_info_are_not_double_escaped(entity, character):
    """An escape already present in ``PP_INFO`` still decodes to a single character."""
    contents = NAMELIST_UPF.replace("title='O',", f"title='O{entity}',")
    assert f"title='O{character}'," in UPFDict.from_str(contents)["info"]["inputfile"]


def test_cdata_is_left_alone():
    """Ampersands inside CDATA are already literal, so they are not escaped."""
    contents = NAMELIST_UPF.replace(" &input", "<![CDATA[ &input").replace(" /\n", " /]]>\n", 1)
    assert _escape_pp_info(contents) == contents
    assert UPFDict.from_str(contents)["info"]["inputfile"].startswith("&input")


def test_only_pp_info_is_escaped():
    """A bare ampersand outside ``PP_INFO`` is not silently repaired."""
    contents = NAMELIST_UPF.replace('element=" O"', 'element=" O & N"')
    assert 'element=" O & N"' in _escape_pp_info(contents)
    with pytest.raises(ParseError):
        UPFDict.from_str(contents)


def test_namelist_survives_a_round_trip(pslibfile):
    """``to_str`` writes the namelist back out, escaped, and reads back identically."""
    psp = UPFDict.from_upf(pslibfile)
    written = UPFDict.from_str(psp.to_str())
    assert written["info"]["inputfile"] == psp["info"]["inputfile"]
