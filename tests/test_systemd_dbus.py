"""Tests for svci.systemd_dbus module."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from svci import systemd_dbus as sd


@pytest.fixture()
def mock_dbus(monkeypatch):
    """Mock _bus context manager and _call for all D-Bus tests."""
    conn = MagicMock()
    bus_user_bus_values = []

    @contextmanager
    def fake_bus(user_bus):
        bus_user_bus_values.append(user_bus)
        yield conn

    monkeypatch.setattr(sd, "_bus", fake_bus)

    call_mock = MagicMock(return_value=("/org/unit/path",))
    monkeypatch.setattr(sd, "_call", call_mock)

    return call_mock, conn, bus_user_bus_values


# ── daemon_reload ──────────────────────────────────────────────────


class TestDaemonReload:
    def test_user_bus(self, mock_dbus):
        _, _, bus_calls = mock_dbus
        sd.daemon_reload(user_bus=True)
        assert bus_calls == [True]

    def test_system_bus(self, mock_dbus):
        _, _, bus_calls = mock_dbus
        sd.daemon_reload(user_bus=False)
        assert bus_calls == [False]

    def test_calls_reload(self, mock_dbus):
        call_mock, _, _ = mock_dbus
        sd.daemon_reload(user_bus=True)
        msg = call_mock.call_args[0][1]
        assert msg.header.fields is not None  # jeepney Message was created


# ── start / stop / enable ──────────────────────────────────────────


class TestStartUnit:
    def test_sends_start(self, mock_dbus):
        _, _, bus_calls = mock_dbus
        sd.start_unit("myapp.service", user_bus=True)
        assert bus_calls == [True]

    def test_call_invoked(self, mock_dbus):
        call_mock, _, _ = mock_dbus
        sd.start_unit("myapp.service", user_bus=True)
        call_mock.assert_called_once()


class TestStopUnit:
    def test_sends_stop(self, mock_dbus):
        _, _, bus_calls = mock_dbus
        sd.stop_unit("myapp.service", user_bus=False)
        assert bus_calls == [False]


class TestEnableUnit:
    def test_sends_enable(self, mock_dbus):
        _, _, bus_calls = mock_dbus
        sd.enable_unit("myapp.service", user_bus=True)
        assert bus_calls == [True]


# ── state queries ──────────────────────────────────────────────────


class TestGetUnitActiveState:
    def test_returns_active(self, monkeypatch):
        conn = MagicMock()

        @contextmanager
        def fake_bus(user_bus):
            yield conn

        monkeypatch.setattr(sd, "_bus", fake_bus)

        # First call: GetUnit returns object path
        # Second call: Get returns variant (sig, value)
        call_results = iter([("/org/unit/myapp",), (("s", "active"),)])
        monkeypatch.setattr(sd, "_call", lambda c, m: next(call_results))

        state = sd.get_unit_active_state("myapp.service", user_bus=True)
        assert state == "active"

    def test_returns_not_found_on_error(self, monkeypatch):
        conn = MagicMock()

        @contextmanager
        def fake_bus(user_bus):
            yield conn

        monkeypatch.setattr(sd, "_bus", fake_bus)
        monkeypatch.setattr(sd, "_call", MagicMock(side_effect=RuntimeError("no unit")))

        state = sd.get_unit_active_state("missing.service", user_bus=True)
        assert state == "not-found"


class TestGetUnitFileState:
    def test_returns_enabled(self, monkeypatch):
        conn = MagicMock()

        @contextmanager
        def fake_bus(user_bus):
            yield conn

        monkeypatch.setattr(sd, "_bus", fake_bus)
        monkeypatch.setattr(sd, "_call", MagicMock(return_value=("enabled",)))

        state = sd.get_unit_file_state("myapp.service", user_bus=True)
        assert state == "enabled"

    def test_returns_not_found_on_error(self, monkeypatch):
        conn = MagicMock()

        @contextmanager
        def fake_bus(user_bus):
            yield conn

        monkeypatch.setattr(sd, "_bus", fake_bus)
        monkeypatch.setattr(sd, "_call", MagicMock(side_effect=RuntimeError("nope")))

        state = sd.get_unit_file_state("missing.service", user_bus=True)
        assert state == "not-found"


# ── linger ─────────────────────────────────────────────────────────


class TestCheckLinger:
    def test_file_exists_fast_path(self, monkeypatch):
        monkeypatch.setattr("os.getlogin", lambda: "testuser")
        monkeypatch.setattr(Path, "exists", lambda self: True)
        assert sd.check_linger("testuser") is True

    def test_file_missing_dbus_true(self, monkeypatch):
        monkeypatch.setattr("os.getlogin", lambda: "testuser")
        monkeypatch.setattr("os.getuid", lambda: 1000)

        # File check returns False
        monkeypatch.setattr(Path, "exists", lambda self: False)

        conn = MagicMock()

        @contextmanager
        def fake_bus(user_bus):
            yield conn

        monkeypatch.setattr(sd, "_bus", fake_bus)

        # GetUser returns path, then Get returns linger=True
        call_results = iter([("/org/user/1000",), (("b", True),)])
        monkeypatch.setattr(sd, "_call", lambda c, m: next(call_results))

        assert sd.check_linger("testuser") is True

    def test_dbus_error_returns_false(self, monkeypatch):
        monkeypatch.setattr("os.getlogin", lambda: "testuser")
        # File doesn't exist
        monkeypatch.setattr(Path, "exists", lambda self: False)

        @contextmanager
        def failing_bus(user_bus):
            raise OSError("no bus")
            yield  # noqa: unreachable

        monkeypatch.setattr(sd, "_bus", failing_bus)

        assert sd.check_linger("testuser") is False


class TestPrintLingerStatus:
    def test_enabled(self, monkeypatch, capsys):
        monkeypatch.setattr("os.getlogin", lambda: "testuser")
        monkeypatch.setattr(sd, "check_linger", lambda u: True)

        result = sd.print_linger_status("testuser")
        assert result is True
        assert "enabled" in capsys.readouterr().out.lower()

    def test_disabled(self, monkeypatch, capsys):
        monkeypatch.setattr("os.getlogin", lambda: "testuser")
        monkeypatch.setattr(sd, "check_linger", lambda u: False)

        result = sd.print_linger_status("testuser")
        assert result is False
        output = capsys.readouterr().out
        assert "NOT enabled" in output
        assert "loginctl enable-linger" in output
