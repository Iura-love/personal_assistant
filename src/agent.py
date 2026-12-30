"""主入口（控制台）：个人全能助手。

整合四块：模型（llm）+ 工具（tools/sandbox）+ 记忆（memory/database）+ prompt 拼装（prompts）。
运行：python src/agent.py
（main.py 留给后续 web 端可视化，cli 暂不做）
"""

import sys
from pathlib import Path

# 让 memory / database 等根目录包可被 import
_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

import prompts
from config import MAX_INPUT_LEN
from llm import deepseek_flash_model
from memory import Memory
from tools import tool_map, tools



def render_tool_docs() -> str:
    """把工具清单渲染成文本，拼进系统提示的「可用工具」块。"""
    lines = []
    for t in tools:
        desc = (t.description or "").strip().splitlines()[0] if t.description else ""
        lines.append(f"- {t.name}：{desc}")
    return "\n".join(lines)


def chat_turn(model, messages: list, user_input: str) -> str:
    """跑一轮对话（含工具循环），流式打印，返回最终回复文本。"""
    reply_parts = []  # 模型开口说的文字（可能先说一句再开工单，最终答复也在这里）
    while True:
        ai_msg = None
        printed = False
        for chunk in model.stream(messages):
            if chunk.content:
                if not printed:
                    print("助手：", end="", flush=True)
                    printed = True
                print(chunk.content, end="", flush=True)
                reply_parts.append(chunk.content)
            # 用 + 累加碎片，工具调用的参数 JSON 会被自动合并解析
            ai_msg = chunk if ai_msg is None else ai_msg + chunk
        print("")
        messages.append(ai_msg)

        if not ai_msg.tool_calls:
            break

        for call in ai_msg.tool_calls:
            tool_fn = tool_map.get(call["name"])
            if tool_fn is None:
                result = f"未知工具：{call['name']}"
            else:
                try:
                    result = tool_fn.invoke(call["args"])
                except Exception as e:
                    result = f"工具执行出错：{e}"
            print(f"  [调用工具] {call['name']}({call['args']}) = {result}")
            messages.append(ToolMessage(content=str(result), tool_call_id=call["id"]))

    return "".join(reply_parts).strip()


def main() -> None:
    mem = Memory()
    sid = mem.start_session()
    model = deepseek_flash_model.bind_tools(tools)
    messages: list = []

    print(f"个人全能助手已启动（会话 {sid}，输入 exit 退出）")
    try:
        while True:
            try:
                user_input = input("我：").strip()
            except EOFError:
                break
            if not user_input:
                print("（输入为空，请重新输入）")
                continue
            if len(user_input) > MAX_INPUT_LEN:
                print(f"（输入过长，最多 {MAX_INPUT_LEN} 字符，当前 {len(user_input)}）")
                continue
            if user_input.lower() in {"exit", "quit"}:
                break

            # --- 记忆：用户消息落 L0，并按本轮问题召回相关记忆 ---
            mem.add_message(sid, "user", user_input)
            system_text = prompts.build_system_prompt(
                memory_context=mem.build_context(user_input),
                tool_docs=render_tool_docs(),
            )
            # 每轮刷新系统提示：记忆按 query 召回，内容会变
            if messages and isinstance(messages[0], SystemMessage):
                messages[0] = SystemMessage(content=system_text)
            else:
                messages.insert(0, SystemMessage(content=system_text))
            messages.append(HumanMessage(content=user_input))

            # --- 对话 + 工具循环 ---
            reply = chat_turn(model, messages, user_input)

            # --- 记忆：回复落 L0，轮末按阈值抽取 L1 ---
            if reply:
                mem.add_message(sid, "assistant", reply)
            mem.maybe_extract(sid)
    except KeyboardInterrupt:
        print("")
    finally:
        result = mem.end_session(sid)  # 收尾：强制把未提取的对话蒸馏成记忆
        print(f"会话已结束（本次对话已归档，新提取记忆 {result.get('extracted', 0)} 条）。")


if __name__ == "__main__":
    main()
