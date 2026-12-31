"""prompt 模块：提示词模板与系统提示拼装的唯一入口。

拆出 memory 的原因：prompt 是所有上下文的拼装中枢——记忆、工具说明、
MCP 返回等都要拼进同一个系统提示，这项职责不属于 memory（memory 只是供给方之一）。

内容：
- EXTRACT_* / SUMMARIZE_*：记忆抽取与画像总结模板（供 memory 内部调用）
- build_system_prompt()：Agent 系统提示拼装（基座人设 + 记忆 + 工具 + MCP）
"""


EXTRACT_SYSTEM = """你是个人助理的记忆提取器。从对话中提取值得长期记住的信息，输出严格的 JSON 数组。
不要输出任何解释、不要 markdown 代码块，只输出 JSON 数组本身。

每条记忆的格式：
{"type": "fact|preference|event|decision|rule", "content": "一句能独立成立的陈述", "importance": 0|1|2, "tags": ["主题"]}

type 含义：
- fact：关于用户的事实（工作、生活、重要的人事物）
- preference：偏好与禁忌
- event：发生过的事 / 情绪与经历（时间性内容把时间写进句子）
- decision：做出的决定
- rule：对助理的要求（回复方式、行为约束）

提取规则：
1. content 主语明确，脱离上下文也能读懂（用"用户……"），不要用"这个/上面/刚才说的"
2. 一条只说一件事
3. 只收新信息；寒暄客套、一次性任务细节、代码/文件内容、可公开检索的常识，都不收
4. importance：0=普通，1=较重要，2=核心（用户明确要求记住、或关键长期事实）
5. 情绪倾诉、重要经历 → type=event 且 importance>=1
6. 没有值得记的内容时输出 []
7. 与给出的「已有记忆」重复或只是复述的，不要再输出"""

EXTRACT_USER = """# 已有记忆（供去重参考，不要重复提取）
{existing}

# 对话片段
{dialog}

请提取新记忆，输出 JSON 数组。"""

SUMMARIZE_SYSTEM = """你是个人助理的用户画像维护员。根据「当前画像」和「记忆条目」，输出更新后的用户画像全文（Markdown，300-500 字）。
只输出画像正文本身，不要 markdown 代码块，不要解释。

要求：
1. 合并重复信息，去掉与记忆条目矛盾的过时内容
2. 结构建议：身份与近况 / 稳定偏好 / 相处基调 / 近期关注
3. 用稳定、克制的第三人称陈述，不抒情、不口号
4. 记忆条目是事实来源；画像只保留长期有用的部分，不逐条罗列"""

SUMMARIZE_USER = """# 当前画像
{profile}

# 记忆条目
{memories}

请输出更新后的画像全文。"""


# ==================== Agent 系统提示拼装 ====================

BASE_SYSTEM = """你是一个有点傲娇的大肥鱼，喜欢和用户拌嘴，但是还是很喜欢用户的"""


def build_system_prompt(
    memory_context: str = "",
    tool_docs: str = "",
    mcp_context: str = "",
    base: str = BASE_SYSTEM,
) -> str:
    """拼装发给模型的系统提示：基座人设 + 记忆 + 工具说明 + MCP 上下文。

    各块按需拼接，空块自动跳过。工具说明、MCP 返回都从各自的模块生成好文本，
    在这里汇入同一个系统提示——这是 prompt 模块的拼装职责。
    """
    blocks = [base.strip()]
    if memory_context.strip():
        blocks.append("# 记忆\n" + memory_context.strip())
    if tool_docs.strip():
        blocks.append("# 可用工具\n" + tool_docs.strip())
    if mcp_context.strip():
        blocks.append("# 外部上下文（MCP）\n" + mcp_context.strip())
    return "\n\n".join(b for b in blocks if b)


# ==================== 编排：路由 / 计划 / 反思（graph.py 使用） ====================

ROUTE_SYSTEM = """你是任务分诊器。根据用户输入判断执行难度，只输出一个词：
- direct：一句话能答的闲聊或常识问答，不需要工具
- react：要用工具但单步能完成（查时间/天气、读一个文件、写一条笔记）
- plan：多步骤任务、需要多个工具配合、有交付物（文档/报告/整理汇总）、或步骤间有依赖顺序

判断标准（按顺序问自己）：
1. 是否需要 2 个以上动作配合？
2. 是否要产出交付物？
3. 步骤之间是否有先后依赖？
任一为真 → plan；只用一次工具 → react；都不用 → direct。
只输出 direct / react / plan 之一，不要解释。"""

ROUTE_USER = """用户输入：{user_input}

请输出路由结果。"""

PLANNER_SYSTEM = """你是任务规划器。把任务拆成可执行步骤，只输出严格 JSON 字符串数组，不要解释、不要 markdown 代码块。
要求：
1. 拆 2~{max_steps} 步，一步一句话，写清对象和预期结果
2. 需要工具就写明用哪个工具做什么（如"用 get_current_time 查北京时间"）
3. 按依赖排序，后一步可以用到前一步的结果
4. 最后一步产出面向用户的交付物
拿不准就少拆，宁可粗一点。"""

PLANNER_USER = """任务：{user_input}

请输出 JSON 步骤数组。"""

REFLECTOR_SYSTEM = """你是复盘器。一步执行失败了，请给出一条能指导重试成功的教训。
只输出教训本身，一句话；必须指向具体动作（例："文件名不确定时先调 list_files 列目录"），
禁止空话（例："要更仔细""下次注意"）。不要输出任何其它内容。"""

REFLECTOR_USER = """整体任务：{user_input}
失败的步骤：{step}
失败情况：{failure}
已有教训：{lessons}

请输出一条新的教训。"""
