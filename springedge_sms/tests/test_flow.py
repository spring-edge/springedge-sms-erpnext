"""Integration tests: the real send flow against a tiny SpringEdge stub running inside the test process.

Run with:  bench --site <site> run-tests --app springedge_sms     (needs `bench set-config allow_tests true`)
Nothing leaves the machine: the stub listens on 127.0.0.1 and is added to the allowed hosts for the test.
"""
import json
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import frappe

try:                                   # Frappe v16
    from frappe.tests import IntegrationTestCase as _Base
except ImportError:                    # Frappe v15
    from frappe.tests.utils import FrappeTestCase as _Base

from springedge_sms import api, sms
from springedge_sms import gateway as gw

DT = "SpringEdge SMS Message"


class Stub:
    """Answers like SpringEdge. `script` is a list of (status, body, headers); the last entry repeats."""

    def __init__(self):
        self.requests, self.script = [], [(200, '{"groupID":1,"MessageIDs":"%s-1","status":"AWAITED-DLR"}', {})]
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                fields = {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode("utf-8")).items()}
                outer.requests.append({"path": self.path, "fields": fields})
                i = min(len(outer.requests) - 1, len(outer.script) - 1)
                status, body, headers = outer.script[i]
                if self.path.endswith("/status/message"):
                    status, body, headers = 200, json.dumps({"id": fields.get("messageid"), "Recipient": "919876543210", "status": outer.status, "UpdatedTime": "2026-12-14 16:29:06"}), {}
                if "%s" in body:
                    body = body % len(outer.requests)
                data = body.encode()
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.status = "DELIVRD"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/api/web/send"

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


class TestFlow(_Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.stub = Stub()
        s = frappe.get_single("SMS Settings")          # remembered, and put back after every test (the hourly job commits)
        cls.saved = {
            "url": s.sms_gateway_url, "message": s.message_parameter, "receiver": s.receiver_parameter, "post": s.use_post,
            "rows": [{"parameter": r.parameter, "value": r.value, "header": r.header} for r in s.get("parameters") or []],
        }

    @classmethod
    def tearDownClass(cls):
        cls.stub.stop()
        super().tearDownClass()

    def restore_settings(self):
        s = frappe.get_single("SMS Settings")
        s.sms_gateway_url, s.message_parameter, s.receiver_parameter, s.use_post = self.saved["url"], self.saved["message"], self.saved["receiver"], self.saved["post"]
        s.set("parameters", [])
        for r in self.saved["rows"]:
            s.append("parameters", r)
        s.save(ignore_permissions=True)

    def setUp(self):
        self.stub.requests.clear()
        self.stub.script = [(200, '{"groupID":1,"MessageIDs":"%s-1","status":"AWAITED-DLR"}', {})]
        frappe.local.conf["springedge_sms_hosts"] = ["127.0.0.1"]
        frappe.local.conf["springedge_sms_min_interval"] = 0
        self.before = set(frappe.get_all(DT, pluck="name"))      # rows that were there before the test are never touched
        s = frappe.get_single("SMS Settings")
        s.sms_gateway_url, s.message_parameter, s.receiver_parameter, s.use_post = self.stub.url, "message", "to", 1
        s.set("parameters", [])
        for k, v in (("apikey", "UNIT-TEST-KEY"), ("sender", "SEDEMO")):
            s.append("parameters", {"parameter": k, "value": v})
        s.save(ignore_permissions=True)
        frappe.local.message_log = []

    def tearDown(self):
        frappe.local.conf.pop("springedge_sms_hosts", None)
        frappe.local.conf.pop("springedge_sms_min_interval", None)
        frappe.db.rollback()
        for name in set(frappe.get_all(DT, pluck="name")) - self.before:
            frappe.delete_doc(DT, name, force=True, ignore_permissions=True)
        self.restore_settings()
        frappe.db.commit()

    def rows(self):
        rows = frappe.get_all(DT, fields=["name", "recipient", "send_result", "delivery_status", "message_id", "error", "message"], order_by="creation asc, name asc")
        return [r for r in rows if r.name not in self.before]

    def red(self):
        return " ".join(m.get("message", "") for m in map(lambda x: json.loads(x) if isinstance(x, str) else x, frappe.local.message_log) if m.get("indicator") == "red")

    def test_success(self):
        out = sms.deliver(["98765 43210"], "Hello", cfg=sms.get_config())
        self.assertEqual(out["accepted"], ["919876543210"])
        self.assertEqual(self.stub.requests[0]["fields"]["to"], "919876543210")
        self.assertEqual(self.stub.requests[0]["fields"]["format"], "json")
        self.assertEqual(self.stub.requests[0]["fields"]["apikey"], "UNIT-TEST-KEY")
        row = self.rows()[0]
        self.assertEqual((row.send_result, row.delivery_status), ("Accepted", "AWAITED-DLR"))
        self.assertTrue(row.message_id)
        self.assertFalse(self.red())

    def test_every_error_is_refused_and_logged(self):
        for e in ["Invalid Template Match", "Invalid API Key", "Invalid Sender ID", "Invalid Credentials or Inactive Account", "Insufficent Funds",
                  "Promo Time Exceeded.", "Invalid Mobile Numbers", "Invalid Input Data", "Invalid Label", "Invalid callback URL"]:
            self.before = set(frappe.get_all(DT, pluck="name"))
            frappe.local.message_log = []
            self.stub.requests.clear()
            self.stub.script = [(200, json.dumps({"error": e}), {})]
            out = sms.deliver(["9876543210"], "x", cfg=sms.get_config())
            self.assertEqual(out["accepted"], [], e)
            self.assertEqual(self.rows()[0].send_result, "Refused", e)
            self.assertIn(e.rstrip("."), self.red(), e)
            self.assertTrue(frappe.db.exists("Error Log", {"method": ["like", f"%{e[:20]}%"]}), e)

    def test_partial_list(self):
        self.stub.script = [(200, '{"MessageIDs":"1-1"}', {}), (200, '{"error":"Invalid Mobile Numbers"}', {}), (200, '{"MessageIDs":"3-1"}', {})]
        out = sms.deliver(["9876500001", "9876500002", "9876500003"], "x", cfg=sms.get_config())
        self.assertEqual(out["accepted"], ["919876500001", "919876500003"])
        self.assertEqual([r.send_result for r in self.rows()], ["Accepted", "Refused", "Accepted"])
        self.assertIn("919876500002", self.red())
        self.assertNotIn("919876500001", self.red())

    def test_fatal_error_stops_the_list(self):
        self.stub.script = [(200, '{"error":"Invalid Template Match"}', {})]
        sms.deliver(["9876500001", "9876500002"], "x", cfg=sms.get_config())
        self.assertEqual(len(self.stub.requests), 1)
        self.assertEqual([r.send_result for r in self.rows()], ["Refused", "Not sent"])

    def test_invalid_and_duplicate_numbers(self):
        out = sms.deliver(["12345", "98765 43210", "+91 98765 43210"], "x", cfg=sms.get_config())
        self.assertEqual(len(self.stub.requests), 1)
        self.assertEqual(sorted(r.send_result for r in self.rows()), ["Accepted", "Duplicate", "Invalid number"])
        self.assertIn("12345", self.red())
        self.assertEqual(out["accepted"], ["919876543210"])

    def test_text_cleaning(self):
        sms.deliver(["9876543210"], "A &amp; B &lt;1&gt;", cfg=sms.get_config())
        self.assertEqual(self.stub.requests[0]["fields"]["message"], "A & B <1>")
        self.assertNotIn("unicode", self.stub.requests[0]["fields"])
        sms.deliver(["9876543211"], "नमस्ते", cfg=sms.get_config())
        self.assertEqual(self.stub.requests[1]["fields"]["unicode"], "1")

    def test_429_retry_and_no_resend(self):
        self.stub.script = [(429, "", {"Retry-After": "1"}), (200, '{"MessageIDs":"1-1"}', {})]
        sms.deliver(["9876543210"], "x", cfg=sms.get_config())
        self.assertEqual(len(self.stub.requests), 2)
        self.assertEqual(self.rows()[-1].send_result, "Accepted")
        self.before = set(frappe.get_all(DT, pluck="name"))
        self.stub.requests.clear()
        self.stub.script = [(429, "", {"Retry-After": "30"})]
        sms.deliver(["9876543210"], "x", cfg=sms.get_config())
        self.assertEqual(len(self.stub.requests), 1)
        self.assertEqual(self.rows()[0].send_result, "Not sent")

    def test_http_500_is_unknown_and_not_resent(self):
        self.stub.script = [(500, "boom", {})]
        before = frappe.db.count("SMS Log") if frappe.db.exists("DocType", "SMS Log") else 0
        sms.deliver(["9876543210"], "x", cfg=sms.get_config())
        self.assertEqual(len(self.stub.requests), 1)
        self.assertEqual(self.rows()[0].send_result, "Unknown")
        if frappe.db.exists("DocType", "SMS Log"):
            self.assertEqual(frappe.db.count("SMS Log"), before)

    def test_status_refresh(self):
        sms.deliver(["9876543210"], "x", cfg=sms.get_config())
        name = self.rows()[0].name
        self.stub.requests.clear()
        api._refresh(frappe.get_doc(DT, name), sms.get_config())
        fields = self.stub.requests[0]["fields"]
        self.assertEqual(set(fields), {"apikey", "messageid", "format"})
        self.assertTrue(self.stub.requests[0]["path"].endswith("/api/status/message"))
        self.assertEqual(frappe.db.get_value(DT, name, "delivery_status"), "DELIVRD")

    def test_hourly_job_only_touches_fresh_pending_rows(self):
        for i in range(3):
            sms.deliver([f"987654321{i}"], "x", cfg=sms.get_config())
        names = [r.name for r in self.rows()]
        frappe.db.sql(f"update `tab{DT}` set delivery_status = 'DELIVRD' where delivery_status = 'AWAITED-DLR' and name in %s", [tuple(self.before)] if self.before else [("",)])
        frappe.db.set_value(DT, names[1], "creation", frappe.utils.add_days(frappe.utils.now_datetime(), -4))
        frappe.db.set_value(DT, names[2], "delivery_status", "DELIVRD")
        self.stub.requests.clear()
        with mock.patch.object(frappe.db, "commit"):        # the job commits per row; keep the test inside its transaction
            self.assertEqual(api.refresh_pending(), 1)
        self.assertEqual(len(self.stub.requests), 1)
        self.assertEqual(frappe.db.get_value(DT, names[0], "delivery_status"), "DELIVRD")
        self.assertEqual(frappe.db.get_value(DT, names[1], "delivery_status"), "AWAITED-DLR")

    def test_other_gateway_is_left_alone(self):
        s = frappe.get_single("SMS Settings")
        s.sms_gateway_url = "https://api.msg91.com/api/v2/sendsms"
        s.save(ignore_permissions=True)
        self.assertIsNone(sms.get_config())
        self.assertFalse(sms.is_active())

    def test_key_never_stored(self):
        self.stub.script = [(200, '{"error":"Invalid API Key"}', {})]
        sms.deliver(["9876543210"], "x", cfg=sms.get_config())
        blob = json.dumps(self.rows(), default=str) + json.dumps(frappe.get_all(DT, fields=["gateway_reply", "error", "message"]), default=str)
        blob += json.dumps(frappe.get_all("Error Log", fields=["method", "error"], limit=50, order_by="creation desc"), default=str)
        self.assertNotIn("UNIT-TEST-KEY", blob)


if __name__ == "__main__":
    unittest.main()
