"""LLM 调用：模型初始化。

职责边界：只管模型的构造与配置（参数在 config.py）。
对话循环、工具调度、记忆注入在 agent.py（主入口）。
"""

from langchain.chat_models import init_chat_model
import os

from config import LLM_API_KEY_ENV, LLM_MODEL, LLM_PROVIDER, LLM_TEMPERATURE, LLM_TIMEOUT

# 初始化模型
deepseek_flash_model = init_chat_model(
    model = LLM_MODEL,
    model_provider = LLM_PROVIDER,
    api_key = os.getenv(LLM_API_KEY_ENV),
    temperature = LLM_TEMPERATURE,
    timeout = LLM_TIMEOUT,
)
