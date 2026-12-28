"""Trellis core: the shared engine (cases, runs, graders, judges, targets, guard, reports).

Every product package depends on core; core depends on none of them.
"""

from trellis_core._compat import install as _install_old_paths

_install_old_paths()
