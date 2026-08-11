Usage
=====

The :class:`UPFDict` class is the heart of ``upf-tools``. It is an ordered dictionary with a few extra functionalities.

.. autoclass:: upf_tools.UPFDict
    :members:

When only the header of a pseudopotential is wanted, ``read_header`` fetches it without
reading the body.

.. autofunction:: upf_tools.read_header

.. autofunction:: upf_tools.header_from_str
