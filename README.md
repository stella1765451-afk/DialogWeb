# Gemini Chat

一个用 Streamlit + Gemini API 搭建的对话应用，类似 Gemini Pro 网页版。

## 功能

- ✨ **动态模型列表**：自动从 Gemini API 拉取可用模型，新模型上线无需改代码
- 🖼️ **多模态输入**：支持图片、PDF、文档、代码、音频、视频
- 🌊 **流式输出**：边生成边显示，体验和官方网页一致
- 💬 **完整对话历史**：保留多轮上下文
- ⚙️ **可调参数**：temperature、max tokens、system prompt
- 🔒 **API Key 隔离**：通过 Streamlit Secrets 管理，不进代码仓库

## 快速开始

### 1. 拿 API Key

去 [Google AI Studio](https://aistudio.google.com/apikey) 创建一个免费 API Key。

### 2. 本地运行

```bash
git clone <你的仓库>
cd gemini-chat
pip install -r requirements.txt

# 创建 secrets 文件（不要提交！）
mkdir -p .streamlit
echo 'GEMINI_API_KEY = "你的key"' > .streamlit/secrets.toml

streamlit run app.py
```

### 3. 部署到 Streamlit Cloud

1. 把代码推到 GitHub（确保 `.streamlit/secrets.toml` 没被提交）
2. 打开 [share.streamlit.io](https://share.streamlit.io/)，用 GitHub 登录
3. New app → 选仓库 → 主文件填 `app.py`
4. Advanced settings → Secrets 里粘贴：
   ```toml
   GEMINI_API_KEY = "你的key"
   ```
5. Deploy，几十秒后得到 `https://xxx.streamlit.app`

## 文件说明

```
gemini-chat/
├── app.py                  # 主程序
├── requirements.txt        # Python 依赖
├── .streamlit/
│   ├── config.toml        # Streamlit 配置（上传上限 500MB）
│   └── secrets.toml       # ⚠️ API Key（gitignore，本地用）
├── .gitignore
└── README.md
```

## 加访问密码（可选）

在 `app.py` 开头加一段：

```python
PWD = st.secrets.get("ACCESS_PASSWORD")
if PWD:
    pwd = st.sidebar.text_input("访问密码", type="password")
    if pwd != PWD:
        st.sidebar.warning("请输入密码")
        st.stop()
```

然后在 Secrets 里加 `ACCESS_PASSWORD = "你的密码"`。
