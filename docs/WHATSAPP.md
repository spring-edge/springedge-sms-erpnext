# WhatsApp in ERPNext with SpringEdge

Send WhatsApp templates from ERPNext (for example the invoice PDF when a Sales Invoice is submitted), chat with customers, and see delivery and read status, using your SpringEdge WhatsApp number.

It uses two free apps together:
- **frappe_whatsapp** (open source, https://github.com/shridarpatil/frappe_whatsapp): the WhatsApp screens, templates, notifications and chat.
- **springedge_sms** (this app, version 1.1.0 or newer): also cleans phone numbers and PDF links so SpringEdge accepts them. Without it, a number saved as `+91 98765 43210` or `098765 43210` is refused.

## Before you start
- A SpringEdge account with WhatsApp connected (panel > WhatsApp > Connections), and an API key with WhatsApp allowed (panel > API Keys).
- Your number's **Phone number ID** and **WABA ID** (panel > Developers > WhatsApp API Documentation, "Your IDs").
- Approved templates. Create them in the SpringEdge panel; ERPNext only reads them. Give every variable an example value when you create a template (WhatsApp requires it, and frappe_whatsapp needs it to fill the values).
- Your ERPNext site must be reachable on the internet over **https** if you send PDFs: WhatsApp downloads the PDF from your site.

## 1. Install
```
bench get-app https://github.com/shridarpatil/frappe_whatsapp
bench get-app https://github.com/spring-edge/springedge-sms-erpnext
bench --site your.site install-app frappe_whatsapp
bench --site your.site install-app springedge_sms      # 1.1.0 or newer
bench restart
```
Frappe Cloud: add both apps to your bench, then install them on the site.

## 2. WhatsApp Account (search bar: "WhatsApp Account" > New)
| Field | Value |
|---|---|
| Account Name | SpringEdge |
| Token | your SpringEdge API key |
| URL | `https://web.springedge.com/api/whatsapp` (without `/v1`) |
| Version | `v1` |
| Phone ID | your Phone number ID |
| Business ID | your WABA ID |
| Status | Active; tick Default Outgoing and Default Incoming |
| App ID, Webhook Verify Token | leave empty (not used by SpringEdge) |

## 3. Templates
Open **WhatsApp Templates** and press **Fetch** (list view menu). Your approved SpringEdge templates appear. Do not create templates here: SpringEdge does not take new templates from ERPNext.

## 4. Send automatically (example: invoice PDF on submit)
**WhatsApp Notification** > New:
- Reference DocType: Sales Invoice; Notification Type: DocType Event; DocType Event: After Submit
- Template: your template with a Document header (for example "Hi {{1}}, your invoice is attached.")
- Field Name: `contact_mobile` (the field that holds the customer's number)
- Fields: one row per template variable, in order (for example `customer_name`)
- Attach Document Print: ticked

Submit a Sales Invoice: the customer gets the template with the invoice PDF.

## 5. Replies and delivery status
SpringEdge panel > WhatsApp API > Webhook settings: enter
`https://your.site/api/method/frappe_whatsapp.utils.webhook.webhook` and press **Send test**. No verify token is needed.
Customers' replies then appear as **WhatsApp Message** (type Incoming), and your messages move to delivered / read.

## Good to know
- Free text, files and buttons can only be sent within 24 hours of the customer's last message (WhatsApp's rule). Outside it, ERPNext shows error **131047**: send a template instead.
- Errors appear with WhatsApp's code (for example `(#132001)`: template name or language wrong; `(#131026)`: the number is not on WhatsApp). The SpringEdge panel's API Logs show the full reason.
- frappe_whatsapp does not check the webhook signature. Keep the webhook address private.
- Numbers: with springedge_sms installed, `98765 43210`, `+91 98765 43210`, `098765 43210` all become `919876543210`; numbers from other countries keep their country code (save them with `+`).

## Tested
18 Dec 2026 on ERPNext 15.129 / Frappe 15.131 with frappe_whatsapp 1.0.12 against a test copy of the SpringEdge WhatsApp API: account, template fetch, template and text messages, the 24-hour error, incoming replies, delivery status, and the Sales Invoice notification with the PDF (number typed as `98765 43210`). The SpringEdge WhatsApp API itself was checked live the same day (template delivered).
