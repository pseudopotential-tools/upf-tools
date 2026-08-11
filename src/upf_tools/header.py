"""Read the header of a UPF file without parsing the rest of it."""

from __future__ import annotations

import io
from pathlib import Path
from typing import IO, Any, Dict, Optional, Union
from xml.etree import ElementTree  # noqa

from defusedxml.ElementTree import fromstring as defused_fromstring
from packaging.version import Version

from .utils import get_version_number
from .v1 import block_to_dict as v1_block_to_dict
from .v1 import extract_block, sanitise_header
from .v2 import _escape_bare_ampersands
from .v2 import block_to_dict as v2_block_to_dict

__all__ = ["header_from_str", "read_header"]

# How much to fetch per read while hunting for the end of the header.
_CHUNK_SIZE = 1 << 16
_START_TAG = "<PP_HEADER"
_END_TAG = "</PP_HEADER"


def _end_of_start_tag(text: str, start: int) -> Optional[int]:
    """Find the ``>`` that closes the tag opening at *start*.

    Quoted attribute values are skipped, so a ``>`` inside one is not mistaken
    for the end of the tag.

    :param text: text containing the tag
    :param start: index of the ``<`` that opens the tag
    :returns: the index of the closing ``>``, or None if *text* ends first
    """
    quote = None
    for index in range(start, len(text)):
        character = text[index]
        if quote is not None:
            if character == quote:
                quote = None
        elif character in "\"'":
            quote = character
        elif character == ">":
            return index
    return None


def _extract_header(text: str) -> Optional[str]:
    """Cut the ``PP_HEADER`` element out of *text*, verbatim.

    Both spellings are recognised: the self-closing ``<PP_HEADER .../>`` of UPF
    v2 and the ``<PP_HEADER>...</PP_HEADER>`` block of UPF v1.

    :param text: a UPF file, or the start of one
    :returns: the element including its tags, or None if *text* stops before
        the element does
    """
    start = text.find(_START_TAG)
    if start == -1 or len(text) <= start + len(_START_TAG):
        return None
    if text[start + len(_START_TAG)] not in " \t\r\n/>":
        return None

    end = _end_of_start_tag(text, start)
    if end is None:
        return None
    if text[end - 1] == "/":
        return text[start : end + 1]

    close = text.find(_END_TAG, end)
    if close == -1:
        return None
    close_end = text.find(">", close)
    if close_end == -1:
        return None
    return text[start : close_end + 1]


def _read_up_to_header(stream: IO[str]) -> str:
    """Read *stream* in chunks, stopping once a complete header has been read.

    :param stream: a readable text stream positioned at the start of a UPF file
    :returns: the text read, which is a prefix of the file
    """
    text = ""
    while True:
        chunk = stream.read(_CHUNK_SIZE)
        if not chunk:
            return text
        text += chunk
        if _extract_header(text) is not None:
            return text


def _read_stream(stream: IO[Any]) -> str:
    """Read up to the header of an open stream, in either text or binary mode.

    A binary stream is decoded through a wrapper that is detached again
    afterwards, leaving the caller's stream open.

    :param stream: a readable stream positioned at the start of a UPF file
    :returns: the text read, which is a prefix of the file
    """
    if isinstance(stream.read(0), bytes):
        wrapper = io.TextIOWrapper(stream)  # type: ignore[arg-type]
        try:
            return _read_up_to_header(wrapper)
        finally:
            wrapper.detach()
    return _read_up_to_header(stream)


def _header_v1(text: str) -> Dict[str, Any]:
    """Extract the header of a UPF v1 file from its text.

    :param text: a UPF v1 file, or enough of one to contain the header
    :raises ValueError: the header is absent, unterminated, or short of fields
    :returns: the header entries
    """
    try:
        block = extract_block("PP_HEADER", text.split("\n"))
        return sanitise_header(v1_block_to_dict(block[1:-1]))
    except (IndexError, ValueError) as exc:
        raise ValueError(f"Could not read the PP_HEADER of this UPF v1 file: {exc}") from exc


def _header_v2(text: str) -> Dict[str, Any]:
    """Extract the header of a UPF v2 file from its text.

    Only the header element is handed to the XML parser, so the ``&input``
    namelist that ``ld1.x`` quotes inside ``PP_INFO`` is never seen.

    :param text: a UPF v2 file, or enough of one to contain the header
    :raises ValueError: the header is absent, unterminated, or not valid XML
    :returns: the header entries
    """
    element_text = _extract_header(text)
    if element_text is None:
        raise ValueError("Could not find a complete <PP_HEADER> element in this UPF v2 file")
    try:
        element = defused_fromstring(_escape_bare_ampersands(element_text))
    except ElementTree.ParseError as exc:
        raise ValueError(f"Could not parse the <PP_HEADER> of this UPF v2 file: {exc}") from exc
    return v2_block_to_dict(element)


def header_from_str(contents: str) -> Dict[str, Any]:
    """Extract the header from the contents of a UPF file.

    *contents* need only reach the end of the header; what follows is ignored,
    whether or not :meth:`upf_tools.UPFDict.from_str` could parse it. A header
    that is absent or malformed raises :class:`ValueError`.

    :param contents: a UPF file, or enough of one to contain the header
    :returns: the header entries, keyed and typed as the full parser reports them
    """
    if get_version_number(contents) >= Version("2.0.0"):
        return _header_v2(contents)
    return _header_v1(contents)


def read_header(source: Union[str, Path, IO[Any]]) -> Dict[str, Any]:
    """Read the header of a UPF file without reading or parsing its body.

    The file is read only as far as the end of its header, so a body that
    :meth:`upf_tools.UPFDict.from_upf` chokes on still yields a header::

        from upf_tools import read_header

        read_header("Si.upf")["pseudo_type"]  # 'NC', 'US', 'USPP', 'PAW', ...

    The entries are those the full parser puts under ``psp["header"]``. UPF v1
    headers carry no ``pseudo_type``; there the ``US``/``NC``/``PAW`` field is
    reported as the boolean ``is_ultrasoft``, again matching the full parser.

    A header that is absent or malformed raises :class:`ValueError`.

    :param source: path to a UPF file, or an open stream holding one
    :returns: the header entries, keyed and typed as the full parser reports them
    """
    if isinstance(source, (str, Path)):
        with open(source, "r") as fd:
            return header_from_str(_read_up_to_header(fd))
    return header_from_str(_read_stream(source))
