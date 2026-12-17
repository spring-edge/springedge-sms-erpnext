# Security

Please report security problems privately to **contact@springedge.com**, not in a public issue. We reply within a few working days.

How the app handles your SpringEdge API key:

- The key stays in ERPNext's **SMS Settings**; the app reads it from there and keeps no copy.
- Requests are always sent as POST over HTTPS, so the key never appears in a URL or web server log.
- The key is never written to SpringEdge SMS Message rows, SMS Log, Error Log or error messages (covered by the tests).
