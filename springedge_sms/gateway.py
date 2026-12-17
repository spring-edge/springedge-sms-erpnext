"""Pure SpringEdge helpers: number clean-up, text clean-up, reply parsing and the HTTP call.

Nothing here touches the database, so it is easy to test on its own.
The API key is only ever passed in as part of `params` and is never written to a log or an error text.
"""
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse

DEFAULT_HOSTS = ("web.springedge.com",)

# Result kinds
ACCEPTED = "Accepted"      # SpringEdge answered with MessageIDs
REFUSED = "Refused"        # SpringEdge answered with an error: the SMS was not sent
UNKNOWN = "Unknown"        # no usable answer: the SMS may or may not have been sent. Never resend automatically.
NOT_SENT = "Not sent"      # we know the request never reached SpringEdge

FINAL_STATUSES = {"DELIVRD", "UNDELIV", "FAILED", "EXPIRED", "EXPIRED-DLR", "REJECTD", "DNDNUMB", "INVLD-NUM"}
PENDING_STATUS = "AWAITED-DLR"

# (lower-case fragment, is_fatal_for_the_whole_list, hint). Fatal = the same cause would hit every number.
KNOWN_ERRORS = [
    ("invalid template match", True, "The text does not match an approved DLT template. Compare it with your template word for word."),
    ("invalid sender id", True, "Use a sender ID (DLT header) that is approved on your SpringEdge account, written exactly as approved."),
    ("invalid api key", True, "Check the API key in SMS Settings."),
    ("invalid credentials or inactive account", True, "Check the API key in SMS Settings and that the account is active and has credits."),
    ("account inactive", True, "The SpringEdge account is inactive. Contact SpringEdge."),
    ("insufficient credits", True, "No SMS credits left. Recharge on web.springedge.com."),
    ("insufficent funds", True, "No SMS credits left. Recharge on web.springedge.com."),  # sic, as SpringEdge spells it
    ("insufficient funds", True, "No SMS credits left. Recharge on web.springedge.com."),
    ("promo time exceeded", True, "Promotional SMS can only be sent between 9 AM and 9 PM. Use a transactional sender ID."),
    ("invalid mobile numbers", False, "SpringEdge did not accept this number."),
    ("invalid input data", False, "SpringEdge did not accept the request. Check the message and the sender."),
    ("invalid label", False, "The label parameter is not valid."),
    ("invalid callback url", False, "The callbackurl parameter is not valid."),
]


# ---------------------------------------------------------------- numbers
def normalize_number(raw):
    """Return (number, None) as 91XXXXXXXXXX for an Indian mobile, or (None, reason).

    Accepts 98765 43210, 098765 43210, +91 98765-43210, 0091 98765 43210, (98765) 43210 and so on.
    """
    if raw is None:
        return None, "empty"
    digits = re.sub(r"\D", "", str(raw))
    if not digits:
        return None, "empty"
    if digits.startswith("0091") and len(digits) == 14:
        digits = digits[4:]
    elif digits.startswith("091") and len(digits) == 13:
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if len(digits) == 10 and digits[0] in "6789":
        return "91" + digits, None
    return None, "not an Indian mobile number (need 10 digits starting 6 to 9)"


# ---------------------------------------------------------------- text
_GSM_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
_GSM_EXT = set("^{}\\[~]|€")
_ENTITIES = {"&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&#x27;": "'", "&#34;": '"', "&apos;": "'"}
_ENTITY_RE = re.compile("|".join(re.escape(k) for k in _ENTITIES))


def clean_message(text):
    """Undo the HTML escaping ERPNext puts on values read from document fields (one pass, so &amp;lt; becomes &lt;)."""
    if text is None:
        return ""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    return _ENTITY_RE.sub(lambda m: _ENTITIES[m.group(0)], str(text))


def needs_unicode(text):
    """True when the text has any character outside the GSM 7-bit alphabet (Hindi, rupee sign, emoji, tab...)."""
    return any(ch not in _GSM_BASIC and ch not in _GSM_EXT for ch in text)


# ---------------------------------------------------------------- urls
def is_springedge_url(url, extra_hosts=()):
    try:
        host = (urlparse((url or "").strip()).hostname or "").lower()
    except ValueError:
        return False
    return bool(host) and host in {h.lower() for h in (*DEFAULT_HOSTS, *(extra_hosts or ()))}


def status_url(send_url):
    """https://web.springedge.com/api/web/send  ->  https://web.springedge.com/api/status/message"""
    base = (send_url or "").strip().split("?")[0].rstrip("/")
    for tail in ("/web/send", "/web/json", "/web/xml", "/web/custom_json"):
        if base.endswith(tail):
            return base[: -len(tail)] + "/status/message"
    p = urlparse(base)
    return f"{p.scheme}://{p.netloc}/api/status/message"


# ---------------------------------------------------------------- replies
@dataclass
class Result:
    kind: str
    message_id: str = ""
    group_id: str = ""
    status: str = ""
    error: str = ""
    fatal: bool = False
    http_status: int = 0
    reply: str = ""        # short excerpt of what SpringEdge said, for the audit row (never contains the key)


def describe_error(text):
    """(is_fatal, hint) for a SpringEdge error text."""
    low = (text or "").lower()
    for frag, fatal, hint in KNOWN_ERRORS:
        if frag in low:
            return fatal, hint
    return False, ""


def _ids(value):
    if isinstance(value, (list, tuple)):
        return ",".join(str(v) for v in value)
    return str(value) if value not in (None, "") else ""


def parse_send_reply(http_status, body):
    """Classify one answer from web/send."""
    import json
    text = body if isinstance(body, str) else (body or b"").decode("utf-8", "replace")
    excerpt = text.strip()[:300]
    if http_status >= 500:
        return Result(UNKNOWN, error=f"SpringEdge answered HTTP {http_status}. The SMS may or may not have been sent.", http_status=http_status, reply=excerpt)
    data = None
    try:
        data = json.loads(text)
    except ValueError:
        pass
    err = None
    if isinstance(data, dict):
        if data.get("MessageIDs") not in (None, "", []) and not data.get("error"):
            return Result(ACCEPTED, message_id=_ids(data.get("MessageIDs")), group_id=_ids(data.get("groupID")),
                          status=str(data.get("status") or PENDING_STATUS), http_status=http_status, reply=excerpt)
        err = data.get("error") or data.get("Error") or data.get("message")
    elif isinstance(data, str):
        err = data
    elif data is None and text.strip() and len(text.strip()) <= 200 and "<" not in text:
        err = text.strip()     # plain-string error from the older API
    if err:
        err = str(err).strip()
        fatal, _ = describe_error(err)
        if http_status == 429:
            return Result(NOT_SENT, error=f"SpringEdge is rate limiting this account: {err}", http_status=http_status, reply=excerpt)
        return Result(REFUSED, error=err, fatal=fatal, http_status=http_status, reply=excerpt)
    if http_status == 429:
        return Result(NOT_SENT, error="SpringEdge is rate limiting this account (HTTP 429).", http_status=http_status, reply=excerpt)
    if http_status >= 400:
        return Result(REFUSED, error=f"SpringEdge answered HTTP {http_status}.", http_status=http_status, reply=excerpt)
    return Result(UNKNOWN, error="SpringEdge's answer could not be understood. The SMS may or may not have been sent.", http_status=http_status, reply=excerpt)


def parse_status_reply(http_status, body, message_id=""):
    """(status, updated_time, error) from status/message. status is '' when unknown."""
    import json
    text = body if isinstance(body, str) else (body or b"").decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except ValueError:
        return "", "", (text.strip()[:200] or f"HTTP {http_status}")
    if isinstance(data, list):
        data = next((d for d in data if isinstance(d, dict) and str(d.get("id")) == str(message_id)), data[0] if data and isinstance(data[0], dict) else {})
    if isinstance(data, dict) and data.get("status"):
        return str(data["status"]), str(data.get("UpdatedTime") or ""), ""
    if isinstance(data, dict) and data.get("error"):
        return "", "", str(data["error"])
    if isinstance(data, str):
        return "", "", data
    return "", "", f"Unexpected reply (HTTP {http_status})"


# ---------------------------------------------------------------- http
def post(url, params, *, timeout=(5, 30), sleep=time.sleep, session=None):
    """POST form-encoded and return (http_status, body, headers) or raise Lost/NotSent.

    A 429 is retried once, but only when Retry-After is 5 seconds or less. Nothing else is ever retried:
    a lost answer might hide a sent SMS.
    """
    import requests
    s = session or requests
    for attempt in (1, 2):
        try:
            r = s.post(url, data=params, headers={"Accept": "application/json"}, timeout=timeout)
        except requests.exceptions.ConnectTimeout:
            raise NotSent("could not connect to SpringEdge (timeout)") from None
        except requests.exceptions.ConnectionError as e:
            reason = getattr(e.args[0], "reason", None) if e.args else None
            name = type(reason).__name__
            if name in ("NewConnectionError", "ConnectTimeoutError", "NameResolutionError", "SSLError"):
                raise NotSent(f"could not connect to SpringEdge ({name})") from None
            raise Lost(f"connection broke while waiting for SpringEdge ({type(e).__name__})") from None
        except requests.exceptions.Timeout:
            raise Lost("no answer from SpringEdge in time") from None
        except requests.exceptions.RequestException as e:
            raise Lost(f"request problem ({type(e).__name__})") from None
        if r.status_code == 429 and attempt == 1:
            wait = _retry_after(r.headers.get("Retry-After"))
            if wait is not None and wait <= 5:
                sleep(wait)
                continue
        return r.status_code, r.text, r.headers
    raise AssertionError("unreachable")


def _retry_after(value):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


class NotSent(Exception):
    """The request never reached SpringEdge."""


class Lost(Exception):
    """The request may have reached SpringEdge but there is no usable answer."""
