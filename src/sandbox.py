"""沙箱关卡：agent 碰文件、碰进程的唯一出口。

核心设计：工具不直接操作 OS，一律调用本模块。
即使工具写错、模型被骗、参数被注入，越权操作也会在这里被拦下。
配套说明文档见 docs/沙箱详解.md。
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# ==================== 边界定义 ====================

ROOT = Path(__file__).resolve().parent.parent

WORKSPACE_DIR = ROOT / "workspace"
WORKSPACE_DIR.mkdir(exist_ok=True)
WORKSPACE = WORKSPACE_DIR.resolve()  # 必须 resolve，后面复查越界要靠它

# 审计日志放在工作区之外：agent 读不到也改不了，日志才可信
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)
AUDIT_LOG = LOG_DIR / "audit.log"

TMP_DIR = WORKSPACE / ".tmp"
TMP_DIR.mkdir(exist_ok=True)

# ==================== 校验用的常量 ====================

# Windows 保留设备名：用作文件名会引发不可控行为
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
ILLEGAL_CHARS = set('<>:"|?*')  # 反斜杠是路径分隔符，不在此列，后面会先统一掉

MAX_CONTENT = 50_000   # 写入内容长度上限（字符）
MAX_READ = 20_000      # 单次读取上限（字节）
MAX_OUTPUT = 2_000     # 命令输出截断长度（字符）

# 命令白名单：逻辑名 -> 可执行文件绝对路径。只放真正需要的，随时可以删
ALLOWED_EXE: dict[str, str] = {
    "python": sys.executable,
}

# 白名单里的 exe 也要禁掉危险选项：python -c 可以执行任意代码字符串
FORBIDDEN_ARGS = {"-c", "-i"}

# 子进程环境：只给最小必要变量。绝不继承完整环境，否则 DEEPSEEK_API_KEY 等
# 密钥可能被子进程打印出来、再进入模型上下文
CLEAN_ENV = {
    "PATH": os.environ.get("PATH", ""),
    "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
    "TEMP": str(TMP_DIR),
    "TMP": str(TMP_DIR),
}


# ==================== 权限登记表 ====================

# 工具名 -> 允许的文件操作。默认拒绝：未登记的工具一律没有文件权限。
# 以后扩展权限（覆盖、删除、执行……）在这里登记，不要给工具开后门。
FILE_PERMISSIONS = {
    "read_notes": {"read"},
    "list_files": {"read"},
    "save_note": {"write"},
}


def require_permission(tool_name: str, op: str) -> None:
    """检查工具是否被授予某项文件操作权限，未授予则拒绝（fail-closed）。"""
    allowed = FILE_PERMISSIONS.get(tool_name, set())
    if op not in allowed:
        audit("permission", f"{tool_name} 请求 {op}", "拒绝")
        raise PermissionError(f"工具「{tool_name}」未被授予 {op} 权限")


# ==================== 审计 ====================

def audit(action: str, detail: str, result: str = "ok") -> None:
    """记录一次沙箱操作。日志在 logs/audit.log，模型碰不到。

    写日志失败会抛异常，属于 fail-closed：记不下就不放行动作。
    """
    line = f"{datetime.now().isoformat(timespec='seconds')} | {action} | {detail} | {result}\n"
    with AUDIT_LOG.open("a", encoding="utf-8") as f:
        f.write(line)


# ==================== 第 2 层：文件系统 jail ====================

def safe_path(name: str) -> Path:
    """把模型给的文件名约束在工作区内，返回绝对路径。

    任何可疑写法（绝对路径、盘符、..、非法字符、保留名）直接抛 ValueError，
    绝不"尽力而为"地放行。这是整个沙箱最重要的一道闸。
    """
    if not name or not name.strip():
        raise ValueError("文件名不能为空")

    # 统一分隔符，避免模型混用 / 和 \ 让检查逻辑漏判
    normalized = name.replace("\\", "/")

    if normalized.startswith("/"):
        raise ValueError(f"不允许绝对路径: {name}")
    if ":" in normalized:
        # 同时挡掉 C:/ 盘符和 NTFS 的 file.txt:stream 流式写法
        raise ValueError(f"不允许盘符或流式文件名: {name}")

    p = Path(normalized)
    if p.is_absolute():
        raise ValueError(f"不允许绝对路径: {name}")
    if ".." in p.parts:
        raise ValueError(f"不允许 .. 跳出工作区: {name}")

    for part in p.parts:
        # Windows 按"第一个点之前的名字"识别保留设备名：NUL.txt 仍然是 NUL
        if part.split(".")[0].upper() in WINDOWS_RESERVED:
            raise ValueError(f"Windows 保留设备名不能用作文件名: {name}")
        if any(c in ILLEGAL_CHARS for c in part):
            raise ValueError(f"文件名含非法字符: {name}")

    # 拼接后再解析一次（消化掉伪装的 . 和 ..），最后用总闸复查是否还在工作区内
    target = (WORKSPACE / p).resolve()
    if not target.is_relative_to(WORKSPACE):
        raise ValueError(f"路径越界: {name}")
    return target


def read_text(name: str) -> str:
    """读取工作区内的一份文本文件。内容超长会截断，防止灌爆模型上下文。"""
    p = safe_path(name)
    if not p.is_file():
        audit("read_text", name, "拒绝：文件不存在")
        raise FileNotFoundError(f"文件不存在: {name}")
    data = p.read_bytes()[:MAX_READ]
    audit("read_text", name)
    return data.decode("utf-8", errors="replace")


def write_text(name: str, content: str) -> str:
    """写入（覆盖）工作区内的一份文本文件。"""
    p = safe_path(name)
    if len(content) > MAX_CONTENT:
        raise ValueError(f"内容过长（>{MAX_CONTENT} 字符）")
    p.parent.mkdir(parents=True, exist_ok=True)  # 父目录仍在工作区内，safe_path 已保证
    p.write_text(content, encoding="utf-8")
    audit("write_text", f"{name} ({len(content)} 字符)")
    return f"已写入 {name}（{len(content)} 字符）"


def append_text(name: str, content: str) -> str:
    """向工作区内的一份文本文件追加内容（模拟"记一条笔记"）。"""
    p = safe_path(name)
    if len(content) > MAX_CONTENT:
        raise ValueError(f"内容过长（>{MAX_CONTENT} 字符）")
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(content)
    audit("append_text", f"{name} ({len(content)} 字符)")
    return f"已追加到 {name}（{len(content)} 字符）"


def list_files() -> str:
    """列出工作区内的文件清单（递归），返回"路径 + 大小"的纯文本。"""
    lines = []
    for item in sorted(WORKSPACE.rglob("*")):
        if not item.is_file() or ".tmp" in item.parts:
            continue
        rel = item.relative_to(WORKSPACE)
        lines.append(f"{rel}  ({item.stat().st_size} B)")
    audit("list_files", f"{len(lines)} 个文件")
    if not lines:
        return "(工作区为空)"
    shown = lines[:100]
    if len(lines) > 100:
        shown.append(f"……（共 {len(lines)} 个文件，只显示前 100 个）")
    return f"[工作区 | {len(lines)} 个文件]\n" + "\n".join(shown)


# ==================== 第 3 层：进程执行 ====================

def run_cmd(exe_key: str, args: list[str], timeout: int = 15) -> str:
    """在白名单内执行一条命令，返回 exit code + 截断后的输出。

    安全要点：shell=False、参数列表传入、强制超时、环境清洗、输出截断。
    出错返回可读的错误文本而不是抛裸异常，方便模型转告用户。
    """
    if exe_key not in ALLOWED_EXE:
        audit("run_cmd", f"{exe_key} {args}", "拒绝：不在白名单")
        raise ValueError(f"命令不在白名单: {exe_key}（可用：{sorted(ALLOWED_EXE)}）")
    if any(a in FORBIDDEN_ARGS for a in args):
        audit("run_cmd", f"{exe_key} {args}", "拒绝：参数含被禁选项")
        raise ValueError(f"参数包含被禁止的选项: {FORBIDDEN_ARGS}")
    if len(args) > 20:
        raise ValueError("参数过多")

    exe = ALLOWED_EXE[exe_key]
    audit("run_cmd", f"{exe_key} {args}")
    try:
        proc = subprocess.run(
            [exe, *args],           # 参数用列表，永不拼成命令行字符串
            shell=False,            # 必须 False：True 等于把命交给 shell
            capture_output=True,
            text=True,
            timeout=timeout,        # 必须有超时，防挂死
            cwd=str(WORKSPACE),     # 工作目录钉死在工作区
            env=CLEAN_ENV,          # 不继承密钥
        )
    except subprocess.TimeoutExpired:
        audit("run_cmd", f"{exe_key} {args}", f"超时 {timeout}s")
        return f"执行超时（{timeout}秒），已终止"

    out = (proc.stdout + proc.stderr)[:MAX_OUTPUT]
    audit("run_cmd", f"{exe_key} {args}", f"exit={proc.returncode}")
    return f"exit={proc.returncode}\n{out}"


# ==================== 权限分级：确认门 ====================

def confirm(action: str) -> bool:
    """不可逆 / 外部操作前的人工确认门。返回 True 才允许执行。

    这是防提示注入最硬的一道闸：不管模型被带偏成什么样，扣扳机的是人。
    """
    ans = input(f"[确认] 即将执行：{action}\n    允许执行？(y/N): ").strip().lower()
    ok = ans in {"y", "yes"}
    audit("confirm", action, "允许" if ok else "拒绝")
    return ok
