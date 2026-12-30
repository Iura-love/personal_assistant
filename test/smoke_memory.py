"""v1 冒烟测试：不调真实 LLM（抽取/总结用假 llm_fn），只验证存/取/提取链路。

运行：D:\\Anaconda\\envs\\agent_learn\\python.exe test/smoke_memory.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory import Memory


def fake_llm(system: str, user: str) -> str:
    """按 prompt 类型返回固定合法 JSON / 画像文本。"""
    if "记忆提取器" in system:
        return (
            '[{"type": "fact", "content": "用户下周五要交项目报告", '
            '"importance": 1, "tags": ["工作"]}, '
            '{"type": "preference", "content": "用户喜欢先给结论再解释", '
            '"importance": 1, "tags": ["沟通"]}]'
        )
    return "## 用户画像\n用户是工程师，近期在赶报告，喜欢简洁直接的沟通。"


def main() -> None:
    mem = Memory(llm_fn=fake_llm)

    sid = mem.start_session("smoke_test")
    mem.add_message(sid, "user", "我下周五要交项目报告，有点焦虑")
    mem.add_message(sid, "assistant", "别急，到时候我提醒你")
    print("存消息 ok, session =", sid)

    rid = mem.remember("用户讨厌被催", type="preference", tags=["沟通"])
    print("remember ok, id =", rid)

    hits = mem.recall("催")
    print("recall(催) 命中:", [h["content"] for h in hits])

    ctx = mem.build_context("报告")
    print("--- build_context ---")
    print(ctx)
    print("--- 字符数:", len(ctx))

    # 未达阈值应跳过（不调 LLM）
    r = mem.maybe_extract()
    print("maybe_extract(未达阈值):", r)

    # 强制提取（走 fake_llm）
    r = mem.extract_now()
    print("extract_now:", r)

    hits = mem.recall("报告")
    print("recall(提取后 报告) 命中:", [h["content"] for h in hits])

    # 去重：同内容再提取应 0 新增
    r = mem.extract_now()
    print("extract_now(去重):", r)

    mem.summarize_profile()
    print("profile:", mem.get_profile()[:60], "...")

    gone = mem.forget("催")
    print("forget:", gone)

    gone2 = mem.end_session(sid)
    print("end_session:", gone2)

    print("\nSMOKE OK")


if __name__ == "__main__":
    main()
