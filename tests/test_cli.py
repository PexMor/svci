"""Tests for svci.cli module."""

from __future__ import annotations

import sys
from argparse import Namespace
from pathlib import Path

import pytest

from svci.cli import _apply_pyproject, _load_pyproject, build_parser


# ── build_parser ───────────────────────────────────────────────────


class TestBuildParser:
    def test_defaults(self):
        p = build_parser()
        args = p.parse_args(["--working-dir", "/tmp", "--run-cmd", "echo hi"])
        assert args.service_mode == "user"
        assert args.description == "Service managed by svci"
        assert args.install is False
        assert args.diy is False
        assert args.enable is False
        assert args.start is False
        assert args.force is False
        assert args.pyproject is None

    def test_all_flags(self):
        p = build_parser()
        args = p.parse_args([
            "--working-dir", "/tmp",
            "--run-cmd", "echo hi",
            "--install", "--enable", "--start", "--force", "--diy",
        ])
        assert args.install is True
        assert args.enable is True
        assert args.start is True
        assert args.force is True
        assert args.diy is True

    def test_service_mode_choices(self):
        p = build_parser()
        for mode in ("user", "system", "system-at-user"):
            args = p.parse_args([
                "--working-dir", "/tmp", "--run-cmd", "echo",
                "--service-mode", mode,
            ])
            assert args.service_mode == mode

    def test_invalid_service_mode(self):
        p = build_parser()
        with pytest.raises(SystemExit):
            p.parse_args([
                "--working-dir", "/tmp", "--run-cmd", "echo",
                "--service-mode", "invalid",
            ])

    def test_pyproject_no_value(self):
        p = build_parser()
        args = p.parse_args([
            "--working-dir", "/tmp", "--run-cmd", "echo",
            "--pyproject",
        ])
        assert args.pyproject == "pyproject.toml"

    def test_pyproject_explicit_path(self):
        p = build_parser()
        args = p.parse_args([
            "--working-dir", "/tmp", "--run-cmd", "echo",
            "--pyproject", "/path/to/pyproject.toml",
        ])
        assert args.pyproject == "/path/to/pyproject.toml"

    def test_name_and_description(self):
        p = build_parser()
        args = p.parse_args([
            "--working-dir", "/tmp", "--run-cmd", "echo",
            "--name", "myapp", "--description", "My app",
        ])
        assert args.name == "myapp"
        assert args.description == "My app"

    def test_user_and_group(self):
        p = build_parser()
        args = p.parse_args([
            "--working-dir", "/tmp", "--run-cmd", "echo",
            "--user", "joe", "--group", "staff",
        ])
        assert args.user == "joe"
        assert args.group == "staff"


# ── _load_pyproject ────────────────────────────────────────────────


class TestLoadPyproject:
    def test_valid_file(self, tmp_path):
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            '[tool.svci]\n'
            'name = "testapp"\n'
            'run_cmd = "python app.py"\n'
        )
        result = _load_pyproject(pyproject)
        assert result["name"] == "testapp"
        assert result["run_cmd"] == "python app.py"

    def test_missing_file_exits(self, tmp_path):
        with pytest.raises(SystemExit):
            _load_pyproject(tmp_path / "nonexistent.toml")

    def test_no_tool_svci_section_exits(self, tmp_path):
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text('[project]\nname = "foo"\n')
        with pytest.raises(SystemExit):
            _load_pyproject(pyproject)

    def test_with_environment(self, tmp_path):
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            '[tool.svci]\n'
            'name = "testapp"\n'
            '\n'
            '[tool.svci.environment]\n'
            'DEBUG = "false"\n'
        )
        result = _load_pyproject(pyproject)
        assert result["environment"]["DEBUG"] == "false"

    def test_with_systemd_overrides(self, tmp_path):
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            '[tool.svci]\n'
            'name = "testapp"\n'
            '\n'
            '[tool.svci.systemd]\n'
            'restart = "always"\n'
            'restart_sec = 3\n'
        )
        result = _load_pyproject(pyproject)
        assert result["systemd"]["restart"] == "always"
        assert result["systemd"]["restart_sec"] == 3


# ── _apply_pyproject ───────────────────────────────────────────────


class TestApplyPyproject:
    def _base_args(self, **overrides):
        defaults = dict(
            name=None,
            description="Service managed by svci",
            working_dir=None,
            run_cmd=None,
            service_mode="user",
            user=None,
            group=None,
            template=None,
        )
        defaults.update(overrides)
        return Namespace(**defaults)

    def test_fills_none_fields(self):
        args = self._base_args()
        _apply_pyproject(args, {
            "name": "fromtoml",
            "run_cmd": "python app.py",
            "working_dir": "/tmp/app",
        })
        assert args.name == "fromtoml"
        assert args.run_cmd == "python app.py"
        assert args.working_dir == "/tmp/app"

    def test_cli_precedence(self):
        args = self._base_args(name="fromcli", run_cmd="cli cmd")
        _apply_pyproject(args, {
            "name": "fromtoml",
            "run_cmd": "toml cmd",
        })
        assert args.name == "fromcli"
        assert args.run_cmd == "cli cmd"

    def test_description_override(self):
        args = self._base_args()
        _apply_pyproject(args, {"description": "Custom desc"})
        assert args.description == "Custom desc"

    def test_description_not_overridden_if_set(self):
        args = self._base_args(description="CLI desc")
        _apply_pyproject(args, {"description": "TOML desc"})
        # CLI desc != default, so it should be kept
        assert args.description == "CLI desc"

    def test_environment_applied(self):
        args = self._base_args()
        _apply_pyproject(args, {"environment": {"KEY": "val"}})
        assert args.environment == {"KEY": "val"}

    def test_systemd_overrides(self):
        args = self._base_args()
        _apply_pyproject(args, {"systemd": {"restart": "always"}})
        assert args.systemd_overrides == {"restart": "always"}

    def test_launchd_overrides(self):
        args = self._base_args()
        _apply_pyproject(args, {"launchd": {"run_at_load": False}})
        assert args.launchd_overrides == {"run_at_load": False}


# ── main validation ────────────────────────────────────────────────


class TestMainValidation:
    def test_missing_working_dir(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["svci", "--run-cmd", "echo hi"])
        from svci.cli import main
        with pytest.raises(SystemExit):
            main()

    def test_missing_run_cmd(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["svci", "--working-dir", "/tmp"])
        from svci.cli import main
        with pytest.raises(SystemExit):
            main()


# ── --help-platform ───────────────────────────────────────────────


class TestHelpPlatform:
    def test_shows_systemd_help(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", [
            "svci", "--name", "myapp", "--help-platform",
        ])
        monkeypatch.setattr("sys.platform", "linux")
        from svci.cli import main
        main()
        output = capsys.readouterr().out
        assert "systemctl" in output
        assert "journalctl" in output
        assert "myapp" in output

    def test_with_working_dir_infers_name(self, monkeypatch, capsys, tmp_path):
        wd = tmp_path / "coolapp"
        wd.mkdir()
        monkeypatch.setattr(sys, "argv", [
            "svci", "--working-dir", str(wd), "--help-platform",
        ])
        monkeypatch.setattr("sys.platform", "linux")
        from svci.cli import main
        main()
        output = capsys.readouterr().out
        assert "coolapp" in output

    def test_no_name_uses_placeholder(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["svci", "--help-platform"])
        monkeypatch.setattr("sys.platform", "linux")
        from svci.cli import main
        main()
        output = capsys.readouterr().out
        assert "<svc-name>" in output
        assert "<user>" in output

    def test_help_platform_flag_in_parser(self):
        p = build_parser()
        args = p.parse_args([
            "--working-dir", "/tmp", "--run-cmd", "echo",
            "--help-platform",
        ])
        assert args.help_platform is True
