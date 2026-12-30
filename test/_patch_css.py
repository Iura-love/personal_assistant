from pathlib import Path

p = Path(r"D:\Agent_learn\web\css\pixel.css")
t = p.read_text(encoding="utf-8")

old = """@media (max-width: 860px) {
  .app {
    grid-template-columns: 1fr;
  }

  .sidebar {
    position: fixed;
    inset: 0 auto 0 0;
    width: min(280px, 86vw);
    transform: translateX(-105%);
    transition: transform 0.18s ease;
    box-shadow: 8px 0 0 rgba(0, 161, 214, 0.12);
  }

  .sidebar.open {
    transform: translateX(0);
  }

  .only-mobile {
    display: grid;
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

assert old in t, "mobile block not found"
t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
print("CSS OK")
