"""Public planning errors and bounded service diagnostics."""

import logging


class PlanningError(ValueError):
    MESSAGES = {
        "quota": "A learning service has reached its usage limit. Please try again later.",
        "timeout": "The plan took too long to build. Please try again.",
        "configuration": "Planning is unavailable due to a server configuration problem. Please contact the site operator.",
        "unavailable": "We couldn't finish your plan. Please retry.",
    }

    def __init__(self, kind):
        self.kind = kind
        super().__init__(self.MESSAGES[kind])


def log_failure(logger: logging.Logger, service, exc, elapsed, status=None,
                quota=(), retry=()):
    # Never include exception messages, request URLs, bodies or headers.
    logger.warning("service=%s status=%s quota=%s retry_delay=%s exception=%s elapsed=%.2fs retries=0",
                   service, status, quota, retry, type(exc).__name__, elapsed)
