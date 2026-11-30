"""Domain-specific HTTP exceptions for ValetIQ."""

from __future__ import annotations

from fastapi import HTTPException, status


class DomainError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str, details: dict | None = None):
        super().__init__(
            status_code=status_code,
            detail={"code": code, "message": message, "details": details or {}},
        )


class ConflictError(DomainError):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(status.HTTP_409_CONFLICT, code, message, details)


class NotFoundError(DomainError):
    def __init__(self, code: str, message: str):
        super().__init__(status.HTTP_404_NOT_FOUND, code, message)


class ForbiddenError(DomainError):
    def __init__(self, code: str = "FORBIDDEN", message: str = "Access denied"):
        super().__init__(status.HTTP_403_FORBIDDEN, code, message)


class BadRequestError(DomainError):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(status.HTTP_400_BAD_REQUEST, code, message, details)
