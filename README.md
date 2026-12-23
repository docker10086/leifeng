# 模拟雷锋排行榜

Vue 3、FastAPI、SQLite 实现的计时与排行网站。前端资源在 static/，无需 Node.js 构建。

- 已登录用户可以生成一次性邀请码。邀请码仅在生成时显示，成功注册后失效。管理员可在「最近操作」中直接撤销未使用的邀请码。
- 管理员输入用户名确认后可删除普通账号，清除头像、登录会话和计时记录，撤销该用户发出的未用邀请码。保留操作日志和内部编号。管理员账号和正在计时的账号不能删除。
- 北京时间 18 点后可开始计时。跨夜记录归入开始当天，每天凌晨 3 点更新昨日榜，每月 1 日凌晨 3 点更新上月榜。
- 管理员可以按时间范围统计、导出 Excel 和张贴自定义榜。自定义统计只计算记录与所选范围重叠的部分。

## 本地运行

在 Linux 和 Python 3.10 环境中从仓库根目录执行。Python 3.9 测试环境使用 requirements-py39.txt。

```bash
umask 077
mkdir -p data logs
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 18091
```

访问 http://localhost:18091/ 。首次启动空库会创建 admin 账号，初始密码保存在 data/initial-password。登录后更换密码并妥善清理初始密码文件。数据库默认为 data/site.db，可通过 LF_DB 指定路径。远程访问需使用 HTTPS，登录 Cookie 带 Secure 标记。

## 部署

将项目放到 /usr/local/leifeng，创建系统用户 leifeng，按照上面的步骤安装依赖。应用只需写入 data 目录，代码和配置由 root 管理。以下示例适用于已安装 Supervisor 和 Nginx 的 Ubuntu。

```bash
cd /usr/local/leifeng
id leifeng || useradd --system --home-dir /usr/local/leifeng --shell /usr/sbin/nologin leifeng
install -d -o leifeng -g leifeng -m 700 data
install -d logs
install -m 644 deploy/supervisor.conf /etc/supervisor/conf.d/leifeng.conf
supervisorctl reread
supervisorctl update leifeng
supervisorctl status leifeng
```

用实际域名替换 deploy/nginx.conf.example 中的 leifeng.example.com，配置有效证书和自动续期后放入 /etc/nginx/conf.d/leifeng.conf。执行 nginx -t && systemctl reload nginx。示例使用 HTTPS 8443 端口，后端只监听回环地址。日志为 logs/app.log 和 /var/log/nginx/ 下的站点日志。

## 备份与测试

以下命令启用每天北京时间 03:30 的本机备份，保留约 30 天。脚本适用于默认数据库路径。备份会移除登录会话，并校验数据库完整性。

```bash
install -d -m 700 /var/backups/leifeng
install -m 750 deploy/leifeng-backup /usr/local/sbin/
install -m 644 deploy/leifeng-backup.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now leifeng-backup.timer
systemctl start leifeng-backup.service
```

先在测试环境运行 test.py，再发布到正式环境。脚本需要独立安装 Playwright、可用的 18092 端口和 /usr/lib64/chromium-browser/headless_shell。它从 venv/bin/python 启动测试服务，使用临时 SQLite 库和模拟时钟。正式发布仅更新程序和静态资源，保留各环境独立的数据目录。

static/vue.js 使用 Vue 3.5.22，许可证见 VUE-LICENSE.txt。
