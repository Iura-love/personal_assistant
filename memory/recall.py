"""读取：召回与上下文组装。

对应问题「怎么拿」：v1 无向量，关键词 ILIKE + 标签命中；
组装时画像 + 钉住记忆必带，其余检索补位，总预算封顶。
"""

import re
from typing import Optional

from .store import normalize_content

from .config import DEFAULT_BUDGET  # 可调参数见 memory/config.py


def _tokens(query: str) -> list[str]:
    """把查询切成可供 ILIKE 的片段。中文单字也有意义，整段兜底。"""
    q = normalize_content(query)
    if not q:
        return []
    parts = re.split(r"[\s,，。；;、/\\|]+", q)
    toks = [p for p in parts if len(p) >= 2]
    return toks if toks else [q]


def recall(conn, query: str, limit: int = 8) -> list[dict]:
    """关键词召回活跃记忆。优先级：importance 高 > 命中数多 > 新。"""
    toks = _tokens(query)
    if not toks:
        return conn.execute(
            "SELECT id, type, content, importance, tags, created_at "
            "FROM memories WHERE status = 'active' "
            "ORDER BY importance DESC, created_at DESC LIMIT %s",
            (limit,),
        ).fetchall()

    # 每个 token 一次 ILIKE，命中越多分越高（bool 要转 int 才能加）
    conds = " OR ".join(["content ILIKE %s"] * len(toks))
    hits_expr = " + ".join(["(content ILIKE %s)::int"] * len(toks))
    params = [f"%{t}%" for t in toks]
    rows = conn.execute(
        f"""
        SELECT id, type, content, importance, tags, created_at,
               ({hits_expr}) AS hits
        FROM memories
        WHERE status = 'active' AND ({conds})
        ORDER BY hits DESC, importance DESC, created_at DESC
        LIMIT %s
        """,
        params + params + [limit],
    ).fetchall()
    return [{k: r[k] for k in r if k != "hits"} for r in rows]


def get_profile(conn) -> str:
    row = conn.execute("SELECT content FROM profile WHERE id = 1").fetchone()
    return (row["content"] or "") if row else ""


def pinned(conn) -> list[dict]:
    return conn.execute(
        "SELECT id, type, content, tags FROM memories "
        "WHERE status = 'active' AND importance = 2 "
        "ORDER BY created_at DESC"
    ).fetchall()


def touch_recalled(conn, ids: list[int]) -> None:
    if not ids:
        return
    conn.execute(
        "UPDATE memories SET last_recalled_at = now() WHERE id = ANY(%s)", (ids,)
    )


def build_context(conn, query: str = "", char_budget: int = DEFAULT_BUDGET) -> str:
    """组装注入 Agent 的记忆块。预算内优先保证画像和钉住记忆。"""
    profile = get_profile(conn)
    pins = pinned(conn)
    hits = recall(conn, query, limit=10) if query else []

    # 召回结果里去掉与钉住重复的
    pin_ids = {p["id"] for p in pins}
    hits = [h for h in hits if h["id"] not in pin_ids]

    sections: list[str] = []
    used = 0

    if profile:
        p = profile.strip()
        block = p if p.startswith("#") else f"## 用户画像\n{p}"
        sections.append(block)
        used += len(block)

    if pins:
        lines = "\n".join(f"- [{p['type']}] {p['content']}" for p in pins)
        block = f"## 重要记忆\n{lines}"
        if used + len(block) <= char_budget:
            sections.append(block)
            used += len(block)

    if hits:
        lines = []
        for h in hits:
            line = f"- [{h['type']}] {h['content']}"
            # 最后一条相关记忆放不下就截断
            if used + len("\n".join(lines + [line])) > char_budget:
                break
            lines.append(line)
        if lines:
            sections.append("## 相关记忆\n" + "\n".join(lines))

    touch_recalled(conn, [h["id"] for h in hits])
    return "\n\n".join(sections)


def search_messages(conn, query: str, session_id: Optional[str] = None, limit: int = 5) -> list[dict]:
    """回查 L0 原话（用户问「我之前说过什么」时用）。"""
    toks = _tokens(query)
    if not toks:
        return []
    conds = " OR ".join(["content ILIKE %s"] * len(toks))
    params = [f"%{t}%" for t in toks]
    sql = (
        "SELECT id, session_id, role, content, created_at FROM messages "
        f"WHERE ({conds})"
    )
    if session_id:
        sql += " AND session_id = %s"
        params.append(session_id)
    sql += " ORDER BY created_at DESC LIMIT %s"
    params.append(limit)
    return conn.execute(sql, params).fetchall()
