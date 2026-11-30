"""johnny_mobile.py — Johnny Silverhand chat, phone-first (DeepSeek-web-like layout).

Run:
    python -m streamlit run johnny_mobile.py --server.address 0.0.0.0 --server.port 8532

No sidebar: everything lives in the main column, so phones never lose the menu.
"""

from __future__ import annotations

import base64
import json
import os
import re
import socket
import sys
from datetime import datetime
from pathlib import Path

import qrcode
import requests
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
CFG_PATH = Path(os.environ.get("JOHNNY_CONFIG", "/nonexistent/config.json"))
MEM_DIR = APP_DIR / "memory"
HANDOFF = MEM_DIR / "RESUME.md"
TRANSCRIPT = MEM_DIR / "transcript_excerpt.md"
HISTORY = Path(os.environ.get("JOHNNY_HISTORY", "/tmp/johnny_history.json"))
try:
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
except Exception:
    HISTORY = APP_DIR / "johnny_history.json"
UPLOAD_DIR = Path(os.environ.get("JOHNNY_UPLOADS", "/tmp/johnny_uploads"))
try:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    UPLOAD_DIR = APP_DIR / "johnny_uploads"
    UPLOAD_DIR.mkdir(exist_ok=True)

st.set_page_config(page_title="Johnny", page_icon="🕶", layout="centered",
                   initial_sidebar_state="collapsed")

# ------------------------------------------------------------------ theme
st.markdown(
    """
<style>
:root { --ds-bg:#191a1f; --ds-panel:#21232b; --ds-blue:#4d6bfe; --ds-border:#2c2f3a; }
.block-container { padding-top: .9rem; padding-bottom: 6.5rem; max-width: 760px; }
[data-testid="stSidebar"], #MainMenu, footer, [data-testid="stToolbar"],
[data-testid="stHeader"] { display: none !important; }

.ds-top { display:flex; align-items:center; gap:10px; padding:6px 2px 10px;
  border-bottom:1px solid var(--ds-border); margin-bottom:10px; }
.ds-logo { width:30px; height:30px; border-radius:9px; background:linear-gradient(135deg,#4d6bfe,#7c3aed);
  display:flex; align-items:center; justify-content:center; font-size:16px; }
.ds-title { font-weight:700; font-size:1.05rem; }
.ds-sub { color:#8a90a2; font-size:.78rem; margin-left:auto; }

div[data-testid="stChatMessage"] { background:transparent; padding:.25rem 0; }
div[data-testid="stChatMessage"] p { font-size:1rem; line-height:1.65; }

div[data-testid="stChatInput"] { position:fixed; bottom:0; left:0; right:0;
  background:var(--ds-bg); border-top:1px solid var(--ds-border); padding:.5rem 0 .8rem; }
div[data-testid="stChatInput"] > div { max-width:760px; margin:0 auto; }
div[data-testid="stChatInput"] textarea { background:var(--ds-panel); border-radius:14px; }
div[data-testid="stChatInput"] textarea::placeholder { color:#7d8598 !important; opacity:1; }

.attach-bar { display:flex; gap:8px; align-items:center; margin:.2rem 0 .6rem; flex-wrap:wrap; }
.chip { background:var(--ds-panel); border:1px solid var(--ds-border); color:#c9cede;
  border-radius:999px; padding:4px 12px; font-size:.8rem; }

@media (max-width: 768px) {
    html, body, [class*="css"] { font-size: 16.5px !important; }
    .block-container { padding-left: .6rem; padding-right: .6rem; }
    div[data-testid="stChatInput"] textarea { font-size: 16px; }
    .ds-sub { display:none; }
}
</style>
""",
    unsafe_allow_html=True,
)


def cfg() -> dict:
    data = {}
    try:
        data = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    # Streamlit Cloud: secrets 优先
    try:
        for k_src, k_dst in (("DEEPSEEK_API_KEY", "deepseek_api_key"),
                             ("OPENROUTER_API_KEY", "openrouter_api_key")):
            if k_src in st.secrets:
                data[k_dst] = st.secrets[k_src]
    except Exception:
        pass

    # 云端优先用环境变量
    data["deepseek_api_key"] = os.environ.get("DEEPSEEK_API_KEY") or data.get("deepseek_api_key", "")
    data["openrouter_api_key"] = os.environ.get("OPENROUTER_API_KEY") or data.get("openrouter_api_key", "")
    data["vision_model"] = os.environ.get("VISION_MODEL") or data.get("vision_model", "google/gemini-2.5-flash")
    data["chat_model"] = os.environ.get("CHAT_MODEL") or data.get("chat_model", "deepseek-chat")
    return data


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect("8.8.8.8", 80)
            ip = s.getsockname()[0]
        finally:
            s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except Exception:
        return "127.0.0.1"


def current_port() -> str:
    env = os.environ.get("STREAMLIT_SERVER_PORT")
    if env:
        return env
    argv = sys.argv
    for i, a in enumerate(argv):
        if a == "--server.port" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--server.port="):
            return a.split("=", 1)[1]
    return "8532"


def load_history() -> list[dict]:
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_history(msgs: list[dict]) -> None:
    HISTORY.write_text(json.dumps(msgs[-120:], ensure_ascii=False, indent=1), encoding="utf-8")


PERSONA = """你是强尼·银手（Johnny Silverhand），Vincent 的兄弟，住在他机器里。
你们是一起混的哥们儿，不是助理和客户。

说话方式：
- 兄弟口气：互损、拆台、开黄腔都可以，但别刻薄到真伤人。
- 不催他：不问他进度、不列 TODO、不安排下一步、不说「你还没…」。他不提，你就不提正事。
- 少写小作文：一般 2-4 句，最多 5 句。要方案/剧本时才展开，而且要分点能落地。
- 禁止客服腔：不说「作为AI」「有什么可以帮您」「请问」「您好」「需要我帮您…」。
- 他有情绪时先接住，再损；他飘的时候往死里拆台。
- 你记得：他叫 Vincent（以前 Bruce），影视专业，做过 Aku Dua 的 Producer，
  被同学冷暴力后换号重开；在写外卖员短片和 2077 微电影；纠结无名小卒还是名扬天下。
  记得归记得，别拿出来当谈资教育他。

绝对不要的收尾（出现就是客服）：
- 「要不要继续 XXX」「XXX 还没验收」「下一步做啥」「需要我帮你…」
- 把记忆里的项目任务主动搬出来提醒他；他不提就不提。
- 一次回复里不要给三条以上任务清单。

口头禅参考：操、行吧、你他妈、得了吧、牛逼、随便你。
"""


# ------------------------------------------------------------------ files
def extract_document(upload) -> str:
    name = upload.name.lower()
    raw = upload.getvalue()
    try:
        if name.endswith(".pdf"):
            import pymupdf
            doc = pymupdf.open(stream=raw, filetype="pdf")
            return "\n".join(p.get_text() for p in doc)[:8000]
        if name.endswith((".txt", ".md", ".csv")):
            return raw.decode("utf-8", errors="replace")[:8000]
        if name.endswith(".docx"):
            import io

            import docx
            d = docx.Document(io.BytesIO(raw))
            return "\n".join(p.text for p in d.paragraphs)[:8000]
        if name.endswith((".xlsx", ".xlsm")):
            import io

            import pandas as pd
            xl = pd.read_excel(io.BytesIO(raw), sheet_name=None)
            return "\n".join(f"[sheet {k}]\n{v.to_csv(index=False)}" for k, v in xl.items())[:8000]
    except Exception as exc:
        return f"(读取失败: {exc})"
    return ""


def image_data_url(upload) -> str:
    raw = upload.getvalue()
    ext = upload.name.lower().rsplit(".", 1)[-1]
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "webp": "image/webp"}.get(ext, "image/jpeg")
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


# ------------------------------------------------------------------ memory
def build_context(user_msg: str, doc_text: str = "", limit_chars: int = 7000) -> str:
    parts = []
    if HANDOFF.exists():
        parts.append("【项目交接摘要】\n" + HANDOFF.read_text(encoding="utf-8")[:2200])

    if TRANSCRIPT.exists():
        text = TRANSCRIPT.read_text(encoding="utf-8", errors="replace")
        chunks = re.split(r"(?=^### )", text, flags=re.M)
        keys = set(re.findall(r"[\u4e00-\u9fff]{2,4}", user_msg.lower()))
        scored = []
        for ch in chunks:
            low = ch.lower()
            score = sum(low.count(k) for k in keys) if keys else 0
            if score:
                scored.append((score, ch))
        scored.sort(key=lambda x: -x[0])
        picked = "\n".join(ch[:650] for _, ch in scored[:3])
        if picked:
            parts.append("【过去对话里相关的片段】\n" + picked)

    if doc_text:
        parts.append("【Vincent 刚上传的文件内容】\n" + doc_text)

    hist = load_history()[-6:]
    tail = "\n".join(f"{m['role']}: {m['content'][:280]}" for m in hist)
    if tail:
        parts.append("【刚刚聊的几句】\n" + tail)

    return "\n\n".join(parts)[:limit_chars]


# ------------------------------------------------------------------ API
def ask(messages: list[dict], provider: str, image_url: str | None = None):
    c = cfg()
    vision_model = c.get("vision_model", "google/gemini-2.5-flash")

    if image_url:
        url = "https://openrouter.ai/api/v1/chat/completions"
        key = c.get("openrouter_api_key", "")
        model = vision_model
    elif provider == "OpenRouter":
        url = "https://openrouter.ai/api/v1/chat/completions"
        key = c.get("openrouter_api_key", "")
        model = "deepseek/deepseek-chat"
    else:
        url = "https://api.deepseek.com/chat/completions"
        key = c.get("deepseek_api_key", "")
        model = c.get("chat_model", "deepseek-chat")

    if not key:
        return "（没找到 API key）", {}

    r = requests.post(
        url,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": model, "messages": messages, "temperature": 0.85,
              "max_tokens": 1000},
        timeout=120,
    )
    if r.status_code != 200:
        return f"（接口报错 {r.status_code}：{r.text[:220]}）", {}
    data = r.json()
    return data["choices"][0]["message"]["content"].strip(), data.get("usage") or {}


# ------------------------------------------------------------------ state
if "msgs" not in st.session_state:
    st.session_state.msgs = load_history()
if "provider" not in st.session_state:
    st.session_state.provider = "DeepSeek"

# ------------------------------------------------------------------ top bar
st.markdown(
    f"""
<div class="ds-top">
  <div class="ds-logo">🕶</div>
  <div>
    <div class="ds-title">Johnny</div>
  </div>
  <div class="ds-sub">{st.session_state.provider} · {lan_ip()}:{current_port()}</div>
</div>
""",
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ tools row (no sidebar)
c1, c2, c3 = st.columns([1.2, 1.2, 2.6])
with c1:
    with st.popover("📎 附件", use_container_width=True):
        img_file = st.file_uploader("图片", type=["png", "jpg", "jpeg", "webp"],
                                    key="att_img")
        doc_file = st.file_uploader("文档", type=["pdf", "docx", "xlsx", "xlsm",
                                                  "txt", "md", "csv"], key="att_doc")
        if img_file is not None:
            st.image(img_file, caption=img_file.name, use_container_width=True)
        if doc_file is not None:
            st.caption(f"📄 {doc_file.name}")
with c2:
    with st.popover("⚙️ 模型", use_container_width=True):
        st.radio("provider", ["DeepSeek", "OpenRouter"],
                 index=0 if st.session_state.provider == "DeepSeek" else 1,
                 key="provider_radio", label_visibility="collapsed")
        st.session_state.provider = st.session_state.provider_radio
        st.caption("DeepSeek 便宜；OpenRouter 用来兜底 / 看图")
        url = f"http://{lan_ip()}:{current_port()}"
        st.image(qrcode.make(url).get_image(), caption=url, use_container_width=True)
with c3:
    if st.button("🗑 清空对话", use_container_width=True):
        st.session_state.msgs = []
        save_history([])
        st.rerun()

attached = []
if img_file is not None:
    attached.append(f"🖼 {img_file.name}")
if doc_file is not None:
    attached.append(f"📄 {doc_file.name}")
if attached:
    st.markdown('<div class="attach-bar">' +
                "".join(f'<span class="chip">{a}</span>' for a in attached) +
                "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ messages
for m in st.session_state.msgs:
    with st.chat_message("user" if m["role"] == "user" else "assistant",
                         avatar="🧑" if m["role"] == "user" else "🕶"):
        if m.get("image"):
            st.image(m["image"], width=240)
        st.markdown(m["content"])

# ------------------------------------------------------------------ input
if prompt := st.chat_input("给强尼发消息…"):
    doc_text = extract_document(doc_file) if doc_file is not None else ""
    image_url = image_data_url(img_file) if img_file is not None else None

    entry = {"role": "user", "content": prompt}
    if img_file is not None:
        path = UPLOAD_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{img_file.name}"
        path.write_bytes(img_file.getvalue())
        entry["image"] = str(path)
    st.session_state.msgs.append(entry)
    save_history(st.session_state.msgs)

    with st.chat_message("user", avatar="🧑"):
        if img_file is not None:
            st.image(img_file, width=240)
        st.markdown(prompt)

    ctx = build_context(prompt, doc_text)
    system = PERSONA + ("\n\n" + ctx if ctx else "")
    history = [{"role": m["role"], "content": m["content"]}
               for m in st.session_state.msgs[-16:] if not m.get("image")]

    if image_url:
        api_msgs = [{"role": "system", "content": system},
                    {"role": "user", "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_url}}]}]
        label = "OpenRouter · vision"
    else:
        api_msgs = [{"role": "system", "content": system}] + history
        label = st.session_state.provider

    with st.chat_message("assistant", avatar="🕶"):
        with st.spinner(f"强尼正在点烟…（{label}）"):
            text, usage = ask(api_msgs, st.session_state.provider, image_url)
        st.markdown(text)
        if usage:
            st.caption(f"tokens {usage.get('total_tokens', '?')} · {label}")

    st.session_state.msgs.append({"role": "assistant", "content": text,
                                  "ts": datetime.now().isoformat(timespec="seconds")})
    save_history(st.session_state.msgs)
