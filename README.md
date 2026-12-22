# SpringEdge Messaging for ERPNext

[![Tests](https://github.com/spring-edge/springedge-erpnext/actions/workflows/ci.yml/badge.svg)](https://github.com/spring-edge/springedge-erpnext/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/spring-edge/springedge-erpnext)](https://github.com/spring-edge/springedge-erpnext/releases/latest)
[![Frappe v15 | v16](https://img.shields.io/badge/Frappe-v15%20%7C%20v16-0089FF)](https://frappe.io)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](license.txt)

**SMS and WhatsApp messaging for [ERPNext](https://erpnext.com) v15 and v16**, through your [SpringEdge](https://www.springedge.com) account.

A Frappe app (`springedge_sms`) that makes ERPNext's built-in SMS work properly with SpringEdge. It sits behind the **SMS Settings** form you already use and fixes what ERPNext core gets wrong: it reads SpringEdge's reply, so a refused SMS is no longer reported as *sent*, and it keeps a delivery status for every message.

Works for **Send SMS** (document menu), **SMS Center**, **Notifications** (channel SMS) and **two-factor login codes**. From 1.1.0 it also makes WhatsApp through SpringEdge work with the community frappe_whatsapp app (see [WhatsApp](#whatsapp-110)).

## Why you need it

ERPNext's own SMS code only checks that the gateway answered, not what it said. If SpringEdge refuses a message (wrong template, sender ID, API key, no credits, bad number), ERPNext still shows *SMS sent successfully* and logs it as sent. This app fixes that and more:

| ERPNext core | With this app |
|---|---|
| Ignores the reply; refused SMS shown as sent | Reads the reply. A refused SMS shows a red message with SpringEdge's reason and a hint, is **not** logged as sent, and goes to **Error Log** |
| Sends numbers as typed (`+91…`, `0…`, spaces) | Cleans every number to `91XXXXXXXXXX`; invalid numbers are reported, duplicates sent once |
| Field values arrive HTML-escaped (`&amp;`, `&lt;`), breaking DLT template matching | Undoes the escaping so the text matches your approved template |
| No Unicode flag for Hindi | Adds `unicode=1` when the text needs it |
| No message ID or delivery status | One **SpringEdge SMS Message** row per number with MessageID and delivery status; **Refresh delivery status** button and an hourly refresh |
| v15: one failed number stops the rest of the list | Number errors skip only that number; account errors (template, sender, key, funds) stop the list and say why |
| May retry or report wrongly on timeouts | A lost reply is marked **Unknown** and never resent |

The app only acts when the SMS Gateway URL in SMS Settings is `web.springedge.com`. With any other gateway ERPNext behaves exactly as before.

## Requirements

- Frappe / ERPNext **v15 or v16** (tested on ERPNext 15.129 and 16.64). v14 and older are not supported.
- A [SpringEdge](https://www.springedge.com/signup) account with SMS credits, an approved sender ID (DLT header) and approved DLT templates.
- Outgoing HTTPS from your server to `web.springedge.com`.

## Installation

Self-hosted bench:

```sh
bench get-app https://github.com/spring-edge/springedge-erpnext
bench --site your.site install-app springedge_sms
bench restart
```

**Frappe Cloud:** in your bench group choose **Apps > Add App > From GitHub**, paste `https://github.com/spring-edge/springedge-erpnext`, deploy, then install the app on your site.

## Configuration

Open **SMS Settings** (search bar, Ctrl+K) and enter:

| Field | Value |
|---|---|
| SMS Gateway URL | `https://web.springedge.com/api/web/send` |
| Message Parameter | `message` |
| Receiver Parameter | `to` |
| Use POST | Ticked |
| Static Parameters | `apikey` = your API key, `sender` = your approved sender ID, `format` = `json` (leave *Header* unticked) |
| Allowed Roles | Roles that may use Send SMS and SMS Center |

The API key stays in SMS Settings. The app reads it from there, always sends it by POST (never in a URL) and never copies it into a row, log or error message.

The full customer guide, covering Notifications, SMS Center, DLT template tips, Hindi, phone number formats and troubleshooting, is in **[docs/GUIDE.md](docs/GUIDE.md)**.

## Usage

- Send SMS as before. On success you see *SMS accepted by SpringEdge for N number(s)*; on a problem, a red box lists each number with SpringEdge's reason.
- Open **SpringEdge SMS Message** to see every number: send result, MessageID, delivery status and last check. Select rows and choose **Refresh delivery status**, or use the button on a row.

| Send result | Meaning |
|---|---|
| Accepted | SpringEdge returned a MessageID |
| Refused | SpringEdge rejected it (reason shown) |
| Unknown | No usable reply; it may have been sent, check SpringEdge reports |
| Not sent | Never left, or stopped after an account-level refusal |
| Invalid number | Not an Indian mobile number |
| Duplicate | Number repeated in the list; sent once |

## Optional settings

In `site_config.json`:

| Key | Default | Purpose |
|---|---|---|
| `springedge_sms_min_interval` | `0.2` | Seconds between requests in one send (keeps under SpringEdge's 300 requests a minute) |
| `springedge_sms_connect_timeout` | `5` | Connect timeout in seconds |
| `springedge_sms_read_timeout` | `30` | Read timeout in seconds |
| `springedge_sms_hosts` | `[]` | Extra host names treated as SpringEdge (for testing against a stand-in) |

## WhatsApp (1.1.0)

With the free community app [frappe_whatsapp](https://github.com/shridarpatil/frappe_whatsapp) installed next to this one, ERPNext can send WhatsApp templates (for example the invoice PDF when a Sales Invoice is submitted), receive replies and show delivery and read status through your SpringEdge WhatsApp number. Setup: **[docs/WHATSAPP.md](docs/WHATSAPP.md)**.

This app makes that work with SpringEdge:

- Cleans the numbers frappe_whatsapp sends: `98765 43210`, `+91 98765 43210` and `098765 43210` all become `919876543210`; numbers from other countries keep their country code. Without it SpringEdge refuses them.
- Percent-encodes PDF and media links (ERPNext PDF links contain spaces).
- Uses the SpringEdge WhatsApp Python library, bundled as `springedge_sms/whatsapp_lib`.

Without frappe_whatsapp nothing changes.

## How it works

All of ERPNext's SMS paths end in `frappe.core.doctype.sms_settings.sms_settings`.

- **v16** provides official `send_sms` and `send_token_via_sms` hooks; `hooks.py` registers them. Nothing is patched.
- **v15** has no such hooks, so the app replaces the single module function `send_via_gateway` (used by the dialog, SMS Center and Notifications) and `frappe.twofactor.send_token_via_sms`, once per process via `before_request` / `before_job`.
- Every replacement checks on each call that the app is still installed and SMS Settings points at SpringEdge; otherwise it calls ERPNext's original code. Uninstalling restores ERPNext's behaviour immediately, without a restart.
- Failures are shown with a red message rather than an exception, so the audit rows and Error Log entry are kept, and a failed Notification never blocks saving or submitting a document.

## Limitations

- Indian mobile numbers only.
- One request per number (about 0.2 s each) inside the web request: send very long lists in batches.
- The hourly status refresh needs the scheduler and covers messages up to 3 days old; older ones can be refreshed with the button.
- On v15, code run outside a request or background job (for example `bench console`) is not patched unless it first calls `springedge_sms.sms.apply_patches()`.

## Uninstall

```sh
bench --site your.site uninstall-app springedge_sms
```

This removes the SpringEdge SMS Message doctype and its rows. SMS Settings, SMS Log and Notifications are untouched and keep working as before.

## Development

```sh
# Unit tests (no database needed)
python -m unittest springedge_sms.tests.test_pure springedge_sms.tests.test_whatsapp_compat

# Full suite inside a bench (unit + flow tests against a local stub; nothing is sent)
bench --site your.site set-config allow_tests 1 --parse
bench --site your.site run-tests --app springedge_sms
```

## Support

- Email: [contact@springedge.com](mailto:contact@springedge.com)
- Bugs and feature requests: [GitHub issues](https://github.com/spring-edge/springedge-erpnext/issues)
- Security issues: see [SECURITY.md](SECURITY.md)

## License

[MIT](license.txt) © Spring Edge
