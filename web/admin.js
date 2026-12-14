async function members() {
  const obj = await action("admin");
  if (!obj) return;
  $("codes").innerHTML =
    obj.invites
      .map(
        (i) =>
          '<div class="entry split"><span>尾号 ' +
          esc(i.tag) +
          "<small>" +
          fmt(i.expires) +
          ' 到期</small></span><button data-revoke="' +
          esc(i.tag) +
          '">撤销</button></div>',
      )
      .join("") || "<small>暂无可用邀请码</small>";
  $("people").innerHTML =
    obj.users
      .map(
        (m) =>
          '<div class="entry split"><div><b>' +
          esc(m.name) +
          "</b><small>" +
          (m.blocked
            ? "已停用"
            : !m.bound
              ? "尚未绑定"
              : m.result === "LOGIN_REQUIRED"
                ? "需要重新登录"
                : m.result === "CHECK_FAILED"
                  ? "上次检查失败"
                  : m.enabled
                    ? "保活已开启"
                    : "仅查看") +
          (m.last ? " · " + fmt(m.last) : "") +
          '</small></div><button data-member="' +
          m.uid +
          '" data-value="' +
          (m.blocked ? 0 : 1) +
          '">' +
          (m.blocked ? "恢复" : "停用") +
          "</button></div>",
      )
      .join("") || "<small>暂无其他成员</small>";
}
$("members").onclick = () => {
  pop(
    "成员管理",
    '<p>每个邀请码仅限一人注册，7 天内有效。新成员默认只读。</p><button class="panelBtn primaryBtn" id="createInvite">生成邀请码</button><div id="inviteCode" hidden><small>请现在复制并私下发送，关闭后只显示尾号。</small><input readonly id="issued"><button class="panelBtn" id="copyCode">复制邀请码</button></div><h3>待使用</h3><div id="codes"></div><h3>成员列表</h3><div id="people"></div>',
  );
  $("createInvite").onclick = async () => {
    $("createInvite").disabled = true;
    const d = await action("invite", {});
    $("createInvite").disabled = false;
    if (!d) return;
    $("inviteCode").hidden = false;
    $("issued").value = d.code;
    $("copyCode").textContent = "复制邀请码";
    members();
  };
  $("copyCode").onclick = async () => {
    try {
      await navigator.clipboard.writeText($("issued").value);
      $("copyCode").textContent = "已复制";
    } catch {
      $("issued").select();
    }
  };
  $("codes").onclick = async (e) => {
    const tag = e.target.dataset.revoke;
    if (
      tag &&
      confirm("撤销这个邀请码？") &&
      (await action("revoke", { tag }))
    ) {
      $("inviteCode").hidden = true;
      members();
    }
  };
  $("people").onclick = async (e) => {
    const { member: id, value: block } = e.target.dataset;
    if (
      id &&
      confirm(
        block === "1"
          ? "停用此账号并停止后续保活？"
          : "恢复此账号？保活需要成员自行重新开启。",
      ) &&
      (await action("block", { id, block }))
    )
      members();
  };
  members();
};
