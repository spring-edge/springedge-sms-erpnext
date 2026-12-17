"""Delivery status: ask SpringEdge what happened to messages it accepted."""
import json
import time

import frappe
from frappe import _
from frappe.utils import add_days, now_datetime

from springedge_sms import gateway as gw
from springedge_sms.sms import DOCTYPE, get_config

MAX_PER_RUN = 100       # SpringEdge allows 120 status calls a minute


def _api_key(cfg):
    key = (cfg["statics"].get("apikey") or "").strip()
    if not key:
        frappe.throw(_("SMS Settings has no static parameter called apikey"))
    return key


def _refresh(doc, cfg):
    """Ask for one message's status and save it. Returns the status text, or '' when SpringEdge gave none."""
    if not doc.message_id or doc.send_result != gw.ACCEPTED:
        return ""
    # A comma list of ids is possible; the status call takes one id, so ask for the first.
    mid = doc.message_id.split(",")[0].strip()
    params = {"apikey": _api_key(cfg), "messageid": mid, "format": "json"}
    try:
        http_status, body, _h = gw.post(gw.status_url(cfg["url"]), params, timeout=(5, 20))
    except (gw.NotSent, gw.Lost) as e:
        doc.db_set({"delivery_checked_on": now_datetime(), "delivery_note": str(e)[:140]}, update_modified=False)
        return ""
    status, updated, error = gw.parse_status_reply(http_status, body, mid)
    values = {"delivery_checked_on": now_datetime(), "delivery_note": (error or "")[:140]}
    if status:
        values.update({"delivery_status": status, "delivery_updated_on": updated[:40] or None})
    doc.db_set(values, update_modified=False)
    return status


@frappe.whitelist()
def refresh_status(name):
    """Button on the form: refresh one SpringEdge SMS Message."""
    frappe.has_permission(DOCTYPE, "write", name, throw=True)
    cfg = get_config()
    if not cfg:
        frappe.throw(_("SMS Settings does not point at SpringEdge"))
    doc = frappe.get_doc(DOCTYPE, name)
    status = _refresh(doc, cfg)
    return {"status": status or doc.delivery_status, "error": doc.delivery_note or ""}


@frappe.whitelist()
def refresh_many(names):
    """List action: refresh the selected rows (at most 50)."""
    names = json.loads(names) if isinstance(names, str) else names
    cfg = get_config()
    if not cfg:
        frappe.throw(_("SMS Settings does not point at SpringEdge"))
    done = 0
    for name in (names or [])[:50]:
        frappe.has_permission(DOCTYPE, "write", name, throw=True)
        _refresh(frappe.get_doc(DOCTYPE, name), cfg)
        done += 1
    return done


def refresh_pending(limit=MAX_PER_RUN):
    """Hourly job: rows still AWAITED-DLR and younger than 3 days, least recently checked first."""
    if "springedge_sms" not in frappe.get_installed_apps():
        return 0
    cfg = get_config()
    if not cfg or not (cfg["statics"].get("apikey") or "").strip():
        return 0
    names = frappe.get_all(
        DOCTYPE,
        filters={"send_result": gw.ACCEPTED, "delivery_status": gw.PENDING_STATUS, "creation": [">=", add_days(now_datetime(), -3)]},
        order_by="delivery_checked_on asc, creation asc",
        limit=limit,
        pluck="name",
    )
    pause = frappe.conf.get("springedge_sms_min_interval")
    pause = 0.5 if pause is None else float(pause)
    for i, name in enumerate(names):
        try:
            _refresh(frappe.get_doc(DOCTYPE, name), cfg)
            frappe.db.commit()
        except Exception:
            frappe.log_error(title="SpringEdge SMS: status refresh failed", message=f"Row {name}\n{frappe.get_traceback()}")
        if pause and i < len(names) - 1:
            time.sleep(pause)
    return len(names)
