from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.code.replace("_", " ").capitalize()
        super().__init__(self.message)


class Unauthorized(AppError):
    status_code = 401
    code = "unauthorized"


class Forbidden(AppError):
    status_code = 403
    code = "forbidden"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class TooManyAttempts(AppError):
    status_code = 429
    code = "too_many_attempts"


class CaptchaFailed(AppError):
    status_code = 400
    code = "captcha_failed"


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )


class InsufficientFunds(AppError):
    status_code = 409
    code = "insufficient_funds"


class IdempotencyConflict(AppError):
    status_code = 409
    code = "idempotency_conflict"


class LedgerError(AppError):
    status_code = 400
    code = "ledger_error"
