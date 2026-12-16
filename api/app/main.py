import logging

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.routes import ask, auth, calls, capture, programmes, reports, summaries, system, team

settings = get_settings()
if settings.auth_secret == "dev-only-change-me":
    if not settings.demo_login:
        raise RuntimeError("Set AUTH_SECRET before turning DEMO_LOGIN off (real logins need a real secret).")
    logging.getLogger("awaaz").warning("AUTH_SECRET is the built-in dev value - fine for the demo, never for real data.")

app = FastAPI(title="Awaaz API", version="0.1.0",
              description="Voice-first programme reporting for Mantra4Change (demo).")
log = logging.getLogger("awaaz")
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

v1 = APIRouter(prefix="/api/v1")
for r in (auth.router, team.router, programmes.router, reports.router, capture.router, calls.router, ask.router,
          summaries.router, system.router):
    v1.include_router(r)
app.include_router(v1)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    # Log the details on the server; never send stack traces to the browser.
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={
        "detail": "Something went wrong on the server. Try again; if it keeps happening, tell the tech team."})


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


@app.get("/health")
def health():
    return {"status": "ok"}
