"""Pytest bootstrap: make the package importable when running from a source checkout.

When the project is installed (``pip install .`` or ``pip install -e .``) this
is a no-op, but it keeps ``python -m pytest`` working from a bare checkout
without an install step.
"""

import os
import sys

_root = os.path.dirname(os.path.abspath(__file__))
if _root not in sys.path:
    sys.path.insert(0, _root)
