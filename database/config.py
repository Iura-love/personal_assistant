"""database 模块配置：连接与库名集中在此。

.env 提供连接凭据：
    DATABASE_URL   管理库连接串（含密码），建库和派生业务库地址都用它
    PG_DBNAME      业务库名（可选，默认 agent_memory）
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# 先加载 .env，下面的 os.getenv 才读得到
load_dotenv(Path(__file__).resolve().parents[1] / ".env")


# 业务库名：记忆数据（会话/消息/记忆/画像）都存在这个库
DB_NAME = os.getenv("PG_DBNAME", "agent_memory")
# 管理连接串读 .env 的哪个变量（用于建库，业务库地址从它派生）
ADMIN_URL_ENV = "DATABASE_URL"
# 建表脚本文件名（放在 database/ 目录下，幂等可重跑）
SCHEMA_FILENAME = "schema.sql"
