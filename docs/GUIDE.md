# SpringEdge Messaging for ERPNext: SMS setup guide

Send SMS from ERPNext through your SpringEdge account: one at a time from a document, to a list from SMS Center, or automatically with a Notification. You fill in one settings form that ERPNext already has. We also give you a small free app (recommended) that fixes the gaps in ERPNext's own SMS code. For WhatsApp, see [WHATSAPP.md](WHATSAPP.md).

| | |
|---|---|
| Works with | ERPNext and Frappe version 15 and 16 (tested on ERPNext 15.129.2 with Frappe 15.131.0, and ERPNext 16.64.0 with Frappe 16.66.0). |
| Setup time | About 10 minutes. |
| App | https://github.com/spring-edge/springedge-erpnext (free, MIT licence) |
| You need | A SpringEdge account with SMS credits, an approved sender ID (DLT header) and approved DLT templates. No account yet? Sign up at https://www.springedge.com/signup |

## Read this first

ERPNext's own SMS code does not read SpringEdge's reply. It only checks that SpringEdge answered. So if SpringEdge refuses an SMS (wrong template text, wrong sender ID, no credits, bad number), ERPNext still says **SMS sent successfully** and records it as sent.

**The SpringEdge SMS app fixes this.** With the app installed, ERPNext reads the reply, shows a red message for every SMS that SpringEdge refuses, and keeps a delivery status for each one. Install it (section 2). If you cannot install apps, you can still use SMS Settings alone: then check the reports on https://web.springedge.com after your first test, and now and then after that. Section "If an SMS does not arrive" covers both cases.

Both ways have been checked with real SMS through SpringEdge, and every one was delivered: the plain setup (SMS Settings only, a 10-digit number), and the app with an English message and a Hindi message (status DELIVRD for both).

## What you can do

| | |
|---|---|
| Text one person | Open a submitted Sales Order, Quotation, Sales Invoice, Delivery Note, Purchase Order or similar, then click the three-dot menu and choose **Send SMS**. |
| Text a list | **SMS Center**: all contacts, all customers, all suppliers, open leads, active employees, or numbers you type. |
| Send automatically | A **Notification** with channel SMS, for example when a Sales Invoice is submitted. |
| Keep a record | Every send is listed in **SMS Log**. With the app, every number also gets a row in **SpringEdge SMS Message** with SpringEdge's MessageID and delivery status. |

## 1. Fill in SMS Settings

Press Ctrl+K (the search bar), type **SMS Settings** and open it. (Official ERPNext docs call it Home > Settings > SMS Settings.) Enter these values and **Save**.

| Field | Value |
|---|---|
| SMS Gateway URL | `https://web.springedge.com/api/web/send` |
| Message Parameter | `message` |
| Receiver Parameter | `to` |
| Use POST | Ticked |
| Static Parameters, row 1 | Parameter `apikey`, Value `YOUR_API_KEY` |
| Static Parameters, row 2 | Parameter `sender`, Value `YOUR_SENDER_ID` (your approved DLT header, for example SEDEMO) |
| Static Parameters, row 3 | Parameter `format`, Value `json` |
| Header (tick box in each row) | Leave unticked |
| Allowed Roles | Add the roles that may send by hand (see below) |

The API key is in the developer section of https://web.springedge.com.

Notes:

- **Only enter the part of the address before any question mark.** The URL above is complete.
- **Allowed Roles.** Only System Manager can use **Send SMS** and **SMS Center** unless you add roles here. Notifications do not check this list: they send for any user who triggers them.
- ERPNext keeps the API key in its database as plain text. Give System Manager access only to people you trust.
- The server running ERPNext must be able to reach `web.springedge.com` on HTTPS (port 443). On Frappe Cloud this works already.

## 2. Install the SpringEdge SMS app (recommended)

The app is a small add-on for ERPNext and Frappe **version 15 or 16**. It needs the SMS Settings from step 1.

What it does:

- Reads SpringEdge's reply. A refused SMS shows a red message with SpringEdge's reason, is **not** written to SMS Log as sent, and is saved in **Error Log**.
- Turns every number into `91XXXXXXXXXX` (removes `+91`, a leading `0`, spaces, hyphens and brackets). Numbers that are not Indian mobiles are reported and not sent.
- Adds `unicode=1` by itself when the text has Hindi or other non-GSM characters, and always sends `format=json`.
- Undoes the `&amp;` style escaping ERPNext puts on values from fields, so your text matches the DLT template.
- Saves SpringEdge's MessageID for every number in **SpringEdge SMS Message**, with a **Refresh delivery status** button, and refreshes pending messages every hour.
- Never sends a message again by itself. If SpringEdge does not answer in time, the row says **Unknown** and you check the SpringEdge report.
- Works for Send SMS, SMS Center, Notifications and two-factor codes by SMS. It only acts when the SMS Gateway URL is `web.springedge.com`. It keeps no copy of your API key.

Install, on your ERPNext server (self-hosted bench), from your bench folder:

```
bench get-app https://github.com/spring-edge/springedge-erpnext
bench --site your.site install-app springedge_sms
bench restart
```

To install a fixed version, add `--branch v1.1.0` to `bench get-app`.

On **Frappe Cloud**: in your bench group, choose **Apps > Add App > From GitHub**, paste `https://github.com/spring-edge/springedge-erpnext`, deploy, then install the app on your site.

After installing, open **SpringEdge SMS Message** (search bar). It stays empty until the first SMS. Send a test as in step 9.

To remove it: `bench --site your.site uninstall-app springedge_sms`. SMS Settings, SMS Log and Notifications stay as they are, and ERPNext goes back to sending as before.

Good to know:

- The app always posts the SMS as a POST request, so the API key never appears in a web address.
- The app sends one request per number, a fifth of a second apart, to stay under SpringEdge's 300 requests a minute. Send very long lists in batches.
- The hourly status refresh needs the ERPNext scheduler to be running. You can always press **Refresh delivery status** on a row, or select rows in the list.

## 3. Send an SMS from a document

1. Open a **submitted** document, such as a Sales Order. Draft documents do not show the option.
2. Click the three-dot menu at the top right and choose **Send SMS**.
3. ERPNext fills in the customer's mobile number and a standard sentence. **Replace the sentence with your approved DLT template text.** ERPNext's own sentences, such as "Sales Order SAL-ORD-2026-00001 has been created against", will not match any template.
4. Click **Send**. Without the app you see "SMS sent successfully" (see "Read this first"). With the app you see "SMS accepted by SpringEdge", or a red box with the reason.

The option only appears once SMS Settings has a gateway URL. It is missing from Customer, Lead and Purchase Invoice pages. To text a customer or lead, use SMS Center.

## 4. Send to a list with SMS Center

1. Press Ctrl+K, type **SMS Center**, open it.
2. Choose **Send To** (All Contact, All Customer Contact, All Supplier Contact, All Sales Partner Contact, All Lead (Open), All Employee (Active), All Sales Person). Pick a customer, supplier, department or branch if the form asks.
3. Click **Create Receiver List**. Check the list. You can edit it, one line per person, written as `Name - 98765 43210`.
4. Type the message and click **Send SMS**.

Things to know:

- ERPNext sends one request per number. 100 numbers means 100 requests, one after another. Do not send to thousands at once.
- If the same number is on the list twice, the person gets the SMS twice. Remove duplicates first.
- "All Contact" takes every contact that has a mobile number.

## 5. Send automatically with a Notification

1. Press Ctrl+K, type **Notification List**, open it and click **New**.
2. **Document Type**: for example Sales Invoice.
3. **Send Alert On**: for example Submit. Other choices are New, Save, Cancel, Value Change, Days Before and Days After. Days Before and Days After need the ERPNext scheduler to be running.
4. **Channel**: SMS.
5. **Recipients**, add a row and set **Receiver By Document Field** to the field holding the mobile number. On Sales Order, Sales Invoice and Quotation it is **Mobile No** (contact_mobile). On Customer and Lead it is **Mobile No** (mobile_no). You can also use **Receiver By Role** to text every user who has a role and a mobile number.
6. **Message**: paste your approved template and put ERPNext fields where the template has variables, for example:

```
Hello {{ doc.customer_name.split(' ')[0] }}, This is a ERPNext message from spring edge.
```

7. Tick **Enabled** and Save.

If the Notification cannot send (no mobile number on the document, SpringEdge unreachable), the document still saves or submits normally. The failure goes to **Error Log**, titled "Failed to send Notification".

## 6. Write messages that match your DLT template

SpringEdge delivers an SMS only if its text matches one of your approved DLT templates. ERPNext sends exactly the text you give it (the app only undoes the `&amp;` style escaping), so:

- Copy the approved template word for word, including spaces, punctuation and capital letters.
- Replace only the variable parts (the `{#var#}` parts) with ERPNext fields.
- Check how the Notification text comes out. Send a test to your own phone and compare it with the template.

Watch out for these:

| What | What happens | What to do |
|---|---|---|
| `&`, `<`, `>` inside a field value (a customer name such as "Tom & Jerry") | ERPNext stores them as `&amp;`, `&lt;`, `&gt;`. Without the app a Notification sends them like that, so the SMS reads "Tom &amp; Jerry". | With the app: nothing, it undoes this. Without it, add a clean-up to the field: `{{ doc.customer_name \| replace('&amp;', '&') \| replace('&lt;', '<') \| replace('&gt;', '>') }}` |
| `&`, `<`, `>`, quotes, or a new line typed directly into the message | Sent exactly as typed. The SMS Log shows `&amp;` for `&`, but that is only how the log displays it. | Nothing. |
| Long field values | The variable may be longer than your template allows. | Keep names short, or cut them: `{{ doc.customer_name[:20] }}` |
| Amounts | `{{ doc.grand_total }}` gives 100.0. | Use `{{ frappe.utils.fmt_money(doc.grand_total, currency='INR') }}` (gives ₹ 100.00, and ₹ may not be in your template) or `{{ '%.2f' \| format(doc.grand_total) }}` (gives 100.00). |
| Full stops after a number | Fine. | |

## 7. Hindi and other languages

ERPNext sends the text as UTF-8, so Hindi text reaches SpringEdge unchanged. Your Hindi template must be approved in DLT as a Unicode template. A Hindi SMS sent through the app was delivered in a real test (status DELIVRD).

SpringEdge's send call has a `unicode` option.

- **With the app:** `unicode=1` is added by itself for messages that have Hindi, the rupee sign or other characters outside the standard SMS alphabet, and left out for plain English messages. You do nothing.
- **Without the app:** ERPNext can only add fixed values, so it cannot switch this on for Hindi messages only. If a Hindi SMS arrives with question marks or boxes, add a static parameter `unicode` with value `1`. Every SMS from ERPNext is then sent as Unicode, which fits only 70 characters per part, so English messages would cost more parts. If you send both, install the app.

## 8. Phone numbers

**With the app**, type Indian mobile numbers in any usual form. The app sends `91` and the 10 digits:

| You type | SpringEdge receives |
|---|---|
| `98765 43210` | `919876543210` |
| `+91 91234-56789` | `919123456789` |
| `08123456780` | `918123456780` |
| `0091 98765 43210` | `919876543210` |
| `12345` or a foreign number | not sent; the red box says so |

**Without the app**, ERPNext removes spaces, hyphens and brackets from a number, and nothing else:

| You type | SpringEdge receives |
|---|---|
| `98765 43210` | `9876543210` |
| `(98765) 43210` | `9876543210` |
| `+91 91234-56789` | `+919123456789` |
| `08123456780` | `08123456780` |

Keep Indian mobile numbers as **10 digits** on your Contacts, Customers and Leads. A plain 10-digit number has been delivered through ERPNext in a real test, and SpringEdge also accepts `+91` followed by 10 digits. A number with a leading `0` is passed on as it is, and SpringEdge may refuse it without ERPNext telling you. If your records mix formats, install the app, which cleans every number.

## 9. Test it

1. Fill in SMS Settings (step 1), and install the app if you use it (step 2).
2. Open any submitted Sales Order, choose **Send SMS**, enter your own mobile number, paste one of your approved templates with real values, and click **Send**.
3. The SMS should reach your phone within seconds.
4. With the app: open **SpringEdge SMS Message**. Your row shows SpringEdge's MessageID. Press **Refresh delivery status**; it should say DELIVRD (or AWAITED-DLR for a moment).
5. Open https://web.springedge.com and look at the report for that message. Its status should be delivered or awaiting delivery.
6. **SMS Log** in ERPNext also lists the message. Without the app, that only proves ERPNext sent a request.

## If an SMS does not arrive

**With the app**, ERPNext tells you: a red box lists each number with SpringEdge's reason, and **SpringEdge SMS Message** has a row for every number. **Without the app**, ERPNext shows "SMS sent successfully" in the rows marked "looks fine in ERPNext", so look at SpringEdge's reports first.

| Symptom | Likely cause | What to do |
|---|---|---|
| Red box with Invalid Template Match (without the app: looks fine in ERPNext, SMS never arrives) | Text does not match the DLT template | Compare the SMS Log or SpringEdge SMS Message text with the approved template, character by character. Fix the Notification or message. |
| Invalid API Key, or Invalid Credentials or Inactive Account (without the app: looks fine, nothing arrives) | Wrong or inactive API key, or no credits | Check the key in SMS Settings (no spaces) and the credit balance at web.springedge.com. |
| Invalid Sender ID | Sender ID not approved on your account | Use a sender ID shown in your SpringEdge account, exactly as written. |
| Invalid Mobile Numbers, or "Invalid number" | Number refused, or not an Indian mobile | With the app, correct the number on the record. Without it, save the number as 10 digits. |
| Insufficent Funds or Insufficient Credits | No SMS credits left | Recharge on web.springedge.com. |
| Promo Time Exceeded | A promotional sender used outside 9 AM to 9 PM | Use a transactional sender ID, or send in the allowed hours. |
| Result **Unknown** (app) | SpringEdge did not answer in time or the answer was unreadable | The SMS may have been sent. Check the SpringEdge report before sending it again. The app never resends by itself. |
| Result **Not sent** (app) | Could not connect, SpringEdge asked to slow down (HTTP 429), or the rest of a list was stopped after an account-level refusal | Fix the cause shown, then send again. |
| Red message "SMS gateway request failed" (without the app) | SpringEdge could not be reached, or answered with an error status such as 429 or 5xx | Open **Error Log**, find "SMS gateway request failed". Check the gateway URL (https, no typo) and that your server can reach web.springedge.com. Wait a minute and try again. |
| "Please Update SMS Settings" | SMS Gateway URL is empty | Fill in step 1. |
| "Please enter valid mobile nos" | The mobile field is empty | Add the number to the contact, customer, lead or the form. |
| "You are not permitted to send SMS" | The user's role is not in Allowed Roles | Add the role in SMS Settings. |
| No **Send SMS** option in the menu | Document is a draft, cancelled or closed, SMS Settings is empty, or the page is a Customer, Lead or Purchase Invoice | Submit the document, fill in SMS Settings, or use SMS Center. |
| Notification does nothing | Not enabled, condition not met, or Receiver By Document Field is empty | Check Enabled and Condition. Open **Error Log** for "Failed to send Notification". |
| SMS text has `&amp;` or `&lt;` in it | ERPNext stored the characters as HTML | Install the app, or use the clean-up in section 6. |
| Same SMS sent twice | The number appears twice in the list (the app sends it once), or two Notifications fire | Remove duplicates; check Notification List. |
| Without the app: sending several numbers stops half way | One request failed. In version 15 the rest of the list is not sent and nothing is written to SMS Log, even for the ones that went out. | Check SpringEdge reports to see who got the SMS before you send again. (The app carries on with the rest and lists the numbers that failed.) |
| Delivery status stays AWAITED-DLR | The phone is off or SpringEdge has no report yet | Press **Refresh delivery status** later. The hourly job stops after 3 days. |

## Limits to know about

- **Without the app, ERPNext cannot see SpringEdge's reply.** It shows no delivery status or refusals. Use the reports on https://web.springedge.com.
- **One request per number.** SpringEdge allows 300 requests a minute per key. Without the app, a list of more than 300 numbers hits that limit and the rest of the list is not sent. The app waits a fifth of a second between numbers and tries once more after a short 429, but send very long lists in batches.
- **No automatic resend.** If a request fails, ERPNext does not try again, and neither does the app, because a lost answer may hide an SMS that was sent.
- **SMS Log counts what was sent to SpringEdge**, not what was delivered. The app's delivery status is the better guide.
- **Promotional SMS** can only be sent between 9 AM and 9 PM (SpringEdge rule). Use a transactional sender for invoices and reminders.
- **Only one SMS gateway** can be set up in ERPNext.
- The app handles Indian mobile numbers only.

## FAQ

**Do I need the app?** No, SMS Settings alone sends SMS. But the app tells you when SpringEdge refuses an SMS, cleans numbers, handles Hindi and shows delivery status, so we recommend it.

**Does this work on Frappe Cloud and self-hosted ERPNext?** Yes. Both only need to reach `web.springedge.com` over HTTPS. The app installs on a self-hosted bench with `bench get-app`, and on Frappe Cloud from GitHub.

**Can I send OTP or login codes?** ERPNext's two-factor login by SMS uses the same SMS Settings (and the app). ERPNext writes the text itself ("Your verification code is ..."), and it must match your approved OTP template. You can change that text in System Settings (OTP SMS Template). Test it with your own account before you switch two-factor on for everyone.

**Can I send WhatsApp?** Not with this setup.

**Can I use `GET` instead of `POST`?** Yes. Untick **Use POST**. We advise against it: the API key and the message then travel in the web address, where proxies and servers may log them. The app always uses POST.

**How do I switch it off?** Clear the SMS Gateway URL in SMS Settings. The Send SMS option disappears, and Notifications with channel SMS stop sending. To remove the app only, uninstall it (step 2); ERPNext then sends as it did before.

**Where do I get help?** Write to contact@springedge.com or visit https://www.springedge.com.
