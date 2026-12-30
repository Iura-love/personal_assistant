# personal_assistant

个人全能助手 · 浅色简约 Web 端

## 启动（Web 前端）

```bash
# 激活 conda 环境
conda activate agent_learn

# 项目根目录
python src/main.py
# 浏览器打开 http://127.0.0.1:8000
```

也可用 uvicorn：

```bash
conda activate agent_learn
uvicorn src.main:app --host 127.0.0.1 --port 8000
```

## 依赖

```bash
conda activate agent_learn
pip install fastapi uvicorn sse-starlette python-multipart
pip install langchain langchain-deepseek psycopg python-dotenv
pip install pandas openpyxl python-docx pypdf
```

## 环境变量

复制 `.env.example` 为 `.env`，填入：

- `DEEPSEEK_API_KEY`：DeepSeek API Key
- `DATABASE_URL`：PostgreSQL 连接串（默认本地）

## 功能

- 会话管理（DeepSeek 风格）：新建 / 切换 / 重命名 / 删除
- 流式对话 + 工具调用展示（天气、时间、笔记、工作区文件）
- 记忆系统（L0 消息 / L1 记忆 / L2 画像），会话自动落库
- 浅色简约 UI：蓝 / 白 / 粉，微交互动效（anime.js）、气泡提示（floating-ui）、shimmer 质感（magicui 思路）

## 目录

```
src/main.py       Web 入口（FastAPI）
web/              前端静态资源（HTML / CSS / JS）
database/         PostgreSQL 连接与 schema
memory/           记忆抽取 / 召回 / 画像
src/agent.py      控制台版对话（可选）
```
