class DocumentValidationError(ValueError):
    """The uploaded document cannot be safely processed."""


class EmbeddingProviderNotConfigured(RuntimeError):
    """Embedding credentials or provider settings are missing."""


class EmbeddingProviderError(RuntimeError):
    """The configured embedding provider failed or returned invalid data."""


class AnswerProviderNotConfigured(RuntimeError):
    """Answer generation credentials are missing."""


class AnswerProviderError(RuntimeError):
    """The configured answer provider failed."""


class ProviderRateLimited(EmbeddingProviderError, AnswerProviderError):
    """The configured provider remains rate limited after bounded retries."""
