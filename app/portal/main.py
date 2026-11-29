"""Application factory. Tests pass fakes for the repository, the token verifier and the OIDC
client; production builds the real ones from the environment."""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import api, pages
from .config import Settings
from .db import DatabaseUnavailable
from .metrics import MetricsMiddleware
from .session import SessionCodec

HERE = Path(__file__).parent


def create_app(settings: Settings, repo, verifier, oidc) -> FastAPI:
    app = FastAPI(title="Innovatech HR portal", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.repo = repo
    app.state.verifier = verifier
    app.state.oidc = oidc
    app.state.codec = SessionCodec(settings.session_key)
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.globals["base"] = settings.base_path
    app.state.templates = templates

    app.include_router(api.router)
    app.include_router(pages.router)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    @app.middleware("http")
    async def write_session_cookie(request: Request, call_next):
        response = await call_next(request)
        new = getattr(request.state, "new_session", None)
        if new is not None:
            response.set_cookie(
                settings.cookie_name,
                app.state.codec.dump(new),
                max_age=settings.session_max_age,
                path=settings.cookie_path,
                secure=settings.cookie_secure,
                httponly=True,
                samesite="lax",
            )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        return response

    # Outermost, so it also counts requests that end in an exception handler.
    app.add_middleware(MetricsMiddleware)

    def is_api(request: Request) -> bool:
        return request.url.path.startswith("/api/")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        if is_api(request):
            return await http_exception_handler(request, exc)
        return pages.render(request, "error.html", exc.status_code, status=exc.status_code, detail=exc.detail)

    @app.exception_handler(pages.LoginRequired)
    async def login_required(request: Request, exc: pages.LoginRequired):
        resp = pages.redirect(request, "/login")
        resp.delete_cookie(settings.cookie_name, path=settings.cookie_path)
        return resp

    @app.exception_handler(DatabaseUnavailable)
    async def db_down(request: Request, exc: DatabaseUnavailable):
        detail = "the employee database is not available"
        if is_api(request):
            return JSONResponse({"detail": detail}, status_code=503)
        return pages.render(request, "error.html", 503, status=503, detail=detail)

    return app
