"""Tests for svci.template module."""

from __future__ import annotations

from svci.template import BUILTIN_TEMPLATE, LAUNCHD_TEMPLATE, SYSTEMD_TEMPLATE


class TestSystemdTemplate:
    def test_has_required_placeholders(self):
        for key in [
            "{description}", "{working_dir}", "{run_cmd}", "{install_date}",
            "{user_group_block}", "{environment_block}", "{install_target}",
        ]:
            assert key in SYSTEMD_TEMPLATE, f"Missing placeholder: {key}"

    def test_has_unit_sections(self):
        assert "[Unit]" in SYSTEMD_TEMPLATE
        assert "[Service]" in SYSTEMD_TEMPLATE
        assert "[Install]" in SYSTEMD_TEMPLATE

    def test_format_succeeds(self):
        result = SYSTEMD_TEMPLATE.format(
            install_date="2025-01-15 12:00:00",
            description="Test",
            working_dir="/tmp/app",
            run_cmd="python app.py",
            name="testapp",
            user_group_block="# no user",
            environment_block="# no env",
            install_target="WantedBy=default.target",
        )
        assert "[Unit]" in result
        assert "ExecStart=python app.py" in result


class TestLaunchdTemplate:
    def test_has_required_placeholders(self):
        for key in [
            "{install_date}", "{label}", "{program_arguments}", "{working_dir}",
            "{run_at_load}", "{log_dir}", "{name}", "{user_name_block}",
            "{environment_block}",
        ]:
            assert key in LAUNCHD_TEMPLATE, f"Missing placeholder: {key}"

    def test_is_valid_plist_structure(self):
        assert '<?xml version="1.0"' in LAUNCHD_TEMPLATE
        assert "<plist" in LAUNCHD_TEMPLATE
        assert "</plist>" in LAUNCHD_TEMPLATE

    def test_format_succeeds(self):
        result = LAUNCHD_TEMPLATE.format(
            install_date="2025-01-15 12:00:00",
            label="com.svci.test",
            program_arguments="        <string>python</string>",
            working_dir="/tmp/app",
            run_at_load="true",
            log_dir="/tmp/logs",
            name="test",
            user_name_block="",
            environment_block="",
        )
        assert "<string>com.svci.test</string>" in result
        assert "<string>python</string>" in result


class TestBuiltinAlias:
    def test_builtin_is_systemd(self):
        assert BUILTIN_TEMPLATE is SYSTEMD_TEMPLATE
