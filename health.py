from pathlib import Path
import json, time, subprocess, sys
from urllib.parse import urlsplit
import re
from policy import remaining, DAY


class LoginRequired(Exception):
    pass


def needs_login(url, body):
    return bool(
        re.search(
            r"/(?:login|signin|sign-in|passport)(?:/|$)", urlsplit(url).path, re.I
        )
        or re.search(r"请重新登录|登录已失效|登录已过期|扫码登录|验证码登录|密码登录|登录已过期", body)
    )


def issue(text):
    if "下架" in text:
        return "HOST_RETIRING"
    if "已关机" in text and remaining(text) is None:
        return "UNKNOWN_TIMER"
    if "已关机" in text and remaining(text) <= DAY:
        return "URGENT"
    return "OK"


def record(result, rows):
    f = Path("health.tmp")
    f.write_text(json.dumps(dict(time=int(time.time()), status=result, instances=rows)))
    f.replace("health.json")


def report():
    alerts = []
    for unit, expected in [("timer", "active"), ("service", "inactive")]:
        res = subprocess.run(
            ["systemctl", "--user", "is-active", "autodl-keeper." + unit],
            capture_output=True,
            text=True,
        ).stdout.strip()
        if unit == "service" and res in ("active", "activating"):
            continue
        if res != expected:
            alerts.append(unit.upper() + "_" + res.upper())
    f = Path("health.json")
    if not f.exists():
        return alerts + ["NO_REPORT"]
    h = json.loads(f.read_text())
    if time.time() - h["time"] > 7 * 3600:
        alerts.append("STALE")
    if h["status"] != "OK":
        alerts.append(h["status"])
    alerts += [v + "_" + k for k, v in h["instances"].items() if v != "OK"]
    pending = Path("pending.json")
    if pending.exists():
        r = json.loads(pending.read_text())
        if (
            r["stage"] in ["running", "requested", "stopping"]
            and time.time() - r["ts"] > 300
        ):
            alerts.insert(0, "CHECK_POWER_" + r["k"])
    return alerts


if __name__ == "__main__":
    print(" ".join(report()) or "OK")
