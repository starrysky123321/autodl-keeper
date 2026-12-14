from common import *
import subprocess, sys


def launch(uid, mode, lock, conn=None, account=""):
    args = [
        sys.executable,
        "-B",
        str(ROOT / "runner.py"),
        str(uid),
        mode,
        str(lock.fileno()),
    ]
    fds = [lock.fileno()]
    if conn:
        args.append(str(conn.fileno()))
        fds.append(conn.fileno())
    return subprocess.run(
        args,
        pass_fds=fds,
        input=account.encode(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode


if __name__ == "__main__":
    with db() as c:
        ids = c.execute(
            "SELECT uid FROM members WHERE blocked=0 AND enabled=1 AND agreed>0 AND secret IS NOT NULL AND due<=? ORDER BY due",
            (now(),),
        ).fetchall()
    for row in ids:
        uid = row[0]
        f = locked(uid)
        if not f:
            continue
        with f:
            if launch(uid, "run", f):
                with db() as c:
                    c.execute(
                        "UPDATE members SET due=? WHERE uid=? AND due<=?",
                        (now() + 3600, uid, now()),
                    )
