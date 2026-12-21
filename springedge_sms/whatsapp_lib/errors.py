"""Errors raised by the client."""


class SpringEdgeWhatsAppError(Exception):
    """A request that did not succeed. ``kind``:

    - ``invalid``: stopped here before anything was sent (bad input or settings).
    - ``refused``: SpringEdge or WhatsApp refused it. Nothing was sent or charged.
    - ``retry``: too many calls (HTTP 429). Nothing was sent; try later with the same idempotency key.
    - ``unknown``: no clear answer (timeout, 409, 5xx). It MAY have been sent: check the status, never resend blindly.
    """

    def __init__(self, message, kind, code=None, http_status=None, details=None, retry_after=None):
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.code = code
        self.http_status = http_status
        self.details = details
        self.retry_after = retry_after

    @property
    def can_fall_back_to_sms(self):
        """True when the message was certainly not sent, so sending an SMS instead cannot double up."""
        return self.kind != "unknown"


class ValidationError(SpringEdgeWhatsAppError):
    def __init__(self, message):
        super().__init__(message, "invalid", details=message)


class TransportError(Exception):
    """Raised by a transport on network failure or timeout."""
