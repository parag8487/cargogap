"""Errors that become API responses with one consistent shape."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FieldProblem:
    field: str
    message: str


class AppError(Exception):
    status = 500

    def __init__(self, code: str, message: str, fields: Sequence[FieldProblem] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.fields = tuple(fields)


class UnauthenticatedError(AppError):
    status = 401


class ForbiddenError(AppError):
    status = 403


class NotFoundError(AppError):
    status = 404


class ConflictError(AppError):
    status = 409


class TooLargeError(AppError):
    status = 413


class InvalidInputError(AppError):
    status = 422


class RateLimitedError(AppError):
    status = 429


class ProviderError(AppError):
    """The configured model failed or returned something unusable."""

    status = 502


class UnavailableError(AppError):
    status = 503


class ProviderTimeoutError(AppError):
    status = 504


def invalid_fields(message: str, *problems: tuple[str, str]) -> InvalidInputError:
    return InvalidInputError(
        "invalid_input", message, [FieldProblem(field, text) for field, text in problems]
    )
