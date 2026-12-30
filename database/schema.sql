-- agent_memory v1：个人助理记忆库
-- 层次：L0 会话日志（messages）/ L1 原子记忆（memories）/ L2 用户画像（profile）

-- 会话
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL DEFAULT '新对话',
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at    TIMESTAMPTZ,
    summary     TEXT
);
-- 旧库补列（已建过表的环境）
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT '新对话';

-- L0 原始消息（append-only，抽取原料；extracted 标记是否已处理）
CREATE TABLE IF NOT EXISTS messages (
    id          BIGSERIAL PRIMARY KEY,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content     TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    extracted   BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS idx_messages_unextracted ON messages (id) WHERE NOT extracted;
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages (session_id, id);

-- L1 原子记忆
CREATE TABLE IF NOT EXISTS memories (
    id               BIGSERIAL PRIMARY KEY,
    type             TEXT NOT NULL CHECK (type IN ('fact', 'preference', 'event', 'decision', 'rule')),
    content          TEXT NOT NULL,
    importance       SMALLINT NOT NULL DEFAULT 0 CHECK (importance BETWEEN 0 AND 2),
    tags             TEXT[] NOT NULL DEFAULT '{}',
    confidence       REAL NOT NULL DEFAULT 1.0,
    source_session   TEXT,
    status           TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'deleted')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_recalled_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_memories_active ON memories (importance DESC, created_at DESC) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS idx_memories_tags ON memories USING GIN (tags) WHERE status = 'active';
-- 同一内容的活跃记忆只保留一条（去重靠它兜底）
CREATE UNIQUE INDEX IF NOT EXISTS uq_memories_active_content ON memories (content) WHERE status = 'active';

-- L2 用户画像（单行）
CREATE TABLE IF NOT EXISTS profile (
    id          SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    content     TEXT,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 元数据（抽取次数等）
CREATE TABLE IF NOT EXISTS memory_meta (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
