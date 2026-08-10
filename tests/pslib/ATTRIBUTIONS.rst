Attribution
-----------

The pseudopotential in this directory comes from PSlibrary, and is included
because it is written in the form that ``ld1.x`` emits directly: the generation
input is quoted inside ``PP_INFO`` as a bare Fortran namelist. The copies
redistributed through SSSP (see ``tests/sssp``) have had that namelist escaped,
so they do not exercise the same reader path.

Pslibrary 0.3.0
   E. Küçükbenli *et al.*,
   `arXiv:1404.3015 <http://arxiv.org/abs/1404.3015>`__.
   WEB: http://theossrv1.epfl.ch/Main/Pseudopotentials, LICENSE: GNU
   General Public License (version 2 or later).
