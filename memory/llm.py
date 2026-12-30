"""DeepSeek 调用（OpenAI 兼容 HTTP，非流式）。

职责边界：只管一次 chat 请求。抽取/总结模块通过它拿文本，
也可注入自定义 llm_fn(system, user) -> str 替换实现。
"""

import json
import os

import requests
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from .config import LLM_API_URL as API_URL, LLM_MODEL as MODEL, LLM_TIMEOUT  # 可调参数见 memory/config.py


def chat(system: str, user: str, temperature: float = 0.2) -> str:
    """一次非流式对话，返回 assistant 文本。"""
    resp = requests.post(
        API_URL,
        headers={
            "Authorization": f"Bearer {os.getenv('DEEPSEEK_API_KEY')}",
            "Content-Type": "application/json",
        },
        json={
            "model": MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "stream": False,
        },
        timeout=LLM_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]
