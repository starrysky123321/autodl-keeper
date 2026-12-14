import tempfile, os, sys, threading, socket, http.client, urllib.parse, time, subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory() as td:
    os.environ["KEEPER_STATE"] = td
    os.environ["KEEPER_ORIGIN"] = "https://example.org"
    from portal import *

    init()
    sock = ("127.0.0.1", 0)
    srv = Server(sock, Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def req(path, cookie="", args=None, origin="https://example.org"):
        c = http.client.HTTPConnection(*srv.server_address, timeout=10)
        c.request(
            "POST" if args != None else "GET",
            path,
            urllib.parse.urlencode(args) if args != None else None,
            {
                "Cookie": cookie,
                "Origin": origin,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        return c, c.getresponse()

    def call(path, cookie="", args=None, expect=200):
        c, r = req(path, cookie, args)
        assert r.status == expect, (path, r.status, expect)
        body = r.read()
        c.close()
        if r.getheader("Set-Cookie"):
            return r.getheader("Set-Cookie").split(";")[0]
        return json.loads(body) if body else None

    with db() as c:
        c.execute(
            "INSERT INTO members(uid,name,pw,created) VALUES(1,'admin','00:00',0)"
        )
        admin = cookie + "=" + issue(c, 1)

    def invite():
        return call("/keeper/invite", admin, {})["code"]

    a = invite()
    b = invite()
    z = invite()
    call("/keeper/revoke", admin, {"tag": z[-6:]}, 204)

    def signup(user, code, status=204):
        return call(
            "/keeper/signup",
            "",
            dict(username=user, password="example-valid-pw", invite=code),
            status,
        )

    signup("unused", z, 409)
    A = signup("user_a", a)
    signup("double", a, 409)
    B = signup("user_b", b)
    call(
        "/keeper/signin", "", dict(username="user_a", password="example-valid-pw"), 204
    )
    assert len(call("/keeper/admin", admin)["users"]) == 2
    for item in (A, B):
        call("/keeper/admin", item, expect=403)
        call("/keeper/invite", item, {}, 403)
        assert not call("/keeper/mine", item)["enabled"]
        call("/keeper/settings", item, dict(enabled="1", days=4), 409)
        call("/keeper/block", item, dict(id=1, block=1), 403)
    print("invite, account and access tests OK", flush=True)
    for uid in [2, 3]:
        secret = encrypt(uid, {"cookies": [], "origins": []})
        assert decrypt(uid, secret)["cookies"] == []
        try:
            decrypt(5, secret)
            assert False
        except AssertionError:
            raise
        except Exception:
            pass
        with db() as cx:
            cx.execute(
                "UPDATE members SET account=?,secret=?,result='OK' WHERE uid=?",
                ("test" + str(uid), secret, uid),
            )
        d = folder(uid)
        (d / "inventory.json").write_text(
            json.dumps(
                {
                    "items": {
                        str(uid): dict(
                            label="User" + str(uid),
                            ends=now() + 10000,
                            retiring=False,
                            state="已关机",
                            gpu="Demo",
                        )
                    },
                    "asof": now(),
                }
            )
        )
    assert list(call("/keeper/mine", A)["items"]) == ["2"]
    assert list(call("/keeper/mine", B)["items"]) == ["3"]
    call("/keeper/settings", A, dict(enabled=1, days=4), 400)
    call(
        "/keeper/settings",
        A,
        dict(enabled=1, days=4, terms="nocard-010-min001-v1"),
        204,
    )
    assert member(2)["enabled"] and not member(3)["enabled"]
    call("/keeper/settings", A, dict(enabled=0, days=4), 204)
    call("/keeper/block", admin, dict(id=2, block=1), 204)
    call("/keeper/mine", A, expect=403)
    call("/keeper/unbind", B, dict(confirm="yes"), 204)
    assert not member(3)["secret"] and not call("/keeper/mine", B)["items"]
    print("isolation, consent, disable, unbind OK", flush=True)
    srv.shutdown()
    srv.server_close()
    with sync_playwright() as w:
        browser = w.chromium.launch(executable_path=os.getenv("TEST_CHROMIUM"))
        p = browser.new_page()
        errors = []
        p.on("pageerror", lambda err: errors.append(str(err)))
        p.set_default_timeout(3000)
        me = member(2)

        def mock(route):
            path = route.request.url.split("/")[-1]
            if not path:
                route.fulfill(path=str(ROOT / "member.html"))
            elif path == "mine":
                route.fulfill(json=snapshot(me))
            else:
                route.fulfill(status=404)

        p.route("**/*", mock)
        p.goto("https://example.org/keeper/")
        p.wait_for_selector("tr[data-key]")
        p.click("#control")
        p.click("#enable")
        assert "确认" in p.inner_text("#managerError")
        assert not errors, errors
        print("dashboard OK")
