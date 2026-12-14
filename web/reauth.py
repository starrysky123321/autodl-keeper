import time, select, json, base64
from urllib.parse import urlsplit


def login(conn, page, url, account, verify):
    def send(state, png=None):
        data = {"state": state}
        if png:
            data["image"] = base64.b64encode(png).decode()
        conn.sendall(json.dumps(data).encode() + b"\n")

    def path():
        u = urlsplit(page.url)
        if u.scheme != "https" or u.netloc != "www.autodl.com":
            return ""
        return u.path.rstrip("/") or "/"

    qr = False
    redirected = False
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=18000)
        end = time.monotonic() + 150
        while time.monotonic() < end:
            if select.select([conn], [], [], 0)[0]:
                return
            here = path()
            if here == "/login" and not qr:
                btn = page.get_by_text("微信登录", exact=True)
                if btn.is_visible():
                    btn.click(timeout=4000)
            elif here == "/wx-login" and not qr:
                img = page.locator(".img img:visible").first
                img.wait_for(timeout=10000)
                img.evaluate("(el)=>el.decode()", timeout=5000)
                png = img.screenshot(timeout=4000)
                if path() != "/wx-login":
                    continue
                send("scan", png)
                qr = True
                end = time.monotonic() + 150
            elif here and here not in ("/login", "/wx-login"):
                if page.get_by_text(account, exact=True).first.is_visible():
                    send("checking")
                    send("done" if verify() == b"OK" else "failed")
                    return
                if (
                    qr
                    and here.startswith("/console")
                    and page.get_by_text("容器实例", exact=True).count()
                ):
                    page.wait_for_timeout(2000)
                    if not page.get_by_text(account, exact=True).first.is_visible():
                        send("wrong")
                        return
                if qr and not redirected and not here.startswith("/console"):
                    redirected = True
                    page.wait_for_timeout(1800)
                    page.goto(url, wait_until="domcontentloaded", timeout=15000)
            if not qr and end - time.monotonic() < 125:
                break
            page.wait_for_timeout(700)
        send("timeout" if qr else "failed")
    except Exception:
        try:
            send("failed")
        except OSError:
            pass
    finally:
        if path() == "/wx-login":
            try:
                page.goto("about:blank", timeout=3000)
            except Exception:
                pass
