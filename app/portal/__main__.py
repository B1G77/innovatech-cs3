"""Container entry point: metrics on port 9100, the portal on port 8000."""
import os

import uvicorn
from prometheus_client import start_http_server

from . import config
from .auth import OIDCClient, TokenVerifier
from .db import Repository
from .logs import LOG_CONFIG
from .main import create_app


def main() -> None:
    settings = config.from_env()
    start_http_server(int(os.environ.get("METRICS_PORT", "9100")))
    app = create_app(settings, Repository(), TokenVerifier(settings), OIDCClient(settings))
    # Traefik is the only client; its forwarded headers are not needed because every URL the
    # portal builds comes from PUBLIC_URL.
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), server_header=False,
                log_config=LOG_CONFIG)


if __name__ == "__main__":
    main()
