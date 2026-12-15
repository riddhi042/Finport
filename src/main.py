
import math
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src import assess

load_dotenv()


@asynccontextmanager
async def lifespan(_app):
    assess.init()
    yield


app = FastAPI(title="FinPort risk scoring", lifespan=lifespan)
app.include_router(assess.router)


def make_json_safe(value):
    """Replace non-finite floats in validation errors with safe strings."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: make_json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [make_json_safe(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
):
    return JSONResponse(
        status_code=422,
        content={"detail": make_json_safe(exc.errors())},
    )


@app.get("/health")
def health():
    return {"status": "ok"}
