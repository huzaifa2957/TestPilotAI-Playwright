"""Global exception handlers."""

from fastapi import Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return 422 like FastAPI does, but without the echoed ``input`` values.

    The default body repeats the submitted input, which would leak plain passwords into
    responses (FR1.2, SEC-4/SEC-5). ``loc``, ``msg``, ``type`` and ``ctx`` are kept.
    """
    errors = [{k: v for k, v in err.items() if k not in ("input", "url")} for err in exc.errors()]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": jsonable_encoder(errors)},
    )
