# Changelog

## 1.1.0 (2026-12-18)

- **WhatsApp through SpringEdge** with the community [frappe_whatsapp](https://github.com/shridarpatil/frappe_whatsapp) app: setup guide in [docs/WHATSAPP.md](docs/WHATSAPP.md).
- Cleans the phone numbers frappe_whatsapp sends (spaces, leading `0`, `+91`) so SpringEdge accepts them; other countries keep their country code.
- Percent-encodes PDF and media links (ERPNext PDF links contain spaces).
- Bundles the SpringEdge WhatsApp Python library (`springedge_sms/whatsapp_lib`). Without frappe_whatsapp nothing changes.
- SMS unchanged. Tested on ERPNext 15.129 / Frappe 15.131 and ERPNext 16.64 / Frappe 16.66.

## 1.0.0 (2026-12-17)

First release.

- Reads SpringEdge's reply for Send SMS, SMS Center, Notifications and two-factor SMS; refused messages are shown with the reason and logged to Error Log instead of being reported as sent.
- **SpringEdge SMS Message** doctype: one row per number with MessageID, send result and delivery status; refresh button on the form and list, plus an hourly refresh.
- Number clean-up to `91XXXXXXXXXX`, invalid-number and duplicate handling.
- Automatic `unicode=1` for non-GSM text; undoes ERPNext's HTML escaping of field values.
- One retry on HTTP 429 with a short `Retry-After`; lost replies marked Unknown and never resent.
- Frappe v16 via official hooks; Frappe v15 via a reversible runtime patch.
