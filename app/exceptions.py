class DomainError(Exception):
    """Base business exception."""


class ValidationError(DomainError):
    """Raised on invalid input."""


class NotFoundError(DomainError):
    """Raised when entity does not exist."""


class PaymentLimitError(DomainError):
    """Raised when payment exceeds order total."""


class PaymentStateError(DomainError):
    """Raised on invalid payment state transition."""


class ExternalServiceError(Exception):
    """Raised when external service is unavailable or inconsistent."""


class BankApiError(ExternalServiceError):
    """Raised on bank API communication errors."""
