from __future__ import annotations


class BotError(Exception):
    """Base exception for application errors."""


class InvalidTagError(BotError):
    """Raised when a Clash of Clans player or clan tag is malformed."""


class CoCApiError(BotError):
    """Raised when an official Clash of Clans API call fails."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        reason: str | None = None,
        endpoint: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.reason = reason
        self.endpoint = endpoint
        self.retry_after = retry_after


class CoCNotConfiguredError(CoCApiError):
    """Raised when COC_API_TOKEN is missing or still a placeholder."""


class CoCNotFoundError(CoCApiError):
    """404 Not Found from official API."""


class CoCForbiddenError(CoCApiError):
    """403 Forbidden (invalid token, IP mismatch, or private war log)."""


class CoCRateLimitError(CoCApiError):
    """429 Too Many Requests."""


class CoCMaintenanceError(CoCApiError):
    """503 In Maintenance."""


class QuotaExceededError(BotError):
    """Raised when a user reaches their subscription plan limit."""
