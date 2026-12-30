from pathlib import Path

p = Path(r"D:\Agent_learn\web\css\pixel.css")
t = p.read_text(encoding="utf-8")

# 1) app 改 flex + overflow hidden，避免收起时文字拖影
old = """.app {
  display: grid;
  grid-template-columns: 280px 1fr;
  height: 100vh;
  overflow: hidden;
}

.app.sidebar-collapsed {
  grid-template-columns: 0 1fr;
}

.app.sidebar-collapsed .sidebar {
  transform: translateX(-100%);
  opacity: 0;
  pointer-events: none;
  border-right: none;
}"""
new = """.app {
  display: flex;
  height: 100vh;
  overflow: hidden;
}

/* 收起侧栏：整体平移并淡出，不压缩内部文字（无拖影） */
.app.sidebar-collapsed .sidebar {
  margin-left: -280px;
  opacity: 0;
  pointer-events: none;
  border-right-color: transparent;
}"""
assert old in t, "app/collapsed block not found"
t = t.replace(old, new, 1)

# 2) sidebar：固定宽度 + overflow hidden + GPU 层
old = """.sidebar {
  background: linear-gradient(180deg, #eef8fd 0%, #fdeff4 100%);
  border-right: 3px solid var(--blue-border);
  display: flex;
  flex-direction: column;
  min-width: 0;
  z-index: 20;
  transition: transform 0.18s ease, opacity 0.18s ease;
}"""
new = """.sidebar {
  width: 280px;
  flex: 0 0 280px;
  background: linear-gradient(180deg, #eef8fd 0%, #fdeff4 100%);
  border-right: 3px solid var(--blue-border);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  z-index: 20;
  transition: margin-left 0.22s ease, opacity 0.18s ease, border-right-color 0.18s ease;
  will-change: margin-left, opacity;
  backface-visibility: hidden;
}"""
assert old in t, "sidebar block not found"
t = t.replace(old, new, 1)

# 3) 去掉界面分割线（只留 sidebar 与主区分界）
# brand 下边线
t = t.replace("  border-bottom: 2px dashed var(--blue-border);\n", "", 1)
# foot 上边线
t = t.replace("  border-top: 2px dashed var(--pink-border);\n", "", 1)
# topbar 下边线
t = t.replace("  border-bottom: 3px solid var(--blue-border);\n", "", 1)
# composer 上边线
t = t.replace("  border-top: 3px solid var(--blue-border);\n", "", 1)

p.write_text(t, encoding="utf-8")
print("CSS patched")

# 校验
left = []
for kw in ("border-bottom:", "border-top:"):
    for i, line in enumerate(t.splitlines(), 1):
        if kw in line and "border-top: 2px dashed var(--line)" not in line:
            left.append((i, line.strip()))
print("remaining top/bottom borders:")
for i, l in left:
    print(i, l)
