/* 大肥鱼助手 · 前端交互
 * 会话管理对齐 DeepSeek：列表 / 新建 / 切换 / 重命名 / 删除
 * 对话：SSE 流式 + 工具卡片
 */

(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const els = {
    sidebar: $("#sidebar"),
    sessionList: $("#session-list"),
    sessionEmpty: $("#session-empty"),
    chatTitle: $("#chat-title"),
    sessionPill: $("#session-pill"),
    messages: $("#messages"),
    emptyState: $("#empty-state"),
    chatScroll: $("#chat-scroll"),
    input: $("#input"),
    btnSend: $("#btn-send"),
    btnNewChat: $("#btn-new-chat"),
    btnRename: $("#btn-rename"),
    btnDelete: $("#btn-delete"),
    charCount: $("#char-count"),
    toast: $("#toast"),
    modalRename: $("#modal-rename"),
    renameInput: $("#rename-input"),
    modalDelete: $("#modal-delete"),
  };

  const state = {
    sessions: [],
    currentId: null,
    sending: false,
  };

  // ---------- utils ----------

  function showToast(text, ms = 2200) {
    els.toast.textContent = text;
    els.toast.hidden = false;
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => {
      els.toast.hidden = true;
    }, ms);
  }

  function fmtTime(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    const now = new Date();
    const sameDay =
      d.getFullYear() === now.getFullYear() &&
      d.getMonth() === now.getMonth() &&
      d.getDate() === now.getDate();
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    if (sameDay) return `${hh}:${mm}`;
    return `${d.getMonth() + 1}/${d.getDate()} ${hh}:${mm}`;
  }

  function escapeHtml(s) {
    return String(s ?? "")
      .replaceAll("&", "&" + "amp;")
      .replaceAll("<", "&" + "lt;")
      .replaceAll(">", "&" + "gt;")
      .replaceAll('"', "&" + "quot;");
  }

  async function api(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    if (!res.ok) {
      let msg = `请求失败 (${res.status})`;
      try {
        const data = await res.json();
        if (data.detail) msg = typeof data.detail === "string" ? data.detail : msg;
      } catch (_) {
        /* ignore */
      }
      throw new Error(msg);
    }
    return res.json();
  }

  // ---------- sessions ----------

  async function loadSessions() {
    state.sessions = await api("/api/sessions");
    renderSessions();
  }

  function renderSessions() {
    const list = els.sessionList;
    list.innerHTML = "";
    const has = state.sessions.length > 0;
    els.sessionEmpty.classList.toggle("show", !has);

    for (const s of state.sessions) {
      const li = document.createElement("li");
      li.className = "session-item" + (s.id === state.currentId ? " active" : "");
      li.dataset.id = s.id;
      li.innerHTML = `
        <div class="s-title">${escapeHtml(s.title || "新对话")}</div>
        <div class="s-meta">
          <span>${fmtTime(s.started_at)}</span>
          <span>${s.message_count ?? 0} 条</span>
        </div>
      `;
      li.addEventListener("click", () => selectSession(s.id));
      list.appendChild(li);
    }
  }

  async function selectSession(id) {
    if (state.sending) {
      showToast("等回复说完再切换会话哦");
      return;
    }
    state.currentId = id;
    const s = state.sessions.find((x) => x.id === id);
    els.chatTitle.textContent = s?.title || "新对话";
    els.sessionPill.textContent = id.slice(0, 12);
    renderSessions();
    await loadMessages(id);
    closeSidebarMobile();
  }

  async function createSession() {
    if (state.sending) {
      showToast("等回复说完再开新对话哦");
      return;
    }
    const s = await api("/api/sessions", {
      method: "POST",
      body: JSON.stringify({}),
    });
    state.sessions.unshift({ ...s, message_count: 0 });
    state.currentId = s.id;
    els.chatTitle.textContent = s.title || "新对话";
    els.sessionPill.textContent = s.id.slice(0, 12);
    renderSessions();
    clearMessages();
    els.input.focus();
    closeSidebarMobile();
  }

  async function renameSession() {
    if (!state.currentId) {
      showToast("先选择一个会话");
      return;
    }
    const s = state.sessions.find((x) => x.id === state.currentId);
    els.renameInput.value = s?.title || "";
    els.modalRename.hidden = false;
    els.renameInput.focus();
    els.renameInput.select();
  }

  async function deleteSession() {
    if (!state.currentId) {
      showToast("先选择一个会话");
      return;
    }
    els.modalDelete.hidden = false;
  }

  // ---------- messages UI ----------

  function clearMessages() {
    els.messages.innerHTML = "";
    els.emptyState.classList.remove("hidden");
  }

  function hideEmpty() {
    els.emptyState.classList.add("hidden");
  }

  function appendMessage(role, content, tools = []) {
    hideEmpty();
    const wrap = document.createElement("div");
    wrap.className = `msg ${role}`;
    const avatar = role === "user" ? "我" : "鱼";
    wrap.innerHTML = `
      <div class="msg-avatar">${avatar}</div>
      <div class="msg-body">
        <div class="msg-bubble">${escapeHtml(content)}</div>
        ${renderToolCards(tools)}
        <div class="msg-meta">${role === "user" ? "用户" : "大肥鱼"}</div>
      </div>
    `;
    els.messages.appendChild(wrap);
    scrollBottom();
    return wrap.querySelector(".msg-bubble");
  }

  function renderToolCards(tools) {
    if (!tools || !tools.length) return "";
    return tools
      .map(
        (t) => `
      <div class="tool-card">
        <div class="tool-name">[工具] ${escapeHtml(t.name)}</div>
        <div>${escapeHtml(JSON.stringify(t.args || {}))}</div>
        <div class="tool-result">${escapeHtml(t.result || "")}</div>
      </div>`
      )
      .join("");
  }

  function scrollBottom() {
    requestAnimationFrame(() => {
      els.chatScroll.scrollTop = els.chatScroll.scrollHeight;
    });
  }

  async function loadMessages(sessionId) {
    const msgs = await api(`/api/sessions/${encodeURIComponent(sessionId)}/messages`);
    els.messages.innerHTML = "";
    if (!msgs.length) {
      els.emptyState.classList.remove("hidden");
      return;
    }
    hideEmpty();
    for (const m of msgs) {
      // 历史里不还原工具卡片（数据库只存最终文本）
      appendMessage(m.role, m.content);
    }
    scrollBottom();
  }

  // ---------- chat (SSE) ----------

  async function sendMessage() {
    const text = els.input.value.trim();
    if (!text) return;
    if (state.sending) {
      showToast("正在回复中…");
      return;
    }
    if (text.length > 2000) {
      showToast("消息过长（最多 2000 字）");
      return;
    }

    // 确保有会话
    if (!state.currentId) {
      await createSession();
    }

    state.sending = true;
    els.btnSend.disabled = true;
    els.input.value = "";
    updateCount();

    appendMessage("user", text);

    // 流式助手气泡
    hideEmpty();
    const wrap = document.createElement("div");
    wrap.className = "msg assistant";
    wrap.innerHTML = `
      <div class="msg-avatar">鱼</div>
      <div class="msg-body">
        <div class="msg-bubble"><span class="stream-text"></span><span class="cursor"></span></div>
        <div class="tool-slot"></div>
        <div class="msg-meta">大肥鱼 · 输入中</div>
      </div>
    `;
    els.messages.appendChild(wrap);
    scrollBottom();

    const streamEl = wrap.querySelector(".stream-text");
    const toolSlot = wrap.querySelector(".tool-slot");
    const cursor = wrap.querySelector(".cursor");
    const meta = wrap.querySelector(".msg-meta");
    const bubble = wrap.querySelector(".msg-bubble");

    let acc = "";
    const tools = [];

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: state.currentId, message: text }),
      });

      if (!res.ok) {
        let msg = `发送失败 (${res.status})`;
        try {
          const data = await res.json();
          if (data.detail) msg = data.detail;
        } catch (_) {
          /* ignore */
        }
        throw new Error(msg);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let idx;
        while ((idx = buffer.indexOf("\n\n")) >= 0) {
          const chunk = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 2);
          const line = chunk.trim();
          if (!line.startsWith("data:")) continue;
          const payload = line.slice(5).trim();
          if (!payload) continue;

          let ev;
          try {
            ev = JSON.parse(payload);
          } catch (_) {
            continue;
          }

          if (ev.type === "token") {
            acc += ev.text || "";
            streamEl.textContent = acc;
            scrollBottom();
          } else if (ev.type === "tool") {
            tools.push(ev);
            toolSlot.insertAdjacentHTML(
              "beforeend",
              renderToolCards([{ name: ev.name, args: ev.args, result: ev.result }])
            );
            meta.textContent = `大肥鱼 · 调用工具 ${ev.name}`;
            scrollBottom();
          } else if (ev.type === "done") {
            if (ev.text) {
              acc = ev.text;
              streamEl.textContent = acc;
            }
            meta.textContent = "大肥鱼";
          } else if (ev.type === "error") {
            throw new Error(ev.message || "对话出错");
          }
        }
      }

      if (!acc) {
        streamEl.textContent = "（这次没有回复内容）";
      }
      cursor.remove();
      bubble.classList.add("finished");

      // 刷新会话列表标题/条数
      await loadSessions();
      const s = state.sessions.find((x) => x.id === state.currentId);
      if (s) {
        els.chatTitle.textContent = s.title || "新对话";
      }
    } catch (err) {
      cursor.remove();
      if (!streamEl.textContent) {
        streamEl.textContent = `出错了：${err.message}`;
      } else {
        streamEl.textContent += `\n\n[错误] ${err.message}`;
      }
      meta.textContent = "大肥鱼 · 失败";
      showToast(err.message);
    } finally {
      state.sending = false;
      els.btnSend.disabled = false;
      els.input.focus();
    }
  }

  // ---------- input ----------

  function updateCount() {
    const n = els.input.value.length;
    els.charCount.textContent = `${n} / 2000`;
    els.btnSend.disabled = state.sending || !els.input.value.trim();
  }

  function autoGrow() {
    els.input.style.height = "auto";
    els.input.style.height = Math.min(els.input.scrollHeight, 160) + "px";
  }

  // ---------- sidebar mobile ----------

  function closeSidebarMobile() {
    els.sidebar.classList.remove("open");
  }

  function toggleSidebar() {
    els.sidebar.classList.toggle("open");
  }

  // ---------- events ----------

  function bind() {
    els.btnNewChat.addEventListener("click", () => createSession());
    els.btnSend.addEventListener("click", () => sendMessage());
    els.btnRename.addEventListener("click", () => renameSession());
    els.btnDelete.addEventListener("click", () => deleteSession());

    $("#btn-sidebar-toggle")?.addEventListener("click", toggleSidebar);
    $("#btn-open-sidebar")?.addEventListener("click", toggleSidebar);

    els.input.addEventListener("input", () => {
      autoGrow();
      updateCount();
    });

    els.input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        sendMessage();
      }
    });

    // 建议词
    document.querySelectorAll(".chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        els.input.value = chip.dataset.text || chip.textContent;
        autoGrow();
        updateCount();
        els.input.focus();
      });
    });

    // 重命名
    $("#rename-cancel").addEventListener("click", () => {
      els.modalRename.hidden = true;
    });
    $("#rename-ok").addEventListener("click", async () => {
      const title = els.renameInput.value.trim();
      if (!title) {
        showToast("标题不能为空");
        return;
      }
      try {
        await api(`/api/sessions/${encodeURIComponent(state.currentId)}`, {
          method: "PATCH",
          body: JSON.stringify({ title }),
        });
        els.modalRename.hidden = true;
        els.chatTitle.textContent = title;
        await loadSessions();
        showToast("已重命名");
      } catch (e) {
        showToast(e.message);
      }
    });
    els.renameInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") $("#rename-ok").click();
      if (e.key === "Escape") els.modalRename.hidden = true;
    });

    // 删除
    $("#delete-cancel").addEventListener("click", () => {
      els.modalDelete.hidden = true;
    });
    $("#delete-ok").addEventListener("click", async () => {
      try {
        await api(`/api/sessions/${encodeURIComponent(state.currentId)}`, {
          method: "DELETE",
        });
        els.modalDelete.hidden = true;
        state.currentId = null;
        clearMessages();
        els.chatTitle.textContent = "新对话";
        els.sessionPill.textContent = "未开始";
        await loadSessions();
        showToast("会话已删除");
      } catch (e) {
        showToast(e.message);
      }
    });

    // 点击遮罩关闭
    [els.modalRename, els.modalDelete].forEach((mask) => {
      mask.addEventListener("click", (e) => {
        if (e.target === mask) mask.hidden = true;
      });
    });
  }

  // ---------- boot ----------

  async function boot() {
    bind();
    updateCount();
    try {
      await loadSessions();
      // DeepSeek 风格：有历史会话则默认打开最新一条
      if (state.sessions.length) {
        await selectSession(state.sessions[0].id);
      }
    } catch (e) {
      showToast("无法连接后端：" + e.message, 4000);
    }
    els.input.focus();
  }

  boot();
})();
