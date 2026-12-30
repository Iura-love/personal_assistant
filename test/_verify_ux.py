from pathlib import Path

js = Path(r"D:\Agent_learn\web\js\app.js").read_text(encoding="utf-8")
html = Path(r"D:\Agent_learn\web\index.html").read_text(encoding="utf-8")
css = Path(r"D:\Agent_learn\web\css\pixel.css").read_text(encoding="utf-8")

checks = [
    ("js startDraft", "function startDraft" in js),
    ("js createSession once in send", js.count("await createSession()") == 1),
    ("js updateChrome", "function updateChrome" in js),
    ("js setSidebarCollapsed", "function setSidebarCollapsed" in js),
    ("js els.main", 'main: $(".main")' in js),
    ("js boot collapse", "setSidebarCollapsed(true)" in js),
    ("js no btn-open-sidebar", "btn-open-sidebar" not in js),
    ("js draft state", "draft: false" in js),
    ("html topbar id", 'id="topbar"' in html),
    ("html fab", "btn-sidebar-fab" in html),
    ("html collapse btn", "btn-collapse" in html),
    ("css sidebar-collapsed", "sidebar-collapsed" in css),
    ("css topbar.hidden", "topbar.hidden" in css),
    ("css fab display", "sidebar-fab" in css),
]
for name, ok in checks:
    print(("PASS" if ok else "FAIL"), name)
print("ALL", all(o for _, o in checks))
