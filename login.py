from playwright.sync_api import sync_playwright
from settings import account
import os

os.umask(0o077)
import fcntl

lock = open("lock", "a")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
with sync_playwright() as pw:
    c = pw.chromium.launch_persistent_context(
        "profile",
        headless=False,
        viewport={"width": 1350, "height": 770},
        args=["--window-size=1390,880"],
        locale="zh-CN",
    )
    p = c.pages[0]
    p.goto(
        "https://www.autodl.com/console/instance/list",
        wait_until="domcontentloaded",
        timeout=60000,
    )
    try:
        print("Sign in to AutoDL and open your container list.")
        p.get_by_text(account(), exact=True).first.wait_for(timeout=900000)
        p.get_by_text("租用新实例", exact=True).first.wait_for(timeout=60000)
        print("Console ready. Saving profile.")
    finally:
        c.close()
