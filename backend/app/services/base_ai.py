class ProviderError(Exception):
    """recoverable=True means hybrid mode may try the other provider."""

    def __init__(self, message: str, recoverable: bool = True):
        super().__init__(message)
        self.recoverable = recoverable
