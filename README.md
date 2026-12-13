# AutoDL Keeper

在 Linux 上定期检查 AutoDL 普通容器实例的释放倒计时。通过 Playwright 操作网页版控制台，使用 systemd 调度。支持单账号、自动发现新增实例和翻页。非官方项目，与 AutoDL 无隶属关系。

**默认只读。** 启用自动操作后，符合条件的新实例也会纳入。请确认你有管理权限、接受费用并遵守平台规则。请勿在多人共用的账号上启用。

## 工作方式

1. 按北京时间每天 00:15、06:15、12:15、18:15 检查，附加最多两分钟随机延迟。启动时也做只读检查。
2. 读取普通容器列表，核对总数与 ID。按剩余时间排序，只处理已关机、健康正常、按量计费且剩余不超过 5 天的实例。
3. 逐台选择无卡模式。确认框须显示无 GPU、每小时 0.10 元、最低消费 0.01 元。条件不匹配时中止该次确认。运行约一分钟后核对模式和关机目标，关机后确认剩余至少 14 天。
4. 浏览器使用独立的本地资料目录。登录过期时需要本人重新登录。服务只记录本地状态，没有外部推送。

[AutoDL 数据保留说明](https://www.autodl.com/docs/instance_data/) · [无卡模式说明](https://www.autodl.com/docs/save_money/)

> 关机失败可能持续计费。运行期间请勿同时操作同一实例。网页结构、账号状态、开机脚本及平台规则变化都可能影响结果。主机下架或磁盘损坏仍可能导致数据丢失，请开启平台预警并独立备份。

## 安装与首次登录

适用于 Python 3.11+、systemd 用户服务和 Chromium。以下命令使用普通用户，安装系统依赖时可能提示输入 sudo 密码。首次登录需要图形会话。远程服务器请使用可信的远程桌面或 SSH X11 转发，不要对公网开放调试端口。

```bash
git clone https://github.com/starrysky123321/autodl-keeper.git ~/autodl-keeper
cd ~/autodl-keeper
chmod 700 .
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/playwright install --with-deps chromium
cp -n config.example.toml config.toml
```

编辑 config.toml，将 account 设为控制台显示的完整昵称。保持 enable_power_actions = false。请勿填写密码。以下命令应在仓库目录内运行。

```bash
venv/bin/python login.py
venv/bin/python keeper.py check
```

在打开的浏览器中自行登录并进入普通容器列表。确认输出的 inventory 与账号中的实例总数相符。due 表示符合处理条件，off 表示已关机但无需处理，skip 表示跳过。数字是剩余秒数。

## 定时运行

服务模板假设安装目录为 ~/autodl-keeper。先以只读模式运行。

```bash
mkdir -p ~/.config/systemd/user
cp autodl-*.service autodl-keeper.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now autodl-session.service autodl-keeper.timer
systemctl --user list-timers autodl-keeper.timer
venv/bin/python request.py check
journalctl --user -u autodl-session.service -n 50
```

需要退出 SSH 后继续运行时，可由管理员执行 `sudo loginctl enable-linger "$USER"`。核对账号、实例与费用后，要开启自动开关机，在 config.toml 中将 enable_power_actions 改为 true。下轮任务自动读取。要停止后续开机，将其改回 false 并等当前批次结束。

## 排查与恢复

- `venv/bin/python health.py` 检查最近状态。LOGIN_REQUIRED 表示需要重新登录，STALE 表示记录超过 7 小时，CHECK_POWER 表示应立即检查实例是否仍在计费。
- 先执行 `systemctl --user stop autodl-keeper.timer` 暂停调度。检查任务日志和 pending.json，确保没有执行中的开关机，再执行 `systemctl --user stop autodl-session.service`。
- 重新运行 login.py 和只读检查，然后执行 `systemctl --user start autodl-session.service autodl-keeper.timer`。
- 账号名称变更时同步更新 config.toml。不要上传 profile、凭据、运行日志或账号截图。提交问题前请隐去实例 ID 和个人信息。

## 测试

在仓库目录执行，使用模拟实例和本地 HTML，不会启动付费实例。

```bash
for f in policy.py test_offline.py test_health.py test_pages.py; do
  venv/bin/python "$f" || exit 1
done
```

## 许可

[MIT](LICENSE)
