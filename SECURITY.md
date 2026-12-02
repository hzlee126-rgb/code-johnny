# SECURITY.md — 剧组 App 服务器安全基线

> 适用：89.251.25.49（Ubuntu 18.04 + Docker + Caddy + Fail2ban）
> 目标：任何新服务上线前，必须满足本文件的最低要求。

---

## 0. 一句话总览

```
公网只开 2222(SSH) / 80 / 443
应用只监听 127.0.0.1，由 Caddy 反代
SSH 只认 key，端口 2222，3 次失败封 6 小时
HTTP 单 IP 超 60 次/分钟封 1 小时
密钥只放 secrets.toml（600）或环境变量
报错不暴露路径与代码
```

---

## 1. 网络层（UFW）

```bash
ufw status
# 22 已删除，只留：
# 2222/tcp ALLOW
# 80/tcp   ALLOW
# 443/tcp  ALLOW
# Default: deny (incoming)
```

规则：

- 新服务**不要**直接 `-p 0.0.0.0:PORT` 暴露；改成 `-p 127.0.0.1:PORT:PORT`
- 需要公网访问 → 走 Caddy 反代 + HTTPS
- 新增端口前先想清楚：真的需要公网吗？

## 2. SSH

```bash
grep -E '^Port|^PasswordAuthentication|^PermitRootLogin' /etc/ssh/sshd_config
# Port 2222
# PasswordAuthentication no
# PermitRootLogin prohibit-password
```

- 只允许 ed25519 key
- 本地私钥：`~/.ssh/id_ed25519_crew`
- 本机别名：`ssh crew-vps`
- 换端口流程：**先 UFW 放行新端口 → 改配置 → sshd -t → 重启 → 新端口验证 → 最后删旧端口**

## 3. Fail2ban

| Jail | 触发 | 封禁 |
|---|---|---|
| sshd | 3 次认证失败 / 10 分钟 | 6 小时 |
| caddy-ratelimit | 60 请求 / 60 秒 | 1 小时 |

```bash
fail2ban-client status
fail2ban-client status sshd
fail2ban-client unban <IP>     # 误封时解封
```

日志轮转：`/etc/logrotate.d/caddy`（每日，保留 7 天，压缩）

## 4. HTTPS 与响应头（Caddy）

```
89-251-25-49.sslip.io {
    encode gzip
    header {
        X-Content-Type-Options nosniff
        X-Frame-Options SAMEORIGIN
        Referrer-Policy no-referrer
        Permissions-Policy "geolocation=(), microphone=(), camera=()"
        -Server
    }
    log { output file /var/log/caddy/access.log
          format console }
    reverse_proxy 127.0.0.1:8501
}
```

- 证书由 Let's Encrypt 自动签发续期（Caddy 内建）
- 只暴露 HTTPS；HTTP 会被 Caddy 自动跳转

## 5. 应用层（Streamlit）

`/root/crew_app/.streamlit/config.toml`：

```toml
[server]
headless = true
enableCors = true
enableXsrfProtection = true
enableStaticServing = false
fileWatcherType = "none"

[client]
showErrorDetails = false     # 报错不露代码路径
toolbarMode = "minimal"

[browser]
gatherUsageStats = false
```

启动方式（只绑本机）：

```bash
docker run -d --name crewapp --restart unless-stopped \
  -p 127.0.0.1:8501:8501 \
  -v /root/crew_app:/app crewapp:3
```

## 6. 密钥管理

| 位置 | 权限 | 内容 |
|---|---|---|
| `/root/crew_app/.streamlit/secrets.toml` | `600 root:root` | Google OAuth、Telegram token、admin chat id |
| 容器环境变量 | 进程内 | DeepSeek / OpenRouter key、bot token |

铁律：

- 源码里**绝不**出现 key（`grep -r "sk-" .` 必须为空）
- 不把 `secrets.toml` 提交到 Git（`.gitignore` 已含）
- 不在前端 HTML / print 里输出环境变量
- 定期轮换：DeepSeek / OpenRouter / Telegram / Google Secret

## 7. 数据隔离

所有业务表都带 `group_id`，查询必须带：

```sql
WHERE group_id = ?
```

审批通过时也只在目标组插入 `group_members`，不能跨组。

## 8. 备份

```bash
# 每日备份 crew.db（建议加 cron）
cp /root/crew_app/crew.db /root/backup/crew-$(date +%F).db
```

保留 7 天；重要拍摄前手动备份一次。

## 9. 新服务上线的 Checklist

- [ ] 只监听 `127.0.0.1`
- [ ] 经 Caddy 反代，走 HTTPS
- [ ] 密钥走 secrets / env，不进代码
- [ ] 报错详情关闭（showErrorDetails=false 或等价配置）
- [ ] 需要的端口加入 UFW（尽量不加）
- [ ] 加进 Fail2ban（有日志可统计的话）
- [ ] 数据按 tenant/group 隔离
- [ ] 备份覆盖到新数据

## 10. 事件响应

```bash
# 谁在打
tail -f /var/log/caddy/access.log
journalctl -u ssh -n 50

# 封一个 IP（临时）
ufw deny from <IP> to any

# 解封
fail2ban-client unban <IP>
ufw delete deny from <IP> to any
```

发现异常：

1. 先断：`ufw default deny incoming`（保留已放行规则）
2. 再查日志与 `docker ps`
3. 轮换所有 key
4. 从备份恢复数据库

---

_最后更新：2026-12-02 · 本文件同时存放于本地仓库与服务器 /root/SECURITY.md_
