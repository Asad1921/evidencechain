"""EvidenceChain FastAPI entry point.

Exposes documented REST APIs for the Namal InfoSec Suite module #21:
EvidenceChain – Digital Evidence Integrity and Chain of Custody Manager.
"""

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.database import engine
from core.config import get_settings
from routers import audit, auth, cases, custody, dashboard, demo, evidence, reports, users

settings = get_settings()

app = FastAPI(
    title="EvidenceChain API",
    description="Case management, digital evidence integrity, chain of custody and audit reporting.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# Restrict CORS to explicitly configured frontend origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    expose_headers=["Content-Disposition", "X-Evidence-SHA256", "X-Report-SHA256"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach defensive HTTP security headers to every response.

    Note: `/docs`, `/redoc`, and `/openapi.json` keep Swagger UI functional while
    API JSON endpoints disable caching so sensitive metadata isn't cached by browsers.
    """
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if request.url.path.startswith(settings.API_V1_PREFIX):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """Return consistent JSON error format for HTTP exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.status_code,
                "message": exc.detail if isinstance(exc.detail, str) else "Request error",
                "details": exc.detail if not isinstance(exc.detail, str) else None,
            }
        },
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return sanitized validation errors without leaking internal server state."""
    safe_errors = [
        {"field": ".".join(str(loc) for loc in err["loc"]), "message": err["msg"]}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": status.HTTP_422_UNPROCESSABLE_ENTITY,
                "message": "Input validation failed",
                "details": safe_errors,
            }
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    """Catch-all error handler that never exposes stack traces or secrets."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "message": "An internal server error occurred",
                "details": None,
            }
        },
    )


@app.get(f"{settings.API_V1_PREFIX}/health", tags=["Health"])
def health_check() -> dict:
    """Verify API availability and database connectivity."""
    db_status = "ok"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"

    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "service": settings.APP_NAME,
        "module": "EvidenceChain",
        "project_number": 21,
        "course": "CSC-252 Information Security",
        "suite": "Namal InfoSec Suite",
        "database": db_status,
        "database_dialect": engine.dialect.name,
        "max_upload_size": settings.MAX_UPLOAD_SIZE_BYTES,
        "extensions": sorted(settings.allowed_extensions_set),
    }


app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(users.router, prefix=settings.API_V1_PREFIX)
app.include_router(cases.router, prefix=settings.API_V1_PREFIX)
app.include_router(evidence.router, prefix=settings.API_V1_PREFIX)
app.include_router(custody.router, prefix=settings.API_V1_PREFIX)
app.include_router(audit.router, prefix=settings.API_V1_PREFIX)
app.include_router(
    demo.router, prefix=settings.API_V1_PREFIX, include_in_schema=settings.ALLOW_DEMO_TAMPER
)
app.include_router(reports.router, prefix=settings.API_V1_PREFIX)
app.include_router(dashboard.router, prefix=settings.API_V1_PREFIX)
