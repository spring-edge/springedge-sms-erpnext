"""Unit tests for the parts that need no database: numbers, text, replies, the HTTP call."""
import unittest
from unittest import mock

import requests

from springedge_sms import gateway as gw

ERRORS = [
    "Invalid Input Data", "Invalid API Key", "Invalid Sender ID", "Invalid Template Match", "Invalid Mobile Numbers",
    "Insufficent Funds", "Insufficient Credits", "Promo Time Exceeded.", "Invalid Label", "Invalid callback URL",
    "Invalid Credentials or Inactive Account", "Account Inactive",
]


class TestNumbers(unittest.TestCase):
    def test_accepted_forms(self):
        for raw in ["98765 43210", "9876543210", "09876543210", "+91 98765 43210", "+91-98765-43210", "919876543210",
                    "0091 9876543210", "(98765) 43210", " 98765-43210 ", "098765 43210", 9876543210]:
            self.assertEqual(gw.normalize_number(raw), ("919876543210", None), raw)

    def test_rejected(self):
        for raw in [None, "", "  ", "abc", "12345", "5876543210", "98765432", "98765432101", "+1 415 555 2671", "91987654321"]:
            number, why = gw.normalize_number(raw)
            self.assertIsNone(number, raw)
            self.assertTrue(why)

    def test_first_digit_6_to_9(self):
        self.assertEqual(gw.normalize_number("6123456789")[0], "916123456789")
        self.assertIsNone(gw.normalize_number("5123456789")[0])


class TestText(unittest.TestCase):
    def test_entities_undone(self):
        self.assertEqual(gw.clean_message("Tom &amp; Jerry &lt;Rs 500&gt; it&#39;s &quot;ok&quot; &#x27;x&#x27;"), "Tom & Jerry <Rs 500> it's \"ok\" 'x'")

    def test_single_pass(self):
        self.assertEqual(gw.clean_message("&amp;lt;"), "&lt;")
        self.assertEqual(gw.clean_message("&amp;amp;"), "&amp;")

    def test_other_text_untouched(self):
        self.assertEqual(gw.clean_message("A & B < C &copy; &nbsp;"), "A & B < C &copy; &nbsp;")
        self.assertEqual(gw.clean_message(None), "")
        self.assertEqual(gw.clean_message(b"caf\xc3\xa9"), "café")

    def test_unicode_detection(self):
        for text in ["नमस्ते", "Rs ₹ 5", "emoji \U0001F600", "tab\there", "back`tick"]:
            self.assertTrue(gw.needs_unicode(text), text)
        for text in ["Hello, This is a test.", "it's \"ok\" <x> & y\r\nline", "{a} [b] ~ | ^ \\ € £ ¥ é ù ñ ü Ä Ö", "100% @ $5 #1 _x_ !?"]:
            self.assertFalse(gw.needs_unicode(text), text)


class TestUrls(unittest.TestCase):
    def test_hosts(self):
        self.assertTrue(gw.is_springedge_url("https://web.springedge.com/api/web/send"))
        self.assertTrue(gw.is_springedge_url("HTTPS://WEB.SPRINGEDGE.COM/api/web/send?x=1"))
        self.assertFalse(gw.is_springedge_url("https://api.msg91.com/api/v2/sendsms"))
        self.assertFalse(gw.is_springedge_url("https://web.springedge.com.evil.example/x"))
        self.assertFalse(gw.is_springedge_url(""))
        self.assertFalse(gw.is_springedge_url(None))
        self.assertTrue(gw.is_springedge_url("http://standin:8080/api/web/send", ["standin"]))

    def test_status_url(self):
        self.assertEqual(gw.status_url("https://web.springedge.com/api/web/send"), "https://web.springedge.com/api/status/message")
        self.assertEqual(gw.status_url("https://web.springedge.com/api/web/send/"), "https://web.springedge.com/api/status/message")
        self.assertEqual(gw.status_url("http://standin:8080/custom"), "http://standin:8080/api/status/message")


class TestReplies(unittest.TestCase):
    def test_success(self):
        r = gw.parse_send_reply(200, '{"groupID":10,"MessageIDs":"133967398-1","status":"AWAITED-DLR"}')
        self.assertEqual((r.kind, r.message_id, r.group_id, r.status), (gw.ACCEPTED, "133967398-1", "10", "AWAITED-DLR"))

    def test_success_with_list_of_ids(self):
        self.assertEqual(gw.parse_send_reply(200, '{"MessageIDs":["1-1","1-2"]}').message_id, "1-1,1-2")

    def test_every_error_text_is_refused(self):
        for e in ERRORS:
            for body in ('{"error": "%s"}' % e, '"%s"' % e, e):
                r = gw.parse_send_reply(200, body)
                self.assertEqual(r.kind, gw.REFUSED, (e, body))
                self.assertEqual(r.error, e)

    def test_http_403_error(self):
        self.assertEqual(gw.parse_send_reply(403, '{"error":"Promo Time Exceeded."}').kind, gw.REFUSED)

    def test_fatal_errors(self):
        for e in ["Invalid Template Match", "Invalid Sender ID", "Invalid API Key", "Invalid Credentials or Inactive Account",
                  "Insufficent Funds", "Insufficient Credits", "Account Inactive", "Promo Time Exceeded."]:
            self.assertTrue(gw.parse_send_reply(200, '{"error":"%s"}' % e).fatal, e)
        for e in ["Invalid Mobile Numbers", "Invalid Input Data", "Invalid Label"]:
            self.assertFalse(gw.parse_send_reply(200, '{"error":"%s"}' % e).fatal, e)

    def test_error_wins_over_ids(self):
        self.assertEqual(gw.parse_send_reply(200, '{"error":"Invalid Sender ID","MessageIDs":"1"}').kind, gw.REFUSED)

    def test_unknown(self):
        for status, body in [(200, ""), (200, "<html>oops</html>"), (200, "{}"), (200, "[]"), (200, "x" * 500), (500, "boom"), (502, "<html>"), (503, '{"error":"x"}')]:
            self.assertEqual(gw.parse_send_reply(status, body).kind, gw.UNKNOWN, (status, body))

    def test_429_is_not_sent(self):
        self.assertEqual(gw.parse_send_reply(429, '{"error":"Too many requests"}').kind, gw.NOT_SENT)
        self.assertEqual(gw.parse_send_reply(429, "").kind, gw.NOT_SENT)

    def test_other_4xx(self):
        self.assertEqual(gw.parse_send_reply(404, "<html>nope</html>").kind, gw.REFUSED)

    def test_status_replies(self):
        self.assertEqual(gw.parse_status_reply(200, '{"id":"1-1","Recipient":"919876543210","status":"DELIVRD","UpdatedTime":"2026-12-14 16:29:06"}'),
                         ("DELIVRD", "2026-12-14 16:29:06", ""))
        self.assertEqual(gw.parse_status_reply(200, '[{"id":"x","status":"FAILED"},{"id":"1-1","status":"DELIVRD"}]', "1-1")[0], "DELIVRD")
        self.assertEqual(gw.parse_status_reply(200, '{"error":"Invalid Credentials or Inactive Account"}')[2], "Invalid Credentials or Inactive Account")
        self.assertEqual(gw.parse_status_reply(200, "not json")[0], "")


class FakeResponse:
    def __init__(self, status, text="", headers=None):
        self.status_code, self.text, self.headers = status, text, headers or {}


class FakeSession:
    def __init__(self, *items):
        self.items, self.calls = list(items), 0

    def post(self, *a, **k):
        self.calls += 1
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class TestPost(unittest.TestCase):
    def test_429_retried_once_when_retry_after_small(self):
        sleeps = []
        s = FakeSession(FakeResponse(429, "", {"Retry-After": "2"}), FakeResponse(200, "{}"))
        status, body, _h = gw.post("http://x", {}, sleep=sleeps.append, session=s)
        self.assertEqual((status, s.calls, sleeps), (200, 2, [2.0]))

    def test_429_not_retried_when_retry_after_large(self):
        s = FakeSession(FakeResponse(429, "", {"Retry-After": "6"}))
        self.assertEqual(gw.post("http://x", {}, sleep=lambda x: None, session=s)[0], 429)
        self.assertEqual(s.calls, 1)

    def test_429_without_retry_after_is_not_retried(self):
        s = FakeSession(FakeResponse(429))
        gw.post("http://x", {}, sleep=lambda x: None, session=s)
        self.assertEqual(s.calls, 1)

    def test_429_only_one_retry(self):
        s = FakeSession(FakeResponse(429, "", {"Retry-After": "1"}), FakeResponse(429, "", {"Retry-After": "1"}), FakeResponse(200))
        self.assertEqual(gw.post("http://x", {}, sleep=lambda x: None, session=s)[0], 429)
        self.assertEqual(s.calls, 2)

    def test_timeouts_and_resets_are_lost_never_retried(self):
        for exc in (requests.exceptions.ReadTimeout(), requests.exceptions.ConnectionError(OSError("reset"))):
            s = FakeSession(exc, FakeResponse(200, "{}"))
            with self.assertRaises(gw.Lost):
                gw.post("http://x", {}, session=s)
            self.assertEqual(s.calls, 1)

    def test_connect_failures_are_not_sent(self):
        s = FakeSession(requests.exceptions.ConnectTimeout())
        with self.assertRaises(gw.NotSent):
            gw.post("http://x", {}, session=s)

    def test_error_texts_never_contain_the_key(self):
        s = FakeSession(requests.exceptions.ReadTimeout("HTTPSConnectionPool(host='x'): Read timed out. apikey=SECRET"))
        with self.assertRaises(gw.Lost) as cm:
            gw.post("http://x", {"apikey": "SECRET"}, session=s)
        self.assertNotIn("SECRET", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
