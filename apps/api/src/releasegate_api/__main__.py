"""Run the API with uvicorn: ``python -m releasegate_api [--reload]``.

Host and port come from ``RG_API_HOST`` and ``RG_API_PORT``.
"""

from __future__ import annotations

import argparse

import uvicorn

from releasegate_api.settings import get_api_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m releasegate_api", description=__doc__)
    parser.add_argument("--reload", action="store_true", help="restart when the code changes")
    args = parser.parse_args(argv)
    settings = get_api_settings()
    uvicorn.run(
        "releasegate_api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=args.reload,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
