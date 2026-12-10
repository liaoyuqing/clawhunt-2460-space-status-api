"""Domain errors mapped to HTTP status codes by the app exception handler."""
from __future__ import annotations


class DomainError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class DateOutOfWindow(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__(422, "DATE_OUT_OF_WINDOW", message)


class ReminderTooFrequent(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__(429, "REMINDER_TOO_FREQUENT", message)
