from pathlib import Path

p = Path(r"D:\Agent_learn\web\css\pixel.css")
t = p.read_text(encoding="utf-8")

old = """@media (max-width: 860px) {
  .app,
  .app.sidebar-collapsed {
    grid-template-columns: 1fr;
  }

  .sidebar {
    position: fixed;
    inset: 0 auto 0 0;
    width: min(280px, 86vw);
    transition: transform 0.18s ease;
    box-shadow: 8px 0 0 rgba(0, 161, 214, 0.12);
  }

  /* 与桌面共用 sidebar-collapsed：收起时滑出 */
  .app.sidebar-collapsed .sidebar {
    transform: translateX(-105%);
  }

  .app:not(.sidebar-collapsed) .sidebar {
    transform: translateX(0);
  }

  .chat-title {
    max-width: 42vw;
    font-size: 16px;
  }

  .msg-body {
    max-width: 88%;
  }
}"""

new = """@media (max-width: 860px) {
  .app,
  .app.sidebar-collapsed {
    display: block;
  }

  .sidebar {
    position: fixed;
    inset: 0 auto 0 0;
    width: min(280px, 86vw);
    flex: none;
    margin-left: 0 !important;
    opacity: 1 !important;
    transition: transform 0.22s ease;
    box-shadow: 8px 0 0 rgba(0, 161, 214, 0.12);
  }

  /* 窄屏：收起时整体滑出，不压缩内部文字 */
  .app.sidebar-collapsed .sidebar {
    transform: translateX(-102%);
    opacity: 0 !important;
    pointer-events: none;
    border-right-color: transparent;
  }

  .app:not(.sidebar-collapsed) .sidebar {
    transform: translateX(0);
    pointer-events: auto;
  }

  .chat-title {
    max-width: 42vw;
    font-size: 16px;
  }

  .msg-body {
    max-width: 88%;
  }
}"""

assert old in t, "mobile block not found"
t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
print("mobile CSS ok")
