"""memory 模块配置：抽取 / 总结 / 召回的可调参数集中在此。

其它模块的配置：src/config.py（模型、工具、沙箱）、database/config.py（数据库）。
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# 先加载 .env，下面的 os.getenv 才读得到
load_dotenv(Path(__file__).resolve().parents[1] / ".env")


# ==================== 抽取时机（extract.py 使用） ====================

# 未提取消息攒到这么多条就自动抽取一次 L1 记忆
EXTRACT_THRESHOLD = 10
# 每成功抽取这么多次，自动做一次画像总结（L1 -> L2）
SUMMARIZE_EVERY = 3
# 单次抽取最多喂给模型的对话文本（字符），超长截断
MAX_DIALOG_CHARS = 12000


# ==================== 召回预算（recall.py 使用） ====================

# build_context 注入的记忆块字符预算（画像 + 钉住 + 相关，超出裁剪）
DEFAULT_BUDGET = 1500


# ==================== 记忆模型（llm.py / extract.py / summarize.py 使用） ====================

# OpenAI 兼容接口地址；.env 的 DEEPSEEK_BASE_URL 可覆盖
LLM_API_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/chat/completions")
# 模型名；.env 的 DEEPSEEK_MODEL 可覆盖
LLM_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
# 请求超时（秒）
LLM_TIMEOUT = 120
# 记忆抽取的温度：低一点，输出更稳定（JSON 更可靠）
EXTRACT_TEMPERATURE = 0.2
# 画像总结的温度：略高一点，文字更顺
SUMMARIZE_TEMPERATURE = 0.3
