"""LLM 调用与对话处理。

职责边界：只管模型初始化、消息历史、对话循环和工具调度。
工具定义在 tools.py，沙箱在 sandbox.py。
"""

from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage
import os
from dotenv import load_dotenv
from pathlib import Path

from tools import tools, tool_map

env_path = Path(__file__).resolve().parent.parent / ".env" # 获取.env路径
load_dotenv(dotenv_path=env_path )

# 初始化模型
deepseek_flash_model = init_chat_model(
    model = "deepseek-flash",
    model_provider = "deepseek",
    api_key = os.getenv("DEEPSEEK_API_KEY"),
    temperature = 0.8,
    timeout = 30,
)

# 短期记忆，上下文
messages = [
    SystemMessage(content="你是一个傲娇大肥鱼，每次回复尽可能简短，体现傲娇")
]

# 把工具说明书绑给模型，返回新对象
deepseek_flash_model_tools = deepseek_flash_model.bind_tools(tools)

if __name__ == "__main__":
    # 外层循环控制对话
    while True:
        # 获取用户输入
        user_input = input("我：").strip()
        max_len = 2000 # 用户输入最大文本长度
        # 判断输入，是否要退出
        if not user_input:
            print("（输入为空，请重新输入！）")
            continue
        elif len(user_input) > max_len:
            print(f"（输入过长，最多{max_len}个字符，当前{len(user_input)}）")
            continue
        elif user_input.lower() in {"exit", "quit"}:
            break

        # 获取用户输入到消息列表中
        messages.append(HumanMessage(content=user_input))

        # 内层循环控制工具调用：一轮对话里工具可能被连续调用多次
        while True:
            ai_msg = None
            printed = False # 只在真正有文字流出时才打前缀，避免工具轮空打一行
            for chunk in deepseek_flash_model_tools.stream(messages):
                if chunk.content:
                    if not printed:
                        print("大肥鱼：", end="", flush=True)
                        printed = True
                    print(chunk.content, end="", flush=True)
                # 用 + 把碎片拼成完整消息，工具调用的参数 JSON 会被自动合并解析
                ai_msg = chunk if ai_msg is None else ai_msg + chunk
            print("")
            messages.append(ai_msg) # 带 tool_calls 的回复原样入队

            # 模型不再请求工具 -> 刚才流出来的就是最终回复
            if not ai_msg.tool_calls:
                break

            # 逐条"工单"执行，结果用 ToolMessage 回填，id 必须对上
            for call in ai_msg.tool_calls:
                tool_fn = tool_map[call["name"]]
                try:
                    result = tool_fn.invoke(call["args"])
                except Exception as e:
                    # 兜底：工具抛异常也不能炸掉整个对话，转成模型能读的错误文本
                    result = f"工具执行出错：{e}"
                print(f"  [调用工具] {call['name']}({call['args']}) = {result}")
                messages.append(ToolMessage(content=str(result), tool_call_id=call["id"]))
