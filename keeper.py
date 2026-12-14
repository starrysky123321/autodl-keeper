import sys, time, os, fcntl, json, re
from settings import account, enabled
from pathlib import Path
from playwright.sync_api import sync_playwright
from policy import ID_PATTERN, remaining, eligible, DAY

inventory = None


def acquire_lock():
    os.chdir(Path(__file__).resolve().parent)
    os.umask(0o077)
    lock = open("lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return lock


url = "https://www.autodl.com/console/instance/list"


def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def row_present(k):
    return p.get_by_role("row").filter(has_text=k).count() == 1


def row(k):
    r = p.get_by_role("row").filter(has_text=k)
    check(r.count() == 1, "missing or duplicate " + k)
    return r


def state(k):
    return row(k).inner_text(timeout=3500)


from health import record, issue, needs_login, LoginRequired

health = {}
busy = False


def visible_rows():
    rows = {}
    for r in p.get_by_role("row").all():
        cells = r.get_by_role("cell")
        if not cells.count():
            continue
        first = cells.first.inner_text()
        ids = ID_PATTERN.findall(first)
        if not ids:
            continue
        check(len(ids) == 1 and ids[0] not in rows, "ambiguous instance ID")
        rows[ids[0]] = r.inner_text()
    return rows


def pages():
    seen = set()
    total = None
    previous = set()
    while True:
        end = time.monotonic() + 15
        while True:
            m = re.search(r"共\s*(\d+)\s*条", p.locator("body").inner_text())
            rows = visible_rows()
            if m and rows and not previous.intersection(rows):
                break
            if m and m[1] == "0" and not rows and time.monotonic() + 12 < end:
                time.sleep(1)
            if time.monotonic() > end:
                if m and m[1] == "0" and not rows and not seen:
                    return
                raise RuntimeError("list not ready or unsupported IDs")
            time.sleep(0.35)
        if total is None:
            total = int(m[1])
        check(int(m[1]) == total and not seen.intersection(rows), "inventory changed")
        seen.update(rows)
        check(len(seen) <= total, "inventory count changed")
        yield rows
        if len(seen) == total:
            return
        nxt = p.locator(".el-pagination .btn-next").filter(visible=True)
        check(nxt.count() == 1 and nxt.is_enabled(), "cannot read all pages")
        previous = set(rows)
        nxt.click()


def home():
    p.goto(url, wait_until="domcontentloaded", timeout=45000)
    try:
        match = p.get_by_text(account(), exact=True).filter(visible=True)
        match.first.wait_for(timeout=20000)
        if inventory:
            box = match.first.bounding_box()
            check(
                match.count() == 1
                and box
                and box["x"] > p.viewport_size["width"] * 0.60
                and box["y"] < 195,
                "account header mismatch",
            )
    except Exception:
        if needs_login(p.url, p.locator("body").inner_text()):
            raise LoginRequired("AutoDL login required") from None
        raise
    check(p.url.split("?")[0] == url, "check origin")


def scan(target=None):
    global busy
    home()
    if target:
        for group in pages():
            if target in group:
                if inventory:
                    inventory.sync({target: group[target]}, False)
                health[target] = issue(group[target])
                return [target] if eligible(group[target]) else []
        health.pop(target, None)
        return []
    rows = {}
    for group in pages():
        rows.update(group)
    if inventory:
        inventory.sync(rows)
    busy = any("无卡模式" in s and "已关机" not in s for s in rows.values())
    health.clear()
    for k, s in rows.items():
        health[k] = issue(s)
        print(
            k, remaining(s), "due" if eligible(s) else ("off" if "已关机" in s else "skip")
        )
    print("inventory", len(rows))
    return sorted(
        (k for k, s in rows.items() if eligible(s)), key=lambda k: remaining(rows[k])
    )


def button(k, name):
    return row(k).get_by_role("button", name=name, exact=True)


pending = Path("pending.json")


def save(k, stage):
    tmp = Path("pending.tmp")
    tmp.write_text(json.dumps(dict(k=k, stage=stage, ts=time.time())))
    tmp.replace(pending)
    if inventory and stage == "verified":
        inventory.verified(k)


def wait_for(k, fn, seconds):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        s = state(k)
        if fn(s):
            return s
        time.sleep(2)
    raise RuntimeError(k + " timeout")


def yes():
    p.get_by_role("button", name="确定", exact=True).filter(visible=True).click()


def start(k):
    check(eligible(state(k)), "no longer eligible")
    button(k, "更多").hover()
    p.get_by_text("无卡模式开机", exact=True).filter(visible=True).click()
    p.get_by_text("确认无卡模式开机吗？", exact=True).wait_for()
    dialog = re.sub(r"\s", "", p.locator("body").inner_text().split("确认无卡模式开机吗？")[-1])
    check(
        "无GPU卡" in dialog and "配置费用:￥0.10/时，最低消费￥0.01" in dialog and eligible(state(k)),
        "terms changed",
    )
    if inventory:
        check(enabled(), "permission revoked")
    save(k, "requested")
    yes()
    print(k, "requested")
    s = wait_for(k, lambda s: "运行中" in s, 90)
    check("无卡模式" in s, "unexpected running mode")
    print(k, "no GPU confirmed")
    save(k, "running")


def stop(k):
    rec = json.loads(pending.read_text())
    check(
        rec["k"] == k and rec["stage"] == "running" and time.time() - rec["ts"] < 240,
        "ownership uncertain",
    )
    time.sleep(max(0, rec["ts"] + 60 - time.time()))
    scan(k)
    s = state(k)
    check("运行中" in s and "无卡模式" in s, "mode changed")
    button(k, "关机").click()
    p.get_by_text("确认关机吗？", exact=True).wait_for()
    check("无卡模式" in state(k) and "运行中" in state(k), "mode changed before confirmation")
    question = re.sub(r"\s", "", p.locator("body").inner_text().split("确认关机吗？")[-1])
    check(question == "实例：" + k + "取消确定", "wrong stop target")
    yes()
    save(k, "stopping")
    print(k, "stopping")
    wait_for(k, lambda s: "已关机" in s, 120)
    scan(k)
    after = state(k)
    check(
        "已关机" in after and (remaining(after) or 0) >= 14 * DAY, "release not extended"
    )
    print(k, "verified", remaining(after))
    save(k, "verified")
    with open("verified.log", "a") as fp:
        print(time.strftime("%F %T"), k, remaining(after), file=fp)


def initial_scan():
    # Retry only the preflight. Never retry a payment or power action here.
    for delay in (0, 30, 120):
        if delay:
            time.sleep(delay)
        try:
            return scan()
        except Exception as exc:
            if inventory:
                raise
            print("preflight", type(exc).__name__)
            if delay == 120:
                raise


def main(mode):
    due = initial_scan()
    if mode != "run" or not enabled():
        print("read-only check", len(due), "eligible")
        return
    failed = []
    if pending.exists():
        rec = json.loads(pending.read_text())
        k = rec["k"]
        if rec["stage"] not in ("verified", "idle"):
            if k not in health:
                save(k, "idle")
                return
            scan(k)
            s = state(k)
            if "已关机" in s and (remaining(s) or 0) >= 14 * DAY:
                save(k, "verified")
            elif rec["stage"] == "running" and time.time() - rec["ts"] < 240:
                stop(k)
            elif "已关机" in s and time.time() - rec["ts"] > 600:
                save(k, "verified" if (remaining(s) or 0) >= 14 * DAY else "idle")
            else:
                raise RuntimeError("manual review required " + k)
    started = time.monotonic()
    for k in due:
        if not enabled():
            break
        if time.monotonic() - started > 2100:
            break
        if k not in scan():
            continue
        if busy:
            print("no-card slot busy")
            return
        if not row_present(k) and k not in scan(k):
            continue
        try:
            start(k)
        except Exception as err:
            print("rechecking", k, type(err).__name__)
            scan(k)
            s = state(k)
            if "已关机" in s:
                time.sleep(12)
                scan(k)
                if "已关机" in state(k):
                    failed.append(k)
                    save(k, "idle")
                    continue
            rec = json.loads(pending.read_text()) if pending.exists() else {}
            check(
                rec.get("k") == k
                and rec.get("stage") == "requested"
                and time.time() - rec["ts"] < 180,
                "cannot confirm start",
            )
            wait_for(k, lambda x: "运行中" in x and "无卡模式" in x, 45)
            save(k, "running")
        for attempt in range(3):
            try:
                stop(k)
                break
            except Exception as err:
                print(k, "check after stop error", type(err).__name__)
                time.sleep(4)
                scan(k)
                s = state(k)
                if "已关机" in s and (remaining(s) or 0) >= 14 * DAY:
                    save(k, "verified")
                    break
                if (
                    attempt == 2
                    or json.loads(pending.read_text())["stage"] != "running"
                ):
                    raise
        time.sleep(3)
    check(not failed, "check failed starts " + str(failed))
    print("cycle complete")


def execute(mode):
    health.clear()
    try:
        main(mode)
        record("OK", health)
        return b"OK"
    except LoginRequired:
        record("LOGIN_REQUIRED", health)
        print("login required")
        return b"LOGIN_REQUIRED"
    except Exception as exc:
        record("CHECK_FAILED", health)
        print("failed", type(exc).__name__)
        return b"CHECK_FAILED"


def serve():
    import socket, signal
    from contextlib import closing

    endpoint = Path("session.sock")
    if endpoint.is_socket():
        endpoint.unlink()
    with closing(socket.socket(socket.AF_UNIX)) as listener:
        listener.bind(str(endpoint))
        listener.listen(3)

        def shutdown(*args):
            raise SystemExit()

        signal.signal(signal.SIGTERM, shutdown)
        result = execute("check")
        while True:
            if p.is_closed() or not c.browser.is_connected():
                raise RuntimeError("browser disconnected")
            listener.settimeout(10)
            try:
                conn, _ = listener.accept()
            except socket.timeout:
                p.wait_for_timeout(50)
                continue
            with conn:
                conn.settimeout(5)
                try:
                    cmd = conn.recv(32)
                except OSError:
                    continue
                if cmd not in (b"check", b"run"):
                    continue
                result = execute(cmd.decode())
                try:
                    conn.sendall(result)
                except OSError:
                    pass


if __name__ == "__main__":
    lock = acquire_lock()
    with sync_playwright() as pw:
        c = pw.chromium.launch_persistent_context(
            "profile",
            headless=True,
            viewport={"width": 1800, "height": 1150},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        p = c.pages[0]
        p.set_default_timeout(5000)
        try:
            if len(sys.argv) == 1:
                sys.exit(0 if execute("check") == b"OK" else 1)
            if sys.argv[1] == "serve":
                serve()
            else:
                sys.exit(0 if execute(sys.argv[1]) == b"OK" else 1)
        finally:
            c.close()
