"""Web 服务入口：个人全能助手 · 浅色像素风聊天界面。

启动：
    python src/main.py
或：
    uvicorn src.main:app --host 127.0.0.1 --port 8000

职责：HTTP API（会话/消息/流式对话）+ 静态前端。
对话与记忆逻辑复用 agent / memory / tools。
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
_SRC = str(ROOT / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from pydantic import BaseModel, Field

import prompts
from config import MAX_INPUT_LEN
from llm import deepseek_flash_model
from memory import Memory
from tools import tool_map, tools

WEB_DIR = ROOT / "web"

app = FastAPI(title="个人全能助手", version="1.0.0")

# 单例：记忆门面 + 绑定工具的模型
mem = Memory()
model = deepseek_flash_model.bind_tools(tools)

# 会话内存态对话历史（messages 列表，供多轮工具调用）
_chat_histories: dict[str, list] = {}


# ---------- schemas ----------

class SessionCreate(BaseModel):
    title: Optional[str] = None


class SessionPatch(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=MAX_INPUT_LEN)


# ---------- helpers ----------

def render_tool_docs() -> str:
    lines = []
    for t in tools:
        desc = (t.description or "").strip().splitlines()[0] if t.description else ""
        lines.append(f"- {t.name}：{desc}")
    return "\n".join(lines)


def _session_row(conn, session_id: str) -> dict:
    row = conn.execute(
        "SELECT id, title, started_at, ended_at, summary FROM sessions WHERE id = %s",
        (session_id,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "会话不存在")
    return _serialize_session(row)


def _serialize_session(row: dict) -> dict:
    return {
        "id": row["id"],
        "title": row.get("title") or "新对话",
        "started_at": row["started_at"].isoformat() if row.get("started_at") else None,
        "ended_at": row["ended_at"].isoformat() if row.get("ended_at") else None,
        "summary": row.get("summary"),
    }


def _serialize_message(row: dict) -> dict:
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
    }


def _derive_title(text: str) -> str:
    t = " ".join(text.strip().split())
    if len(t) > 24:
        t = t[:24] + "…"
    return t or "新对话"


# ---------- API: sessions ----------

@app.get("/api/sessions")
def list_sessions() -> list[dict]:
    from database import db

    with db.connection() as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.title, s.started_at, s.ended_at, s.summary,
                   COUNT(m.id) AS message_count
            FROM sessions s
            LEFT JOIN messages m ON m.session_id = s.id
            GROUP BY s.id, s.title, s.started_at, s.ended_at, s.summary
            ORDER BY s.started_at DESC
            """
        ).fetchall()
    result = []
    for r in rows:
        item = _serialize_session(r)
        item["message_count"] = r["message_count"]
        result.append(item)
    return result


@app.post("/api/sessions")
def create_session(body: SessionCreate | None = None) -> dict:
    sid = "sess_" + uuid.uuid4().hex[:12]
    title = (body.title.strip() if body and body.title else "新对话") or "新对话"
    mem.start_session(sid)
    from database import db

    with db.connection() as conn:
        conn.execute("UPDATE sessions SET title = %s WHERE id = %s", (title, sid))
        row = conn.execute(
            "SELECT id, title, started_at, ended_at, summary FROM sessions WHERE id = %s",
            (sid,),
        ).fetchone()
    return _serialize_session(row)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str) -> dict:
    from database import db

    with db.connection() as conn:
        return _session_row(conn, session_id)


@app.patch("/api/sessions/{session_id}")
def rename_session(session_id: str, body: SessionPatch) -> dict:
    from database import db

    with db.connection() as conn:
        conn.execute(
            "UPDATE sessions SET title = %s WHERE id = %s",
            (body.title.strip(), session_id),
        )
        return _session_row(conn, session_id)


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str) -> dict:
    from database import db

    _chat_histories.pop(session_id, None)
    with db.connection() as conn:
        row = conn.execute(
            "DELETE FROM sessions WHERE id = %s RETURNING id", (session_id,)
        ).fetchone()
    if not row:
        raise HTTPException(404, "会话不存在")
    return {"ok": True}


@app.get("/api/sessions/{session_id}/messages")
def list_messages(session_id: str) -> list[dict]:
    from database import db

    with db.connection() as conn:
        _session_row(conn, session_id)
        rows = conn.execute(
            """
            SELECT id, role, content, created_at
            FROM messages
            WHERE session_id = %s
            ORDER BY id ASC
            """,
            (session_id,),
        ).fetchall()
    return [_serialize_message(r) for r in rows]


# ---------- API: chat (SSE) ----------

@app.post("/api/chat")
def chat(body: ChatRequest):
    text = body.message.strip()
    if not text:
        raise HTTPException(400, "消息不能为空")
    if len(text) > MAX_INPUT_LEN:
        raise HTTPException(400, f"消息过长，最多 {MAX_INPUT_LEN} 字符")

    session_id = body.session_id
    mem.start_session(session_id)

    # 首条消息时把会话标题改成摘要
    from database import db

    with db.connection() as conn:
        row = conn.execute(
            "SELECT title FROM sessions WHERE id = %s", (session_id,)
        ).fetchone()
        if row and (not row["title"] or row["title"] == "新对话"):
            conn.execute(
                "UPDATE sessions SET title = %s WHERE id = %s",
                (_derive_title(text), session_id),
            )

    mem.add_message(session_id, "user", text)

    history = _chat_histories.setdefault(session_id, [])

    def event_stream() -> AsyncIterator[str]:
        reply_parts: list[str] = []
        tool_events: list[dict] = []
        try:
            system_text = prompts.build_system_prompt(
                memory_context=mem.build_context(text),
                tool_docs=render_tool_docs(),
            )
            if history and isinstance(history[0], SystemMessage):
                history[0] = SystemMessage(content=system_text)
            else:
                history.insert(0, SystemMessage(content=system_text))
            history.append(HumanMessage(content=text))

            yield _sse({"type": "start", "session_id": session_id})

            while True:
                ai_msg = None
                for chunk in model.stream(history):
                    if chunk.content:
                        reply_parts.append(chunk.content)
                        yield _sse({"type": "token", "text": chunk.content})
                    ai_msg = chunk if ai_msg is None else ai_msg + chunk

                if ai_msg is None:
                    break
                history.append(ai_msg)

                if not getattr(ai_msg, "tool_calls", None):
                    break

                for call in ai_msg.tool_calls:
                    tool_fn = tool_map.get(call["name"])
                    if tool_fn is None:
                        result = f"未知工具：{call['name']}"
                    else:
                        try:
                            result = tool_fn.invoke(call["args"])
                        except Exception as e:  # noqa: BLE001
                            result = f"工具执行出错：{e}"
                    event = {
                        "type": "tool",
                        "name": call["name"],
                        "args": call.get("args") or {},
                        "result": str(result),
                    }
                    tool_events.append(event)
                    yield _sse(event)
                    history.append(
                        ToolMessage(content=str(result), tool_call_id=call["id"])
                    )

            reply = "".join(reply_parts).strip()
            if reply:
                mem.add_message(session_id, "assistant", reply)
            mem.maybe_extract(session_id)
            yield _sse(
                {
                    "type": "done",
                    "text": reply,
                    "tools": tool_events,
                }
            )
        except Exception as e:  # noqa: BLE001
            yield _sse({"type": "error", "message": str(e)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _sse(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


# ---------- API: misc ----------

@app.get("/api/profile")
def get_profile() -> dict:
    return {"content": mem.get_profile()}


@app.get("/api/memories")
def list_memories(limit: int = 20) -> list[dict]:
    from database import db

    with db.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, type, content, importance, tags, created_at
            FROM memories
            WHERE status = 'active'
            ORDER BY importance DESC, created_at DESC
            LIMIT %s
            """,
            (max(1, min(limit, 100)),),
        ).fetchall()
    out = []
    for r in rows:
        out.append(
            {
                "id": r["id"],
                "type": r["type"],
                "content": r["content"],
                "importance": r["importance"],
                "tags": list(r["tags"] or []),
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
        )
    return out


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


# ---------- static frontend ----------

@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")


if __name__ == "__main__":
    main()
