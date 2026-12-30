"""个人助理记忆系统 v1（pgsql 存储，无向量 / 无 skill）。

对应设计的四个问题：
- 怎么存：add_message / remember / add_memory
- 怎么拿：build_context / recall / search_messages
- 怎么提取：maybe_extract / extract_now（LLM 抽取 L0 → L1）
- 什么时候提取：每轮后 maybe_extract；会话结束 end_session 时必提取；
  未提取消息 ≥ 10 条也会中途提取；画像每 3 次抽取自动总结

用法：
    from memory import Memory

    mem = Memory()
    sid = mem.start_session()
    mem.add_message(sid, "user", "我下周五要交报告")
    mem.add_message(sid, "assistant", "好的，到时候提醒你")
    ctx = mem.build_context("报告")          # 注入给模型的上下文块
    mem.end_session(sid)                     # 结束会话 → 自动提取记忆
"""

from typing import Callable, Iterable, Optional
import sys
from pathlib import Path

# 保证无论从哪个 cwd/import 方式进来，都能找到项目根的 database 包
_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
# prompt 模块在 src/prompts.py，同样要能从任意入口 import 到
_SRC = str(Path(__file__).resolve().parent.parent / 'src')
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from database import db
from memory.config import DEFAULT_BUDGET
from memory import extract as _extract
from memory import recall as _recall
from memory import store as _store
from memory import summarize as _summarize

LlmFn = Callable[[str, str], str]

__all__ = ["Memory", "db"]


class Memory:
    """记忆门面。内部每次操作用短连接，调用方无需管连接生命周期。"""

    def __init__(self, llm_fn: Optional[LlmFn] = None):
        """llm_fn 可注入自定义模型调用（system, user) -> str，默认走 DeepSeek。"""
        self.llm_fn = llm_fn
        db.ensure_database()

    # ---------- 存 ----------
    def start_session(self, session_id: Optional[str] = None) -> str:
        with db.connection() as conn:
            return _store.create_session(conn, session_id)

    def add_message(self, session_id: str, role: str, content: str) -> int:
        with db.connection() as conn:
            return _store.add_message(conn, session_id, role, content)

    def remember(self, content: str, type: str = "rule", tags: Optional[Iterable[str]] = None) -> Optional[int]:
        """用户说「记住 X」→ 钉住（importance=2）。"""
        with db.connection() as conn:
            return _store.remember(conn, content, type=type, tags=tags)

    def forget(self, key: str | int) -> list[dict]:
        """用户说「忘掉 X」→ 软删。返回删掉的内容供确认。"""
        with db.connection() as conn:
            return _store.forget(conn, key)

    # ---------- 拿 ----------
    def recall(self, query: str, limit: int = 8) -> list[dict]:
        with db.connection() as conn:
            return _recall.recall(conn, query, limit=limit)

    def build_context(self, query: str = "", char_budget: int = DEFAULT_BUDGET) -> str:
        """组装注入 Agent 的记忆块（画像 + 钉住 + 相关，预算封顶）。"""
        with db.connection() as conn:
            return _recall.build_context(conn, query=query, char_budget=char_budget)

    def search_messages(self, query: str, session_id: Optional[str] = None, limit: int = 5) -> list[dict]:
        """回查 L0 原话。"""
        with db.connection() as conn:
            return _recall.search_messages(conn, query, session_id=session_id, limit=limit)

    def get_profile(self) -> str:
        with db.connection() as conn:
            return _recall.get_profile(conn)

    # ---------- 提取与时机 ----------
    def maybe_extract(self, session_id: Optional[str] = None, force: bool = False) -> dict:
        """每轮对话结束后调用。未达阈值会跳过（不调 LLM）。"""
        with db.connection() as conn:
            return _extract.maybe_extract(
                conn, session_id=session_id, force=force, llm_fn=self.llm_fn
            )

    def extract_now(self, session_id: Optional[str] = None) -> dict:
        """立刻抽取全部未处理消息。"""
        with db.connection() as conn:
            return _extract.extract_now(conn, session_id=session_id, llm_fn=self.llm_fn)

    def summarize_profile(self) -> bool:
        """手动刷新用户画像。"""
        with db.connection() as conn:
            return _summarize.summarize_profile(conn, llm_fn=self.llm_fn, force=True)

    def end_session(self, session_id: str) -> dict:
        """结束会话：标记结束 + 必提取。返回提取结果。"""
        with db.connection() as conn:
            _store.end_session(conn, session_id)
            result = _extract.maybe_extract(
                conn, session_id=None, on_session_end=True, llm_fn=self.llm_fn
            )
        return result
