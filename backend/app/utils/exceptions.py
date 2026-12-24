"""Custom application exceptions mapped to HTTP status codes."""

from typing import Any, Optional


class InteriaException(Exception):
    """Base exception for domain errors in Interia."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        error_code: Optional[str] = None,
        details: Optional[Any] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.details = details


class BadRequestError(InteriaException):
    status_code = 400
    error_code = "BAD_REQUEST"


class UnauthorizedError(InteriaException):
    status_code = 401
    error_code = "UNAUTHORIZED"


class ForbiddenError(InteriaException):
    status_code = 403
    error_code = "FORBIDDEN"


class NotFoundError(InteriaException):
    status_code = 404
    error_code = "NOT_FOUND"


class ConflictError(InteriaException):
    status_code = 409
    error_code = "CONFLICT"


class PayloadTooLargeError(InteriaException):
    status_code = 413
    error_code = "PAYLOAD_TOO_LARGE"


class UnprocessableEntityError(InteriaException):
    status_code = 422
    error_code = "UNPROCESSABLE_ENTITY"


class ServiceUnavailableError(InteriaException):
    status_code = 503
    error_code = "SERVICE_UNAVAILABLE"


class ExternalServiceError(InteriaException):
    status_code = 502
    error_code = "EXTERNAL_SERVICE_ERROR"
