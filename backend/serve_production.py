"""Run one Scanora production worker on Render or behind a local TLS proxy."""

import argparse
import logging
import os
from pathlib import Path

import uvicorn
from starlette.staticfiles import StaticFiles

from config import load_settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true", help="serve the API on the Render-assigned PORT")
    args = parser.parse_args()
    if os.getenv("SCANORA_ENV") != "production":
        raise SystemExit("Set SCANORA_ENV=production in the deployment environment.")
    settings = load_settings()
    if args.render:
        try:
            port = int(os.getenv("PORT", ""))
        except ValueError:
            port = 0
        if not 1 <= port <= 65535:
            parser.error("Render mode requires a valid PORT.")
        host = "0.0.0.0"
    else:
        host, port = "127.0.0.1", 8000
        public = Path(os.getenv("SCANORA_STATIC_DIR", "/app/public"))
        if not (public / "index.html").is_file():
            raise SystemExit("The compiled frontend is missing.")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    from main import app
    if not args.render:
        app.mount("/", StaticFiles(directory=public, html=True))
    uvicorn.run(
        app, host=host, port=port, workers=1, reload=False, access_log=False,
        proxy_headers=bool(settings.trusted_proxies),
        forwarded_allow_ips=",".join(settings.trusted_proxies),
        timeout_graceful_shutdown=settings.shutdown_seconds, timeout_keep_alive=5,
        server_header=False, ws="none", limit_concurrency=100,
    )


if __name__ == "__main__":
    main()
