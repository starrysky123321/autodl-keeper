from pathlib import Path
import sqlite3, os, hashlib, time, secrets, json, re, contextlib, fcntl, datetime
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parent
STATE = Path(os.getenv("KEEPER_STATE", ROOT / "state")).resolve()
os.umask(0o077)
STATE.mkdir(exist_ok=True)


def now():
    return int(time.time())


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()


@contextlib.contextmanager
def db():
    c = sqlite3.connect(STATE / "portal.db", timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def init():
    with db() as c:
        c.executescript(
            """
  PRAGMA secure_delete=ON;
  CREATE TABLE IF NOT EXISTS members(uid INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE COLLATE NOCASE,pw TEXT,created INTEGER,blocked INTEGER DEFAULT 0,account TEXT UNIQUE,enabled INTEGER DEFAULT 0,days INTEGER DEFAULT 5,agreed INTEGER DEFAULT 0,last INTEGER DEFAULT 0,due INTEGER DEFAULT 0,result TEXT DEFAULT '',secret BLOB);
  CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INTEGER,expires INTEGER);
  CREATE TABLE IF NOT EXISTS invites(code TEXT PRIMARY KEY,tag TEXT,expires INTEGER,used INTEGER);
  """
        )
    key = STATE / "key"
    if not key.exists():
        with db() as c:
            if c.execute("SELECT 1 FROM members WHERE secret IS NOT NULL").fetchone():
                raise RuntimeError("Missing session key. Restore your backup.")
        with key.open("xb") as f:
            f.write(os.urandom(32))


def member(uid):
    with db() as c:
        return c.execute("SELECT * FROM members WHERE uid=?", (uid,)).fetchone()


def folder(uid):
    assert isinstance(uid, int) and uid >= 1
    d = STATE / str(uid)
    d.mkdir(exist_ok=True)
    return d


def encrypt(uid, ctx):
    n = os.urandom(12)
    return n + AESGCM((STATE / "key").read_bytes()).encrypt(
        n, json.dumps(ctx).encode(), str(uid).encode()
    )


def decrypt(uid, blob):
    return json.loads(
        AESGCM((STATE / "key").read_bytes()).decrypt(
            blob[:12], blob[12:], str(uid).encode()
        )
    )


def locked(uid):
    f = (folder(uid) / "job.lock").open("a")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    return f


def stamp(ts):
    if not ts:
        return ""
    return datetime.datetime.fromtimestamp(
        ts, datetime.timezone(datetime.timedelta(hours=8))
    ).strftime("%Y-%m-%d %H:%M")


def read(d, name, default):
    p = d / name
    return json.loads(p.read_text()) if p.exists() else default


def pending(uid):
    return read(folder(uid), "pending.json", {}).get("stage", "idle") not in (
        "verified",
        "idle",
    )


def snapshot(u):
    uid = u["uid"]
    d = folder(uid)
    data = (
        read(d, "inventory.json", {"items": {}, "asof": 0})
        if u["account"]
        else {"items": {}, "asof": 0}
    )
    hist = {}
    if (d / "confirmed.log").exists():
        for line in (d / "confirmed.log").read_text().splitlines():
            t, k = line.split()
            hist.setdefault(k, []).append(int(t))
    for k, v in data["items"].items():
        v["history"] = sorted(set(hist.get(k, [])), reverse=True)
    alerts = []
    if pending(uid):
        alerts.append("存在尚未确认关机的实例，请立即前往 AutoDL 核对计费状态")
    if u["result"] in ("LOGIN_REQUIRED", "CHECK_FAILED"):
        alerts.append(u["result"])
    if any(v["retiring"] for v in data["items"].values()):
        alerts.append("有主机即将下架，请及时备份")
    f = locked(uid)
    if f:
        f.close()
    data.update(
        now=now(),
        alerts=alerts,
        working=not f,
        timer="active",
        session="active",
        next=stamp(u["due"]) if u["enabled"] else "",
        enabled=bool(u["enabled"]),
        days=u["days"],
        account=u["account"],
    )
    return data
