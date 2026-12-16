class ProviderNotConfigured(RuntimeError):
    """The API key for this provider is not set in the environment."""


class ProviderError(RuntimeError):
    """The provider answered with an error (bad request, quota, outage...)."""

    def __init__(self, provider: str, status: int, body: str):
        super().__init__(f"{provider} returned HTTP {status}: {body[:300]}")
        self.provider = provider
        self.status = status
