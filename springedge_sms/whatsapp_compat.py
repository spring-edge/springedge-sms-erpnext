"""Makes the community frappe_whatsapp app send clean phone numbers.

frappe_whatsapp only removes a leading "+" from the number it finds on a document, so "+91 98765 43210" or
"098765 43210" go out with spaces or a leading 0 and SpringEdge (and Meta) refuse them. When frappe_whatsapp
is installed, this replaces its number formatting with the SpringEdge rules (shared WhatsApp library):
Indian numbers become 91XXXXXXXXXX, other countries +<digits>. A number that cannot be read is passed on
unchanged, so the API gives its usual error. It also percent-encodes media links (ERPNext's PDF links contain
spaces). Without frappe_whatsapp this does nothing.
"""
import importlib
from urllib.parse import quote

from .whatsapp_lib.errors import ValidationError
from .whatsapp_lib.phone import normalize_phone

_TARGETS = (
    ("frappe_whatsapp.utils", "format_number", None),
    ("frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_message.whatsapp_message", "format_number", None),
    ("frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_profiles.whatsapp_profiles", "format_number", None),
    ("frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_message.whatsapp_message", "format_number", "WhatsAppMessage"),
    ("frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_notification.whatsapp_notification", "format_number", "WhatsAppNotification"),
)
_ORIGINALS = {}


def clean_number(number):
    """SpringEdge form of a number, without raising: 91XXXXXXXXXX or +<digits>; unreadable input comes back stripped."""
    if number is None:
        return number
    try:
        return normalize_phone(number)
    except ValidationError:
        return str(number).strip().lstrip("+")


def _method(_self, number):
    return clean_number(number)


def safe_link(url):
    """Percent-encode spaces and other unsafe characters in a media link (ERPNext PDF links contain
    "doctype=Sales Invoice"), keeping the characters that give the address its meaning."""
    if not isinstance(url, str):
        return url
    return quote(url, safe=":/?&=%#@!$'()*+,;~")


def fix_media_links(data):
    """Encode every header/media link in a message payload before it is sent."""
    if not isinstance(data, dict):
        return data
    for comp in (data.get("template") or {}).get("components") or []:
        for p in comp.get("parameters") or [] if isinstance(comp, dict) else []:
            kind = p.get("type") if isinstance(p, dict) else None
            if kind in ("document", "image", "video") and isinstance(p.get(kind), dict) and "link" in p[kind]:
                p[kind]["link"] = safe_link(p[kind]["link"])
    for kind in ("document", "image", "video", "audio", "sticker"):
        if isinstance(data.get(kind), dict) and "link" in data[kind]:
            data[kind]["link"] = safe_link(data[kind]["link"])
    return data


_NOTIFY = (
    ("frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_notification.whatsapp_notification", "WhatsAppNotification"),
    ("frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_message.whatsapp_message", "WhatsAppMessage"),
)


def _wrap_notify(orig):
    def notify(self, data, *args, **kwargs):
        return orig(self, fix_media_links(data), *args, **kwargs)

    notify._springedge = True
    return notify


def apply(*_args, **_kwargs):
    """Safe to call on every request and job. Returns how many places were patched (0 when frappe_whatsapp is absent)."""
    patched = 0
    for module_name, attr, cls_name in _TARGETS:
        try:
            module = importlib.import_module(module_name)
        except Exception:  # noqa: BLE001 - frappe_whatsapp not installed or a different version
            continue
        owner = getattr(module, cls_name, None) if cls_name else module
        current = getattr(owner, attr, None) if owner is not None else None
        if current is None or getattr(current, "_springedge", False):
            continue
        new = _method if cls_name else clean_number
        wrapper = (lambda f: (lambda *a, **k: f(*a, **k)))(new)
        wrapper._springedge = True
        _ORIGINALS[(module_name, attr, cls_name)] = current
        setattr(owner, attr, wrapper)
        patched += 1
    for module_name, cls_name in _NOTIFY:
        try:
            cls = getattr(importlib.import_module(module_name), cls_name)
        except Exception:  # noqa: BLE001
            continue
        current = getattr(cls, "notify", None)
        if current is None or getattr(current, "_springedge", False):
            continue
        _ORIGINALS[(module_name, "notify", cls_name)] = current
        cls.notify = _wrap_notify(current)
        patched += 1
    return patched


def remove():
    for (module_name, attr, cls_name), orig in list(_ORIGINALS.items()):
        module = importlib.import_module(module_name)
        setattr(getattr(module, cls_name) if cls_name else module, attr, orig)
        _ORIGINALS.pop((module_name, attr, cls_name))
