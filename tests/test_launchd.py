"""Tests for svci.launchd module."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from svci import launchd


@pytest.fixture(autouse=True)
def _mock_uid(monkeypatch):
    monkeypatch.setattr("os.getuid", lambda: 1000)


@pytest.fixture()
def mock_run(monkeypatch):
    mock = MagicMock(return_value=subprocess.CompletedProcess(
        args=[], returncode=0, stdout="", stderr="",
    ))
    monkeypatch.setattr("subprocess.run", mock)
    return mock


# ── label / path helpers ───────────────────────────────────────────


class TestPlistLabel:
    def test_basic(self):
        assert launchd.plist_label("myapp") == "com.svci.myapp"

    def test_prefix(self):
        assert launchd.LABEL_PREFIX == "com.svci"


class TestPlistPath:
    def test_user_mode(self):
        result = launchd.plist_path("myapp", "user")
        assert result == Path.home() / "Library" / "LaunchAgents" / "com.svci.myapp.plist"

    def test_system_mode(self):
        result = launchd.plist_path("myapp", "system")
        assert result == Path("/Library/LaunchDaemons/com.svci.myapp.plist")


class TestPlistFilename:
    def test_basic(self):
        assert launchd.plist_filename("myapp") == "com.svci.myapp.plist"


class TestLogDir:
    def test_user_mode(self):
        result = launchd.log_dir("myapp", "user")
        assert result == Path.home() / "Library" / "Logs" / "svci"

    def test_system_mode(self):
        result = launchd.log_dir("myapp", "system")
        assert result == Path("/var/log/svci")


# ── domain / service targets ──────────────────────────────────────


class TestDomainTarget:
    def test_user(self):
        assert launchd._domain_target("user") == "gui/1000"

    def test_system(self):
        assert launchd._domain_target("system") == "system"


class TestServiceTarget:
    def test_user(self):
        assert launchd._service_target("myapp", "user") == "gui/1000/com.svci.myapp"

    def test_system(self):
        assert launchd._service_target("myapp", "system") == "system/com.svci.myapp"


# ── launchctl wrappers ────────────────────────────────────────────


class TestBootstrap:
    def test_user_mode(self, mock_run):
        launchd.bootstrap("myapp", "user")
        cmd = mock_run.call_args[0][0]
        assert cmd[0] == "launchctl"
        assert cmd[1] == "bootstrap"
        assert cmd[2] == "gui/1000"
        assert "com.svci.myapp.plist" in cmd[3]

    def test_system_mode(self, mock_run):
        launchd.bootstrap("myapp", "system")
        cmd = mock_run.call_args[0][0]
        assert cmd[2] == "system"


class TestBootout:
    def test_calls_bootout(self, mock_run):
        launchd.bootout("myapp", "user")
        cmd = mock_run.call_args[0][0]
        assert cmd[:2] == ["launchctl", "bootout"]
        assert "gui/1000/com.svci.myapp" in cmd[2]

    def test_check_false(self, mock_run):
        launchd.bootout("myapp", "user")
        assert mock_run.call_args[1]["check"] is False


class TestKickstart:
    def test_calls_kickstart(self, mock_run):
        launchd.kickstart("myapp", "user")
        cmd = mock_run.call_args[0][0]
        assert cmd[:3] == ["launchctl", "kickstart", "-k"]


class TestStop:
    def test_calls_kill_sigterm(self, mock_run):
        launchd.stop("myapp", "user")
        cmd = mock_run.call_args[0][0]
        assert cmd[:3] == ["launchctl", "kill", "SIGTERM"]


class TestEnable:
    def test_calls_enable(self, mock_run):
        launchd.enable("myapp", "user")
        cmd = mock_run.call_args[0][0]
        assert cmd[:2] == ["launchctl", "enable"]
        assert "gui/1000/com.svci.myapp" in cmd[2]


class TestDisable:
    def test_calls_disable(self, mock_run):
        launchd.disable("myapp", "system")
        cmd = mock_run.call_args[0][0]
        assert cmd[:2] == ["launchctl", "disable"]
        assert "system/com.svci.myapp" in cmd[2]


# ── status ─────────────────────────────────────────────────────────


class TestGetStatus:
    def test_loaded_with_state_and_pid(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="    state = running\n    pid = 1234\n",
            stderr="",
        )
        info = launchd.get_status("myapp", "user")
        assert info["state"] == "running"
        assert info["pid"] == "1234"

    def test_not_loaded(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="",
        )
        info = launchd.get_status("myapp", "user")
        assert info["state"] == "not-loaded"
        assert info["pid"] == "-"

    def test_loaded_no_pid(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="    state = waiting\n",
            stderr="",
        )
        info = launchd.get_status("myapp", "user")
        assert info["state"] == "waiting"
        assert info["pid"] == "-"


class TestIsLoaded:
    def test_found(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="123\t0\tcom.svci.myapp\n",
            stderr="",
        )
        assert launchd.is_loaded("myapp", "user") is True

    def test_not_found(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="123\t0\tcom.other.app\n", stderr="",
        )
        assert launchd.is_loaded("myapp", "user") is False


class TestPrintStatus:
    def test_not_loaded(self, mock_run, capsys):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="",
        )
        launchd.print_status("myapp", "user")
        output = capsys.readouterr().out
        assert "not loaded" in output

    def test_loaded(self, mock_run, capsys):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="    state = running\n    pid = 42\n",
            stderr="",
        )
        launchd.print_status("myapp", "user")
        output = capsys.readouterr().out
        assert "running" in output
        assert "42" in output


class TestReadExistingPlist:
    def test_file_exists(self, tmp_path, monkeypatch, mock_run):
        # Mock plist_path to return a path in tmp_path
        plist = tmp_path / "com.svci.myapp.plist"
        plist.write_text("<plist>test</plist>")
        monkeypatch.setattr(launchd, "plist_path", lambda n, m: plist)
        # Mock get_status for print_status call
        mock_run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="",
        )
        result = launchd.read_existing_plist("myapp", "user")
        assert result == "<plist>test</plist>"

    def test_file_missing(self, tmp_path, monkeypatch):
        plist = tmp_path / "nonexistent.plist"
        monkeypatch.setattr(launchd, "plist_path", lambda n, m: plist)
        result = launchd.read_existing_plist("myapp", "user")
        assert result is None
