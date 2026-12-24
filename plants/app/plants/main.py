"""Plants app: HTTP API and static UI, served through Home Assistant Ingress."""

import logging
from pathlib import Path

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import config

log = logging.getLogger("plants")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


async def index(request: Request):
    # Asset links in index.html are relative, so they work under Ingress's path prefix.
    # {{v}} busts the browser cache after each update.
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8").replace("{{v}}", config.VERSION)
    return HTMLResponse(html)


async def api_meta(request: Request):
    return JSONResponse({"name": "Plants", "version": config.VERSION, "running_in_ha": config.RUNNING_IN_HA})


async def http_error(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
    return Response(exc.detail, status_code=exc.status_code)


async def server_error(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"error": "Something broke on the server. Check the app's log."}, status_code=500)


class IngressOnly:
    """Under the Supervisor, accept requests only from the Ingress proxy."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and config.INGRESS_ONLY:
            client = (scope.get("client") or ("", 0))[0]
            if client != config.INGRESS_PROXY_IP:
                await Response("Open Plants from the Home Assistant sidebar.", 403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


routes = [
    Route("/", index),
    Mount("/static", StaticFiles(directory=STATIC_DIR), name="static"),
    Route("/api/meta", api_meta),
]


def create_app() -> Starlette:
    logging.basicConfig(
        level=getattr(logging, str(config.OPTIONS.get("log_level", "info")).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    log.info("Plants %s ready", config.VERSION)
    application = Starlette(routes=routes, exception_handlers={HTTPException: http_error, Exception: server_error})
    application.add_middleware(IngressOnly)
    return application


app = create_app()
