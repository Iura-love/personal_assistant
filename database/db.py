"""数据库连接与建表。

职责边界：只管连接串、建库、执行 schema.sql、提供连接上下文。
业务读写在 memory 包（store / recall / extract / summarize）。
"""

from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv
import os

import sys

ROOT = Path(__file__).resolve().parent.parent
# 支持 python database/db.py 直接运行：把项目根放进 import 路径
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from database.config import ADMIN_URL_ENV, DB_NAME, SCHEMA_FILENAME  # 可调参数见 database/config.py
SCHEMA_PATH = Path(__file__).resolve().parent / SCHEMA_FILENAME


def _admin_url() -> str:
    """管理库连接串（用于建库）。默认取 .env 的 DATABASE_URL。"""
    return os.getenv(ADMIN_URL_ENV, "postgresql://postgres@localhost:5432/postgres")


def db_url() -> str:
    """业务库连接串（agent_memory）。"""
    u = urlparse(_admin_url())
    return urlunparse(u._replace(path=f"/{DB_NAME}"))


def ensure_database() -> None:
    """CREATE DATABASE IF NOT EXISTS（不能在事务里跑，用 autocommit）。"""
    with psycopg.connect(_admin_url(), autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (DB_NAME,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{DB_NAME}"')


def init_schema(conn) -> None:
    conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()


def connect(autocommit: bool = False):
    """业务库连接。"""
    return psycopg.connect(db_url(), row_factory=dict_row, autocommit=autocommit)


@contextmanager
def connection(autocommit: bool = True):
    """短连接上下文：`with connection() as conn:`。每次顺手确认表存在（IF NOT EXISTS，开销可忽略）。"""
    ensure_database()
    with connect(autocommit=autocommit) as conn:
        init_schema(conn)
        yield conn


def setup() -> str:
    """建库 + 建表，返回业务库地址（打日志用，不含密码）。"""
    ensure_database()
    with connect(autocommit=True) as conn:
        init_schema(conn)
    u = urlparse(db_url())
    return f"postgresql://{u.hostname}:{u.port}{u.path}"


if __name__ == "__main__":
    print("已就绪:", setup())
