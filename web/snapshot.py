import time, re, json
from pathlib import Path
from policy import remaining, eligible


def sync(rows, full=True):
    try:
        path = Path("inventory.json")
        data = (
            {"items": {}, "asof": 0}
            if full or not path.exists()
            else json.loads(path.read_text())
        )
        now = int(time.time())
        if full:
            data["asof"] = now
        for uid, s in rows.items():
            head = s.split(uid)[0].strip().splitlines()
            label = head[0][:50] if head else uid
            status = next((v for v in ("已关机", "关机中", "开机中", "运行中") if v in s), "未知")
            t = remaining(s) if status == "已关机" else None
            spec = re.search(r"([A-Za-z0-9 ._+-]{2,35})\s*\*\s*(\d+)卡", s)
            data["items"][uid] = dict(
                label=label,
                state=status,
                due=eligible(s),
                ends=now + t if t is not None else None,
                gpu=(spec[1].strip() + " × " + spec[2]) if spec else "—",
                asof=now,
                retiring="下架" in s,
                paid="按量计费" in s,
            )
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False))
        tmp.replace(path)
    except Exception as e:
        print("snapshot failed", type(e).__name__)


def verified(uid):
    try:
        with open("confirmed.log", "a") as f:
            print(int(time.time()), uid, file=f)
    except OSError:
        print("history unavailable")
