"""HA tests need Home Assistant (Python 3.14, Linux); skip them elsewhere."""

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant")
