import os, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

src = Path("keeper.py").read_text()
root = Path.cwd()
with tempfile.TemporaryDirectory() as box, sync_playwright() as pw:
    d = {"__name__": "test", "__file__": str(Path(box) / "keeper.py")}
    exec(src, d)
    d["lock"] = d["acquire_lock"]()
    browser = pw.chromium.launch(executable_path=os.getenv("TEST_CHROMIUM"))
    page = d["p"] = browser.new_page()
    ids = ["test%06d-12345678" % n for n in range(11)]

    def home():
        rows = [
            "<tr><td>"
            + k
            + "</td><td>已关机 正常 按量计费 "
            + ("1" if k == ids[-1] else "12")
            + "天后释放</td></tr>"
            for k in ids
        ]
        page.set_content(
            "<div>共 %d 条</div><table><tbody>" % len(ids)
            + "".join(rows[:10])
            + '</tbody></table><div class="el-pagination"><button class="btn-next">next</button></div><script>document.querySelector("button").onclick=()=>{document.querySelector("tbody").innerHTML="'
            + "".join(rows[10:])
            + '"}</script>'
        )

    d["home"] = home
    assert d["scan"]() == [ids[-1]] and len(d["health"]) == 11
    assert d["scan"](ids[-1]) == [ids[-1]]
    assert d["scan"](ids[0]) == [] and d["row_present"](ids[0])
    old = ids.pop(0)
    assert (
        d["scan"]() == [ids[-1]] and old not in d["health"] and len(d["health"]) == 10
    )
    browser.close()
    d["lock"].close()
    os.chdir(root)
print("dynamic test passed")
