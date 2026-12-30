"""提取：L0 → L1 的异步蒸馏。

对应问题「怎么提取 / 什么时候提取」：
- 怎么提取：把未处理消息交给 LLM，产出 JSON 记忆数组，校验后写入 L1
- 什么时候提取：maybe_extract() 在每轮结束后调用——
  未提取消息 ≥ 阈值，或会话结束（end_session 后），或手动 force 时才真正跑。
  失败不标记 extracted，下一轮自动重试。
"""

import json
import re
from typing import Callable, Optional

import prompts  # 模板在 src/prompts.py（prompt 拼装模块）
from .store import add_memory, normalize_content, VALID_TYPES

# 时机阈值
from .config import EXTRACT_TEMPERATURE, EXTRACT_THRESHOLD, MAX_DIALOG_CHARS, SUMMARIZE_EVERY  # 可调参数见 memory/config.py

LlmFn = Callable[[str, str], str]


def _default_llm(system: str, user: str) -> str:
    from . import llm
    return llm.chat(system, user, temperature=EXTRACT_TEMPERATURE)


def parse_memories(raw: str) -> list[dict]:
    """从 LLM 输出里解析 JSON 数组；容忍 markdown 代码块包裹。"""
    text = raw.strip()
    # 剥掉 ```json ... ```
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    # 兜底：截取第一个 [ 到最后一个 ]
    if not text.startswith("["):
        i, j = text.find("["), text.rfind("]")
        if i == -1 or j == -1:
            raise ValueError(f"输出不是 JSON 数组：{raw[:200]!r}")
        text = text[i : j + 1]
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("输出必须是 JSON 数组")
    return data


def _format_dialog(rows: list[dict]) -> str:
    lines = []
    for r in rows:
        who = {"user": "用户", "assistant": "助理", "system": "系统"}.get(r["role"], r["role"])
        lines.append(f"{who}：{r['content']}")
    return "\n".join(lines)


def _existing_memories(conn, limit: int = 30) -> str:
    rows = conn.execute(
        "SELECT type, content FROM memories WHERE status = 'active' "
        "ORDER BY importance DESC, created_at DESC LIMIT %s",
        (limit,),
    ).fetchall()
    if not rows:
        return "（暂无）"
    return "\n".join(f"- [{r['type']}] {r['content']}" for r in rows)


def extract_now(
    conn,
    session_id: Optional[str] = None,
    llm_fn: Optional[LlmFn] = None,
) -> dict:
    """立刻抽取当前所有未处理消息。返回 {extracted, skipped, errors, summarize}。"""
    llm_fn = llm_fn or _default_llm

    sql = (
        "SELECT id, session_id, role, content FROM messages WHERE NOT extracted "
        + ("AND session_id = %s " if session_id else "")
        + "ORDER BY id LIMIT 500"
    )
    rows = conn.execute(sql, (session_id,) if session_id else ()).fetchall()
    if not rows:
        return {"extracted": 0, "message_ids": [], "errors": [], "summarized": False}

    dialog = _format_dialog(rows)
    if len(dialog) > MAX_DIALOG_CHARS:
        dialog = dialog[:MAX_DIALOG_CHARS]

    user_msg = prompts.EXTRACT_USER.format(
        existing=_existing_memories(conn), dialog=dialog
    )
    raw = llm_fn(prompts.EXTRACT_SYSTEM, user_msg)

    try:
        items = parse_memories(raw)
    except (ValueError, json.JSONDecodeError) as e:
        # 不标记 extracted，留给下一轮重试
        return {
            "extracted": 0,
            "message_ids": [],
            "errors": [f"解析失败：{e}"],
            "summarized": False,
        }

    inserted, errors = [], []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"第{i}条不是对象：{item!r}")
            continue
        content = normalize_content(str(item.get("content", "")))
        typ = item.get("type", "fact")
        if typ not in VALID_TYPES:
            typ = "fact"
        if not content:
            errors.append(f"第{i}条 content 为空")
            continue
        try:
            imp = int(item.get("importance", 0))
        except (TypeError, ValueError):
            imp = 0
        imp = max(0, min(2, imp))
        tags = item.get("tags") or []
        if not isinstance(tags, list):
            tags = []
        new_id = add_memory(
            conn,
            content=content,
            type=typ,
            importance=imp,
            tags=[str(t) for t in tags],
            confidence=float(item.get("confidence", 0.8)),
            source_session=rows[0]["session_id"],
        )
        if new_id is not None:
            inserted.append(new_id)

    # 成功处理完才标记（解析失败上面已 return）
    ids = [r["id"] for r in rows]
    conn.execute("UPDATE messages SET extracted = TRUE WHERE id = ANY(%s)", (ids,))

    # 抽取计数 +1，够次数则总结画像
    meta = conn.execute(
        "SELECT value FROM memory_meta WHERE key = 'extract_runs'"
    ).fetchone()
    runs = int(meta["value"]) if meta else 0
    runs += 1
    conn.execute(
        "INSERT INTO memory_meta (key, value) VALUES ('extract_runs', %s) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
        (str(runs),),
    )

    summarized = False
    if inserted and runs % SUMMARIZE_EVERY == 0:
        from .summarize import summarize_profile
        summarized = summarize_profile(conn, llm_fn=llm_fn)

    return {
        "extracted": len(inserted),
        "message_ids": ids,
        "errors": errors,
        "summarized": summarized,
    }


def maybe_extract(
    conn,
    session_id: Optional[str] = None,
    force: bool = False,
    on_session_end: bool = False,
    llm_fn: Optional[LlmFn] = None,
) -> dict:
    """时机判断入口：每轮对话结束后调用。

    - on_session_end=True（end_session 之后）→ 必提取
    - force=True → 必提取
    - 否则仅当未提取消息 ≥ EXTRACT_THRESHOLD 才提取
    """
    row = conn.execute("SELECT count(*) AS n FROM messages WHERE NOT extracted").fetchone()
    pending = row["n"] if row else 0

    if not (force or on_session_end or pending >= EXTRACT_THRESHOLD):
        return {"skipped": True, "pending": pending, "extracted": 0}

    result = extract_now(conn, session_id=session_id, llm_fn=llm_fn)
    result["skipped"] = False
    result["pending"] = pending
    return result
