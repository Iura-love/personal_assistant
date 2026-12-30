from pathlib import Path

p = Path(r"D:\Agent_learn\web\js\app.js")
t = p.read_text(encoding="utf-8")

old = """  const els = {
    app: $("#app"),
    topbar: $("#topbar"),
    sidebar: $("#sidebar"),"""
new = """  const els = {
    app: $("#app"),
    topbar: $("#topbar"),
    main: $(".main"),
    sidebar: $("#sidebar"),"""
assert old in t, "els block not found"
t = t.replace(old, new, 1)

old = """  function closeSidebarMobile() {
    els.sidebar.classList.remove("open");
  }"""
new = """  function closeSidebarMobile() {
    // 窄屏下点选会话后自动收起侧栏
    if (window.matchMedia("(max-width: 860px)").matches) {
      setSidebarCollapsed(true);
    }
  }"""
assert old in t, "closeSidebarMobile not found"
t = t.replace(old, new, 1)

p.write_text(t, encoding="utf-8")
print("OK")
