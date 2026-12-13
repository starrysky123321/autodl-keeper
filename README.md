# AutoDL Keeper

**帮你在 AutoDL 实例被释放前，自动无卡开机一次，再关机。**

我在 AutoDL 上配好了好几套环境，有时半个月都用不上。可实例[连续关机 15 天就会被释放](https://www.autodl.com/docs/instance_data/)，里面的文件和环境也会一起清空。以前我得隔几天上去看一眼，挨个开机、关机，后来就写了这个脚本。

开启自动保活后，脚本每 6 小时查一次。哪台离释放只剩 5 天或更少，就用无卡模式启动它，运行约 1 分钟后关机，再看倒计时有没有回到 14 天以上。

只处理按量计费的普通容器。正在用的会跳过，新租的会自动加入，删掉的也不用管。

**默认只检查，不开机。** [无卡开机](https://www.autodl.com/docs/save_money/)也收费，每小时 0.10 元，每次最低 0.01 元。关机失败会继续计费。建议开启 AutoDL 的到期提醒，重要文件另做备份。

## 怎么用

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
