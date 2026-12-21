app_name = "springedge_sms"
app_title = "SpringEdge SMS"
app_publisher = "Spring Edge"
app_description = "Send ERPNext SMS through SpringEdge and read SpringEdge's reply: real errors, delivery status, clean numbers."
app_email = "contact@springedge.com"
app_license = "MIT"
required_apps = ["frappe"]

# Frappe/ERPNext v16: the core calls these hooks. Our functions hand every call that is not for SpringEdge back
# to the normal ERPNext code. On v15 the hooks are ignored.
send_sms = ["springedge_sms.sms.send_sms_hook"]
send_token_via_sms = ["springedge_sms.sms.send_token_hook"]

# Frappe/ERPNext v15: no hooks exist, so a small patch is applied once per process (does nothing on v16).
# Clean phone numbers for the community frappe_whatsapp app when it is installed (does nothing otherwise).
before_request = ["springedge_sms.sms.apply_patches", "springedge_sms.whatsapp_compat.apply"]
before_job = ["springedge_sms.sms.apply_patches", "springedge_sms.whatsapp_compat.apply"]

after_install = "springedge_sms.install.after_install"
before_uninstall = "springedge_sms.install.before_uninstall"

scheduler_events = {"hourly": ["springedge_sms.tasks.hourly"]}
