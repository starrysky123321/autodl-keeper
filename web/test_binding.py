import tempfile, os, sys, threading, socket, json
from pathlib import Path

with tempfile.TemporaryDirectory() as td:
    os.environ["KEEPER_STATE"] = td
    from common import *
    import runner
    from playwright.sync_api import Browser

    orig = Browser.new_context

    def mock(self, **opts):
        ctx = orig(self, **opts)

        def route(r):
            if r.request.url.endswith("/login"):
                body = '<a href="/wx-login">微信登录</a>'
            elif r.request.url.endswith("/wx-login"):
                body = """<div class="img"><img width="180" height="180" src="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="></div><script>setTimeout(()=>{localStorage.setItem('demo','verified');location.href='/console/instance/list'},1300)</script>"""
            else:
                body = """<script>if(!localStorage.getItem("demo"))location.replace("/login")</script><div style="position:absolute;right:12px;top:0">DemoAlpha</div><span>容器实例</span><table><tr><td>演示机<br>1234567890-12345678</td><td>已关机 正常 按量计费 1天后释放</td></tr></table>共 1 条"""
            r.fulfill(body="<meta charset=utf-8>" + body, content_type="text/html")

        ctx.route("**/*", route)
        return ctx

    Browser.new_context = mock
    init()
    with db() as c:
        c.execute("insert into members(uid,name,created) values(2,'demo',0)")
    a, b = socket.socketpair()
    runner.run(2, "bind", a, "DemoAlpha")
    a.close()
    print([json.loads(l)["state"] for l in b.makefile("rb")])
    u = member(2)
    assert u["account"] == "DemoAlpha" and u["secret"] and not u["enabled"]
    assert b"verified" not in u["secret"]
    assert "1234567890-12345678" in snapshot(u)["items"]
    assert runner.run(2, "run") == "DENIED"
    print("verified binding, encrypted persistence and payment guard")
    os.chdir(ROOT)
    with db() as c:
        c.execute("update members set enabled=1,agreed=1,due=1 where uid=2")
    assert runner.run(2, "check") == "OK"
    print("restored independent session and read-only sync OK")
    os.chdir(ROOT)
