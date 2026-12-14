# AutoDL Keeper

快到释放时间时，帮你给 AutoDL 实例无卡开机一次，再关机。

我有几台实例，里面的环境配了挺久。有时半个月用不上，等想起来再看，离释放就剩几个小时了。以前得一台台手动开关机，后来干脆写了这个脚本。

现在也有[网页版](web/README.md)了。能看到每台实例还剩多久、上次什么时候保活。想和朋友一起用，发个邀请码就行，大家各自扫码绑定自己的 AutoDL 账号。

## 什么时候会开机？

默认只看，不开机。开启保活后，每 6 小时查一次。默认离释放还有 5 天或更少时，无卡开机约 1 分钟，再关机确认倒计时。网页版可以改成提前 1 到 7 天。

只处理已关机、状态正常的普通按量实例。新租的也会自动加入，删掉的不用管。正在跑任务的实例会跳过。

[无卡开机](https://www.autodl.com/docs/save_money/)也收费，每小时 0.10 元，每次最低 0.01 元。关机失败可能继续计费。保活不能代替备份，[实例释放](https://www.autodl.com/docs/instance_data/)后文件和环境都会清空。

## 一个人用，直接跑脚本

要用网页管理实例，按[网页版安装说明](web/README.md)操作就行，下面这套可以跳过。

找一台能一直开着的 Linux 机器，装好 Python 3.11+ 和 systemd。第一次登录需要能打开浏览器，远程服务器可以用 SSH X11 转发。

```bash
git clone https://github.com/starrysky123321/autodl-keeper.git ~/autodl-keeper
cd ~/autodl-keeper
chmod 700 .
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/playwright install --with-deps chromium
cp -n config.example.toml config.toml
```

在 `config.toml` 里把 `account` 改成 AutoDL 控制台显示的完整昵称，不用填密码。然后运行下面两条命令，在弹出的浏览器里登录，进入「容器实例」。

```bash
venv/bin/python login.py
venv/bin/python keeper.py check
```

看一下 `inventory` 后面的数量对不对。标着 `due` 的就是下次要保活的实例。

## 让它自动跑

```bash
mkdir -p ~/.config/systemd/user
cp autodl-*.service autodl-keeper.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now autodl-session.service autodl-keeper.timer
systemctl --user list-timers autodl-keeper.timer
venv/bin/python request.py check
journalctl --user -u autodl-session.service -n 50
```

确认列表和费用后，把 `config.toml` 里的 `enable_power_actions` 改成 `true`，下次检查就会生效。改回 `false` 可以停掉后续批次。要让服务在退出 SSH 后继续跑，可执行 `sudo loginctl enable-linger "$USER"`。

<details>
<summary>怎么查运行状态？登录过期了怎么办？</summary>

运行 `venv/bin/python health.py` 查看状态。脚本不会主动发通知。

- `CHECK_POWER` 表示需要马上去控制台确认有没有实例还在计费。
- `STALE` 表示超过 7 小时没有更新检查结果。
- `LOGIN_REQUIRED` 表示需要重新登录。

重新登录前，先用 `systemctl --user stop autodl-keeper.timer` 暂停定时任务。确认没有实例正在保活，再执行以下命令。

```bash
systemctl --user stop autodl-session.service
venv/bin/python login.py
venv/bin/python keeper.py check
systemctl --user start autodl-session.service autodl-keeper.timer
```

不要分享 `profile/` 目录、登录凭据或未经处理的日志。

</details>

<details>
<summary>运行离线测试</summary>

```bash
for f in policy.py test_offline.py test_health.py test_pages.py; do
  venv/bin/python "$f" || exit 1
done
```

</details>

非官方项目，通过 Playwright 操作 AutoDL 网页。页面改版可能影响运行。请遵守平台规则，避免在多人共用的账号上开启自动操作。

[MIT](LICENSE)
