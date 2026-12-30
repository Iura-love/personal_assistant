from pathlib import Path

p = Path(r"D:\Agent_learn\web\js\app.js")
t = p.read_text(encoding="utf-8")

old = """    state.currentId = null;
    state.draft = true;
    els.messages.innerHTML = "";
    hideEmpty();
    els.chatTitle.textContent = "新对话";
    els.sessionPill.textContent = "草稿";"""
new = """    state.currentId = null;
    state.draft = true;
    els.messages.innerHTML = "";
    els.emptyState.classList.remove("hidden");
    els.chatTitle.textContent = "新对话";
    els.sessionPill.textContent = "草稿";"""
assert old in t, "startDraft block not found"
t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
print("ok")
