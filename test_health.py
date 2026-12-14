from unittest.mock import Mock, patch
import os, sys, tempfile
from pathlib import Path
from health import issue, needs_login, report, record, LoginRequired

assert needs_login("https://www.autodl.com/login", "")
assert needs_login("https://www.autodl.com/", "请重新登录")
assert not needs_login("https://www.autodl.com/console/instance/list", "SSH登录")
assert issue("主机下架") == "HOST_RETIRING"
assert issue("已关机 04小时后释放") == "URGENT"
assert issue("已关机 3天后释放") == "OK"
src = Path("keeper.py").read_text("utf-8-sig")
with tempfile.TemporaryDirectory() as tmp:
    cwd = os.getcwd()
    d = {"__name__": "test", "__file__": str(Path(tmp) / "keeper.py")}
    exec(src, d)
    d["lock"] = d["acquire_lock"]()
    with patch("time.sleep"):
        d["scan"] = Mock(side_effect=[TimeoutError(), LoginRequired(), ["ok"]])
        assert d["initial_scan"]() == ["ok"]
        d["scan"] = Mock(side_effect=LoginRequired())
        try:
            d["initial_scan"]()
        except LoginRequired:
            pass
        else:
            raise AssertionError()
        assert d["scan"].call_count == 3
    record("LOGIN_REQUIRED", {})
    assert "LOGIN_REQUIRED" in report()
    record("OK", {"DEMO": "HOST_RETIRING"})
    assert "HOST_RETIRING_DEMO" in report()
    d["lock"].close()
    os.chdir(cwd)
print("alert tests OK")
