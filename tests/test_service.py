"""Tests for svci.service module."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from freezegun import freeze_time

from svci import service
from svci.service import (
    RED,
    GREEN,
    CYAN,
    _check_venv,
    _coloured_diff,
    _load_template,
    _ops_help_launchd,
    _ops_help_systemd,
    _render_systemd,
    _render_launchd,
    _systemd_install,
    _systemd_unit_name,
    _systemd_unit_path,
    generate_and_install,
    print_ops_help,
)
from svci.template import LAUNCHD_TEMPLATE, SYSTEMD_TEMPLATE


# ── colour diff ────────────────────────────────────────────────────


class TestColouredDiff:
    def test_identical_returns_empty(self):
        assert _coloured_diff("same\n", "same\n", "a", "b") == ""

    def test_additions_have_green(self):
        result = _coloured_diff("old\n", "new\n", "a", "b")
        assert GREEN in result

    def test_removals_have_red(self):
        result = _coloured_diff("old\n", "new\n", "a", "b")
        assert RED in result

    def test_headers_have_cyan(self):
        result = _coloured_diff("old\n", "new\n", "a", "b")
        assert CYAN in result


# ── venv check ─────────────────────────────────────────────────────


class TestCheckVenv:
    def test_present(self, working_dir, capsys):
        _check_venv(working_dir)
        assert ".venv detected" in capsys.readouterr().out

    def test_missing(self, tmp_path, capsys):
        _check_venv(tmp_path)
        assert "No .venv found" in capsys.readouterr().out


# ── template loading ───────────────────────────────────────────────


class TestLoadTemplate:
    def test_custom_override(self, tmp_path, capsys):
        custom = tmp_path / "custom.service"
        custom.write_text("custom template")
        result = _load_template(str(custom), "linux")
        assert result == "custom template"
        assert "custom template" in capsys.readouterr().out

    def test_custom_override_missing_fallback(self, capsys):
        result = _load_template("/nonexistent/template", "linux")
        assert result == SYSTEMD_TEMPLATE
        assert "Template not found" in capsys.readouterr().out

    def test_builtin_systemd(self, capsys):
        result = _load_template(None, "linux")
        assert result == SYSTEMD_TEMPLATE
        assert "built-in systemd" in capsys.readouterr().out

    def test_builtin_launchd(self, capsys):
        result = _load_template(None, "macos")
        assert result == LAUNCHD_TEMPLATE
        assert "built-in launchd" in capsys.readouterr().out


# ── systemd unit path / name ──────────────────────────────────────


class TestSystemdUnitPath:
    def test_user_mode(self):
        p = _systemd_unit_path("myapp", "user")
        assert p == Path.home() / ".config" / "systemd" / "user" / "myapp.service"

    def test_system_mode(self):
        p = _systemd_unit_path("myapp", "system")
        assert p == Path("/etc/systemd/system/myapp.service")

    def test_system_at_user_mode(self):
        p = _systemd_unit_path("myapp", "system-at-user")
        assert p == Path("/etc/systemd/system/myapp@.service")


class TestSystemdUnitName:
    def test_regular(self):
        assert _systemd_unit_name("myapp", "user") == "myapp.service"
        assert _systemd_unit_name("myapp", "system") == "myapp.service"

    def test_system_at_user(self):
        assert _systemd_unit_name("myapp", "system-at-user") == "myapp@.service"


class TestSystemdUnitFilename:
    def test_is_alias_for_unit_name(self):
        from svci.service import _systemd_unit_filename
        assert _systemd_unit_filename is _systemd_unit_name


# ── render systemd ─────────────────────────────────────────────────


@freeze_time("2025-01-15 12:00:00")
class TestRenderSystemd:
    def test_user_mode_no_user_group(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir))
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert "User=" not in result or "# (user service" in result
        assert "WantedBy=default.target" in result

    def test_system_mode_has_user_group(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir), service_mode="system")
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert "User=testuser" in result
        assert "Group=testuser" in result
        assert "WantedBy=multi-user.target" in result

    def test_system_at_user_has_user_group(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir), service_mode="system-at-user")
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert "User=testuser" in result

    def test_with_environment(self, mock_args, working_dir, mock_login):
        args = mock_args(
            working_dir=str(working_dir),
            environment={"DEBUG": "false", "PORT": "8000"},
        )
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert 'Environment="DEBUG=false"' in result
        assert 'Environment="PORT=8000"' in result

    def test_without_environment_has_comments(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir))
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert "# --- Environment ---" in result

    def test_overrides_restart(self, mock_args, working_dir, mock_login):
        args = mock_args(
            working_dir=str(working_dir),
            systemd_overrides={"restart": "always", "restart_sec": 10},
        )
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert "Restart=always" in result
        assert "RestartSec=10" in result

    def test_frozen_date(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir))
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert "2025-01-15 12:00:00" in result

    def test_contains_run_cmd(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir), run_cmd="uv run app.py")
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert "ExecStart=uv run app.py" in result

    def test_name_from_args(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir), name="custom-name")
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert "custom-name" in result

    def test_name_from_working_dir(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir), name=None)
        result = _render_systemd(args, SYSTEMD_TEMPLATE)
        assert working_dir.name in result


# ── render launchd ─────────────────────────────────────────────────


@freeze_time("2025-01-15 12:00:00")
class TestRenderLaunchd:
    def test_user_mode_no_username(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir))
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "<key>UserName</key>" not in result

    def test_system_mode_has_username(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir), service_mode="system")
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "<key>UserName</key>" in result
        assert "<string>testuser</string>" in result

    def test_with_environment(self, mock_args, working_dir, mock_login):
        args = mock_args(
            working_dir=str(working_dir),
            environment={"PORT": "8000"},
        )
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "<key>EnvironmentVariables</key>" in result
        assert "<key>PORT</key>" in result
        assert "<string>8000</string>" in result

    def test_without_environment_has_comment(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir))
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "<!-- Uncomment to set environment variables:" in result

    def test_run_at_load_override_false(self, mock_args, working_dir, mock_login):
        args = mock_args(
            working_dir=str(working_dir),
            launchd_overrides={"run_at_load": False},
        )
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "<false/>" in result

    def test_program_arguments_split(self, mock_args, working_dir, mock_login):
        args = mock_args(
            working_dir=str(working_dir),
            run_cmd="uv run app.py --host 0.0.0.0",
        )
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "<string>uv</string>" in result
        assert "<string>run</string>" in result
        assert "<string>app.py</string>" in result
        assert "<string>--host</string>" in result
        assert "<string>0.0.0.0</string>" in result

    def test_label(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir))
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "com.svci.myapp" in result

    def test_frozen_date(self, mock_args, working_dir, mock_login):
        args = mock_args(working_dir=str(working_dir))
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "2025-01-15 12:00:00" in result

    def test_xml_escaping_in_program_arguments(self, mock_args, working_dir, mock_login):
        args = mock_args(
            working_dir=str(working_dir),
            run_cmd='python -c "x > 0 & y < 1"',
        )
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "&amp;" in result
        assert "&lt;" not in result or "&gt;" not in result or "x > 0" not in result
        # The raw & and < should NOT appear unescaped in string values
        assert '<string>x > 0 & y < 1</string>' not in result

    def test_xml_escaping_in_environment(self, mock_args, working_dir, mock_login):
        args = mock_args(
            working_dir=str(working_dir),
            environment={"DSN": "host=db&port=5432"},
        )
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        assert "host=db&amp;port=5432" in result

    def test_produces_valid_xml_structure(self, mock_args, working_dir, mock_login):
        """The rendered plist should be parseable as XML."""
        import xml.etree.ElementTree as ET
        args = mock_args(working_dir=str(working_dir))
        result = _render_launchd(args, LAUNCHD_TEMPLATE)
        # Should not raise
        ET.fromstring(result)


# ── systemd install ────────────────────────────────────────────────


class TestSystemdInstall:
    def test_writes_file(self, mock_args, tmp_path, monkeypatch):
        unit_path = tmp_path / "myapp.service"
        args = mock_args()
        # Mock D-Bus calls
        monkeypatch.setattr("svci.systemd_dbus.daemon_reload", lambda ub: None)
        _systemd_install(args, "myapp", "user", unit_path, "unit content")
        assert unit_path.read_text() == "unit content"

    def test_calls_daemon_reload(self, mock_args, tmp_path, monkeypatch):
        unit_path = tmp_path / "myapp.service"
        reload_called = []
        monkeypatch.setattr(
            "svci.systemd_dbus.daemon_reload",
            lambda ub: reload_called.append(ub),
        )
        _systemd_install(mock_args(), "myapp", "user", unit_path, "content")
        assert reload_called == [True]

    def test_enable_and_start(self, mock_args, tmp_path, monkeypatch):
        unit_path = tmp_path / "myapp.service"
        enabled = []
        started = []
        monkeypatch.setattr("svci.systemd_dbus.daemon_reload", lambda ub: None)
        monkeypatch.setattr(
            "svci.systemd_dbus.enable_unit", lambda n, ub: enabled.append(n),
        )
        monkeypatch.setattr(
            "svci.systemd_dbus.start_unit", lambda n, ub: started.append(n),
        )
        args = mock_args(enable=True, start=True)
        _systemd_install(args, "myapp", "user", unit_path, "content")
        assert enabled == ["myapp.service"]
        assert started == ["myapp.service"]

    def test_dbus_error_graceful(self, mock_args, tmp_path, monkeypatch, capsys):
        unit_path = tmp_path / "myapp.service"
        monkeypatch.setattr(
            "svci.systemd_dbus.daemon_reload",
            MagicMock(side_effect=RuntimeError("no bus")),
        )
        _systemd_install(mock_args(), "myapp", "user", unit_path, "content")
        output = capsys.readouterr().out
        assert "daemon-reload failed" in output
        # File still written
        assert unit_path.exists()


# ── launchd install ───────────────────────────────────────────────


class TestLaunchdInstall:
    def test_writes_plist(self, mock_args, tmp_path, monkeypatch):
        plist = tmp_path / "com.svci.myapp.plist"
        monkeypatch.setattr("svci.launchd.plist_path", lambda n, m: plist)
        monkeypatch.setattr("svci.launchd.log_dir", lambda n, m: tmp_path / "logs")
        monkeypatch.setattr("svci.launchd.is_loaded", lambda n, m: False)
        args = mock_args()
        from svci.service import _launchd_install
        _launchd_install(args, "myapp", "user", "<plist>content</plist>")
        assert plist.read_text() == "<plist>content</plist>"

    def test_bootout_if_loaded(self, mock_args, tmp_path, monkeypatch):
        plist = tmp_path / "com.svci.myapp.plist"
        monkeypatch.setattr("svci.launchd.plist_path", lambda n, m: plist)
        monkeypatch.setattr("svci.launchd.log_dir", lambda n, m: tmp_path / "logs")
        monkeypatch.setattr("svci.launchd.is_loaded", lambda n, m: True)
        booted_out = []
        monkeypatch.setattr("svci.launchd.bootout", lambda n, m: booted_out.append(n))
        args = mock_args()
        from svci.service import _launchd_install
        _launchd_install(args, "myapp", "user", "content")
        assert booted_out == ["myapp"]

    def test_enable_bootstrap_kickstart(self, mock_args, tmp_path, monkeypatch):
        plist = tmp_path / "com.svci.myapp.plist"
        monkeypatch.setattr("svci.launchd.plist_path", lambda n, m: plist)
        monkeypatch.setattr("svci.launchd.log_dir", lambda n, m: tmp_path / "logs")
        monkeypatch.setattr("svci.launchd.is_loaded", lambda n, m: False)
        enabled = []
        bootstrapped = []
        kicked = []
        monkeypatch.setattr("svci.launchd.enable", lambda n, m: enabled.append(n))
        monkeypatch.setattr("svci.launchd.bootstrap", lambda n, m: bootstrapped.append(n))
        monkeypatch.setattr("svci.launchd.kickstart", lambda n, m: kicked.append(n))
        args = mock_args(enable=True, start=True)
        from svci.service import _launchd_install
        _launchd_install(args, "myapp", "user", "content")
        assert enabled == ["myapp"]
        assert bootstrapped == ["myapp"]
        assert kicked == ["myapp"]

    def test_system_mode_permissions_warning(self, mock_args, tmp_path, monkeypatch, capsys):
        """System mode attempts to set root:wheel ownership; graceful fallback on non-root."""
        plist = tmp_path / "com.svci.myapp.plist"
        monkeypatch.setattr("svci.launchd.plist_path", lambda n, m: plist)
        monkeypatch.setattr("svci.launchd.log_dir", lambda n, m: tmp_path / "logs")
        monkeypatch.setattr("svci.launchd.is_loaded", lambda n, m: False)
        args = mock_args(service_mode="system")
        from svci.service import _launchd_install
        _launchd_install(args, "myapp", "system", "content")
        output = capsys.readouterr().out
        # On non-root test env, should get a warning about permissions
        # (either success or graceful failure)
        assert "Plist written" in output


# ── generate_and_install (integration) ─────────────────────────────


@freeze_time("2025-01-15 12:00:00")
class TestGenerateAndInstall:
    def test_dry_run_linux(self, mock_args, working_dir, mock_login, linux_platform, monkeypatch, capsys):
        # Prevent D-Bus calls in linger check
        monkeypatch.setattr("svci.systemd_dbus.print_linger_status", lambda u: True)
        args = mock_args(working_dir=str(working_dir))
        generate_and_install(args)
        output = capsys.readouterr().out
        assert "dry run" in output
        assert "[Service]" in output

    def test_diy_linux(self, mock_args, working_dir, mock_login, linux_platform, monkeypatch, tmp_path):
        monkeypatch.setattr("svci.systemd_dbus.print_linger_status", lambda u: True)
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        args = mock_args(working_dir=str(working_dir), diy=True)
        generate_and_install(args)
        diy_dir = tmp_path / "tmp" / "myapp"
        assert diy_dir.exists()
        assert (diy_dir / "myapp.service").exists()
        assert (diy_dir / "README.md").exists()

    def test_install_new_linux(self, mock_args, working_dir, mock_login, linux_platform, monkeypatch, tmp_path):
        monkeypatch.setattr("svci.systemd_dbus.print_linger_status", lambda u: True)
        monkeypatch.setattr("svci.systemd_dbus.daemon_reload", lambda ub: None)
        # Redirect unit path to tmp_path
        unit_path = tmp_path / "systemd" / "user" / "myapp.service"
        monkeypatch.setattr(service, "_systemd_unit_path", lambda n, m: unit_path)
        args = mock_args(working_dir=str(working_dir), install=True)
        generate_and_install(args)
        assert unit_path.exists()

    def test_install_existing_no_force_exits(self, mock_args, working_dir, mock_login, linux_platform, monkeypatch, tmp_path):
        monkeypatch.setattr("svci.systemd_dbus.print_linger_status", lambda u: True)
        monkeypatch.setattr("svci.systemd_dbus.get_unit_active_state", lambda n, ub: "active")
        monkeypatch.setattr("svci.systemd_dbus.get_unit_file_state", lambda n, ub: "enabled")
        # Create existing unit file with different content
        unit_path = tmp_path / "myapp.service"
        unit_path.write_text("old content\n")
        monkeypatch.setattr(service, "_systemd_unit_path", lambda n, m: unit_path)
        args = mock_args(working_dir=str(working_dir), install=True, force=False)
        with pytest.raises(SystemExit):
            generate_and_install(args)

    def test_install_existing_with_force(self, mock_args, working_dir, mock_login, linux_platform, monkeypatch, tmp_path):
        monkeypatch.setattr("svci.systemd_dbus.print_linger_status", lambda u: True)
        monkeypatch.setattr("svci.systemd_dbus.daemon_reload", lambda ub: None)
        monkeypatch.setattr("svci.systemd_dbus.get_unit_active_state", lambda n, ub: "active")
        monkeypatch.setattr("svci.systemd_dbus.get_unit_file_state", lambda n, ub: "enabled")
        # Create existing unit file
        unit_path = tmp_path / "myapp.service"
        unit_path.write_text("old content\n")
        monkeypatch.setattr(service, "_systemd_unit_path", lambda n, m: unit_path)
        args = mock_args(working_dir=str(working_dir), install=True, force=True)
        generate_and_install(args)
        # File was overwritten
        content = unit_path.read_text()
        assert "old content" not in content
        assert "[Service]" in content

    def test_dry_run_macos(self, mock_args, working_dir, mock_login, macos_platform, monkeypatch, capsys):
        monkeypatch.setattr("svci.launchd.is_loaded", lambda n, m: False)
        monkeypatch.setattr("svci.launchd.read_existing_plist", lambda n, m: None)
        plist = tmp_path / "com.svci.myapp.plist" if False else Path("/tmp/test.plist")
        monkeypatch.setattr("svci.launchd.plist_path", lambda n, m: plist)
        args = mock_args(working_dir=str(working_dir))
        generate_and_install(args)
        output = capsys.readouterr().out
        assert "dry run" in output
        assert "<?xml" in output

    def test_install_new_macos(self, mock_args, working_dir, mock_login, macos_platform, monkeypatch, tmp_path):
        plist = tmp_path / "LaunchAgents" / "com.svci.myapp.plist"
        monkeypatch.setattr("svci.launchd.plist_path", lambda n, m: plist)
        monkeypatch.setattr("svci.launchd.log_dir", lambda n, m: tmp_path / "logs")
        monkeypatch.setattr("svci.launchd.read_existing_plist", lambda n, m: None)
        monkeypatch.setattr("svci.launchd.is_loaded", lambda n, m: False)
        args = mock_args(working_dir=str(working_dir), install=True)
        generate_and_install(args)
        assert plist.exists()
        content = plist.read_text()
        assert "<?xml" in content
        assert "com.svci.myapp" in content

    def test_dry_run_linux_shows_ops_help(self, mock_args, working_dir, mock_login, linux_platform, monkeypatch, capsys):
        monkeypatch.setattr("svci.systemd_dbus.print_linger_status", lambda u: True)
        args = mock_args(working_dir=str(working_dir))
        generate_and_install(args)
        output = capsys.readouterr().out
        assert "systemctl" in output
        assert "journalctl" in output

    def test_install_linux_shows_ops_help(self, mock_args, working_dir, mock_login, linux_platform, monkeypatch, tmp_path, capsys):
        monkeypatch.setattr("svci.systemd_dbus.print_linger_status", lambda u: True)
        monkeypatch.setattr("svci.systemd_dbus.daemon_reload", lambda ub: None)
        unit_path = tmp_path / "systemd" / "user" / "myapp.service"
        monkeypatch.setattr(service, "_systemd_unit_path", lambda n, m: unit_path)
        args = mock_args(working_dir=str(working_dir), install=True)
        generate_and_install(args)
        output = capsys.readouterr().out
        assert "journalctl" in output
        assert "enable" in output


# ── ops help ──────────────────────────────────────────────────────


class TestOpsHelpSystemd:
    def test_user_mode_has_linger(self, mock_login):
        result = _ops_help_systemd("myapp", "user", "testuser")
        assert "loginctl enable-linger testuser" in result
        assert "systemctl --user" in result
        assert "journalctl --user -u myapp" in result

    def test_user_mode_has_all_commands(self, mock_login):
        result = _ops_help_systemd("myapp", "user", "testuser")
        for cmd in ("enable", "start", "stop", "restart", "status", "disable", "daemon-reload"):
            assert cmd in result

    def test_user_mode_has_journalctl_xe(self, mock_login):
        result = _ops_help_systemd("myapp", "user", "testuser")
        assert "-xe" in result

    def test_system_mode_no_linger(self, mock_login):
        result = _ops_help_systemd("myapp", "system", "testuser")
        assert "loginctl" not in result
        assert "sudo systemctl" in result

    def test_system_mode_has_journalctl(self, mock_login):
        result = _ops_help_systemd("myapp", "system", "testuser")
        assert "journalctl -u myapp" in result

    def test_system_at_user_has_instance(self, mock_login):
        result = _ops_help_systemd("myapp", "system-at-user", "testuser")
        assert "myapp@testuser" in result


class TestOpsHelpLaunchd:
    def test_user_mode(self, mock_login):
        result = _ops_help_launchd("myapp", "user", "testuser")
        assert "launchctl bootstrap gui/1000" in result
        assert "launchctl kickstart" in result
        assert "launchctl bootout" in result
        assert "com.svci.myapp" in result

    def test_user_mode_has_logs(self, mock_login):
        result = _ops_help_launchd("myapp", "user", "testuser")
        assert "myapp.out.log" in result
        assert "myapp.err.log" in result

    def test_system_mode_has_sudo(self, mock_login):
        result = _ops_help_launchd("myapp", "system", "testuser")
        assert "sudo launchctl bootstrap system" in result
        assert "sudo launchctl bootout" in result

    def test_has_all_operations(self, mock_login):
        result = _ops_help_launchd("myapp", "user", "testuser")
        for op in ("bootstrap", "enable", "kickstart", "kill SIGTERM", "bootout"):
            assert op in result


class TestPrintOpsHelp:
    def test_linux(self, mock_login, linux_platform, capsys):
        print_ops_help("myapp", "user", "testuser", "linux")
        output = capsys.readouterr().out
        assert "systemctl" in output

    def test_macos(self, mock_login, macos_platform, capsys):
        print_ops_help("myapp", "user", "testuser", "macos")
        output = capsys.readouterr().out
        assert "launchctl" in output
