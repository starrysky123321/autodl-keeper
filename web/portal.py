from common import *
from jobs import launch

ORIGIN = os.getenv("KEEPER_ORIGIN", "").rstrip("/")
from http.server import BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from urllib.parse import parse_qs
import hmac, socketserver, threading, sys

cookie = "__Secure-keeper-v2"
interactive = threading.BoundedSemaphore(1)


def hashed(pw, salt=None):
    return hashlib.scrypt(
        pw.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=67108864
    ).hex()


def issue(c, uid):
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM sessions WHERE expires<=?", (now(),))
    c.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), uid, now() + 43200))
    return token


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def finish_response(self, status=200, obj=None, token=None, html=None):
        body = (
            html.encode()
            if html
            else json.dumps(obj).encode()
            if obj is not None
            else b""
        )
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Type", "text/html; charset=utf-8" if html else "application/json"
        )
        self.send_header("Content-Length", str(len(body)))
        if html:
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
            )
        if token != None:
            self.send_header(
                "Set-Cookie",
                cookie
                + "="
                + token
                + "; Path=/keeper/; HttpOnly; Secure; SameSite=Lax"
                + ("" if token else "; Max-Age=0"),
            )
        self.end_headers()
        if body:
            self.wfile.write(body)

    def session(self):
        try:
            self.token = digest(
                SimpleCookie(self.headers.get("Cookie", ""))[cookie].value
            )
        except Exception:
            self.token = ""
        with db() as c:
            return c.execute(
                "SELECT m.* FROM members m JOIN sessions s USING(uid) WHERE s.token=? AND s.expires>? AND m.blocked=0",
                (self.token, now()),
            ).fetchone()

    def do_GET(self):
        self.path = self.path.partition("?")[0]
        u = self.session()
        send = self.finish_response
        if self.path == "/keeper/":
            page = "register.html" if not u else "member.html"
            html = (ROOT / page).read_text()
            if u and u["uid"] == 1:
                html = html.replace(
                    "/*ADMIN*/", (ROOT / "admin.js").read_text()
                ).replace('id="members" hidden', 'id="members"')
            return send(html=html)
        if not u:
            return send(403)
        if self.path == "/keeper/mine":
            return send(200, snapshot(u))
        if self.path == "/keeper/admin" and u["uid"] == 1:
            with db() as c:
                users = [
                    dict(r)
                    for r in c.execute(
                        "SELECT uid,name,blocked,enabled,account IS NOT NULL AS bound,last,result FROM members WHERE uid>1 ORDER BY uid DESC"
                    )
                ]
                invites = [
                    dict(r)
                    for r in c.execute(
                        "SELECT tag,expires FROM invites WHERE used IS NULL AND expires>? ORDER BY expires DESC",
                        (now(),),
                    )
                ]
            return send(200, dict(users=users, invites=invites))
        return send(403)

    def do_POST(self):
        send = self.finish_response
        if not ORIGIN or self.headers.get("Origin") != ORIGIN:
            return send(403)
        endpoint = self.path
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= 1024:
                return send(400)
            form = dict(
                (k, v[0])
                for k, v in parse_qs(
                    self.rfile.read(size).decode(), max_num_fields=6
                ).items()
            )
        except ValueError:
            return send(400)
        user = form.get("username", "").strip().lower()
        pw = form.get("password", "")
        if endpoint in ("/keeper/signup", "/keeper/signin"):
            if not 1 <= len(pw) <= 128 or "\x00" in pw:
                return send(400)
            with db() as c:
                if endpoint == "/keeper/signup":
                    if not re.fullmatch("[a-z][a-z0-9_-]{2,23}", user) or len(pw) < 12:
                        return send(400)
                    code = digest(form.get("invite", "").strip())
                    if not c.execute(
                        "SELECT 1 FROM invites WHERE code=? AND used IS NULL AND expires>?",
                        (code, now()),
                    ).fetchone():
                        return send(409)
                    salt = os.urandom(16)
                    secret = salt.hex() + ":" + hashed(pw, salt)
                    c.execute("BEGIN IMMEDIATE")
                    if c.execute(
                        "SELECT 1 FROM members WHERE name=?", (user,)
                    ).fetchone():
                        return send(409)
                    if not c.execute(
                        "UPDATE invites SET used=? WHERE code=? AND used IS NULL AND expires>?",
                        (now(), code, now()),
                    ).rowcount:
                        return send(409)
                    uid = c.execute(
                        "INSERT INTO members(name,pw,created) VALUES(?,?,?)",
                        (user, secret, now()),
                    ).lastrowid
                else:
                    u = c.execute(
                        "SELECT * FROM members WHERE name=?", (user,)
                    ).fetchone()
                    salt, key = u["pw"].split(":") if u else ("00" * 16, "00" * 32)
                    valid = hmac.compare_digest(hashed(pw, bytes.fromhex(salt)), key)
                    if not valid or not u or u["blocked"]:
                        return send(401)
                    uid = u["uid"]
                token = issue(c, uid)
            return send(204, token=token)
        u = self.session()
        if endpoint == "/keeper/signout":
            with db() as c:
                c.execute("DELETE FROM sessions WHERE token=?", (self.token,))
            return send(204, token="")
        if not u:
            return send(403)
        uid = u["uid"]
        if uid == 1 and endpoint in (
            "/keeper/invite",
            "/keeper/revoke",
            "/keeper/block",
        ):
            with db() as c:
                if endpoint == "/keeper/invite":
                    code = secrets.token_urlsafe(18)
                    c.execute(
                        "INSERT INTO invites VALUES(?,?,?,NULL)",
                        (digest(code), code[-6:], now() + 7 * 86400),
                    )
                    return send(200, dict(code=code))
                if endpoint == "/keeper/revoke":
                    c.execute(
                        "DELETE FROM invites WHERE tag=? AND used IS NULL",
                        (form.get("tag"),),
                    )
                    return send(204)
                if endpoint == "/keeper/block":
                    k = form.get("id", "")
                    if not re.fullmatch("[0-9]{1,9}", k) or int(k) <= 1:
                        return send(400)
                    if not member(int(k)):
                        return send(404)
                    f = locked(int(k))
                    if not f:
                        return send(409)
                    with f:
                        if pending(int(k)):
                            return send(409)
                        c.execute(
                            "UPDATE members SET blocked=?,enabled=0,agreed=0 WHERE uid=? AND uid>1",
                            (int(form.get("block") == "1"), int(k)),
                        )
                        c.execute("DELETE FROM sessions WHERE uid=?", (int(k),))
                    return send(204)
            return send(403)
        if endpoint in ("/keeper/invite", "/keeper/block", "/keeper/revoke"):
            return send(403)
        f = locked(uid)
        if not f:
            return send(409)
        with f:
            u = member(uid)
            if u["blocked"]:
                return send(403)
            if endpoint == "/keeper/unbind":
                if pending(uid) or form.get("confirm") != "yes":
                    return send(409)
                with db() as c:
                    c.execute("PRAGMA secure_delete=ON")
                    c.execute(
                        "UPDATE members SET enabled=0,agreed=0,account=NULL,secret=NULL,due=0,last=0,result='' WHERE uid=?",
                        (uid,),
                    )
                for name in [
                    "inventory.json",
                    "pending.json",
                    "health.json",
                    "confirmed.log",
                    "verified.log",
                ]:
                    (folder(uid) / name).unlink(missing_ok=True)
                return send(204)
            if endpoint == "/keeper/settings":
                if not u["account"]:
                    return send(409)
                enabled = form.get("enabled") == "1"
                days = form.get("days", "")
                if days not in ("1", "2", "3", "4", "5", "6", "7"):
                    return send(400)
                if enabled and (
                    form.get("terms") != "nocard-010-min001-v1" or u["result"] != "OK"
                ):
                    return send(400)
                with db() as c:
                    c.execute(
                        "UPDATE members SET enabled=?,days=?,agreed=?,due=? WHERE uid=?",
                        (
                            int(enabled),
                            int(days),
                            now() if enabled else 0,
                            now() + 60 if enabled else 0,
                            uid,
                        ),
                    )
                return send(204)
            if endpoint not in ("/keeper/bind", "/keeper/refresh"):
                return send(404)
            if not interactive.acquire(False):
                return send(409)
            try:
                if endpoint == "/keeper/refresh":
                    if not u["account"]:
                        return send(409)
                    if now() - u["last"] < 60:
                        return send(429)
                    launch(uid, "check", f)
                    return send(200, snapshot(member(uid)))
                if u["account"] and u["result"] not in (
                    "LOGIN_REQUIRED",
                    "CHECK_FAILED",
                ):
                    return send(409)
                name = u["account"] or form.get("account", "").strip()
                if not re.fullmatch(r"[\w.\-\u4e00-\u9fff ]{2,48}", name):
                    return send(400)
                with db() as c:
                    if c.execute(
                        "SELECT 1 FROM members WHERE account=? AND uid!=?", (name, uid)
                    ).fetchone():
                        return send(409)
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                launch(uid, "bind", f, self.connection, name)
            finally:
                interactive.release()


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 32


if __name__ == "__main__":
    init()
    if not member(1):
        raise SystemExit("Run python web/create_admin.py first")
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(:[0-9]+)?", ORIGIN):
        raise SystemExit("Set KEEPER_ORIGIN to your HTTPS origin without /keeper/")
    with Server(("127.0.0.1", 18762), Handler) as s:
        s.serve_forever()
