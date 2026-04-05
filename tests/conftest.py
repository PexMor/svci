"""Shared test fixtures for svci."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path

import pytest


@pytest.fixture()
def mock_args(tmp_path):
    """Factory fixture that builds args Namespace with sensible defaults."""

    def _make(**overrides):
        wd = overrides.pop("working_dir", str(tmp_path / "myapp"))
        defaults = dict(
            name="myapp",
            description="Test service",
            working_dir=wd,
            run_cmd=".venv/bin/python -m myapp",
            service_mode="user",
            user="testuser",
            group="testuser",
            template=None,
            install=False,
            diy=False,
            enable=False,
            start=False,
            force=False,
            environment={},
            systemd_overrides={},
            launchd_overrides={},
            pyproject=None,
        )
        defaults.update(overrides)
        return Namespace(**defaults)

    return _make


@pytest.fixture()
def working_dir(tmp_path):
    """Create a working directory with a .venv inside."""
    wd = tmp_path / "myapp"
    wd.mkdir()
    (wd / ".venv").mkdir()
    return wd


@pytest.fixture()
def mock_login(monkeypatch):
    """Patch os.getlogin and os.getuid for deterministic output."""
    monkeypatch.setattr("os.getlogin", lambda: "testuser")
    monkeypatch.setattr("os.getuid", lambda: 1000)


@pytest.fixture()
def linux_platform(monkeypatch):
    """Force platform detection to Linux."""
    monkeypatch.setattr("sys.platform", "linux")


@pytest.fixture()
def macos_platform(monkeypatch):
    """Force platform detection to macOS."""
    monkeypatch.setattr("sys.platform", "darwin")
