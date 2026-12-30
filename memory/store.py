"""写入：会话 / 消息 / 记忆。

对应问题「怎么存」：消息只追加进 L0；记忆写入 L1 并用唯一索引兜底去重；
"记住/忘掉"是人工通道，优先级高于抽取。
"""

import re
import uuid
from typing import Iterable, Optional

VALID_TYPES = {"fact", "preference", "event", "decision", "rule"}


def new_session_id() -> str:
    return "sess_" + uuid.uuid4().hex[:12]


def normalize_content(content: str) -> str:
    return re.sub(r"\s+", " ", content.strip())


def create_session(conn, session_id: Optional[str] = None) -> str:
    sid = session_id or new_session_id()
    conn.execute(
        "INSERT INTO sessions (id) VALUES (%s) ON CONFLICT (id) DO NOTHING", (sid,)
    )
    return sid


def end_session(conn, session_id: str) -> None:
    conn.execute(
        "UPDATE sessions SET ended_at = now() WHERE id = %s AND ended_at IS NULL",
        (session_id,),
    )


def add_message(conn, session_id: str, role: str, content: str) -> int:
    if role not in {"user", "assistant", "system"}:
        raise ValueError(f"role 必须是 user/assistant/system，收到 {role!r}")
    if not content or not content.strip():
        raise ValueError("content 不能为空")
    create_session(conn, session_id)  # 保证外键存在
    row = conn.execute(
        "INSERT INTO messages (session_id, role, content) VALUES (%s, %s, %s) RETURNING id",
        (session_id, role, content),
    ).fetchone()
    return row["id"]


def add_memory(
    conn,
    content: str,
    type: str = "fact",
    importance: int = 0,
    tags: Optional[Iterable[str]] = None,
    confidence: float = 1.0,
    source_session: Optional[str] = None,
) -> Optional[int]:
    """写入一条 L1。已存在相同 content 的活跃记忆则跳过（返回 None）。"""
    if type not in VALID_TYPES:
        raise ValueError(f"type 必须是 {sorted(VALID_TYPES)}，收到 {type!r}")
    content = normalize_content(content)
    if not content:
        raise ValueError("content 不能为空")
    tags = [t.strip() for t in (tags or []) if t and t.strip()]
    row = conn.execute(
        """
        INSERT INTO memories (type, content, importance, tags, confidence, source_session)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (content) WHERE status = 'active' DO NOTHING
        RETURNING id
        """,
        (type, content, int(importance), tags, float(confidence), source_session),
    ).fetchone()
    return row["id"] if row else None


def remember(conn, content: str, type: str = "rule", tags: Optional[Iterable[str]] = None) -> Optional[int]:
    """用户明确说「记住 X」→ 直接钉住（importance=2）。"""
    return add_memory(conn, content, type=type, importance=2, tags=tags, confidence=1.0)


def forget(conn, key: str | int) -> list[dict]:
    """用户说「忘掉 X」→ 软删。key 可以是记忆 id，或要匹配的文本片段。
    返回被删掉的记忆列表（供确认展示）。
    """
    if isinstance(key, int) or (isinstance(key, str) and key.isdigit()):
        rows = conn.execute(
            "UPDATE memories SET status = 'deleted', updated_at = now() "
            "WHERE id = %s AND status = 'active' RETURNING id, content",
            (int(key),),
        ).fetchall()
    else:
        like = f"%{normalize_content(key)}%"
        rows = conn.execute(
            "UPDATE memories SET status = 'deleted', updated_at = now() "
            "WHERE status = 'active' AND content ILIKE %s RETURNING id, content",
            (like,),
        ).fetchall()
    return rows
