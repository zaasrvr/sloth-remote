"""Receives support requests from Sloth Remote and forwards them to ntfy.

POST /support/request   {"id": "73138148", "name": "FRONT-DESK-PC"}   (public)
GET  /requests          recent requests (Caddy limits this to the owner's IPs)
"""
import html, json, os, re, sqlite3, threading, time, urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

DB = os.environ.get("DB", "/data/requests.sqlite3")
NTFY = os.environ.get("NTFY_URL", "http://sloth-remote-ntfy")
TOPIC = os.environ["NTFY_TOPIC"]
ALERTS_URL = os.environ["ALERTS_URL"]   # shown on the page, for setting up a phone
TZ = ZoneInfo(os.environ.get("TZ_NAME", "America/Los_Angeles"))
KEEP_DAYS = 30
REPEAT = 120        # the same ID within this many seconds is not alerted again
PER_IP_HOUR = 10
ALL_HOUR = 60
ID_RE = re.compile(r"[A-Za-z0-9_-]{6,16}")
lock = threading.Lock()
db = sqlite3.connect(DB, check_same_thread=False)
db.execute("create table if not exists requests(at real, id text, name text, ip text)")
db.commit()


def pretty(i):
    return re.sub(r"(?<=\d)(?=(\d{3})+$)", " ", i) if i.isdigit() else i


def notify(rid, name):
    body = json.dumps({
        "topic": TOPIC, "title": f"{name} is asking for support",
        "message": f"ID {pretty(rid)}", "tags": ["sos"], "priority": 4,
    }).encode()
    req = urllib.request.Request(NTFY, body, {"Content-Type": "application/json"})
    for attempt in range(3):
        try:
            urllib.request.urlopen(req, timeout=5).close()
            return
        except Exception as e:
            print("ntfy failed:", e, flush=True)
            time.sleep(2)


def record(rid, name, ip):
    """Returns the HTTP status; sends an alert only for a new request."""
    now = time.time()
    with lock:
        n = lambda q, *a: db.execute("select count(*) from requests where at>? " + q, a).fetchone()[0]
        if n("and id=? and ip=?", now - REPEAT, rid, ip):
            return 200
        if n("and ip=?", now - 3600, ip) >= PER_IP_HOUR or n("", now - 3600) >= ALL_HOUR:
            return 429
        db.execute("insert into requests values(?,?,?,?)", (now, rid, name, ip))
        db.execute("delete from requests where at<?", (now - KEEP_DAYS * 86400,))
        db.commit()
    threading.Thread(target=notify, args=(rid, name), daemon=True).start()
    return 200


PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<meta http-equiv="refresh" content="30"><title>Support requests</title><link rel="icon" href="/icon.png"><style>
:root{color-scheme:light dark;--bg:#f5f7f4;--fg:#1c2a20;--mut:#56655a;--card:#fff;--line:#dfe6e0}
@media(prefers-color-scheme:dark){:root{--bg:#121a15;--fg:#e8efe9;--mut:#a3b3a7;--card:#1b2620;--line:#2c3a32}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,"Segoe UI",sans-serif}
main{max-width:44rem;margin:0 auto;padding:2rem 1rem}h1{font-size:1.6rem;margin:0 0 1rem}
.wrap{overflow-x:auto;background:var(--card);border-radius:.7rem}table{border-collapse:collapse;width:100%%}
th,td{text-align:left;padding:.65rem .9rem;border-top:1px solid var(--line);white-space:nowrap}
thead th{border:0;color:var(--mut);font-weight:500}.id{font-weight:600;font-variant-numeric:tabular-nums}
p{color:var(--mut)}code{color:var(--fg);user-select:all}</style></head><body><main><h1>Support requests</h1>
%s<p>Kept for %d days. This page refreshes by itself.</p>
<p>Phone alerts: server <code>%s</code>, topic <code>%s</code>. Keep the topic private.</p>
</main></body></html>"""


def page():
    with lock:
        rows = db.execute("select at,id,name,ip from requests order by at desc limit 200").fetchall()
    if not rows:
        t = "<p>No requests yet.</p>"
    else:
        t = "<div class=wrap><table><thead><tr><th>When<th>Computer<th>ID<th>IP address</thead><tbody>" + "".join(
            "<tr><td>%s<td>%s<td class=id>%s<td>%s" % (
                datetime.fromtimestamp(a, TZ).strftime("%b %-d, %-I:%M %p"),
                html.escape(n), html.escape(pretty(i)), html.escape(p)) for a, i, n, p in rows) + "</tbody></table></div>"
    return (PAGE % (t, KEEP_DAYS, html.escape(ALERTS_URL), html.escape(TOPIC))).encode()


class H(BaseHTTPRequestHandler):
    timeout = 10
    server_version = "sloth"
    sys_version = ""

    def reply(self, code, body=b"", kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Strict-Transport-Security", "max-age=31536000")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/requests":
            return self.reply(200, page(), "text/html; charset=utf-8")
        self.reply(404)

    def do_POST(self):
        self.close_connection = True
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.path != "/support/request" or not 0 < size <= 1024:
                return self.reply(404 if self.path != "/support/request" else 400)
            data = json.loads(self.rfile.read(size))
            rid = str(data["id"]).replace(" ", "")
            name = "".join(c for c in str(data.get("name", "")) if c.isprintable()).strip()[:40] or "A PC"
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.reply(400)
        if not ID_RE.fullmatch(rid):
            return self.reply(400)
        # Caddy sets this header itself and drops any value sent by the client.
        ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[-1].strip()[:45]
        self.reply(record(rid, name, ip), b"{}")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("", 8000), H).serve_forever()
