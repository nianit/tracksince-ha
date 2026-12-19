"""Make the pure logic package importable without Home Assistant.

``custom_components/tracksince/__init__.py`` imports homeassistant, which is not installed locally
(Python 3.13, Windows). Registering a stub package for ``custom_components.tracksince`` that points
at the real directory lets ``custom_components.tracksince.logic`` be imported without running that
``__init__``. This also proves the logic package never needs Home Assistant.
"""

import sys
import types
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2] / "custom_components"

for _name, _path in (
    ("custom_components", _ROOT),
    ("custom_components.tracksince", _ROOT / "tracksince"),
):
    _module = types.ModuleType(_name)
    _module.__path__ = [str(_path)]
    sys.modules[_name] = _module
