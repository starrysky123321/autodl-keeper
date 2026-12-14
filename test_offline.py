"""In-memory UI test. No network or real instance actions."""
import tempfile, os, sys, json
from pathlib import Path
from unittest.mock import Mock, patch

source = Path(sys.argv[1] if len(sys.argv) > 1 else "keeper.py").resolve()
code = source.read_text(encoding="utf-8-sig")
with tempfile.TemporaryDirectory() as box:
    prev = os.getcwd()
    d = {"__name__": "test", "__file__": str(Path(box) / "keeper.py")}
    exec(code, d)
    d["lock"] = d["acquire_lock"]()
    p = d["p"] = Mock()
    d["button"] = Mock()
    d["scan"] = Mock()
    d["yes"] = Mock()
    d["state"] = Mock(return_value="已关机 正常 按量计费 04小时58分33秒后释放")
    d["wait_for"] = Mock(return_value="运行中 无卡模式")

    def refused(fn):
        d["yes"].reset_mock()
        try:
            fn("DEMO")
        except RuntimeError:
            pass
        else:
            raise AssertionError("must abort")
        d["yes"].assert_not_called()

    p.locator.return_value.inner_text.return_value = (
        "确认无卡模式开机吗？无GPU卡配置费用:￥0.20/时，最低消费￥0.01"
    )
    refused(d["start"])
    p.locator.return_value.inner_text.return_value = (
        "确认无卡模式开机吗？无GPU卡配置费用:￥0.10/时，最低消费￥0.01"
    )
    d["start"]("DEMO")
    assert d["yes"].call_count == 1
    with patch("time.sleep"):
        d["state"].return_value = "运行中 GPU"
        refused(d["stop"])
        d["state"].return_value = "运行中 无卡模式"
        p.locator.return_value.inner_text.return_value = "确认关机吗？实例：other取消确定"
        refused(d["stop"])
        p.locator.return_value.inner_text.return_value = "确认关机吗？实例：" + "DEMO" + "取消确定"
        d["state"].side_effect = ["运行中 无卡模式"] * 3 + ["已关机 14天23小时后释放"]
        d["stop"]("DEMO")
        assert json.loads(Path("pending.json").read_text())["stage"] == "verified"
    d["lock"].close()
    os.chdir(prev)
print("offline checks passed")
