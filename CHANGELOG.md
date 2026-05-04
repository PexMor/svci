# Changelog

## 1.2.0

- Lowered minimum Python requirement from 3.14 to 3.10 for broader compatibility
- Added `tomli` as a conditional dependency for Python < 3.11 (`tomllib` is stdlib from 3.11)

## 1.1.1

- Resolve run command executable to absolute path using `shutil.which()` — fixes `203/EXEC` on systemd and `EX_CONFIG` on launchd when the executable (e.g. `uv`) is not in the service manager's default PATH

## 1.1.0

- `--help-platform` flag to show platform-specific commands for managing the service (enable, start, stop, logs, remove)
- Operational help is now displayed after successful install and in dry-run mode

## 1.0.0

Initial release.

- Cross-platform service generation for systemd (Linux) and launchd (macOS)
- Three service modes: `user`, `system`, `system-at-user`
- CLI with ConfigArgParse supporting CLI args, environment variables (`SVCI_*`), and TOML config files
- `--pyproject` flag to read `[tool.svci]` from `pyproject.toml` (environment variables, systemd/launchd overrides)
- Built-in templates for systemd `.service` units and launchd `.plist` files
- Custom template overrides via `--template` flag or `~/.config/svci/templates/`
- Dry-run output by default, `--install` to write and manage services
- DIY mode (`--diy`) generates a deployment bundle with service file and step-by-step README
- D-Bus integration via jeepney for systemd daemon-reload, enable, and start
- Modern launchctl integration (bootstrap, bootout, kickstart, enable)
- Pre-flight checks: `.venv` detection, linger status, existing service detection
- Colored unified diff when overwriting existing service files
- `--force` flag required to overwrite existing services
