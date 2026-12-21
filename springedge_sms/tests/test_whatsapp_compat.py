"""frappe_whatsapp number clean-up (no database needed). Uses stand-in modules shaped like frappe_whatsapp's."""
import sys
import types
import unittest

from springedge_sms import whatsapp_compat as wc


def _fake_frappe_whatsapp():
    names = ["frappe_whatsapp", "frappe_whatsapp.utils", "frappe_whatsapp.frappe_whatsapp", "frappe_whatsapp.frappe_whatsapp.doctype",
             "frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_message",
             "frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_message.whatsapp_message",
             "frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_profiles",
             "frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_profiles.whatsapp_profiles",
             "frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_notification",
             "frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_notification.whatsapp_notification"]
    mods = {n: types.ModuleType(n) for n in names}
    strip = lambda n: n[1:] if n.startswith("+") else n  # noqa: E731 - same as frappe_whatsapp
    mods["frappe_whatsapp.utils"].format_number = strip
    msg = mods["frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_message.whatsapp_message"]
    msg.format_number = strip
    msg.WhatsAppMessage = type("WhatsAppMessage", (), {"format_number": lambda self, n: strip(n), "notify": lambda self, data: data})
    mods["frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_profiles.whatsapp_profiles"].format_number = strip
    notif = mods["frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_notification.whatsapp_notification"]
    notif.WhatsAppNotification = type("WhatsAppNotification", (), {"format_number": lambda self, n: strip(n),
                                                                    "notify": lambda self, data, doc_data=None: data})
    return mods


class TestCompat(unittest.TestCase):
    def test_clean_number(self):
        for raw, want in [("+91 98765 43210", "919876543210"), ("098765 43210", "919876543210"), ("9876543210", "919876543210"),
                          ("919876543210", "919876543210"), ("+65 9123 4567", "+6591234567"), ("+1 (415) 555-0100", "+14155550100"),
                          ("abc", "abc"), ("+12", "12"), (None, None)]:
            self.assertEqual(wc.clean_number(raw), want, raw)

    def test_absent_app_does_nothing(self):
        saved = {k: v for k, v in sys.modules.items() if k.startswith("frappe_whatsapp")}
        for k in saved:
            del sys.modules[k]
        sys.modules["frappe_whatsapp"] = None  # makes every import of it fail, as when the app is not installed
        try:
            self.assertEqual(wc.apply(), 0)
        finally:
            del sys.modules["frappe_whatsapp"]
            sys.modules.update(saved)

    def test_patches_every_place_once_and_removes(self):
        mods = _fake_frappe_whatsapp()
        saved = {k: sys.modules.get(k) for k in mods}
        sys.modules.update(mods)
        try:
            self.assertEqual(wc.apply(), 7)
            self.assertEqual(wc.apply(), 0)  # second call changes nothing
            msg = mods["frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_message.whatsapp_message"]
            notif = mods["frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_notification.whatsapp_notification"]
            self.assertEqual(mods["frappe_whatsapp.utils"].format_number("+91 98765 43210"), "919876543210")
            self.assertEqual(msg.format_number("098765 43210"), "919876543210")
            self.assertEqual(msg.WhatsAppMessage().format_number("98765-43210"), "919876543210")
            self.assertEqual(notif.WhatsAppNotification().format_number("+91 98765 43210"), "919876543210")
            link = "http://erp.example.com/api/method/frappe.utils.print_format.download_pdf?doctype=Sales Invoice&name=ACC-1&key=ab"
            sent = notif.WhatsAppNotification().notify({"template": {"components": [
                {"type": "header", "parameters": [{"type": "document", "document": {"link": link, "filename": "ACC-1.pdf"}}]}]}})
            self.assertEqual(sent["template"]["components"][0]["parameters"][0]["document"]["link"],
                             link.replace("Sales Invoice", "Sales%20Invoice"))
            already = "https://x.example/a%20b.pdf?x=1&y=2"
            self.assertEqual(wc.safe_link(already), already)
            sent = msg.WhatsAppMessage().notify({"type": "image", "image": {"link": "https://x.example/my photo.jpg"}})
            self.assertEqual(sent["image"]["link"], "https://x.example/my%20photo.jpg")
            wc.remove()
            self.assertEqual(notif.WhatsAppNotification().format_number("+91 98765 43210"), "91 98765 43210")
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v


if __name__ == "__main__":
    unittest.main()
