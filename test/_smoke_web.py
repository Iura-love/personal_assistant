"""快速自检：导入 main 并注册路由，验证 API 与静态资源路径。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def main():
    r = client.get("/api/health")
    assert r.status_code == 200, r.text
    print("health", r.json())

    r = client.get("/")
    assert r.status_code == 200, r.status_code
    print("index", r.headers.get("content-type"), "len", len(r.content))

    r = client.get("/static/css/pixel.css")
    assert r.status_code == 200, r.status_code
    print("css ok", len(r.content))

    r = client.get("/static/js/app.js")
    assert r.status_code == 200, r.status_code
    print("js ok", len(r.content))

    r = client.post("/api/sessions", json={})
    assert r.status_code == 200, r.text
    sess = r.json()
    print("create session", sess)
    sid = sess["id"]

    r = client.get("/api/sessions")
    assert r.status_code == 200
    print("list sessions", len(r.json()))

    r = client.patch(f"/api/sessions/{sid}", json={"title": "测试会话"})
    assert r.status_code == 200
    print("rename", r.json()["title"])

    r = client.get(f"/api/sessions/{sid}/messages")
    assert r.status_code == 200
    print("messages", r.json())

    r = client.delete(f"/api/sessions/{sid}")
    assert r.status_code == 200
    print("delete ok")

    print("ALL OK")


if __name__ == "__main__":
    main()
