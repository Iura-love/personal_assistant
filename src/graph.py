"""编排层：路由 / Plan-and-Execute / Reflection（LangGraph 实现）。

一次图执行 = 一轮对话，流程：

    START → route ── direct ─────────────────────────→ finalize
                 ── react  ─────────────────────────→ finalize
                 ── plan   → make_plan → execute_step ⇄ reflect → finalize

设计要点：
- 路由是受控单选（direct/react/plan），判断非法自动回退 ROUTE_DEFAULT
- ReAct 执行器带 MAX_REACT_ROUNDS 上限，到顶视为失败
- 反思只在步骤失败后触发，教训注入重试，重试次数受 MAX_REFLECTION_ATTEMPTS 约束
- 节点只做一件事：吃状态、吐状态增量（dict）
"""

import json
import re
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

import prompts
from config import (
    GRAPH_RECURSION_LIMIT,
    MAX_PLAN_STEPS,
    MAX_REACT_ROUNDS,
    MAX_REFLECTION_ATTEMPTS,
    PLAN_REQUIRE_CONFIRM,
    ROUTE_DEFAULT,
)
from llm import deepseek_flash_model
from tools import tool_manager

model = deepseek_flash_model
model_with_tools = tool_manager.bind(deepseek_flash_model)


# ==================== 状态 ====================

class TurnState(TypedDict):
    user_input: str          # 本轮用户输入
    messages: list           # 会话历史（跨轮累积，图内继续追加消息）
    route: str               # direct / react / plan
    plan: list[str]          # 计划步骤（route=plan 时有值）
    step_idx: int            # 当前执行到第几步
    step_ok: bool            # 刚执行的一步是否成功
    attempts: int            # 当前步骤的反思重试次数
    lessons: list[str]       # 反思出的教训（注入重试）
    step_replies: list[str]  # 各步骤的结果
    reply: str               # 最终回复
    status: str              # ok / failed / cancelled


# ==================== 小工具 ====================

def _ask_llm(system: str, user: str, temperature: float = 0.2) -> str:
    """非流式一问一答（路由/计划/反思用）。"""
    resp = model.invoke([SystemMessage(content=system), HumanMessage(content=user)])
    return (resp.content or "").strip()


def _stream_reply(messages: list, runnable=None) -> tuple:
    """流式输出一轮回复，返回 (ai_msg, 文本)。runnable 缺省用裸模型（不带工具）。"""
    runnable = runnable or model
    ai_msg = None
    parts = []
    printed = False
    for chunk in runnable.stream(messages):
        if chunk.content:
            if not printed:
                print("助手：", end="", flush=True)
                printed = True
            print(chunk.content, end="", flush=True)
            parts.append(chunk.content)
        ai_msg = chunk if ai_msg is None else ai_msg + chunk
    print("")
    return ai_msg, "".join(parts).strip()


def _run_react(messages: list) -> str:
    """ReAct 执行器：模型流式输出 + 工具循环，返回最终文字（空串 = 失败）。"""
    rounds = 0
    while rounds < MAX_REACT_ROUNDS:
        rounds += 1
        ai_msg, text = _stream_reply(messages, model_with_tools)
        if ai_msg is None:
            continue
        messages.append(ai_msg)
        if not ai_msg.tool_calls:
            return text
        for call in ai_msg.tool_calls:
            result = tool_manager.dispatch(call)
            print(f"  [调用工具] {call['name']}({call['args']}) = {result}")
            messages.append(ToolMessage(content=result, tool_call_id=call["id"]))
    print(f"  [编排] 工具循环已达 {MAX_REACT_ROUNDS} 轮上限，判为失败")
    return ""


def _parse_steps(text: str) -> list[str]:
    """从 LLM 输出解析 JSON 字符串数组（容忍代码块与杂讯）。"""
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    if not t.startswith("["):
        i, j = t.find("["), t.rfind("]")
        if i == -1 or j == -1:
            return []
        t = t[i : j + 1]
    try:
        data = json.loads(t)
    except Exception:
        return []
    return [str(s).strip() for s in data if str(s).strip()]


def _step_task(state: TurnState, step: str) -> str:
    """把整体任务、当前步骤、教训拼成一条给执行器的指令。"""
    n = len(state["plan"])
    text = f"【整体任务】{state['user_input']}\n【当前步骤】{state['step_idx'] + 1}/{n}：{step}"
    if state["lessons"]:
        text += "\n【历史教训】\n" + "\n".join(f"- {x}" for x in state["lessons"])
    return text


# ==================== 节点 ====================

def route_node(state: TurnState) -> dict:
    """分诊：direct / react / plan。输出非法自动回退。"""
    raw = _ask_llm(prompts.ROUTE_SYSTEM, prompts.ROUTE_USER.format(user_input=state["user_input"]))
    picked = raw.strip().lower().strip("。.！!\"'")
    route = picked if picked in {"direct", "react", "plan"} else ROUTE_DEFAULT
    note = "" if picked == route else f"（判断输出 {raw[:12]!r} 不合法，回退默认档）"
    print(f"  [路由] {route}{note}")
    return {"route": route}


def direct_node(state: TurnState) -> dict:
    """直接回答：不带工具，闲聊/常识走这条。"""
    messages = state["messages"] + [HumanMessage(content=state["user_input"])]
    ai_msg, text = _stream_reply(messages)
    if ai_msg is not None:
        messages.append(ai_msg)
    return {"messages": messages, "reply": text, "status": "ok"}


def react_node(state: TurnState) -> dict:
    """单步任务：ReAct 工具循环。"""
    messages = state["messages"] + [HumanMessage(content=state["user_input"])]
    reply = _run_react(messages)
    return {
        "messages": messages,
        "reply": reply or "（工具循环没能给出答案，换个问法再试试）",
        "status": "ok" if reply else "failed",
    }


def make_plan_node(state: TurnState) -> dict:
    """出计划（JSON 步骤），可选人工确认。解析失败降级为 react。"""
    raw = _ask_llm(
        prompts.PLANNER_SYSTEM.format(max_steps=MAX_PLAN_STEPS),
        prompts.PLANNER_USER.format(user_input=state["user_input"]),
        temperature=0.3,
    )
    steps = _parse_steps(raw)[:MAX_PLAN_STEPS]
    if not steps:
        print("  [编排] 计划解析失败，降级为 react 直接执行")
        return {"route": "react"}

    print(f"  [计划] 共 {len(steps)} 步：")
    for i, s in enumerate(steps, 1):
        print(f"    {i}. {s}")

    if PLAN_REQUIRE_CONFIRM:
        try:
            ok = input("  按此计划执行？(y/N): ").strip().lower() in {"y", "yes"}
        except EOFError:
            ok = False
        if not ok:
            return {"plan": steps, "reply": "好的，先不按这个计划做。你可以告诉我想调整哪里，或者换个说法再让我来。", "status": "cancelled"}

    return {"plan": steps, "step_idx": 0, "attempts": 0, "step_replies": [], "lessons": []}


def execute_step_node(state: TurnState) -> dict:
    """执行计划中的当前步骤（内部仍是 ReAct）。"""
    step = state["plan"][state["step_idx"]]
    print(f"  [步骤 {state['step_idx'] + 1}/{len(state['plan'])}] {step}")
    messages = state["messages"] + [HumanMessage(content=_step_task(state, step))]
    reply = _run_react(messages)
    replies = list(state["step_replies"])
    while len(replies) <= state["step_idx"]:
        replies.append("")
    replies[state["step_idx"]] = reply  # 重试覆盖同一位置，不产生重复
    update = {
        "messages": messages,
        "step_ok": bool(reply),
        "step_replies": replies,
    }
    if reply:
        update["step_idx"] = state["step_idx"] + 1  # 成功才推进
        update["attempts"] = 0
    return update


def reflect_node(state: TurnState) -> dict:
    """失败复盘：产出一条可执行教训，供重试使用。"""
    step = state["plan"][state["step_idx"]]
    lesson = _ask_llm(
        prompts.REFLECTOR_SYSTEM,
        prompts.REFLECTOR_USER.format(
            user_input=state["user_input"],
            step=step,
            failure=f"工具循环 {MAX_REACT_ROUNDS} 轮内没有产出答案",
            lessons="；".join(state["lessons"]) or "（无）",
        ),
    )
    if lesson:
        print(f"  [反思] {lesson}")
        return {"lessons": state["lessons"] + [lesson], "attempts": state["attempts"] + 1}
    return {"attempts": state["attempts"] + 1}


def finalize_node(state: TurnState) -> dict:
    """收尾：计划路线把各步结果合成最终回复。"""
    if state["status"] == "cancelled":
        return {}
    if state["route"] == "plan" and state["step_replies"]:
        done = [r for r in state["step_replies"] if r]
        reply = "\n\n".join(done) if done else "（各步骤均未产出结果）"
        return {"reply": reply, "status": "ok" if done else "failed"}
    return {}


# ==================== 转移条件 ====================

def _after_plan(state: TurnState) -> str:
    """make_plan 之后：出好计划就执行，取消/降级则换路。"""
    if state["status"] == "cancelled":
        return "finish"
    if not state["plan"]:
        return "react"  # 降级
    return "exec"


def _after_step(state: TurnState) -> str:
    """一步执行后：成功且还有步骤 → 下一步；失败且还有重试额度 → 反思；否则收尾。"""
    if state["step_ok"]:
        return "next" if state["step_idx"] < len(state["plan"]) else "finish"
    return "retry" if state["attempts"] < MAX_REFLECTION_ATTEMPTS else "finish"


def _after_reflect(state: TurnState) -> str:
    return "exec"


def _after_route(state: TurnState) -> str:
    return state["route"]


# ==================== 组图 ====================

def build_graph():
    g = StateGraph(TurnState)
    g.add_node("route", route_node)
    g.add_node("direct", direct_node)
    g.add_node("react", react_node)
    g.add_node("make_plan", make_plan_node)
    g.add_node("execute_step", execute_step_node)
    g.add_node("reflect", reflect_node)
    g.add_node("finalize", finalize_node)

    g.add_edge(START, "route")
    g.add_conditional_edges("route", _after_route, {"direct": "direct", "react": "react", "plan": "make_plan"})
    g.add_edge("direct", "finalize")
    g.add_edge("react", "finalize")
    g.add_conditional_edges("make_plan", _after_plan, {"exec": "execute_step", "react": "react", "finish": "finalize"})
    g.add_conditional_edges("execute_step", _after_step, {"next": "execute_step", "retry": "reflect", "finish": "finalize"})
    g.add_conditional_edges("reflect", _after_reflect, {"exec": "execute_step"})
    g.add_edge("finalize", END)
    return g.compile()


graph = build_graph()


def run_turn(user_input: str, messages: list) -> dict:
    """跑一轮对话（一次图执行），返回 {"reply":..., "status":..., "messages":...}。"""
    result = graph.invoke(
        {
            "user_input": user_input,
            "messages": messages,
            "route": "",
            "plan": [],
            "step_idx": 0,
            "step_ok": True,
            "attempts": 0,
            "lessons": [],
            "step_replies": [],
            "reply": "",
            "status": "",
        },
        {"recursion_limit": GRAPH_RECURSION_LIMIT},
    )
    return result
