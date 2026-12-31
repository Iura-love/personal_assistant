"""src 模块配置：可调参数集中在此，改配置不用翻业务代码。

覆盖范围：模型 / Agent 主循环 / 天气工具 / 文档读取工具 / 沙箱。
其他模块各自的配置在它们自己的 config.py 里：
    memory/config.py    记忆抽取、总结、召回
    database/config.py  数据库连接与库名
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# 先加载 .env，下面的 os.getenv 才读得到（重复加载无副作用）
load_dotenv(Path(__file__).resolve().parents[1] / ".env")


# ==================== 模型（llm.py 使用） ====================

# 模型名（DeepSeek 常见：deepseek-flash / deepseek-v4-pro）；.env 的 DEEPSEEK_MODEL 可覆盖
LLM_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
# 服务商标识（langchain 的 provider 名）
LLM_PROVIDER = "deepseek"
# 温度 0~2：越高越发散、越有创意；越低越稳定
LLM_TEMPERATURE = 0.8
# 单次模型请求超时（秒）
LLM_TIMEOUT = 30
# API key 从 .env 的哪个变量读
LLM_API_KEY_ENV = "DEEPSEEK_API_KEY"


# ==================== Agent 主循环（agent.py 使用） ====================

# 用户单条输入的最大长度（字符），超出拒绝
MAX_INPUT_LEN = 2000


# ==================== 天气工具（tools.py 使用） ====================

# wttr.in 查询地址模板，{city} 会被替换成城市名
WEATHER_URL = "https://wttr.in/{city}?format=4"
# 天气查询超时（秒）
WEATHER_TIMEOUT = 10


# ==================== 文档读取工具（tools.py 使用） ====================

# read_notes 返回给模型的内容截断上限（字符），防止灌爆上下文
READ_MAX_OUTPUT = 4000


# ==================== 沙箱（sandbox.py 使用） ====================

# 工作区目录名（相对项目根）：agent 的文件读写只能发生在里面
WORKSPACE_DIR_NAME = "workspace"
# 审计日志目录名（相对项目根）。故意放在工作区外，agent 改不了自己的日志
LOG_DIR_NAME = "logs"
# 单次写入内容上限（字符）
MAX_CONTENT = 50_000
# 单次读取上限（字节）
MAX_READ = 20_000
# 命令输出截断长度（字符）
MAX_OUTPUT = 2_000
# 命令执行超时（秒）
RUN_CMD_TIMEOUT = 15

# 命令白名单：逻辑名 -> 可执行文件。只放真正需要的，删掉即禁止
ALLOWED_EXE = {
    "python": sys.executable,
}

# 工具 -> 允许的文件操作。默认拒绝：没登记的工具一律没有文件权限
# 以后扩展权限（覆盖、删除、执行）在这里登记，不要给工具开后门
FILE_PERMISSIONS = {
    "read_notes": {"read"},
    "list_files": {"read"},
    "save_note": {"write"},
}


# ==================== 编排（graph.py 使用） ====================

# 路由兜底档：路由判断输出非法时使用的默认路线（direct / react / plan）
ROUTE_DEFAULT = "react"
# ReAct 工具循环的最大模型调用轮数：到顶还没答案视为失败（防失控）
MAX_REACT_ROUNDS = 8
# 计划最多拆几步
MAX_PLAN_STEPS = 5
# 单步失败后的反思重试上限（超过就放弃该步）
MAX_REFLECTION_ATTEMPTS = 2
# 执行计划前是否要人工确认（控制台输入 y/N；测试可关）
PLAN_REQUIRE_CONFIRM = True
# 图执行的递归上限（langgraph 的兜底保险丝）
GRAPH_RECURSION_LIMIT = 60
