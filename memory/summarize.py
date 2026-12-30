"""总结：L1 → L2 用户画像。

对应问题里"总结逻辑"：定期把零散记忆归纳成一页稳定的 user.md，
供 build_context 常驻注入。每 SUMMARIZE_EVERY 次抽取自动跑一次，也可手动 force。
"""

from typing import Callable, Optional

import prompts
from .config import SUMMARIZE_TEMPERATURE  # 模板在 src/prompts.py（prompt 拼装模块）

LlmFn = Callable[[str, str], str]


def _default_llm(system: str, user: str) -> str:
    from . import llm
    return llm.chat(system, user, temperature=SUMMARIZE_TEMPERATURE)


def summarize_profile(conn, llm_fn: Optional[LlmFn] = None, force: bool = False) -> bool:
    """归纳/刷新画像。返回是否实际更新。

    没有任何活跃记忆时不覆盖已有画像。
    """
    llm_fn = llm_fn or _default_llm

    mem_rows = conn.execute(
        "SELECT type, content, importance, created_at FROM memories "
        "WHERE status = 'active' ORDER BY importance DESC, created_at DESC LIMIT 100"
    ).fetchall()
    if not mem_rows:
        return False

    cur = conn.execute("SELECT content FROM profile WHERE id = 1").fetchone()
    profile = (cur["content"] if cur else "") or "（暂无画像）"

    mem_lines = "\n".join(
        f"- [{r['type']}|importance={r['importance']}] {r['content']}" for r in mem_rows
    )
    raw = llm_fn(
        prompts.SUMMARIZE_SYSTEM,
        prompts.SUMMARIZE_USER.format(profile=profile, memories=mem_lines),
    ).strip()

    if not raw:
        return False

    conn.execute(
        "INSERT INTO profile (id, content) VALUES (1, %s) "
        "ON CONFLICT (id) DO UPDATE SET content = EXCLUDED.content, updated_at = now()",
        (raw,),
    )
    return True
