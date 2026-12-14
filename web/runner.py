from common import *
import sys, socket, subprocess, tempfile
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(ROOT.parent))
import policy


def run(uid, mode, stream=None, requested=""):
    u = member(uid)
    if not u or u["blocked"]:
        return "DENIED"
    binding = mode == "bind"
    if not binding and not u["secret"]:
        return "DENIED"
    if mode == "run" and (not u["agreed"] or not u["enabled"] or u["due"] > now()):
        return "DENIED"
    d = folder(uid)
    os.chdir(d)
    import keeper as e
    import snapshot

    name = u["account"] or requested
    if not name:
        return "DENIED"
    e.account = lambda: name
    e.inventory = snapshot
    e.eligible = lambda text: policy.eligible(text, days=u["days"])

    def allowed():
        current = member(uid)
        return (
            mode == "run"
            and current["enabled"]
            and current["agreed"]
            and not current["blocked"]
            and current["account"] == name
        )

    e.enabled = allowed

    def persist(ctx, outcome):
        with db() as c:
            row = member(uid)
            if row["blocked"] or row["account"] != u["account"]:
                return False
            if outcome == "OK":
                c.execute(
                    "UPDATE members SET secret=?,account=? WHERE uid=?",
                    (encrypt(uid, ctx.storage_state(indexed_db=True)), name, uid),
                )
            delay = 21600 if outcome == "OK" else 3600
            c.execute(
                "UPDATE members SET result=?,last=?,due=CASE WHEN ? THEN ? ELSE due END WHERE uid=?",
                (outcome, now(), mode == "run", now() + delay, uid),
            )
            return True

    with sync_playwright() as w:
        browser = w.chromium.launch(
            executable_path=os.getenv("TEST_CHROMIUM"), headless=True
        )
        ctx = browser.new_context(
            storage_state=None if binding else decrypt(uid, u["secret"]),
            viewport={"width": 1800, "height": 1150},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        p = ctx.new_page()
        p.set_default_timeout(5000)
        e.p = p
        if binding:
            from reauth import login

            def verify():
                if member(uid)["blocked"]:
                    return b"DENIED"
                with tempfile.TemporaryDirectory(dir=d) as tmp:
                    os.chdir(tmp)
                    try:
                        if e.execute("check") != b"OK":
                            return b"FAILED"
                        if not persist(ctx, "OK"):
                            return b"DENIED"
                        for f in ("inventory.json", "health.json"):
                            Path(f).replace(d / f)
                        return b"OK"
                    finally:
                        os.chdir(d)

            login(stream, p, e.url, name, verify)
            return "END"
        result = e.execute(mode).decode()
        persist(ctx, result)
        return result


if __name__ == "__main__":
    uid = int(sys.argv[1])
    mode = sys.argv[2]
    lockfd = int(sys.argv[3])
    if mode == "bind":
        with socket.socket(fileno=int(sys.argv[4])) as conn:
            run(uid, mode, conn, sys.stdin.readline().strip())
    else:
        try:
            sys.exit(0 if run(uid, mode) == "OK" else 1)
        except Exception:
            with db() as c:
                c.execute(
                    "UPDATE members SET result='CHECK_FAILED',due=? WHERE uid=?",
                    (now() + 3600, uid),
                )
            raise
