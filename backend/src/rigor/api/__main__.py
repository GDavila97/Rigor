"""Arranque de la API: `python -m rigor.api`."""

import argparse
from collections.abc import Sequence
from pathlib import Path

import uvicorn

SOURCE_DIRECTORY = Path(__file__).parents[1]


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="rigor.api", description="API de Rigor")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="reinicia al cambiar el código")
    options = parser.parse_args(arguments)
    uvicorn.run(
        "rigor.api.main:create_app",
        factory=True,
        host=options.host,
        port=options.port,
        reload=options.reload,
        reload_dirs=[str(SOURCE_DIRECTORY)] if options.reload else None,
        # uvicorn confiaría en X-Forwarded-For de cualquier proceso local.
        proxy_headers=False,
        server_header=False,
    )


if __name__ == "__main__":
    main()
