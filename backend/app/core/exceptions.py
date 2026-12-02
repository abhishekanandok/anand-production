"""Domain exceptions and HTTP error envelope helpers."""

from typing import Any


class StudioError(Exception):
    """Base application error with structured API details."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "STUDIO_ERROR",
        status_code: int = 400,
        details: dict[str, Any] | None = None,
        recovery_hint: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}
        self.recovery_hint = recovery_hint


class DatabaseUnavailableError(StudioError):
    """Raised when Cloud MongoDB is unconfigured or unreachable."""

    def __init__(
        self,
        message: str = "Database is currently unavailable.",
        *,
        details: dict[str, Any] | None = None,
        recovery_hint: str = (
            "Verify MONGODB_URI in .env and ensure MongoDB Atlas network access is enabled."
        ),
    ) -> None:
        super().__init__(
            message,
            code="DATABASE_UNAVAILABLE",
            status_code=503,
            details=details,
            recovery_hint=recovery_hint,
        )


class NotFoundError(StudioError):
    """Raised when a requested resource does not exist."""

    def __init__(self, resource: str, resource_id: str) -> None:
        super().__init__(
            f"{resource} '{resource_id}' was not found.",
            code="NOT_FOUND",
            status_code=404,
            details={"resource": resource, "id": resource_id},
            recovery_hint=f"Verify the {resource.lower()} ID exists and was not deleted.",
        )


class DuplicateRequestError(StudioError):
    """Raised when an idempotency key conflicts with a different payload."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="DUPLICATE_REQUEST_CONFLICT",
            status_code=409,
            details=details,
            recovery_hint="Use a fresh Idempotency-Key for a different project payload.",
        )


class ConfigurationError(StudioError):
    """Raised when environment or provider configuration is invalid."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        recovery_hint: str = "Check .env settings and verify provider/model configuration.",
    ) -> None:
        super().__init__(
            message,
            code="CONFIGURATION_ERROR",
            status_code=500,
            details=details,
            recovery_hint=recovery_hint,
        )


class StorageSecurityError(StudioError):
    """Raised when a path escapes the configured storage root or is invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message,
            code="INVALID_STORAGE_PATH",
            status_code=400,
            recovery_hint="Use valid filenames without path traversal segments.",
        )


class ProviderConfigurationError(StudioError):
    """Raised when a configured provider/model/key cannot execute the task."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "PROVIDER_CONFIGURATION_ERROR",
        details: dict[str, Any] | None = None,
        recovery_hint: str = "Check provider/model and API keys in .env.",
    ) -> None:
        super().__init__(
            message,
            code=code,
            status_code=422,
            details=details,
            recovery_hint=recovery_hint,
        )


class ProviderExecutionError(StudioError):
    """Raised when an AI provider fails (timeout, rate limit, malformed response)."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "PROVIDER_EXECUTION_ERROR",
        status_code: int = 502,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
        recovery_hint: str = "Retry the operation or check provider status/quotas.",
    ) -> None:
        super().__init__(
            message,
            code=code,
            status_code=status_code,
            details=details,
            recovery_hint=recovery_hint,
        )
        self.retryable = retryable


class WorkflowPreconditionError(StudioError):
    """Raised when a required approval or upstream stage is incomplete."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "WORKFLOW_PRECONDITION_FAILED",
        recovery_hint: str = "Complete and approve the prerequisite stage first.",
    ) -> None:
        super().__init__(
            message,
            code=code,
            status_code=409,
            recovery_hint=recovery_hint,
        )


class BudgetExceededError(StudioError):
    """Raised when monthly spend exceeds MONTHLY_BUDGET_USD."""

    def __init__(self, current_usd: float, budget_usd: float) -> None:
        super().__init__(
            f"Monthly budget exceeded (${current_usd:.4f} / ${budget_usd:.2f}).",
            code="BUDGET_EXCEEDED",
            status_code=402,
            details={"current_month_usd": current_usd, "monthly_budget_usd": budget_usd},
            recovery_hint=(
                "Increase MONTHLY_BUDGET_USD in .env or explicitly confirm budget override."
            ),
        )
