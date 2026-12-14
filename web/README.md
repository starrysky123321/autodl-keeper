# 部署网页版

这版适合自己搭一套，邀请几个熟人一起用。每个人各自扫码，看到自己的实例。管理员可以发邀请码、停用成员，不能从管理页查看别人的实例。

如果你已经在用单人脚本，可以继续用。网页版要重新扫码，不会导入原来的登录状态和历史。切换前先确认没有实例正在保活，再停掉旧的定时器，避免同一个账号跑两套任务。

## 安装

下面按 Linux、Python 3.11+、systemd 和已有的 HTTPS 站点来写。用普通用户运行，示例服务文件假定仓库放在 `~/autodl-keeper`。

```bash
git clone https://github.com/starrysky123321/autodl-keeper.git ~/autodl-keeper
cd ~/autodl-keeper
chmod 700 .
python3 -m venv venv
venv/bin/pip install -r web/requirements.txt
venv/bin/playwright install --with-deps chromium
venv/bin/python web/create_admin.py
```

最后一步会让你设置面板管理员的用户名和密码。这个账号也能绑定自己的 AutoDL。

## 接到网站上

把下面的示例地址换成你实际用的 HTTPS 地址。如果有非默认端口就带上，末尾不用写 `/keeper/`。

```bash
echo 'KEEPER_ORIGIN=https://example.org' > web/site.env
mkdir -p ~/.config/systemd/user
cp web/*.service web/*.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now keeper-webapp.service keeper-members.timer
sudo loginctl enable-linger "$USER"
```

服务只监听 `127.0.0.1:18762`。把 [nginx.conf](nginx.conf) 注释中的 `limit_req_zone` 加到 Nginx 的 `http` 块，把三个 `location` 加到对应的 HTTPS `server` 块。运行 `sudo nginx -t && sudo systemctl reload nginx`，打开 `https://example.org/keeper/`。反向代理要保留路径和浏览器发来的 Origin。

## 第一次登录

1. 点「绑定 AutoDL」，填控制台右上角的完整昵称，用自己的微信扫码。核对实例数量和倒计时。
2. 想自动保活，进「账号设置」选提前几天，读完费用说明再开启。新绑定的账号只读。定时器每分钟查有没有到期任务，每个已开启的账号通常每 6 小时检查一次，多个账号排队运行。
3. 邀请朋友时，在「成员管理」生成邀请码，复制后私下发给对方。邀请码一次有效，7 天过期，关掉弹窗后只能看到尾号。朋友在登录页点「有邀请码？注册账号」。

停用成员会退出该成员的面板登录并暂停保活。解除绑定会清掉本站保存的会话和实例记录，不影响 AutoDL 上的实例。

## 遇到问题

```bash
systemctl --user status keeper-webapp.service keeper-members.timer
journalctl --user -u keeper-webapp -u keeper-members -n 50
```

扫码页空白时先检查代理有没有关闭响应缓冲。遇到关机未确认，请直接去 AutoDL 看看实例是否还在计费。

**只在信任的服务器上扫码。** 登录状态用 AES-GCM 加密，密钥和数据库都在服务器的 `web/state/` 里。能读取整个目录的人可以解密会话。不要公开这个目录、备份或二维码。邀请他人前，请确认符合 AutoDL 的使用规则和当地网站运营要求。

## 离线测试

在仓库根目录运行。账号和实例都是临时测试数据，绑定测试用本地模拟页面，不会操作真实实例。

```bash
venv/bin/python web/test_members.py
venv/bin/python web/test_binding.py
```
