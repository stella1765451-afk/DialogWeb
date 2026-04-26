"""
Gemini Chat - 一个类似 Gemini Pro 的 Streamlit 对话应用
支持：动态模型列表、多模态输入（图片/文件/PDF/音视频）、流式输出、对话历史
"""
import os
import re
import tempfile
from pathlib import Path

import streamlit as st
from google import genai
from google.genai import types

# ============================================================
# 页面配置
# ============================================================
st.set_page_config(
    page_title="Gemini Chat",
    page_icon="✨",
    layout="wide",
)

# ============================================================
# 初始化客户端
# ============================================================
API_KEY = st.secrets.get("GEMINI_API_KEY", os.getenv("GEMINI_API_KEY"))
if not API_KEY:
    st.error("⚠️ 请在 Streamlit Secrets 或环境变量中配置 `GEMINI_API_KEY`")
    st.info(
        "本地运行：在 `.streamlit/secrets.toml` 中添加 "
        "`GEMINI_API_KEY = \"你的key\"`\n\n"
        "Streamlit Cloud：在 App 的 Settings → Secrets 中添加同样内容"
    )
    st.stop()


@st.cache_resource
def get_client():
    """复用同一个 client，避免重复初始化"""
    return genai.Client(api_key=API_KEY)


client = get_client()

# ============================================================
# 动态拉取模型列表（带缓存 + 兜底）
# ============================================================
# 兜底列表：万一 list_models 调用失败，至少有这些可用
FALLBACK_MODELS = {
    "Gemini 3.1 Pro Preview (最强)": "gemini-3.1-pro-preview",
    "Gemini 3.1 Flash Lite Preview (快)": "gemini-3.1-flash-lite-preview",
    "Gemini 2.5 Pro": "gemini-2.5-pro",
    "Gemini 2.5 Flash": "gemini-2.5-flash",
    "Gemini 2.5 Flash-Lite": "gemini-2.5-flash-lite",
}


def _pretty_name(model_id: str) -> str:
    """把 'gemini-3.1-pro-preview' 变成 'Gemini 3.1 Pro Preview'"""
    name = model_id.replace("models/", "").replace("-", " ")
    # 把数字版本号保留小写，其他词首字母大写
    parts = []
    for word in name.split():
        if re.match(r"^\d", word):
            parts.append(word)
        else:
            parts.append(word.capitalize())
    return " ".join(parts)


def _model_priority(model_id: str) -> tuple:
    """
    用于排序：版本号大的、Pro 优先于 Flash 优先于 Lite，preview 排在 stable 后面
    返回的 tuple 越小越靠前
    """
    mid = model_id.lower()

    # 提取版本号，例如 "gemini-3.1-pro" -> 3.1
    version_match = re.search(r"gemini-(\d+(?:\.\d+)?)", mid)
    version = float(version_match.group(1)) if version_match else 0.0

    # 等级：pro=0, flash=1, flash-lite=2, 其他=3
    if "flash-lite" in mid:
        tier = 2
    elif "pro" in mid:
        tier = 0
    elif "flash" in mid:
        tier = 1
    else:
        tier = 3

    # stable 优先于 preview/experimental
    is_unstable = 1 if ("preview" in mid or "exp" in mid) else 0

    # 版本越大越靠前 → 用负数
    return (-version, tier, is_unstable, mid)


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_available_models() -> dict[str, str]:
    """
    从 Gemini API 拉取所有可用于 generateContent 的文本对话模型。
    过滤掉：embedding、tts、image 生成、视频生成、audio-only 等非对话模型。
    缓存 1 小时。
    """
    try:
        models = client.models.list()
    except Exception as e:
        st.warning(f"拉取模型列表失败，使用兜底列表：{e}")
        return FALLBACK_MODELS

    result: dict[str, str] = {}
    for m in models:
        model_id = m.name.replace("models/", "")
        mid_lower = model_id.lower()

        # 只保留 gemini 系列
        if not mid_lower.startswith("gemini"):
            continue

        # 必须支持 generateContent
        actions = getattr(m, "supported_actions", None) or \
                  getattr(m, "supported_generation_methods", None) or []
        if actions and "generateContent" not in actions:
            continue

        # 过滤明显不是对话用的变体
        skip_keywords = [
            "embedding", "embed", "tts", "image-generation",
            "image-preview", "live", "native-audio", "aqa",
            "thinking-exp",  # 老的实验性 thinking 模型，已被 3.x 取代
        ]
        if any(kw in mid_lower for kw in skip_keywords):
            continue

        # 跳过 1.x 系列（已下线）和 2.0（即将下线）
        if re.match(r"^gemini-1\.", mid_lower):
            continue

        result[_pretty_name(model_id)] = model_id

    if not result:
        return FALLBACK_MODELS

    # 按优先级排序
    sorted_items = sorted(result.items(), key=lambda kv: _model_priority(kv[1]))
    return dict(sorted_items)


# ============================================================
# 侧边栏
# ============================================================
with st.sidebar:
    st.title("⚙️ 设置")

    col_a, col_b = st.columns([3, 1])
    with col_a:
        st.caption("模型列表每小时自动刷新")
    with col_b:
        if st.button("🔄", help="立即刷新模型列表"):
            fetch_available_models.clear()
            st.rerun()

    available_models = fetch_available_models()
    model_display_name = st.selectbox(
        "选择模型",
        options=list(available_models.keys()),
        index=0,
    )
    model_id = available_models[model_display_name]
    st.caption(f"`{model_id}`")

    st.divider()

    temperature = st.slider("Temperature", 0.0, 2.0, 1.0, 0.1)
    max_tokens = st.number_input(
        "Max Output Tokens", 256, 65536, 8192, 256
    )
    system_prompt = st.text_area(
        "System Prompt（可选）",
        value="",
        height=100,
        placeholder="你是一个乐于助人的助手……",
    )

    st.divider()
    if st.button("🗑️ 清空对话", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    with st.expander("ℹ️ 关于"):
        st.markdown(
            "- 支持图片、PDF、文档、音视频等多模态输入\n"
            "- 图片直接 inline 传输，大文件走 File API\n"
            "- 流式输出，对话历史保留在当前会话\n"
            "- API Key 通过 Streamlit Secrets 注入，不存代码里"
        )

# ============================================================
# 会话状态
# ============================================================
if "messages" not in st.session_state:
    st.session_state.messages = []

# ============================================================
# 主界面
# ============================================================
st.title(f"✨ Gemini Chat")
st.caption(f"当前模型：**{model_display_name}**")

# 文件上传区
uploaded_files = st.file_uploader(
    "📎 上传图片或文件（可选，多选）",
    type=[
        # 图片
        "png", "jpg", "jpeg", "webp", "gif", "heic", "heif",
        # 文档
        "pdf", "txt", "md", "csv", "json", "xml", "html",
        # 代码
        "py", "js", "ts", "java", "cpp", "c", "go", "rs", "rb", "php",
        "css", "sql", "sh", "yaml", "yml", "toml",
        # 音频
        "mp3", "wav", "m4a", "flac", "ogg", "aac",
        # 视频
        "mp4", "mov", "avi", "mkv", "webm", "mpeg",
    ],
    accept_multiple_files=True,
    help="图片直接随消息发送；PDF/音视频等大文件会先上传到 Gemini File API",
)

# ============================================================
# 渲染历史消息
# ============================================================
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        for img_bytes in msg.get("images", []):
            st.image(img_bytes, width=320)
        for fname in msg.get("file_names", []):
            st.caption(f"📎 `{fname}`")
        st.markdown(msg["content"])


# ============================================================
# 把上传的文件转成 Gemini 的 parts
# ============================================================
def files_to_parts(files) -> tuple[list, list[bytes], list[str]]:
    """
    返回 (gemini_parts, image_previews_for_ui, file_names_for_ui)
    图片 < 7MB 用 inline；其他用 File API 上传
    """
    parts = []
    image_previews = []
    file_names = []

    for f in files:
        file_bytes = f.read()
        f.seek(0)  # 重置以防再次读取
        file_names.append(f.name)

        is_image = f.type and f.type.startswith("image/")
        # 小图直接 inline；大图或非图走 File API
        if is_image and len(file_bytes) < 7 * 1024 * 1024:
            parts.append(
                types.Part.from_bytes(data=file_bytes, mime_type=f.type)
            )
            image_previews.append(file_bytes)
        else:
            suffix = Path(f.name).suffix or ""
            with tempfile.NamedTemporaryFile(
                delete=False, suffix=suffix
            ) as tmp:
                tmp.write(file_bytes)
                tmp_path = tmp.name
            try:
                uploaded = client.files.upload(file=tmp_path)
                parts.append(uploaded)
                if is_image:
                    image_previews.append(file_bytes)
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    return parts, image_previews, file_names


# ============================================================
# 构造 Gemini API 需要的 contents
# ============================================================
def build_contents() -> list:
    """从 session_state.messages 构造 API 调用用的 contents"""
    contents = []
    for msg in st.session_state.messages:
        role = "user" if msg["role"] == "user" else "model"
        msg_parts = msg.get("parts") or [msg["content"]]
        contents.append({"role": role, "parts": msg_parts})
    return contents


# ============================================================
# 处理用户输入
# ============================================================
prompt = st.chat_input("输入你的问题…")

if prompt:
    # 1. 处理上传的文件
    with st.spinner("处理上传文件..." if uploaded_files else ""):
        file_parts, image_previews, file_names = (
            files_to_parts(uploaded_files) if uploaded_files else ([], [], [])
        )

    # 2. 组装这一轮的 parts：先文本，再文件
    user_parts = [prompt] + file_parts

    # 3. 写入历史
    st.session_state.messages.append({
        "role": "user",
        "content": prompt,
        "images": image_previews,
        "file_names": file_names,
        "parts": user_parts,
    })

    # 4. 渲染用户消息
    with st.chat_message("user"):
        for img in image_previews:
            st.image(img, width=320)
        for fname in file_names:
            st.caption(f"📎 `{fname}`")
        st.markdown(prompt)

    # 5. 调用 Gemini，流式输出
    with st.chat_message("assistant"):
        placeholder = st.empty()
        full_response = ""

        config = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=int(max_tokens),
            system_instruction=(
                system_prompt.strip() if system_prompt.strip() else None
            ),
        )

        try:
            stream = client.models.generate_content_stream(
                model=model_id,
                contents=build_contents(),
                config=config,
            )
            for chunk in stream:
                if chunk.text:
                    full_response += chunk.text
                    placeholder.markdown(full_response + "▌")
            placeholder.markdown(full_response)
        except Exception as e:
            error_msg = f"❌ 调用出错：`{e}`"
            placeholder.error(error_msg)
            full_response = error_msg

    # 6. 写入助手回复
    st.session_state.messages.append({
        "role": "assistant",
        "content": full_response,
        "images": [],
        "file_names": [],
        "parts": [full_response],
    })
