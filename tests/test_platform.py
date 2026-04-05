"""Tests for svci.platform module."""

from __future__ import annotations

import pytest

from svci.platform import LINUX, MACOS, detect, is_linux, is_macos


class TestDetect:
    def test_linux(self, monkeypatch):
        monkeypatch.setattr("sys.platform", "linux")
        assert detect() == LINUX

    def test_linux_variant(self, monkeypatch):
        monkeypatch.setattr("sys.platform", "linux-aarch64")
        assert detect() == LINUX

    def test_macos(self, monkeypatch):
        monkeypatch.setattr("sys.platform", "darwin")
        assert detect() == MACOS

    def test_unsupported_raises(self, monkeypatch):
        monkeypatch.setattr("sys.platform", "win32")
        with pytest.raises(SystemExit, match="Unsupported platform"):
            detect()


class TestIsLinux:
    def test_with_linux_arg(self):
        assert is_linux("linux") is True

    def test_with_macos_arg(self):
        assert is_linux("macos") is False

    def test_without_arg_on_linux(self, linux_platform):
        assert is_linux() is True

    def test_without_arg_on_macos(self, macos_platform):
        assert is_linux() is False


class TestIsMacos:
    def test_with_macos_arg(self):
        assert is_macos("macos") is True

    def test_with_linux_arg(self):
        assert is_macos("linux") is False

    def test_without_arg_on_macos(self, macos_platform):
        assert is_macos() is True

    def test_without_arg_on_linux(self, linux_platform):
        assert is_macos() is False
