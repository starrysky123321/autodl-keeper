import re

ID_PATTERN = re.compile(r"(?<![A-Za-z0-9_-])[a-z0-9]{10}-[a-z0-9]{8}(?![A-Za-z0-9_-])")
DAY = 86400


def remaining(text):
    vals = re.findall(
        r"((?:\d+天)?(?:\d+小时)?(?:\d+分)?(?:\d+秒)?)后释放", re.sub(r"\s", "", text)
    )
    if len(vals) != 1 or not vals[0]:
        return None
    return sum(
        int(x) * {"天": DAY, "小时": 3600, "分": 60, "秒": 1}[u]
        for x, u in re.findall(r"(\d+)(天|小时|分|秒)", vals[0])
    )


def eligible(text, days=5):
    n = remaining(text)
    return (
        n is not None
        and 0 < n <= days * DAY
        and all(x in text for x in ("已关机", "正常", "按量计费"))
        and not re.search("下架|故障|异常|运行中|迁移中|开机中|关机中", text)
    )


if __name__ == "__main__":

    for t, expected in [
        ("04小时58分33秒", True),
        ("5天00小时00分", True),
        ("5天00小时01分", False),
        ("10天12小时20分", False),
        ("", False),
    ]:
        assert eligible("已关机 正常 按量计费 " + t + "后释放") == expected
    assert not eligible("运行中 正常 按量计费 3小时后释放")
    assert remaining("14天23小时59分后释\n放") == 15 * DAY - 60
    print("policy tests OK")
