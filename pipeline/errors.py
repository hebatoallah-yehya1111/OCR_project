"""Error classes used to decide what to do after a failed call."""


class RateLimited(Exception):
    """HTTP 429 or quota exhausted. Wait longer, then retry."""


class CallTimeout(Exception):
    """The request took too long."""


class Transient(Exception):
    """Server-side or network problem. Retry with backoff."""


class Fatal(Exception):
    """Wrong key, wrong model name, no permission. Retrying every page is pointless: stop the run."""


class PageError(Exception):
    """A page used all its attempts."""

    def __init__(self, message: str, attempts: int, quota_only: bool = False):
        super().__init__(message)
        self.attempts = attempts
        self.quota_only = quota_only      # every failed attempt was a rate-limit rejection
