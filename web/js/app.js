/* 大肥鱼助手 · 前端交互
 * 会话管理对齐 DeepSeek：列表 / 新建 / 切换 / 重命名 / 删除
 * 对话：SSE 流式 + 工具卡片
 * 动效：anime.js（入场 / 交错 / 微交互）
 * 气泡提示：@floating-ui/dom（data-tip 元素）
 * 质感：magicui 思路（shimmer / 流光描边，样式在 CSS 中）
 */

import { animate, stagger } from "../vendor/anime.esm.min.js?v=2";
import {
  computePosition,
  flip,
  shift,
  offset,
  arrow,
  autoUpdate,
} from "../vendor/floating-ui.browser.min.js?v=2";

const $ = (sel) => document.querySelector(sel);
const els = {
  app: $("#app"),
  topbar: $("#topbar"),
  main: $(".main"),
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
  draft: false,
};

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------- utils ----------

function showToast(text, ms = 2200) {
  els.toast.textContent = text;
  els.toast.hidden = false;
  requestAnimationFrame(() => els.toast.classList.add("show"));
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => {
    els.toast.classList.remove("show");
    setTimeout(() => {
      els.toast.hidden = true;
    }, 300);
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

function fishAvatar() {
  return `<img class="avatar-img" src="/static/static/aila-128.jpg" alt="" />`;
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

// ---------- anime.js 动效 ----------

function animateIn(el, opts = {}) {
  if (!el || reduceMotion) return;
  animate(el, {
    opacity: [0, 1],
    y: [14, 0],
    duration: 480,
    ease: "outQuad",
    ...opts,
  });
}

function animateStagger(nodes, opts = {}) {
  if (!nodes?.length || reduceMotion) return;
  animate(nodes, {
    opacity: [0, 1],
    y: [12, 0],
    duration: 460,
    delay: stagger(42),
    ease: "outQuad",
    ...opts,
  });
}

function popScale(el, from = 0.94) {
  if (!el || reduceMotion) return;
  animate(el, {
    scale: [from, 1],
    duration: 360,
    ease: "outElastic(1, .6)",
  });
}

/** 空状态小鱼轻轻漂浮 */
function startFishFloat() {
  const fish = els.emptyState?.querySelector(".hero-fish");
  if (!fish || reduceMotion) return;
  animate(fish, {
    y: [-6, 6],
    rotate: [-2, 2],
    duration: 2600,
    ease: "inOutSine",
    loop: true,
    alternate: true,
  });
}

/** 打开弹窗 / 关闭弹窗 */
function openModal(mask) {
  mask.hidden = false;
  requestAnimationFrame(() => mask.classList.add("visible"));
  if (!reduceMotion) {
    animate(mask.querySelector(".modal"), {
      scale: [0.94, 1],
      opacity: [0, 1],
      duration: 320,
      ease: "outElastic(1, .75)",
    });
  }
}

function closeModal(mask) {
  mask.classList.remove("visible");
  setTimeout(() => {
    mask.hidden = true;
  }, 220);
}

// ---------- floating-ui 气泡提示 ----------

function initTooltips() {
  let tipEl = null;
  let arrowEl = null;
  let cleanup = null;
  let activeTarget = null;

  function ensureTip() {
    if (tipEl) return;
    tipEl = document.createElement("div");
    tipEl.className = "ftip";
    tipEl.setAttribute("role", "tooltip");
    tipEl.innerHTML = `<div class="ftip-arrow"></div><div class="ftip-text"></div>`;
    document.body.appendChild(tipEl);
    arrowEl = tipEl.querySelector(".ftip-arrow");
  }

  async function place(target) {
    const { x, y, placement, middlewareData } = await computePosition(target, tipEl, {
      placement: "top",
      middleware: [offset(10), flip(), shift({ padding: 8 }), arrow({ element: arrowEl })],
    });
    tipEl.style.left = `${x}px`;
    tipEl.style.top = `${y}px`;

    const side = placement.split("-")[0];
    const staticSide = { top: "bottom", bottom: "top", left: "right", right: "left" }[side];
    const arrowX = middlewareData.arrow?.x;
    const arrowY = middlewareData.arrow?.y;
    if (arrowEl) {
      Object.assign(arrowEl.style, {
        left: arrowX != null ? `${arrowX}px` : "",
        top: arrowY != null ? `${arrowY}px` : "",
        right: "",
        bottom: "",
        [staticSide]: "-4px",
      });
    }
  }

  function show(target) {
    ensureTip();
    const text = target.getAttribute("data-tip");
    if (!text) return;
    tipEl.querySelector(".ftip-text").textContent = text;
    tipEl.classList.add("show");
    activeTarget = target;
    place(target);
    cleanup?.();
    cleanup = autoUpdate(target, tipEl, () => place(target));
  }

  function hide() {
    if (!tipEl) return;
    tipEl.classList.remove("show");
    cleanup?.();
    cleanup = null;
    activeTarget = null;
  }

  document.addEventListener("mouseover", (e) => {
    const t = e.target.closest?.("[data-tip]");
    if (t && t !== activeTarget) show(t);
  });
  document.addEventListener("mouseout", (e) => {
    const t = e.target.closest?.("[data-tip]");
    if (t && t === activeTarget) hide();
  });
  document.addEventListener("focusin", (e) => {
    const t = e.target.closest?.("[data-tip]");
    if (t) show(t);
  });
  document.addEventListener("focusout", (e) => {
    const t = e.target.closest?.("[data-tip]");
    if (t && t === activeTarget) hide();
  });
  window.addEventListener("scroll", hide, true);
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

  animateStagger([...list.children]);
}

async function selectSession(id) {
  if (state.sending) {
    showToast("等回复说完再切换会话哦");
    return;
  }
  const s = state.sessions.find((x) => x.id === id);
  enterSession(id, s?.title || "新对话");
  renderSessions();
  await loadMessages(id);
  closeSidebarMobile();
}

/** 真正落库建会话（仅在首次发送时调用） */
async function createSession() {
  const s = await api("/api/sessions", {
    method: "POST",
    body: JSON.stringify({}),
  });
  state.sessions.unshift({ ...s, message_count: 0 });
  enterSession(s.id, s.title || "新对话");
  renderSessions();
  return s;
}

/** 点「开启新对话」：只进入草稿态，不创建会话 */
function startDraft() {
  if (state.sending) {
    showToast("等回复说完再开新对话哦");
    return;
  }
  state.currentId = null;
  state.draft = true;
  els.messages.innerHTML = "";
  els.emptyState.classList.remove("hidden");
  els.chatTitle.textContent = "新对话";
  els.sessionPill.textContent = "草稿";
  updateChrome();
  renderSessions();
  els.input.focus();
  popScale(els.emptyState);
  startFishFloat();
}

async function renameSession() {
  if (!state.currentId) {
    showToast("先选择一个会话");
    return;
  }
  const s = state.sessions.find((x) => x.id === state.currentId);
  els.renameInput.value = s?.title || "";
  openModal(els.modalRename);
  els.renameInput.focus();
  els.renameInput.select();
}

async function deleteSession() {
  if (!state.currentId) {
    showToast("先选择一个会话");
    return;
  }
  openModal(els.modalDelete);
}

// ---------- messages UI ----------

/** 欢迎页把输入框放进欢迎区居中；进入会话后移回底部 */
function layoutComposer() {
  const footer = document.querySelector(".composer");
  const heroSlot = document.querySelector(".hero-input-slot");
  if (!footer) return;
  const home = !state.currentId;
  if (home && heroSlot) {
    if (footer.parentElement !== heroSlot) heroSlot.appendChild(footer);
    footer.classList.add("hero");
  } else {
    if (els.main && footer.parentElement !== els.main) els.main.appendChild(footer);
    footer.classList.remove("hero");
  }
}

/** 未选择会话时隐藏顶部导航 */
function updateChrome() {
  const hasSession = !!state.currentId;
  els.topbar.classList.toggle("hidden", !hasSession);
  els.main?.classList.toggle("no-topbar", !hasSession);
  layoutComposer();
}

/** 进入某个会话：隐藏首页欢迎区，只显示聊天内容 */
function enterSession(id, title) {
  state.currentId = id;
  state.draft = false;
  els.chatTitle.textContent = title || "新对话";
  els.sessionPill.textContent = id.slice(0, 12);
  els.messages.innerHTML = "";
  updateChrome();
  hideEmpty();
}

/** 回到首页：仅刚进入程序时显示欢迎区 */
function showHome() {
  state.currentId = null;
  state.draft = false;
  els.messages.innerHTML = "";
  els.emptyState.classList.remove("hidden");
  els.chatTitle.textContent = "新对话";
  els.sessionPill.textContent = "未开始";
  updateChrome();
}

function hideEmpty() {
  els.emptyState.classList.add("hidden");
}

function appendMessage(role, content, tools = []) {
  hideEmpty();
  const wrap = document.createElement("div");
  wrap.className = `msg ${role}`;
  const avatar = role === "user" ? "我" : fishAvatar();
  wrap.innerHTML = `
      <div class="msg-avatar">${avatar}</div>
      <div class="msg-body">
        <div class="msg-bubble">${escapeHtml(content)}</div>
        ${renderToolCards(tools)}
        <div class="msg-meta">${role === "user" ? "用户" : "大肥鱼"}</div>
      </div>
    `;
  els.messages.appendChild(wrap);
  animateIn(wrap);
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
    // 空会话也不显示首页欢迎区
    hideEmpty();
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

  // 首次发送时才真正创建会话
  if (!state.currentId) {
    try {
      await createSession();
    } catch (e) {
      showToast("创建会话失败：" + e.message);
      return;
    }
  }

  state.sending = true;
  els.btnSend.disabled = true;
  els.input.value = "";
  updateCount();
  popScale(els.btnSend, 0.88);

  appendMessage("user", text);

  // 流式助手气泡
  hideEmpty();
  const wrap = document.createElement("div");
  wrap.className = "msg assistant";
  wrap.innerHTML = `
      <div class="msg-avatar">${fishAvatar()}</div>
      <div class="msg-body">
        <div class="msg-bubble"><span class="stream-text"></span><span class="cursor"></span></div>
        <div class="tool-slot"></div>
        <div class="msg-meta shimmer-text">大肥鱼 · 输入中</div>
      </div>
    `;
  els.messages.appendChild(wrap);
  animateIn(wrap);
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
          meta.classList.remove("shimmer-text");
          scrollBottom();
        } else if (ev.type === "done") {
          if (ev.text) {
            acc = ev.text;
            streamEl.textContent = acc;
          }
          meta.textContent = "大肥鱼";
          meta.classList.remove("shimmer-text");
        } else if (ev.type === "error") {
          throw new Error(ev.message || "对话出错");
        }
      }
    }

    if (!acc) {
      streamEl.textContent = "（这次没有回复内容）";
    }
    cursor.remove();
    meta.classList.remove("shimmer-text");
    bubble.classList.add("finished");

    // 刷新会话列表标题/条数
    await loadSessions();
    const s = state.sessions.find((x) => x.id === state.currentId);
    if (s) {
      els.chatTitle.textContent = s.title || "新对话";
    }
  } catch (err) {
    cursor.remove();
    meta.classList.remove("shimmer-text");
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
  // 窄屏下点选会话后自动收起侧栏
  if (window.matchMedia("(max-width: 860px)").matches) {
    setSidebarCollapsed(true);
  }
}

function setSidebarCollapsed(collapsed) {
  els.app.classList.toggle("sidebar-collapsed", collapsed);
}

function toggleSidebar() {
  els.app.classList.toggle("sidebar-collapsed");
}

// ---------- events ----------

function bind() {
  els.btnNewChat.addEventListener("click", () => {
    popScale(els.btnNewChat, 0.96);
    startDraft();
  });
  els.btnSend.addEventListener("click", () => sendMessage());
  els.btnRename.addEventListener("click", () => renameSession());
  els.btnDelete.addEventListener("click", () => deleteSession());

  $("#btn-sidebar-fab")?.addEventListener("click", toggleSidebar);
  $("#btn-sidebar-toggle")?.addEventListener("click", toggleSidebar);
  $("#btn-collapse")?.addEventListener("click", () => setSidebarCollapsed(true));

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

  // 重命名
  $("#rename-cancel").addEventListener("click", () => {
    closeModal(els.modalRename);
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
      closeModal(els.modalRename);
      els.chatTitle.textContent = title;
      await loadSessions();
      showToast("已重命名");
    } catch (e) {
      showToast(e.message);
    }
  });
  els.renameInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") $("#rename-ok").click();
    if (e.key === "Escape") closeModal(els.modalRename);
  });

  // 删除
  $("#delete-cancel").addEventListener("click", () => {
    closeModal(els.modalDelete);
  });
  $("#delete-ok").addEventListener("click", async () => {
    try {
      await api(`/api/sessions/${encodeURIComponent(state.currentId)}`, {
        method: "DELETE",
      });
      closeModal(els.modalDelete);
      showHome();
      await loadSessions();
      renderSessions();
      showToast("会话已删除");
    } catch (e) {
      showToast(e.message);
    }
  });

  // 点击遮罩关闭
  [els.modalRename, els.modalDelete].forEach((mask) => {
    mask.addEventListener("click", (e) => {
      if (e.target === mask) closeModal(mask);
    });
  });
}

// ---------- boot ----------

async function boot() {
  bind();
  initTooltips();
  updateCount();
  startFishFloat();
  try {
    await loadSessions();
    // 刚进入程序：显示首页欢迎区，不自动进入任何会话
    showHome();
    renderSessions();
    // 首页默认收起侧栏
    setSidebarCollapsed(true);
  } catch (e) {
    showToast("无法连接后端：" + e.message, 4000);
  }
  els.input.focus();
}

boot();
