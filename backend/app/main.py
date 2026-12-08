"""FastAPI application. Serves the JSON API and, when built, the frontend."""
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import settings
from .routers import analysis, auth, companies, statements

CSRF_HEADER = "x-finlens-request"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                               "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'",
}


class BodyLimit:
    """Counts bytes as they arrive, so chunked requests without Content-Length are limited too."""

    def __init__(self, app, limit: int):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        seen, exceeded = 0, False

        async def limited():
            nonlocal seen, exceeded
            if not exceeded:
                message = await receive()
                seen += len(message.get("body", b""))
                if seen <= self.limit:
                    return message
                exceeded = True
            # Stop reading: hand the application an empty, finished body.
            return {"type": "http.request", "body": b"", "more_body": False}

        async def checked(message):
            if not exceeded:
                return await send(message)
            if message["type"] == "http.response.start":      # replace whatever the app answered
                await JSONResponse({"detail": "Request is too large"}, status_code=413,
                                   headers={"Connection": "close"})(scope, receive, send)

        await self.app(scope, limited, checked)


def create_app() -> FastAPI:
    app = FastAPI(title="FinLens", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        is_api = request.url.path.startswith("/api")
        if is_api and request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get(CSRF_HEADER) != "1":
            return JSONResponse({"detail": "Missing request verification header"}, status_code=403)
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > settings.max_upload_bytes + 64 * 1024:
            return JSONResponse({"detail": "Request is too large"}, status_code=413)
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if is_api:
            response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(BodyLimit, limit=settings.max_upload_bytes + 64 * 1024)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        errors = [{"field": ".".join(str(x) for x in e["loc"][1:]) or "request",
                   "message": e["msg"].removeprefix("Value error, ")} for e in exc.errors()]
        # Never echo submitted values (they may include passwords).
        return JSONResponse({"detail": {"message": "Invalid input", "errors": errors}}, status_code=422)

    for module in (auth, companies, statements, analysis):
        app.include_router(module.router)

    dist = settings.frontend_dist
    if (dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}")
        def spa(path: str):
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404, "Not found")
            return FileResponse(dist / "index.html")

    return app


app = create_app()
