# src/enterprise_rag/core/errors.py
class AppError(Exception):
    """An expected problem. The API turns it into a clean JSON error."""

    status_code = 400
    message = "The request could not be processed."

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = 404
    message = "Not found."


class ForbiddenError(AppError):
    status_code = 403
    message = "You do not have permission to do this."


class ConflictError(AppError):
    status_code = 409
    message = "This conflicts with the current state."
