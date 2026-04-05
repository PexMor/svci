"""Example FastAPI service for testing svci deployment."""

from __future__ import annotations

import datetime
import platform
import socket
from pathlib import Path

import configargparse
import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="svc-example", version="0.1.0")

# Serve the REST API under /api/v1
@app.get("/api/v1/health")
def health():
    return {
        "status": "ok",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "hostname": socket.gethostname(),
        "platform": platform.system(),
        "python": platform.python_version(),
    }


# Serve static files (index.html etc.)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


def build_parser() -> configargparse.ArgumentParser:
    p = configargparse.ArgumentParser(
        prog="svc-example",
        description="Example FastAPI service",
    )
    p.add_argument("--host", env_var="SVC_HOST", default="0.0.0.0", help="Bind address")
    p.add_argument("--port", env_var="SVC_PORT", type=int, default=8000, help="Bind port")
    p.add_argument("--reload", action="store_true", help="Enable auto-reload for development")
    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    uvicorn.run(
        "app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
