"use strict";

/**
 * HelpDesk AI — Enterprise Vanilla JavaScript Frontend
 * - Uses Fetch API with async/await and server-managed HttpOnly cookies.
 * - Renders ALL untrusted text and Markdown safely via DOM nodes (zero innerHTML).
 * - Stores ONLY the user's light/dark theme preference in localStorage.
 * - Contains zero API keys, zero AI reasoning, and zero authorization logic.
 */

const THEME_STORAGE_KEY = "helpdesk_theme";

const state = {
  sessionId: createSessionId(),
  isSubmitting: false,
  isRecording: false,
  mediaRecorder: null,
  audioChunks: [],
  mediaStream: null,
  currentEmployee: null,
  activeStopBtn: null,
};

// DOM references (preserving existing IDs and contracts)
const connectionStatus = document.getElementById("connection-status");
const connectionText = document.getElementById("connection-text");
const newChatBtn = document.getElementById("new-chat-btn");
const themeToggleBtn = document.getElementById("theme-toggle-btn");

const userBadge = document.getElementById("user-badge");
const profileBtn = document.getElementById("profile-btn");
const profileDropdown = document.getElementById("profile-dropdown");
const userAvatar = document.getElementById("user-avatar");
const userLabel = document.getElementById("user-label");
const dropdownEmpName = document.getElementById("dropdown-emp-name");
const dropdownEmpId = document.getElementById("dropdown-emp-id");
const dropdownEmpRole = document.getElementById("dropdown-emp-role");
const dropdownEmpDept = document.getElementById("dropdown-emp-dept");
const logoutBtn = document.getElementById("logout-btn");

const loginView = document.getElementById("login-view");
const loginForm = document.getElementById("login-form");
const employeeSelect = document.getElementById("employee-select");
const passcodeInput = document.getElementById("passcode-input");
const togglePasscodeBtn = document.getElementById("toggle-passcode-btn");
const loginError = document.getElementById("login-error");
const loginSubmitBtn = document.getElementById("login-submit-btn");

const chatView = document.getElementById("chat-view");
const chatMessages = document.getElementById("chat-messages");
const welcomeWaves = document.getElementById("welcome-waves");
const chatForm = document.getElementById("chat-form");
const messageInput = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const micBtn = document.getElementById("mic-btn");
const stopRecordBtn = document.getElementById("stop-record-btn");

const voiceStateEl = document.getElementById("voice-state");
const voiceStateText = document.getElementById("voice-state-text");
const stopSpeakingBtn = document.getElementById("stop-speaking-btn");

// Inner thread wrapper for centered max-width conversation flow
const threadInner = document.createElement("div");
threadInner.className = "chat-thread-inner";
chatMessages.appendChild(threadInner);

// ============================================================
// Utilities, Icons & Decorative Waves
// ============================================================
function createSessionId() {
  if (window.crypto && typeof window.crypto.randomUUID === "function") {
    return "chat-" + window.crypto.randomUUID().slice(0, 12);
  }
  return "chat-" + Math.random().toString(36).slice(2, 14);
}

const SVG_NS = "http://www.w3.org/2000/svg";
const ICON_PATHS = {
  sparkle: "M12 1.5Q13 10.8 22.5 12Q13 13.2 12 22.5Q11 13.2 1.5 12Q11 10.8 12 1.5Z",
  copy: "M9 9h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2ZM5 15H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v1",
  check: "M5 13l4 4L19 7",
  volume: "M11 5 6 9H3v6h3l5 4V5ZM15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13",
  stop: "M6 6h12v12H6z",
  retry: "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5",
  doc: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8ZM14 2v6h6M8 13h8M8 17h5",
  chevron: "m7 10 5 5 5-5",
  ticket: "M3 9a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v1.5a1.5 1.5 0 0 0 0 3V15a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-1.5a1.5 1.5 0 0 0 0-3V9Z",
  mic: "M12 2.5a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0v-6a3 3 0 0 0-3-3ZM19 10.5v1a7 7 0 0 1-14 0v-1M12 18.5v3",
};

function createSvgIcon(name, size = 16, filled = false) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("fill", filled ? "currentColor" : "none");
  svg.setAttribute("stroke", filled ? "none" : "currentColor");
  svg.setAttribute("stroke-width", "1.9");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(SVG_NS, "path");
  path.setAttribute("d", ICON_PATHS[name] || ICON_PATHS.sparkle);
  svg.appendChild(path);
  return svg;
}

function renderWelcomeWaves() {
  if (!welcomeWaves || welcomeWaves.childNodes.length > 0) return;
  for (let i = 0; i < 22; i += 1) {
    const line = document.createElementNS(SVG_NS, "path");
    const d =
      "M0 " + (68 + i) +
      " C160 " + (155 - i * 6) +
      " 198 " + (-32 + i * 8) +
      " 358 " + (74 + i * 0.45) +
      " S575 " + (173 - i * 7) +
      " 692 " + (72 + i * 0.55) +
      " S805 " + (24 + i * 6) +
      " 880 77";
    line.setAttribute("d", d);
    line.setAttribute("stroke", i < 10 ? "#6366f1" : "#818cf8");
    line.setAttribute("stroke-opacity", "0.4");
    line.setAttribute("stroke-dasharray", "1 5.5");
    line.setAttribute("stroke-linecap", "round");
    line.setAttribute("fill", "none");
    welcomeWaves.appendChild(line);
  }
}

function initTheme() {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  themeToggleBtn.setAttribute("aria-pressed", String(isDark));
}

function toggleTheme() {
  const currentlyDark = document.documentElement.getAttribute("data-theme") === "dark";
  const nextTheme = currentlyDark ? "light" : "dark";
  if (nextTheme === "dark") {
    document.documentElement.setAttribute("data-theme", "dark");
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
  themeToggleBtn.setAttribute("aria-pressed", String(nextTheme === "dark"));
  try {
    localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
  } catch (_err) {
    // Ignore storage errors in restricted browsing modes.
  }
}

function setVoiceState(mode, label) {
  voiceStateEl.className = "voice-state state-" + mode;
  voiceStateText.textContent = label;
}

function updateSendButtonState() {
  const hasText = messageInput.value.trim().length > 0;
  sendBtn.disabled = state.isSubmitting || state.isRecording || !hasText;
}

function autoResizeTextarea() {
  messageInput.style.height = "auto";
  const maxHeight = 160;
  const nextHeight = Math.min(messageInput.scrollHeight, maxHeight);
  messageInput.style.height = nextHeight + "px";
  messageInput.style.overflowY = messageInput.scrollHeight > maxHeight ? "auto" : "hidden";
}

function setBusy(busy) {
  state.isSubmitting = busy;
  messageInput.disabled = busy || state.isRecording;
  micBtn.disabled = busy || state.isRecording;
  updateSendButtonState();
}

function scrollToBottom() {
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function enterConversationMode() {
  chatView.classList.add("has-messages");
}

function showLoginError(message) {
  loginError.textContent = message;
  loginError.classList.remove("hidden");
}

function clearLoginError() {
  loginError.textContent = "";
  loginError.classList.add("hidden");
}

function setProfileDropdownOpen(open) {
  profileDropdown.classList.toggle("hidden", !open);
  profileBtn.setAttribute("aria-expanded", String(open));
}

function isLikelyStateChangingQuery(text) {
  if (!text) return false;
  return /\b(open|create|submit|file|raise|log)\b.*\bticket\b|\b(yes|confirm|proceed|go ahead)\b/i.test(text);
}

// ============================================================
// Health & Authentication
// ============================================================
async function checkHealth() {
  try {
    const res = await fetch("/health", { credentials: "same-origin" });
    if (!res.ok) {
      throw new Error("Health check HTTP " + res.status);
    }
    const data = await res.json();
    connectionStatus.classList.remove("status-checking", "status-online", "status-degraded", "status-offline");

    if (data.status === "ok") {
      connectionStatus.classList.add("status-online");
      connectionText.textContent = "Online";
      connectionStatus.title = "Backend services healthy";
    } else {
      connectionStatus.classList.add("status-degraded");
      connectionText.textContent = "Degraded";
      connectionStatus.title =
        "Postgres: " + data.postgres +
        " | Qdrant: " + data.qdrant +
        " (" + data.rag_indexed_chunks + " chunks)" +
        " | Groq key: " + (data.groq_configured ? "configured" : "missing");
    }
  } catch (_err) {
    connectionStatus.classList.remove("status-checking", "status-online", "status-degraded");
    connectionStatus.classList.add("status-offline");
    connectionText.textContent = "Offline";
    connectionStatus.title = "Unable to reach the backend health endpoint";
  }
}

async function loadDemoAccounts() {
  try {
    const res = await fetch("/auth/demo-accounts", { credentials: "same-origin" });
    if (!res.ok) return;
    const data = await res.json();
    if (!Array.isArray(data.accounts) || data.accounts.length === 0) return;

    employeeSelect.replaceChildren();
    data.accounts.forEach((acc) => {
      const opt = document.createElement("option");
      opt.value = acc.employee_id;
      opt.textContent = acc.employee_id + " — " + acc.role + " (" + acc.department + ")";
      employeeSelect.appendChild(opt);
    });
  } catch (_err) {
    // Keep fallback options already rendered in HTML if DB is temporarily offline.
  }
}

async function checkCurrentSession() {
  try {
    const res = await fetch("/auth/me", { credentials: "same-origin" });
    if (res.ok) {
      const data = await res.json();
      showAuthenticatedView(data.employee);
      return;
    }
  } catch (_err) {
    // Network error; fall back to login screen.
  }
  showLoginView();
}

function getEmployeeInitials(emp) {
  if (emp.full_name && emp.full_name.trim()) {
    const parts = emp.full_name.trim().split(/\s+/);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    }
    return parts[0].slice(0, 2).toUpperCase();
  }
  const id = String(emp.employee_id || "EM").toUpperCase();
  return id.slice(0, 2);
}

function showAuthenticatedView(employee) {
  state.currentEmployee = employee;
  const empId = employee.employee_id || "";
  const fullName = employee.full_name || empId;
  const role = employee.role || "Employee";
  const department = employee.department || "";

  userAvatar.textContent = getEmployeeInitials(employee);
  userLabel.textContent = empId;
  dropdownEmpName.textContent = fullName;
  dropdownEmpId.textContent = empId;
  dropdownEmpRole.textContent = role;
  dropdownEmpDept.textContent = department;

  setProfileDropdownOpen(false);
  userBadge.classList.remove("hidden");
  newChatBtn.classList.remove("hidden");
  loginView.classList.add("hidden");
  chatView.classList.remove("hidden");
  updateSendButtonState();
  messageInput.focus();
}

function showLoginView() {
  stopSpeaking();
  cleanupMediaStream();
  state.currentEmployee = null;
  setProfileDropdownOpen(false);
  userBadge.classList.add("hidden");
  newChatBtn.classList.add("hidden");
  chatView.classList.add("hidden");
  loginView.classList.remove("hidden");
  passcodeInput.value = "";
  passcodeInput.type = "password";
  togglePasscodeBtn.setAttribute("aria-pressed", "false");
  togglePasscodeBtn.setAttribute("aria-label", "Show passcode");
}

async function handleLoginSubmit(event) {
  event.preventDefault();
  clearLoginError();

  const employeeId = employeeSelect.value.trim();
  const passcode = passcodeInput.value;
  if (!employeeId || !passcode) {
    showLoginError("Please select an employee account and enter the passcode.");
    return;
  }

  loginSubmitBtn.disabled = true;
  loginSubmitBtn.classList.add("is-loading");
  const labelEl = loginSubmitBtn.querySelector(".btn-label");
  if (labelEl) labelEl.textContent = "Signing in...";

  try {
    const res = await fetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ employee_id: employeeId, passcode }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showLoginError(data.detail || "Sign-in failed. Please verify your employee ID and passcode.");
      return;
    }
    resetConversation();
    showAuthenticatedView(data.employee);
  } catch (_err) {
    showLoginError("Unable to reach the server. Confirm the HelpDesk AI backend is running.");
  } finally {
    loginSubmitBtn.disabled = false;
    loginSubmitBtn.classList.remove("is-loading");
    if (labelEl) labelEl.textContent = "Sign in";
  }
}

async function handleLogout() {
  setProfileDropdownOpen(false);
  try {
    await fetch("/auth/logout", {
      method: "POST",
      credentials: "same-origin",
    });
  } catch (_err) {
    // Always return to login screen even if request fails.
  }
  resetConversation();
  showLoginView();
}

// ============================================================
// Safe Allowlist Markdown Renderer (DOM Nodes Only — ZERO innerHTML)
// ============================================================
const BR_SPLIT_RE = /(<br\s*\/?>)/gi;
const BR_EXACT_RE = /^<br\s*\/?>$/i;

function sanitizeHref(rawUrl) {
  try {
    const parsed = new URL(rawUrl, window.location.origin);
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      return parsed.href;
    }
  } catch (_err) {
    // Reject malformed URLs.
  }
  return null;
}

function appendSafeLink(parent, label, rawUrl) {
  const safeHref = sanitizeHref(rawUrl);
  if (!safeHref) {
    parent.appendChild(document.createTextNode(label));
    return;
  }
  const anchor = document.createElement("a");
  anchor.href = safeHref;
  anchor.target = "_blank";
  anchor.rel = "noopener noreferrer";
  anchor.textContent = label;
  parent.appendChild(anchor);
}

function appendInlineMarkdown(parent, text) {
  // Tokenize inline syntax safely; any raw HTML other than <br> stays literal text.
  const tokenRe = /(<br\s*\/?>|`[^`\n]+`|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|https?:\/\/[^\s<>)\]]+|\*\*\*[^*\n]+?\*\*\*|\*\*[^*\n]+?\*\*|__[^_\n]+?__|(?<![*\w])\*[^*\s](?:[^*\n]*?[^*\s])?\*(?![*\w])|(?<![_\w])_[^_\s](?:[^_\n]*?[^_\s])?_(?![_\w]))/gi;
  let lastIndex = 0;
  let match;

  while ((match = tokenRe.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parent.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
    }
    const token = match[0];

    if (BR_EXACT_RE.test(token)) {
      parent.appendChild(document.createElement("br"));
    } else if (token.startsWith("`") && token.endsWith("`")) {
      const code = document.createElement("code");
      code.textContent = token.slice(1, -1);
      parent.appendChild(code);
    } else if (match[2] && match[3]) {
      appendSafeLink(parent, match[2], match[3]);
    } else if (/^https?:\/\//i.test(token)) {
      const trimmed = token.replace(/[.,;:!?*`'")\]]+$/, "");
      const trailing = token.slice(trimmed.length);
      appendSafeLink(parent, trimmed, trimmed);
      if (trailing) {
        parent.appendChild(document.createTextNode(trailing));
      }
    } else if (token.startsWith("***") && token.endsWith("***")) {
      const strong = document.createElement("strong");
      const em = document.createElement("em");
      appendInlineMarkdown(em, token.slice(3, -3));
      strong.appendChild(em);
      parent.appendChild(strong);
    } else if (
      (token.startsWith("**") && token.endsWith("**")) ||
      (token.startsWith("__") && token.endsWith("__"))
    ) {
      const strong = document.createElement("strong");
      appendInlineMarkdown(strong, token.slice(2, -2));
      parent.appendChild(strong);
    } else if (
      (token.startsWith("*") && token.endsWith("*")) ||
      (token.startsWith("_") && token.endsWith("_"))
    ) {
      const em = document.createElement("em");
      appendInlineMarkdown(em, token.slice(1, -1));
      parent.appendChild(em);
    } else {
      parent.appendChild(document.createTextNode(token));
    }

    lastIndex = tokenRe.lastIndex;
  }

  if (lastIndex < text.length) {
    parent.appendChild(document.createTextNode(text.slice(lastIndex)));
  }
}

function appendTextWithBreaks(parent, text) {
  const parts = text.split(BR_SPLIT_RE);
  parts.forEach((part) => {
    if (!part) return;
    if (BR_EXACT_RE.test(part)) {
      parent.appendChild(document.createElement("br"));
    } else {
      appendInlineMarkdown(parent, part);
    }
  });
}

function isTableSeparatorLine(line) {
  const trimmed = line.trim();
  if (!trimmed.includes("-")) return false;
  return /^\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?$/.test(trimmed) || /^\|?\s*:?-{2,}:?\s*\|?$/.test(trimmed) && trimmed.includes("|");
}

function splitTableRow(line) {
  let trimmed = line.trim();
  if (trimmed.startsWith("|")) trimmed = trimmed.slice(1);
  if (trimmed.endsWith("|") && !trimmed.endsWith("\\|")) trimmed = trimmed.slice(0, -1);

  const cells = [];
  let current = "";
  for (let i = 0; i < trimmed.length; i += 1) {
    if (trimmed[i] === "\\" && trimmed[i + 1] === "|") {
      current += "|";
      i += 1;
    } else if (trimmed[i] === "|") {
      cells.push(current.trim());
      current = "";
    } else {
      current += trimmed[i];
    }
  }
  cells.push(current.trim());
  return cells;
}

function parseTableAlignments(separatorLine, colCount) {
  const rawCols = splitTableRow(separatorLine);
  const aligns = [];
  for (let i = 0; i < colCount; i += 1) {
    const token = (rawCols[i] || "").trim();
    if (token.startsWith(":") && token.endsWith(":")) {
      aligns.push("center");
    } else if (token.endsWith(":")) {
      aligns.push("right");
    } else {
      aligns.push("left");
    }
  }
  return aligns;
}

function isHorizontalRule(line) {
  return /^\s*(?:-\s*){3,}$|^\s*(?:\*\s*){3,}$|^\s*(?:_\s*){3,}$/.test(line);
}

function parseListLine(line) {
  const bullet = /^(\s*)(?:[-*•])\s+(.*)$/.exec(line);
  if (bullet) {
    return { ordered: false, indent: bullet[1].replace(/\t/g, "  ").length, text: bullet[2] };
  }
  const numbered = /^(\s*)\d+[.)]\s+(.*)$/.exec(line);
  if (numbered) {
    return { ordered: true, indent: numbered[1].replace(/\t/g, "  ").length, text: numbered[2] };
  }
  return null;
}

function renderListBlock(lines, startIndex) {
  const rootMeta = parseListLine(lines[startIndex]);
  const rootTag = rootMeta.ordered ? "ol" : "ul";
  const rootList = document.createElement(rootTag);
  const stack = [{ indent: rootMeta.indent, ordered: rootMeta.ordered, listEl: rootList, lastLi: null }];

  let i = startIndex;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) break;
    const item = parseListLine(line);
    if (!item) {
      // Allow indented continuation line inside current list item.
      const top = stack[stack.length - 1];
      if (top.lastLi && /^\s{2,}/.test(line)) {
        top.lastLi.appendChild(document.createElement("br"));
        appendTextWithBreaks(top.lastLi, line.trim());
        i += 1;
        continue;
      }
      break;
    }

    while (stack.length > 1 && item.indent < stack[stack.length - 1].indent) {
      stack.pop();
    }

    let current = stack[stack.length - 1];
    if (item.indent > current.indent && current.lastLi) {
      const nestedList = document.createElement(item.ordered ? "ol" : "ul");
      current.lastLi.appendChild(nestedList);
      current = { indent: item.indent, ordered: item.ordered, listEl: nestedList, lastLi: null };
      stack.push(current);
    } else if (item.ordered !== current.ordered && stack.length === 1) {
      // List type switched at top level: terminate so next iteration creates a fresh list.
      break;
    }

    const li = document.createElement("li");
    appendTextWithBreaks(li, item.text);
    current.listEl.appendChild(li);
    current.lastLi = li;
    i += 1;
  }

  return { element: rootList, nextIndex: i };
}

function renderSafeMarkdown(rawText) {
  const container = document.createElement("div");
  container.className = "md-body";

  const normalized = String(rawText || "").replace(/\r\n?/g, "\n");
  const lines = normalized.split("\n");
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block
    if (/^```/.test(trimmed)) {
      const codeLines = [];
      i += 1;
      while (i < lines.length && !/^```/.test(lines[i].trim())) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      const pre = document.createElement("pre");
      const code = document.createElement("code");
      code.textContent = codeLines.join("\n");
      pre.appendChild(code);
      container.appendChild(pre);
      continue;
    }

    // ATX heading (# to ######) mapped safely to h3–h6 inside assistant cards
    const heading = /^(#{1,6})\s+(.+?)\s*#*$/.exec(trimmed);
    if (heading) {
      const level = Math.min(6, Math.max(3, heading[1].length + 2));
      const hEl = document.createElement("h" + level);
      appendTextWithBreaks(hEl, heading[2]);
      container.appendChild(hEl);
      i += 1;
      continue;
    }

    // Horizontal rule
    if (isHorizontalRule(line)) {
      container.appendChild(document.createElement("hr"));
      i += 1;
      continue;
    }

    // Markdown table
    if (
      line.includes("|") &&
      i + 1 < lines.length &&
      isTableSeparatorLine(lines[i + 1])
    ) {
      const headerCells = splitTableRow(line);
      const alignments = parseTableAlignments(lines[i + 1], headerCells.length);

      const wrap = document.createElement("div");
      wrap.className = "md-table-wrap";
      const table = document.createElement("table");
      const thead = document.createElement("thead");
      const headRow = document.createElement("tr");

      headerCells.forEach((cellText, colIdx) => {
        const th = document.createElement("th");
        th.scope = "col";
        th.style.textAlign = alignments[colIdx] || "left";
        appendTextWithBreaks(th, cellText);
        headRow.appendChild(th);
      });
      thead.appendChild(headRow);
      table.appendChild(thead);

      const tbody = document.createElement("tbody");
      i += 2;
      while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
        const rowCells = splitTableRow(lines[i]);
        const tr = document.createElement("tr");
        const maxCols = Math.max(headerCells.length, rowCells.length);
        for (let c = 0; c < maxCols; c += 1) {
          const td = document.createElement("td");
          td.style.textAlign = alignments[c] || "left";
          appendTextWithBreaks(td, rowCells[c] || "");
          tr.appendChild(td);
        }
        tbody.appendChild(tr);
        i += 1;
      }
      table.appendChild(tbody);
      wrap.appendChild(table);
      container.appendChild(wrap);
      continue;
    }

    // Blockquote
    if (/^\s*>\s?/.test(line)) {
      const quoteLines = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ""));
        i += 1;
      }
      const bq = document.createElement("blockquote");
      quoteLines.forEach((qLine, idx) => {
        if (idx > 0) bq.appendChild(document.createElement("br"));
        appendTextWithBreaks(bq, qLine);
      });
      container.appendChild(bq);
      continue;
    }

    // Ordered / Unordered List
    if (parseListLine(line)) {
      const listResult = renderListBlock(lines, i);
      container.appendChild(listResult.element);
      i = listResult.nextIndex;
      continue;
    }

    // Paragraph (stop at block boundaries)
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^```/.test(lines[i].trim()) &&
      !/^#{1,6}\s+/.test(lines[i].trim()) &&
      !isHorizontalRule(lines[i]) &&
      !parseListLine(lines[i]) &&
      !/^\s*>\s?/.test(lines[i]) &&
      !(lines[i].includes("|") && i + 1 < lines.length && isTableSeparatorLine(lines[i + 1]))
    ) {
      paraLines.push(lines[i]);
      i += 1;
    }

    if (paraLines.length > 0) {
      const p = document.createElement("p");
      paraLines.forEach((pLine, idx) => {
        if (idx > 0) p.appendChild(document.createElement("br"));
        appendTextWithBreaks(p, pLine);
      });
      container.appendChild(p);
    } else {
      // Defensive fallback to guarantee loop progress
      const p = document.createElement("p");
      p.textContent = line;
      container.appendChild(p);
      i += 1;
    }
  }

  return container;
}

function toSpeakableText(rawText) {
  return String(rawText || "")
    .replace(/<br\s*\/?>/gi, ". ")
    .replace(/```[\s\S]*?```/g, " Code block omitted. ")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, "$1")
    .replace(/^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$/gm, "")
    .replace(/\|/g, ", ")
    .replace(/^\s*#{1,6}\s+/gm, "")
    .replace(/^\s*(?:[-*•])\s+/gm, "")
    .replace(/^\s*>\s?/gm, "")
    .replace(/^\s*(?:---|\*\*\*|___)\s*$/gm, "")
    .replace(/[*_`]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

function formatTicketTimestamp(rawTimestamp) {
  if (!rawTimestamp) return null;
  const date = new Date(rawTimestamp);
  if (Number.isNaN(date.getTime())) return String(rawTimestamp);
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

// ============================================================
// Message Rendering
// ============================================================
function appendUserMessage(text, isVoice = false) {
  enterConversationMode();
  const row = document.createElement("div");
  row.className = "message-row user";

  const bubble = document.createElement("div");
  bubble.className = "user-bubble";

  if (isVoice) {
    const tag = document.createElement("div");
    tag.className = "voice-tag";
    tag.appendChild(createSvgIcon("mic", 13));
    const tagText = document.createElement("span");
    tagText.textContent = "Voice transcript";
    tag.appendChild(tagText);
    bubble.appendChild(tag);
  }

  // User messages are always rendered strictly as plain text.
  const body = document.createElement("div");
  body.textContent = text;
  bubble.appendChild(body);

  row.appendChild(bubble);
  threadInner.appendChild(row);
  scrollToBottom();
}

function parseSourceEntry(rawSource) {
  const text = String(rawSource || "").trim();
  const parts = text.split(/\s+[—–-]\s+/);
  if (parts.length >= 2) {
    return { doc: parts[0].trim(), section: parts.slice(1).join(" — ").trim() };
  }
  return { doc: text, section: "" };
}

function buildSourcesPanel(sources) {
  const details = document.createElement("details");
  details.className = "sources-panel";

  const summary = document.createElement("summary");
  summary.appendChild(createSvgIcon("doc", 15));
  const summaryLabel = document.createElement("span");
  summaryLabel.textContent = "Sources (" + sources.length + ")";
  summary.appendChild(summaryLabel);
  const chevron = createSvgIcon("chevron", 14);
  chevron.classList.add("sources-chevron");
  summary.appendChild(chevron);
  details.appendChild(summary);

  const grid = document.createElement("div");
  grid.className = "sources-grid";

  sources.forEach((rawSrc) => {
    const parsed = parseSourceEntry(rawSrc);
    const chip = document.createElement("div");
    chip.className = "source-chip";
    chip.appendChild(createSvgIcon("doc", 14));

    const textWrap = document.createElement("div");
    textWrap.className = "source-chip-text";
    const docEl = document.createElement("span");
    docEl.className = "source-doc-name";
    docEl.textContent = parsed.doc;
    textWrap.appendChild(docEl);

    if (parsed.section) {
      const secEl = document.createElement("span");
      secEl.className = "source-section-name";
      secEl.textContent = parsed.section;
      textWrap.appendChild(secEl);
    }

    chip.appendChild(textWrap);
    grid.appendChild(chip);
  });

  details.appendChild(grid);
  return details;
}

function buildTicketCard(ticket) {
  const card = document.createElement("div");
  card.className = "ticket-card";

  const header = document.createElement("div");
  header.className = "ticket-card-header";

  const idWrap = document.createElement("div");
  idWrap.className = "ticket-id-wrap";
  idWrap.appendChild(createSvgIcon("ticket", 16));
  const idText = document.createElement("span");
  idText.textContent = "Ticket " + ticket.ticket_id;
  idWrap.appendChild(idText);
  header.appendChild(idWrap);

  const statusBadge = document.createElement("span");
  statusBadge.className = "ticket-status-badge";
  statusBadge.textContent = String(ticket.status || "open").replace(/_/g, " ");
  header.appendChild(statusBadge);
  card.appendChild(header);

  if (ticket.subject) {
    const subjectEl = document.createElement("div");
    subjectEl.className = "ticket-subject";
    subjectEl.textContent = ticket.subject;
    card.appendChild(subjectEl);
  }

  const meta = document.createElement("div");
  meta.className = "ticket-meta-grid";
  const addMeta = (label, value) => {
    if (!value) return;
    const item = document.createElement("span");
    const strong = document.createElement("strong");
    strong.textContent = label + ": ";
    item.appendChild(strong);
    item.appendChild(document.createTextNode(value));
    meta.appendChild(item);
  };
  addMeta("Category", ticket.category);
  addMeta("Priority", ticket.priority);
  addMeta("Created", formatTicketTimestamp(ticket.created_at));
  if (meta.childNodes.length > 0) {
    card.appendChild(meta);
  }

  if (ticket.description) {
    const desc = document.createElement("p");
    desc.className = "ticket-description";
    desc.textContent = ticket.description;
    card.appendChild(desc);
  }

  return card;
}

function appendAssistantMessage(payload, options = {}) {
  enterConversationMode();
  const row = document.createElement("div");
  const statusClass =
    payload.status === "error"
      ? "error"
      : payload.status === "blocked"
      ? "blocked"
      : "ok";
  row.className = "message-row assistant " + statusClass;

  const card = document.createElement("article");
  card.className = "assistant-card";

  // Assistant header
  const header = document.createElement("div");
  header.className = "assistant-header";
  const avatar = document.createElement("span");
  avatar.className = "assistant-avatar";
  avatar.appendChild(createSvgIcon("sparkle", 15, true));
  header.appendChild(avatar);

  const name = document.createElement("span");
  name.className = "assistant-name";
  name.textContent = "HelpDesk AI";
  header.appendChild(name);

  if (statusClass === "blocked") {
    const badge = document.createElement("span");
    badge.className = "msg-status-pill";
    badge.textContent = "Policy Notice";
    header.appendChild(badge);
  } else if (statusClass === "error") {
    const badge = document.createElement("span");
    badge.className = "msg-status-pill";
    badge.textContent = "Request Error";
    header.appendChild(badge);
  }
  card.appendChild(header);

  // Safe formatted Markdown response body
  const answerText = payload.answer || "No response received.";
  card.appendChild(renderSafeMarkdown(answerText));

  // Expandable RAG sources (never shown when empty)
  if (Array.isArray(payload.sources) && payload.sources.length > 0) {
    card.appendChild(buildSourcesPanel(payload.sources));
  }

  // Verified backend ticket confirmation card
  if (payload.ticket && payload.ticket.ticket_id) {
    card.appendChild(buildTicketCard(payload.ticket));
  }

  // Functional message actions
  const actions = document.createElement("div");
  actions.className = "message-actions";

  if (answerText && statusClass !== "error") {
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "action-btn";
    copyBtn.setAttribute("aria-label", "Copy response");
    copyBtn.appendChild(createSvgIcon("copy", 14));
    const copyLabel = document.createElement("span");
    copyLabel.textContent = "Copy";
    copyBtn.appendChild(copyLabel);
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(answerText);
        copyBtn.classList.add("is-copied");
        copyBtn.replaceChildren(createSvgIcon("check", 14));
        const done = document.createElement("span");
        done.textContent = "Copied";
        copyBtn.appendChild(done);
        window.setTimeout(() => {
          copyBtn.classList.remove("is-copied");
          copyBtn.replaceChildren(createSvgIcon("copy", 14));
          const resetLabel = document.createElement("span");
          resetLabel.textContent = "Copy";
          copyBtn.appendChild(resetLabel);
        }, 1800);
      } catch (_err) {
        copyLabel.textContent = "Copy failed";
      }
    });
    actions.appendChild(copyBtn);
  }

  if (answerText && "speechSynthesis" in window && statusClass !== "error") {
    const stopBtn = document.createElement("button");
    stopBtn.type = "button";
    stopBtn.className = "action-btn is-stop hidden";
    stopBtn.setAttribute("aria-label", "Stop reading aloud");
    stopBtn.appendChild(createSvgIcon("stop", 12, true));
    const stopLabel = document.createElement("span");
    stopLabel.textContent = "Stop";
    stopBtn.appendChild(stopLabel);
    stopBtn.addEventListener("click", stopSpeaking);

    const listenBtn = document.createElement("button");
    listenBtn.type = "button";
    listenBtn.className = "action-btn";
    listenBtn.setAttribute("aria-label", "Read response aloud");
    listenBtn.appendChild(createSvgIcon("volume", 14));
    const listenLabel = document.createElement("span");
    listenLabel.textContent = "Read aloud";
    listenBtn.appendChild(listenLabel);
    listenBtn.addEventListener("click", () => {
      speakText(toSpeakableText(answerText), stopBtn);
    });

    actions.appendChild(listenBtn);
    actions.appendChild(stopBtn);
  }

  if (
    statusClass === "error" &&
    options.retryText &&
    !isLikelyStateChangingQuery(options.retryText)
  ) {
    const retryBtn = document.createElement("button");
    retryBtn.type = "button";
    retryBtn.className = "action-btn is-retry";
    retryBtn.setAttribute("aria-label", "Retry question");
    retryBtn.appendChild(createSvgIcon("retry", 14));
    const retryLabel = document.createElement("span");
    retryLabel.textContent = "Retry";
    retryBtn.appendChild(retryLabel);
    retryBtn.addEventListener("click", () => {
      if (!state.isSubmitting) {
        sendChatMessage(options.retryText);
      }
    });
    actions.appendChild(retryBtn);
  }

  if (actions.childNodes.length > 0) {
    card.appendChild(actions);
  }

  row.appendChild(card);
  threadInner.appendChild(row);
  scrollToBottom();
}

function appendLoadingBubble(labelText = "Thinking") {
  enterConversationMode();
  removeLoadingBubble();

  const row = document.createElement("div");
  row.className = "message-row assistant";
  row.id = "loading-row";

  const card = document.createElement("div");
  card.className = "assistant-card loading-card";

  const avatar = document.createElement("span");
  avatar.className = "assistant-avatar";
  avatar.appendChild(createSvgIcon("sparkle", 15, true));
  card.appendChild(avatar);

  const label = document.createElement("span");
  label.className = "loading-label";
  label.textContent = labelText;
  card.appendChild(label);

  const dots = document.createElement("span");
  dots.className = "typing-dots";
  dots.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 3; i += 1) {
    const dot = document.createElement("span");
    dot.className = "typing-dot";
    dots.appendChild(dot);
  }
  card.appendChild(dots);

  row.appendChild(card);
  threadInner.appendChild(row);
  scrollToBottom();
}

function removeLoadingBubble() {
  const existing = document.getElementById("loading-row");
  if (existing) {
    existing.remove();
  }
}

function resetConversation() {
  stopSpeaking();
  removeLoadingBubble();
  state.sessionId = createSessionId();
  threadInner.replaceChildren();
  chatView.classList.remove("has-messages");
  messageInput.value = "";
  autoResizeTextarea();
  updateSendButtonState();
  setVoiceState("ready", "Ready");
}

// ============================================================
// Chat API Integration
// ============================================================
async function sendChatMessage(rawText) {
  const text = rawText.trim();
  if (!text || state.isSubmitting) return;

  messageInput.value = "";
  autoResizeTextarea();
  appendUserMessage(text, false);
  appendLoadingBubble("Thinking");
  setBusy(true);
  setVoiceState("processing", "Thinking...");

  try {
    const res = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({
        message: text,
        session_id: state.sessionId,
      }),
    });

    if (res.status === 401) {
      removeLoadingBubble();
      showLoginView();
      showLoginError("Your session has expired. Please sign in again.");
      return;
    }

    const data = await res.json().catch(() => ({}));
    removeLoadingBubble();

    if (!res.ok) {
      const safeDetail = typeof data.detail === "string"
        ? data.detail
        : "The service could not complete your request. Please try again.";
      appendAssistantMessage(
        { answer: safeDetail, status: "error" },
        { retryText: text }
      );
      setVoiceState("error", "Error");
      return;
    }

    if (data.session_id) {
      state.sessionId = data.session_id;
    }
    appendAssistantMessage(data, { retryText: text });
    setVoiceState("ready", "Ready");
  } catch (_err) {
    removeLoadingBubble();
    appendAssistantMessage(
      {
        answer: "Unable to reach the HelpDesk AI server. Check your connection and try again.",
        status: "error",
      },
      { retryText: text }
    );
    setVoiceState("error", "Connection error");
  } finally {
    setBusy(false);
    messageInput.focus();
  }
}

// ============================================================
// Voice Recording (MediaRecorder) + Speech Synthesis (TTS)
// ============================================================
async function startRecording() {
  if (state.isSubmitting || state.isRecording) return;

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
    appendAssistantMessage({
      answer: "Voice recording is not supported in this browser. Please type your question.",
      status: "error",
    });
    setVoiceState("error", "Mic unsupported");
    return;
  }

  stopSpeaking();
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    state.mediaStream = stream;
    state.audioChunks = [];

    const preferredType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : MediaRecorder.isTypeSupported("audio/webm")
      ? "audio/webm"
      : "";

    const recorder = preferredType
      ? new MediaRecorder(stream, { mimeType: preferredType })
      : new MediaRecorder(stream);

    recorder.addEventListener("dataavailable", (event) => {
      if (event.data && event.data.size > 0) {
        state.audioChunks.push(event.data);
      }
    });

    recorder.addEventListener("stop", () => {
      const mimeType = recorder.mimeType || "audio/webm";
      const blob = new Blob(state.audioChunks, { type: mimeType });
      cleanupMediaStream();
      uploadVoiceBlob(blob);
    });

    state.mediaRecorder = recorder;
    state.isRecording = true;
    recorder.start();

    micBtn.classList.add("hidden");
    stopRecordBtn.classList.remove("hidden");
    messageInput.disabled = true;
    updateSendButtonState();
    setVoiceState("listening", "Listening...");
  } catch (_err) {
    cleanupMediaStream();
    setVoiceState("error", "Mic permission denied");
    appendAssistantMessage({
      answer: "Microphone access was denied or unavailable. Allow microphone permission in your browser to use voice input.",
      status: "error",
    });
  }
}

function stopRecording() {
  if (!state.isRecording || !state.mediaRecorder) return;
  state.isRecording = false;
  stopRecordBtn.classList.add("hidden");
  micBtn.classList.remove("hidden");
  setVoiceState("processing", "Transcribing...");
  state.mediaRecorder.stop();
}

function cleanupMediaStream() {
  if (state.mediaStream) {
    state.mediaStream.getTracks().forEach((track) => track.stop());
    state.mediaStream = null;
  }
  state.mediaRecorder = null;
  state.isRecording = false;
  stopRecordBtn.classList.add("hidden");
  micBtn.classList.remove("hidden");
}

async function uploadVoiceBlob(blob) {
  if (!blob || blob.size === 0) {
    setVoiceState("error", "Empty recording");
    setBusy(false);
    return;
  }

  setBusy(true);
  appendLoadingBubble("Transcribing");
  setVoiceState("processing", "Transcribing...");

  const formData = new FormData();
  formData.append("audio", blob, "recording.webm");
  formData.append("session_id", state.sessionId);

  try {
    const res = await fetch("/voice", {
      method: "POST",
      credentials: "same-origin",
      body: formData,
    });

    if (res.status === 401) {
      removeLoadingBubble();
      showLoginView();
      showLoginError("Your session has expired. Please sign in again.");
      return;
    }

    const data = await res.json().catch(() => ({}));
    removeLoadingBubble();

    if (!res.ok) {
      const detail = typeof data.detail === "string"
        ? data.detail
        : "Voice processing failed. Please try again.";
      appendAssistantMessage({ answer: detail, status: "error" });
      setVoiceState("error", "Error");
      return;
    }

    if (data.transcript) {
      appendUserMessage(data.transcript, true);
    }
    if (data.session_id) {
      state.sessionId = data.session_id;
    }
    appendAssistantMessage(data);

    // Speak only the clean text of the final, guardrail-filtered backend response.
    if (data.answer && data.status !== "error") {
      speakText(toSpeakableText(data.answer));
    } else {
      setVoiceState("ready", "Ready");
    }
  } catch (_err) {
    removeLoadingBubble();
    appendAssistantMessage({
      answer: "Network error while sending voice audio. Please try again.",
      status: "error",
    });
    setVoiceState("error", "Connection error");
  } finally {
    setBusy(false);
    messageInput.focus();
  }
}

function hideActiveStopButton() {
  if (state.activeStopBtn) {
    state.activeStopBtn.classList.add("hidden");
    state.activeStopBtn = null;
  }
}

function speakText(text, messageStopBtn = null) {
  if (!("speechSynthesis" in window) || !text) return;
  window.speechSynthesis.cancel();
  hideActiveStopButton();

  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = 1.0;

  utterance.onstart = () => {
    setVoiceState("speaking", "Speaking...");
    stopSpeakingBtn.classList.remove("hidden");
    if (messageStopBtn) {
      state.activeStopBtn = messageStopBtn;
      messageStopBtn.classList.remove("hidden");
    }
  };
  utterance.onend = () => {
    hideActiveStopButton();
    stopSpeakingBtn.classList.add("hidden");
    if (!state.isRecording && !state.isSubmitting) {
      setVoiceState("ready", "Ready");
    }
  };
  utterance.onerror = () => {
    hideActiveStopButton();
    stopSpeakingBtn.classList.add("hidden");
    if (!state.isRecording && !state.isSubmitting) {
      setVoiceState("ready", "Ready");
    }
  };

  window.speechSynthesis.speak(utterance);
}

function stopSpeaking() {
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  hideActiveStopButton();
  stopSpeakingBtn.classList.add("hidden");
  if (!state.isRecording && !state.isSubmitting) {
    setVoiceState("ready", "Ready");
  }
}

// ============================================================
// Event Listeners & Initialization
// ============================================================
initTheme();
renderWelcomeWaves();

themeToggleBtn.addEventListener("click", toggleTheme);

togglePasscodeBtn.addEventListener("click", () => {
  const showing = passcodeInput.type === "text";
  passcodeInput.type = showing ? "password" : "text";
  togglePasscodeBtn.setAttribute("aria-pressed", String(!showing));
  togglePasscodeBtn.setAttribute("aria-label", showing ? "Show passcode" : "Hide passcode");
  passcodeInput.focus();
});

profileBtn.addEventListener("click", () => {
  const isOpen = profileDropdown.classList.contains("hidden");
  setProfileDropdownOpen(isOpen);
});

document.addEventListener("click", (event) => {
  if (!event.target.closest("#user-badge")) {
    setProfileDropdownOpen(false);
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    setProfileDropdownOpen(false);
  }
});

loginForm.addEventListener("submit", handleLoginSubmit);
logoutBtn.addEventListener("click", handleLogout);
newChatBtn.addEventListener("click", resetConversation);

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendChatMessage(messageInput.value);
});

messageInput.addEventListener("input", () => {
  autoResizeTextarea();
  updateSendButtonState();
});

messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!sendBtn.disabled) {
      chatForm.requestSubmit();
    }
  }
});

micBtn.addEventListener("click", startRecording);
stopRecordBtn.addEventListener("click", stopRecording);
stopSpeakingBtn.addEventListener("click", stopSpeaking);

document.querySelectorAll(".prompt-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    const prompt = chip.getAttribute("data-prompt");
    if (prompt) {
      sendChatMessage(prompt);
    }
  });
});

// Boot
checkHealth();
loadDemoAccounts();
checkCurrentSession();
