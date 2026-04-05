# svc-example

Minimal FastAPI service for testing `svci` deployment.

## Endpoints

| Path | Description |
|---|---|
| `GET /` | Static HTML dashboard |
| `GET /api/v1/health` | JSON health check |

## Configuration

Host and port can be set via CLI flags or environment variables:

| CLI flag | Env var | Default | Description |
|---|---|---|---|
| `--host` | `SVC_HOST` | `0.0.0.0` | Bind address |
| `--port` | `SVC_PORT` | `8000` | Bind port |
| `--reload` | — | off | Auto-reload for development |

Priority: CLI flag > environment variable > default.

## Run locally

```bash
cd example/svc
uv sync
uv run python app.py                          # default: 0.0.0.0:8000
uv run python app.py --host 127.0.0.1        # bind to localhost only
uv run python app.py --port 9000             # custom port
SVC_PORT=9000 uv run python app.py           # port via env var
uv run python app.py --reload                # dev mode with auto-reload
```

## Deploy with svci

The `[tool.svci]` section in `pyproject.toml` defines the service, including
`SVC_HOST` and `SVC_PORT` as environment variables in the generated unit file.
Edit those values before deploying to change the bind address/port.

```bash
# From the example/svc directory:
svci --pyproject --install --enable --start

# Or from anywhere:
svci --pyproject example/svc/pyproject.toml --install --enable --start

# Preview first (dry run):
svci --pyproject example/svc/pyproject.toml

# Generate a DIY bundle:
svci --pyproject example/svc/pyproject.toml --diy
```
