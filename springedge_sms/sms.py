"""Sending through SpringEdge, and the glue that puts it in front of ERPNext's own SMS code.

Version 16 has a `send_sms` hook and a `send_token_via_sms` hook: hooks.py registers them.
Version 15 has neither, so `apply_patches()` (run by the before_request / before_job hooks) replaces two module level
functions, `sms_settings.send_via_gateway` and `frappe.twofactor.send_token_via_sms`. Both replacements hand every call that is
not for SpringEdge (or when the app is no longer installed) straight to the original function, so removing the app
leaves ERPNext behaving exactly as before.
"""
import json
import time

import frappe
from frappe import _
from frappe.utils import cint, escape_html, now_datetime

from springedge_sms import gateway as gw

APP = "springedge_sms"
DOCTYPE = "SpringEdge SMS Message"


# ---------------------------------------------------------------- settings
def get_config(settings=None):
    """Read SMS Settings. Returns a dict, or None when SMS Settings does not point at SpringEdge."""
    settings = settings or frappe.get_single("SMS Settings")
    url = (settings.sms_gateway_url or "").strip()
    if not gw.is_springedge_url(url, frappe.conf.get("springedge_sms_hosts") or ()):
        return None
    statics = {}
    for row in settings.get("parameters") or []:
        if not row.header and row.parameter:
            statics[row.parameter] = row.value
    return {
        "url": url,
        "message_param": settings.message_parameter or "message",
        "receiver_param": settings.receiver_parameter or "to",
        "statics": statics,
    }


def is_active():
    """True when the app is installed on this site and SMS Settings points at SpringEdge."""
    if APP not in frappe.get_installed_apps():
        return False
    try:
        return get_config() is not None
    except Exception:
        return False


def _timeouts():
    return (float(frappe.conf.get("springedge_sms_connect_timeout") or 5), float(frappe.conf.get("springedge_sms_read_timeout") or 30))


def _pause():
    """Stay under SpringEdge's request limit (300 a minute) when a list is sent."""
    wait = frappe.conf.get("springedge_sms_min_interval")
    return 0.2 if wait is None else float(wait)


# ---------------------------------------------------------------- the send
def deliver(receiver_list, msg, success_msg=True, cfg=None):
    """Send `msg` to every number in `receiver_list`, one request per number. Returns a summary dict."""
    cfg = cfg or get_config()
    if isinstance(receiver_list, str):
        try:
            receiver_list = json.loads(receiver_list)
        except ValueError:
            pass
        if not isinstance(receiver_list, list):
            receiver_list = [receiver_list]
    text = gw.clean_message(msg)
    rows, seen = [], set()
    for raw in receiver_list:
        if raw is None or str(raw).strip() == "":
            continue
        number, why = gw.normalize_number(raw)
        row = {"original": str(raw).strip(), "number": number or "", "kind": "", "error": why or "", "result": None}
        if not number:
            row["kind"] = "Invalid number"
        elif number in seen:
            row["kind"] = "Duplicate"
            row["error"] = "the same number was listed twice; sent once"
        else:
            seen.add(number)
        rows.append(row)
    if not rows:
        frappe.throw(_("Please enter valid mobile nos"))
    if not text.strip():
        frappe.throw(_("The SMS text is empty"))

    params_base = dict(cfg["statics"])
    params_base[cfg["message_param"]] = text
    params_base["format"] = "json"
    if gw.needs_unicode(text):
        params_base["unicode"] = "1"

    stop_error = None
    first = True
    for row in rows:
        if row["kind"]:
            continue
        if stop_error:
            row["kind"] = gw.NOT_SENT
            row["error"] = f"not attempted because SpringEdge refused the first SMS: {stop_error}"
            continue
        if not first and _pause():
            time.sleep(_pause())
        first = False
        params = dict(params_base)
        params[cfg["receiver_param"]] = row["number"]
        try:
            status, body, _headers = gw.post(cfg["url"], params, timeout=_timeouts())
            res = gw.parse_send_reply(status, body)
        except gw.NotSent as e:
            res = gw.Result(gw.NOT_SENT, error=str(e))
        except gw.Lost as e:
            res = gw.Result(gw.UNKNOWN, error=f"{e}. The SMS may or may not have been sent.")
        row["result"], row["kind"], row["error"] = res, res.kind, res.error
        if res.kind == gw.REFUSED and res.fatal:
            stop_error = res.error
    summary = _record(rows, text, params_base)
    _tell_user(summary, success_msg)
    return summary


def _record(rows, text, params_base):
    """Write the audit rows, the SMS Log for accepted numbers and an Error Log for problems."""
    accepted = [r for r in rows if r["kind"] == gw.ACCEPTED]
    problems = [r for r in rows if r["kind"] not in (gw.ACCEPTED, "Duplicate")]
    summary = {
        "accepted": [r["number"] for r in accepted],
        "problems": [{"number": r["number"] or r["original"], "result": r["kind"], "error": r["error"]} for r in problems],
        "sender": params_base.get("sender"),
    }
    try:
        for r in rows:
            res = r["result"]
            frappe.get_doc({
                "doctype": DOCTYPE,
                "recipient": r["number"] or r["original"],
                "original_number": r["original"],
                "message": text,
                "send_result": r["kind"],
                "error": r["error"] or None,
                "message_id": res.message_id if res else None,
                "group_id": res.group_id if res else None,
                "delivery_status": (res.status or gw.PENDING_STATUS) if res and res.kind == gw.ACCEPTED else None,
                "http_status": res.http_status if res else None,
                "gateway_reply": (res.reply if res else None),
                "sender_id": params_base.get("sender"),
                "sent_on": now_datetime(),
            }).insert(ignore_permissions=True)
        if accepted and frappe.db.exists("DocType", "SMS Log"):
            log = frappe.new_doc("SMS Log")
            log.sent_on = frappe.utils.nowdate()
            log.message = text
            log.no_of_requested_sms = len(rows)
            log.requested_numbers = "\n".join(r["number"] or r["original"] for r in rows)
            log.no_of_sent_sms = len(accepted)
            log.sent_to = "\n".join(r["number"] for r in accepted)
            log.flags.ignore_permissions = True
            log.save()
        for r in problems:
            frappe.log_error(
                title=f"SpringEdge SMS {r['kind'].lower()}: {r['error']}"[:140],
                message=f"Number: {r['number'] or r['original']}\nResult: {r['kind']}\nSpringEdge said: {r['error']}\nHTTP status: {r['result'].http_status if r['result'] else '-'}",
            )
    except Exception:
        frappe.log_error(title="SpringEdge SMS: could not write the record", message=frappe.get_traceback())
    return summary


def _tell_user(summary, success_msg):
    n_ok, problems = len(summary["accepted"]), summary["problems"]
    if problems:
        lines = []
        for p in problems:
            _fatal, hint = gw.describe_error(p["error"])
            err = str(p["error"]).strip()
            err += "" if err.endswith((".", "!", "?")) else "."
            lines.append(f"<li><b>{escape_html(str(p['number']))}</b> ({escape_html(p['result'])}): {escape_html(err)}" + (f" {escape_html(hint)}" if hint else "") + "</li>")
        head = _("{0} SMS accepted by SpringEdge. Problems with {1}:").format(n_ok, len(problems)) if n_ok else _("No SMS was sent. SpringEdge reported:")
        frappe.msgprint(f"{head}<ul>{''.join(lines)}</ul>", title=_("SpringEdge SMS"), indicator="red")
    elif n_ok and success_msg:
        frappe.msgprint(_("SMS accepted by SpringEdge for {0} number(s). Check the SpringEdge SMS Message list for delivery.").format(n_ok))


# ---------------------------------------------------------------- hooks / patches
def send_sms_hook(receiver_list, msg, sender_name="", success_msg=True):
    """Frappe v16 `send_sms` hook. Also called by the v15 patch below."""
    cfg = get_config() if APP in frappe.get_installed_apps() else None
    if cfg:
        return deliver(receiver_list, msg, success_msg, cfg)
    return _core_send(receiver_list, msg, sender_name, success_msg)


def _core_send(receiver_list, msg, sender_name="", success_msg=True):
    """What ERPNext does without us (v16's hook replaces the whole function, so its tail is repeated here)."""
    from frappe.core.doctype.sms_settings import sms_settings as core

    if isinstance(receiver_list, str):
        receiver_list = json.loads(receiver_list)
        if not isinstance(receiver_list, list):
            receiver_list = [receiver_list]
    receiver_list = core.validate_receiver_nos(receiver_list)
    arg = {"receiver_list": receiver_list, "message": frappe.safe_decode(msg).encode("utf-8"), "success_msg": success_msg}
    if frappe.db.get_single_value("SMS Settings", "sms_gateway_url"):
        return core.send_via_gateway(arg)
    frappe.msgprint(_("Please Update SMS Settings"))


def send_token_hook(otpsecret, token=None, phone_no=None):
    """Two-factor code by SMS (v16 hook, also used by the v15 patch). Same SMS Settings, so same rules."""
    if not phone_no:
        return False
    cfg = get_config() if APP in frappe.get_installed_apps() else None
    if not cfg:
        return _core_token(otpsecret, token, phone_no)
    import pyotp
    from frappe.twofactor import get_rendered_otp_message

    text = get_rendered_otp_message(pyotp.HOTP(otpsecret).at(int(token)))
    frappe.enqueue("springedge_sms.sms.send_otp_job", queue="short", timeout=300, receiver=phone_no, text=text)
    return True


def send_otp_job(receiver, text):
    cfg = get_config()
    if cfg:
        deliver([receiver], text, success_msg=False, cfg=cfg)


def _core_token(otpsecret, token, phone_no):
    import pyotp
    from frappe.core.doctype.sms_settings.sms_settings import get_headers, send_request
    from frappe.twofactor import get_rendered_otp_message

    ss = frappe.get_doc("SMS Settings", "SMS Settings")
    if not ss.sms_gateway_url:
        return False
    args = {ss.message_parameter: get_rendered_otp_message(pyotp.HOTP(otpsecret).at(int(token)))}
    for d in ss.get("parameters"):
        args[d.parameter] = d.value
    args[ss.receiver_parameter] = phone_no
    frappe.enqueue(method=send_request, queue="short", timeout=300, event=None, is_async=True, job_name=None, now=False,
                   params=args, gateway_url=ss.sms_gateway_url, use_post=ss.use_post)
    return True


_ORIGINALS = {}


def apply_patches(*_args, **_kwargs):
    """Frappe v15 only. Safe to call many times; does nothing when the core already has the hooks (v16) or the
    patch is already in place. Called from the before_request and before_job hooks and after install."""
    from frappe.core.doctype.sms_settings import sms_settings as core

    if "get_hooks" in core._send_sms.__code__.co_names:      # v16: use the hooks, patch nothing
        return "hooks"
    if not getattr(core.send_via_gateway, "_springedge", False):
        orig = core.send_via_gateway

        def send_via_gateway(arg):
            if is_active():
                return deliver(arg.get("receiver_list"), frappe.safe_decode(arg.get("message")), arg.get("success_msg", True))
            return orig(arg)

        send_via_gateway._springedge = True
        _ORIGINALS["send_via_gateway"] = orig
        core.send_via_gateway = send_via_gateway
    import frappe.twofactor as tf

    if not getattr(tf.send_token_via_sms, "_springedge", False) and "get_hooks" not in tf.send_token_via_sms.__code__.co_names:
        orig_tok = tf.send_token_via_sms

        def send_token_via_sms(otpsecret, token=None, phone_no=None):
            if phone_no and is_active():
                return send_token_hook(otpsecret, token, phone_no)
            return orig_tok(otpsecret, token, phone_no)

        send_token_via_sms._springedge = True
        _ORIGINALS["send_token_via_sms"] = orig_tok
        tf.send_token_via_sms = send_token_via_sms
    return "patched"


def remove_patches():
    """Put the original functions back in this process (other processes simply stop acting once the app is uninstalled)."""
    from frappe.core.doctype.sms_settings import sms_settings as core
    import frappe.twofactor as tf

    if "send_via_gateway" in _ORIGINALS:
        core.send_via_gateway = _ORIGINALS.pop("send_via_gateway")
    if "send_token_via_sms" in _ORIGINALS:
        tf.send_token_via_sms = _ORIGINALS.pop("send_token_via_sms")
