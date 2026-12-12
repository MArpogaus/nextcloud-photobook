"""Tests of pyproject.toml: the build pins."""

import tomllib

from conftest import REPO


class TestBuildPins:
    """The pins of the build backend."""

    def test_build_group_matches_build_system(self):
        """The ``build`` group pins the same packages as ``[build-system]``."""
        config = tomllib.loads((REPO / "pyproject.toml").read_text())
        requires = config["build-system"]["requires"]
        assert sorted(requires) == sorted(config["dependency-groups"]["build"])
