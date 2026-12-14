from getpass import getpass
from portal import db, init, member, os, hashed, now, re

init()
if member(1):
    raise SystemExit("Administrator already exists")
name = input("Admin username: ").strip().lower()
if not re.fullmatch("[a-z][a-z0-9_-]{2,23}", name):
    raise SystemExit(
        "Use 3-24 letters, numbers, underscores or hyphens. Start with a letter."
    )
pw = getpass("Password (12-128 characters): ")
if not 12 <= len(pw) <= 128 or pw != getpass("Repeat password: "):
    raise SystemExit("Invalid length or passwords do not match")
salt = os.urandom(16)
with db() as c:
    c.execute(
        "INSERT INTO members(uid,name,pw,created) VALUES(1,?,?,?)",
        (name, salt.hex() + ":" + hashed(pw, salt), now()),
    )
print("Admin created")
