"""Application-level error hierarchy, handled by a global exception handler.

Java 类比：等价于 @ControllerAdvice + @ExceptionHandler，业务层只抛语义化异常，
由统一处理器映射为 HTTP 状态码与 JSON 错误体，避免 Controller 散落 try/except。
"""

from typing import ClassVar


class AppError(Exception):
    """Base class for expected business failures."""

    status_code: ClassVar[int] = 400

    def __init__(self, message: str) -> None:
        """Store a client-safe message."""
        self.message = message
        super().__init__(message)


class AuthenticationError(AppError):
    """Invalid or missing credentials."""

    status_code: ClassVar[int] = 401


class ForbiddenError(AppError):
    """Authenticated but insufficient permissions."""

    status_code: ClassVar[int] = 403


class NotFoundError(AppError):
    """Requested resource does not exist."""

    status_code: ClassVar[int] = 404


class ConflictError(AppError):
    """Resource conflicts with an existing unique constraint."""

    status_code: ClassVar[int] = 409


class InvalidStateError(AppError):
    """Operation is not allowed in the current state."""

    status_code: ClassVar[int] = 422


class ExternalServiceError(AppError):
    """An upstream dependency (LLM, search, etc.) failed or returned unusable data."""

    status_code: ClassVar[int] = 502
