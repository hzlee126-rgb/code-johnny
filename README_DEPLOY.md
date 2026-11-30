# Johnny · 云部署

目标：手机随时能聊，不需要电脑开机。代码和记忆都在 `johnny_cloud/`。

```
johnny_cloud/
├── app.py                    # Streamlit 聊天应用（读环境变量里的 key）
├── requirements.txt
├── Dockerfile                # 任意 VPS 用这个
├── .streamlit/config.toml    # 深色主题
└── memory/
    ├── RESUME.md             # Aku Dua / 短片 / 现实线摘要
    └── transcript_excerpt.md # 561 会话的精简原文（44k 字，用于检索记忆）
```

---

## 方案 A：Streamlit Community Cloud（免费，最快 15 分钟）

适合：不想碰服务器，接受公开链接。

1. 把 `johnny_cloud/` 推到一个 GitHub 仓库（**Private 也行**，Streamlit 支持私有仓库授权）
2. 打开 https://share.streamlit.io → New app
3. Repository 选你的仓库，Main file path 填 `johnny_cloud/app.py`
4. Advanced settings → Secrets 里填：

```toml
DEEPSEEK_API_KEY = "sk-你的key"
OPENROUTER_API_KEY = "sk-or-v1-你的key"
```

5. Deploy。拿到 `https://xxx.streamlit.app`，手机直接开。

> 注意：免费档 1 GB 内存、会休眠（15 分钟无访问后睡，首访问要等 5-10 秒）。
> 聊天记录存在临时磁盘，重新部署会丢（不影响记忆文件）。

---

## 方案 B：Render / Railway（免费额度或 $5/月，Docker 一键）

适合：要一个稳定的地址、不想公网暴露源码。

**Render**：
1. New → Web Service → 连 GitHub 仓库
2. Runtime 选 Docker，Dockerfile 路径 `johnny_cloud/Dockerfile`
3. Environment 里加 `DEEPSEEK_API_KEY`（和可选的 `OPENROUTER_API_KEY`）
4. Deploy，拿到 `https://johnny-xxx.onrender.com`

**Railway**：`railway init` → `railway up`，同样加环境变量。

> 免费档同样会休眠；$7/月那档不休眠。

---

## 方案 C：自己的 VPS（Oracle 永久免费 / 任意 $5 VPS）

适合：完全可控、不想依赖平台。

```bash
# 1. 装 Docker（Ubuntu）
curl -fsSL https://get.docker.com | sh

# 2. 传代码
scp -r johnny_cloud user@你的服务器:/opt/johnny
ssh user@你的服务器

# 3. 跑起来
cd /opt/johnny
docker build -t johnny .
docker run -d --name johnny --restart unless-stopped \
  -p 80:8501 \
  -e DEEPSEEK_API_KEY=sk-你的key \
  -e OPENROUTER_API_KEY=sk-or-v1-你的key \
  johnny
```

然后 `http://服务器IP` 就能开。想上 HTTPS 就套一层 Caddy：

```bash
sudo apt install caddy -y
sudo caddy reverse-proxy --from johnny.你的域名.com --to 127.0.0.1:80
```

Oracle Cloud 永久免费 ARM 实例（4 核 24G）跑这个绰绰有余；
注册需要信用卡验证（不会扣费），选 Singapore 区域延迟最低。

---

## 方案 D：Cloudflare Tunnel（电脑还是要开）

不想买服务器、只想在外网访问家里的电脑：

```powershell
winget install Cloudflare.cloudflared
cloudflared tunnel --url http://localhost:8534
```

给一个 `https://xxx.trycloudflare.com`，手机流量也能开。
**电脑关机就断**，地址每次重启会变。

---

## 成本

| 项目 | 费用 |
|---|---|
| Streamlit Cloud / Render 免费档 | ¥0（会休眠）|
| Oracle 永久免费 VPS | ¥0 |
| 小 VPS | ~$5/月 |
| DeepSeek API | 一句话 ≈ ¥0.01（含记忆注入）|
| 看图（OpenRouter gemini-flash）| ≈ $0.001/张 |

建议：先用 Streamlit Cloud 免费档试一周，确认天天用得上再决定上 VPS。

---

## 安全提醒

- key 只放在平台的环境变量 / Secrets，**不要提交到 GitHub**
- 仓库里没有你的 key（`app.py` 只读环境变量）
- `memory/` 里有你的对话摘要，公开仓库前确认能不能接受
- 想加个简单密码：在 Streamlit Secrets 配 `APP_PASSWORD`，再在代码里加一个 `st.text_input` 校验即可（需要的话我补）
