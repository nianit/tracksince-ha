"""Smoke test: the pure logic package imports."""

import custom_components.tracksince.logic as logic


def test_logic_package_imports() -> None:
    assert logic.__doc__
