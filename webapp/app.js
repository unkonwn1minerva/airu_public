const chatLog = document.getElementById("chatLog");
const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const resetBtn = document.getElementById("resetBtn");
const apiKeyBtn = document.getElementById("apiKeyBtn");
const apiKeyDialog = document.getElementById("apiKeyDialog");
const apiKeyInput = document.getElementById("apiKeyInput");
const apiKeySaveBtn = document.getElementById("apiKeySaveBtn");
const apiKeyClearBtn = document.getElementById("apiKeyClearBtn");
const serverBadge = document.getElementById("serverBadge");
const sessionBadge = document.getElementById("sessionBadge");
const newChatBtn = document.getElementById("newChatBtn");
const newFolderBtn = document.getElementById("newFolderBtn");
const moveToFolderBtn = document.getElementById("moveToFolderBtn");
const removeFromFolderBtn = document.getElementById("removeFromFolderBtn");
const deleteChatBtn = document.getElementById("deleteChatBtn");
const chatTree = document.getElementById("chatTree");
const chatTitle = document.getElementById("chatTitle");
const chatSubtitle = document.getElementById("chatSubtitle");
const chatCountBadge = document.getElementById("chatCountBadge");
const chatSearchInput = document.getElementById("chatSearchInput");
const sidebar = document.getElementById("sidebar");
const sidebarToggleBtn = document.getElementById("sidebarToggleBtn");
const welcomePanel = document.getElementById("welcomePanel");
const warningList = document.getElementById("warningList");
const evidenceToggle = document.getElementById("evidenceToggle");
const folderDialog = document.getElementById("folderDialog");
const folderDialogTitle = document.getElementById("folderDialogTitle");
const folderDialogDescription = document.getElementById("folderDialogDescription");
const folderNameInput = document.getElementById("folderNameInput");
const folderNameOptions = document.getElementById("folderNameOptions");
const folderDialogCancelBtn = document.getElementById("folderDialogCancelBtn");
const folderDialogSaveBtn = document.getElementById("folderDialogSaveBtn");
const authStatusPill = document.getElementById("authStatusPill");
const loginBtn = document.getElementById("loginBtn");
const logoutBtn = document.getElementById("logoutBtn");
const authDialog = document.getElementById("authDialog");
const authForm = document.getElementById("authForm");
const authUsernameInput = document.getElementById("authUsernameInput");
const authPasswordInput = document.getElementById("authPasswordInput");
const authRegisterBtn = document.getElementById("authRegisterBtn");
const authLoginSubmitBtn = document.getElementById("authLoginSubmitBtn");
const authStatus = document.getElementById("authStatus");
const oauthProviders = document.getElementById("oauthProviders");
const oauthHint = document.getElementById("oauthHint");

const WORKSPACE_STORAGE_PREFIX = "airu_web_workspace_v3";
const LEGACY_SESSION_KEY = "airu_web_session_id";
const API_KEY_STORAGE = "airu_web_api_key";
const EVIDENCE_TOGGLE_STORAGE = "airu_web_show_evidence";
const CLIENT_ID_STORAGE = "airu_web_client_id";
const MAX_API_HISTORY = 18;
const WORKSPACE_SYNC_DEBOUNCE_MS = 600;

let folderDialogMode = "create";
let authState = { authenticated: false, user: null };
let workspace = loadWorkspace();
let workspaceHydrated = false;
let workspaceSyncTimer = null;
let authProviders = [];

function uid(prefix) {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

function nowIso() {
  return new Date().toISOString();
}

function createChat(folderId = null) {
  return {
    id: uid("chat"),
    title: "새 대화",
    folderId,
    sessionId: "",
    messages: [],
    createdAt: nowIso(),
    updatedAt: nowIso(),
  };
}

function createFolder(name) {
  return {
    id: uid("folder"),
    name,
    collapsed: false,
    createdAt: nowIso(),
  };
}

function safeJsonParse(raw) {
  try {
    return JSON.parse(raw);
  } catch (_error) {
    return null;
  }
}

function setStatusBox(target, type, text) {
  if (!target) {
    return;
  }
  target.hidden = false;
  target.className = `survey-status ${type}`;
  target.textContent = text;
}

function hideStatusBox(target) {
  if (!target) {
    return;
  }
  target.hidden = true;
  target.textContent = "";
  target.className = "survey-status";
}

function getClientId() {
  let clientId = String(localStorage.getItem(CLIENT_ID_STORAGE) || "").trim();
  if (!/^client_[a-z0-9_]+$/i.test(clientId)) {
    clientId = uid("client");
    localStorage.setItem(CLIENT_ID_STORAGE, clientId);
  }
  return clientId;
}

function currentOwnerKey() {
  if (authState.authenticated && authState.user?.id) {
    return `user:${authState.user.id}`;
  }
  return `guest:${getClientId()}`;
}

function currentWorkspaceStorageKey() {
  return `${WORKSPACE_STORAGE_PREFIX}:${currentOwnerKey()}`;
}

function createEmptyWorkspace() {
  const initialChat = createChat();
  const legacySessionId = localStorage.getItem(LEGACY_SESSION_KEY) || "";
  if (legacySessionId) {
    initialChat.sessionId = legacySessionId;
  }

  return {
    folders: [],
    chats: [initialChat],
    activeChatId: initialChat.id,
  };
}

function normalizeWorkspace(saved) {
  if (saved && Array.isArray(saved.chats) && Array.isArray(saved.folders)) {
    if (!saved.chats.length) {
      const chat = createChat();
      saved.chats.push(chat);
      saved.activeChatId = chat.id;
    }
    if (!saved.activeChatId || !saved.chats.some((chat) => chat.id === saved.activeChatId)) {
      saved.activeChatId = saved.chats[0].id;
    }
    return saved;
  }
  return createEmptyWorkspace();
}

function loadWorkspace() {
  const saved = safeJsonParse(localStorage.getItem(currentWorkspaceStorageKey()) || "");
  return normalizeWorkspace(saved);
}

function saveWorkspaceLocal() {
  localStorage.setItem(currentWorkspaceStorageKey(), JSON.stringify(workspace));
}

function cloneWorkspace(data) {
  return safeJsonParse(JSON.stringify(data || createEmptyWorkspace())) || createEmptyWorkspace();
}

function hasMeaningfulWorkspace(data) {
  if (!data || !Array.isArray(data.chats)) {
    return false;
  }
  return data.chats.some((chat) => {
    const title = String(chat?.title || "").trim();
    const messages = Array.isArray(chat?.messages) ? chat.messages : [];
    return messages.length > 0 || (title && title !== "새 대화");
  });
}

function renderAuthState() {
  if (authStatusPill) {
    const label = authState.user?.display_name || authState.user?.username || "";
    authStatusPill.textContent = authState.authenticated && label ? label : "게스트";
  }
  if (loginBtn) {
    loginBtn.hidden = Boolean(authState.authenticated);
  }

  const userMenu = document.getElementById("userMenu");
  const userAvatarLetter = document.getElementById("userAvatarLetter");
  const userDropdownName = document.getElementById("userDropdownName");
  if (userMenu) {
    userMenu.hidden = !authState.authenticated;
    if (authState.authenticated) {
      const label = authState.user?.display_name || authState.user?.username || "U";
      if (userAvatarLetter) userAvatarLetter.textContent = label.charAt(0).toUpperCase();
      if (userDropdownName) userDropdownName.textContent = label;
    }
  }
}

function latestWorkspaceStamp(data) {
  const values = [];
  const pushValue = (value) => {
    if (!value) {
      return;
    }
    const time = new Date(value).getTime();
    if (!Number.isNaN(time)) {
      values.push(time);
    }
  };

  pushValue(data?.updatedAt);
  (data?.folders || []).forEach((folder) => {
    pushValue(folder.createdAt);
  });
  (data?.chats || []).forEach((chat) => {
    pushValue(chat.createdAt);
    pushValue(chat.updatedAt);
    (chat.messages || []).forEach((message) => pushValue(message.ts));
  });

  return values.length ? Math.max(...values) : 0;
}

function hasPendingMessages(data) {
  return (data?.chats || []).some((chat) =>
    (chat.messages || []).some((message) => message.pending)
  );
}

function buildAuthHeaders() {
  const headers = { "Content-Type": "application/json" };
  headers["x-airu-client-id"] = getClientId();
  const apiKey = getApiKey();
  if (apiKey) {
    headers["x-airu-key"] = apiKey;
  }
  return headers;
}

async function fetchAuthSession() {
  const resp = await fetch("/api/auth/session", {
    method: "GET",
    headers: buildAuthHeaders(),
  });
  if (!resp.ok) {
    throw new Error(`auth session fetch failed: HTTP ${resp.status}`);
  }
  return resp.json();
}

async function fetchAuthProviders() {
  const resp = await fetch("/api/auth/providers", {
    method: "GET",
    headers: buildAuthHeaders(),
  });
  if (!resp.ok) {
    throw new Error(`auth providers fetch failed: HTTP ${resp.status}`);
  }
  return resp.json();
}

async function submitAuthAction(action, username, password) {
  const resp = await fetch(`/api/auth/${action}`, {
    method: "POST",
    headers: buildAuthHeaders(),
    body: JSON.stringify({ username, password }),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || `${action} failed`);
  }
  return data;
}

function renderAuthProviders() {
  const googleBtn = document.getElementById("oauthGoogleBtn");
  const appleBtn = document.getElementById("oauthAppleBtn");
  const items = Array.isArray(authProviders) ? authProviders : [];
  const configuredIds = new Set(items.map((p) => p.id));

  if (googleBtn) {
    if (configuredIds.has("google")) {
      googleBtn.disabled = false;
      googleBtn.title = "";
      googleBtn.onclick = () => {
        window.location.href = "/api/auth/oauth/google/start?return_to=/";
      };
    } else {
      googleBtn.disabled = true;
      googleBtn.title = "Google 로그인이 아직 설정되지 않았습니다";
    }
  }


  if (!oauthProviders || !oauthHint) return;
  oauthProviders.innerHTML = "";
  oauthProviders.hidden = true;
  oauthHint.hidden = true;
}

async function logoutAuthSession() {
  const resp = await fetch("/api/auth/logout", {
    method: "POST",
    headers: buildAuthHeaders(),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || "logout failed");
  }
  return data;
}

async function fetchWorkspaceFromServer() {
  const resp = await fetch("/api/workspace", {
    method: "GET",
    headers: buildAuthHeaders(),
  });
  if (!resp.ok) {
    if (resp.status === 401) {
      openApiKeyDialog();
    }
    throw new Error(`workspace fetch failed: HTTP ${resp.status}`);
  }
  return resp.json();
}

async function pushWorkspaceToServer() {
  const resp = await fetch("/api/workspace", {
    method: "PUT",
    headers: buildAuthHeaders(),
    body: JSON.stringify({ workspace }),
  });
  if (!resp.ok) {
    if (resp.status === 401) {
      openApiKeyDialog();
    }
    throw new Error(`workspace sync failed: HTTP ${resp.status}`);
  }
  const data = await resp.json();
  if (data && Array.isArray(data.chats) && Array.isArray(data.folders)) {
    workspace = data;
    saveWorkspaceLocal();
  }
}

function queueWorkspaceSync() {
  if (!workspaceHydrated) {
    return;
  }
  window.clearTimeout(workspaceSyncTimer);
  workspaceSyncTimer = window.setTimeout(() => {
    if (hasPendingMessages(workspace)) {
      queueWorkspaceSync();
      return;
    }
    pushWorkspaceToServer().catch((error) => {
      console.warn(error.message);
    });
  }, WORKSPACE_SYNC_DEBOUNCE_MS);
}

function persistWorkspace(options = {}) {
  saveWorkspaceLocal();
  if (options.sync !== false) {
    queueWorkspaceSync();
  }
}

function applyAuthPayload(payload) {
  authState = {
    authenticated: Boolean(payload?.authenticated && payload?.user?.id),
    user: payload?.user || null,
  };
  renderAuthState();
}

function replaceWorkspaceForCurrentOwner(fallbackWorkspace = null) {
  window.clearTimeout(workspaceSyncTimer);
  const loaded = loadWorkspace();
  if (fallbackWorkspace && !hasMeaningfulWorkspace(loaded) && hasMeaningfulWorkspace(fallbackWorkspace)) {
    workspace = cloneWorkspace(fallbackWorkspace);
    saveWorkspaceLocal();
  } else {
    workspace = loaded;
  }
  renderWorkspace();
}

async function refreshAuthState() {
  const payload = await fetchAuthSession();
  applyAuthPayload(payload);
  return payload;
}

async function hydrateWorkspace() {
  let shouldPushLocal = false;
  try {
    const remote = await fetchWorkspaceFromServer();
    if (remote && Array.isArray(remote.chats) && Array.isArray(remote.folders)) {
      const localStamp = latestWorkspaceStamp(workspace);
      const remoteStamp = latestWorkspaceStamp(remote);
      if (remoteStamp > localStamp) {
        workspace = remote;
      } else if (localStamp > remoteStamp) {
        shouldPushLocal = true;
      }
      saveWorkspaceLocal();
    } else {
      shouldPushLocal = true;
    }
  } catch (_error) {
    shouldPushLocal = true;
  } finally {
    workspaceHydrated = true;
    renderWorkspace();
    if (shouldPushLocal) {
      queueWorkspaceSync();
    }
  }
}

function getActiveChat() {
  return workspace.chats.find((chat) => chat.id === workspace.activeChatId) || workspace.chats[0];
}

function getFolderById(folderId) {
  return workspace.folders.find((folder) => folder.id === folderId) || null;
}

function sortChats(chats) {
  return [...chats].sort((a, b) => {
    const av = new Date(a.updatedAt).getTime();
    const bv = new Date(b.updatedAt).getTime();
    return bv - av;
  });
}

function formatWhen(iso) {
  if (!iso) {
    return "방금";
  }
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "방금";
  }
  return date.toLocaleString("ko-KR", {
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function deriveTitle(text) {
  const compact = String(text || "").replace(/\s+/g, " ").trim();
  if (!compact) {
    return "새 대화";
  }
  return compact.length > 28 ? `${compact.slice(0, 28)}...` : compact;
}

function updateSessionBadge() {
  if (!sessionBadge) {
    return;
  }
  const chat = getActiveChat();
  if (!chat || !chat.sessionId) {
    sessionBadge.textContent = "세션 없음";
    return;
  }
  sessionBadge.textContent = `세션 ${chat.sessionId.slice(0, 8)}`;
}

function setServerBadge(state, text) {
  if (!serverBadge) {
    return;
  }
  serverBadge.className = `footer-badge ${state}`;
  serverBadge.textContent = text;
}

function getApiKey() {
  return localStorage.getItem(API_KEY_STORAGE) || "";
}

function setSidebarOpen(open) {
  if (!sidebar) {
    return;
  }
  sidebar.classList.toggle("open", Boolean(open));
}

function renderFolderOptions() {
  if (!folderNameOptions) {
    return;
  }
  folderNameOptions.innerHTML = "";
  workspace.folders
    .sort((a, b) => a.name.localeCompare(b.name, "ko"))
    .forEach((folder) => {
      const option = document.createElement("option");
      option.value = folder.name;
      folderNameOptions.appendChild(option);
    });
}

function renderSidebar() {
  if (!chatTree) {
    return;
  }
  chatTree.innerHTML = "";

  const filter = (chatSearchInput?.value || "").trim().toLowerCase();
  const matches = (value) => !filter || String(value || "").toLowerCase().includes(filter);
  const chats = workspace.chats;
  const folders = workspace.folders;
  const looseChats = sortChats(chats.filter((chat) => !chat.folderId && matches(chat.title)));
  const folderCards = folders
    .map((folder) => ({
      folder,
      chats: sortChats(
        chats.filter(
          (chat) =>
            chat.folderId === folder.id &&
            (matches(chat.title) || matches(folder.name))
        )
      ),
    }))
    .filter((entry) => entry.chats.length || matches(entry.folder.name));

  if (chatCountBadge) {
    chatCountBadge.textContent = String(chats.length);
  }

  if (!looseChats.length && !folderCards.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "표시할 대화가 없습니다.";
    chatTree.appendChild(empty);
    return;
  }

  if (looseChats.length) {
    const group = document.createElement("section");
    group.className = "tree-group";

    const label = document.createElement("div");
    label.className = "tree-label";
    label.textContent = "최근 대화";
    group.appendChild(label);

    looseChats.forEach((chat) => group.appendChild(createChatButton(chat)));
    chatTree.appendChild(group);
  }

  folderCards.forEach(({ folder, chats: items }) => {
    const card = document.createElement("section");
    card.className = `folder-card${folder.collapsed ? " collapsed" : ""}`;

    const head = document.createElement("button");
    head.type = "button";
    head.className = "folder-head";
    head.addEventListener("click", () => {
      folder.collapsed = !folder.collapsed;
      persistWorkspace();
      renderSidebar();
    });

    const left = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = folder.name;
    const sub = document.createElement("span");
    sub.textContent = `${items.length}개 대화`;
    left.appendChild(title);
    left.appendChild(sub);

    const toggle = document.createElement("span");
    toggle.textContent = folder.collapsed ? "펼치기" : "접기";

    head.appendChild(left);
    head.appendChild(toggle);
    card.appendChild(head);

    const folderItems = document.createElement("div");
    folderItems.className = "folder-items";
    items.forEach((chat) => folderItems.appendChild(createChatButton(chat)));
    card.appendChild(folderItems);

    chatTree.appendChild(card);
  });
}

function createChatButton(chat) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = `chat-item${chat.id === workspace.activeChatId ? " active" : ""}`;
  btn.addEventListener("click", () => {
    workspace.activeChatId = chat.id;
    persistWorkspace();
    renderWorkspace();
    setSidebarOpen(false);
  });

  const title = document.createElement("strong");
  title.textContent = chat.title || "새 대화";
  const meta = document.createElement("span");
  meta.textContent = formatWhen(chat.updatedAt);

  btn.appendChild(title);
  btn.appendChild(meta);
  return btn;
}

function renderWorkspace() {
  renderAuthState();
  renderSidebar();
  renderFolderOptions();
  renderChat();
  updateSessionBadge();
}

function renderChat() {
  const chat = getActiveChat();
  if (!chat) {
    return;
  }

  const folder = chat.folderId ? getFolderById(chat.folderId) : null;
  if (chatTitle) {
    chatTitle.textContent = chat.title || "새 대화";
  }
  if (chatSubtitle) {
    chatSubtitle.textContent = folder
      ? `${folder.name} 폴더 · 마지막 업데이트 ${formatWhen(chat.updatedAt)}`
      : `분류되지 않음 · 마지막 업데이트 ${formatWhen(chat.updatedAt)}`;
  }

  chatLog.innerHTML = "";
  warningList.innerHTML = "";

  if (!chat.messages.length) {
    welcomePanel.hidden = false;
    chatLog.hidden = true;
    return;
  }

  welcomePanel.hidden = true;
  chatLog.hidden = false;

  chat.messages.forEach((message) => {
    chatLog.appendChild(createMessageNode(message));
    if (message.warnings && message.warnings.length) {
      warningList.appendChild(createWarningPanel(message.warnings));
    }
  });

  chatLog.scrollTop = chatLog.scrollHeight;
}

function createMessageNode(message) {
  const row = document.createElement("article");
  row.className = `message-row ${message.role === "user" ? "user" : "assistant"}`;

  const card = document.createElement("div");
  card.className = "message-card";

  const role = document.createElement("div");
  role.className = "message-role";
  role.textContent = message.role === "user" ? "You" : "AIRU";

  const text = document.createElement("div");
  text.className = "message-text";
  text.textContent = message.text || "";

  const meta = document.createElement("div");
  meta.className = "message-meta";
  meta.textContent = message.pending ? "응답 생성 중..." : formatWhen(message.ts);

  card.appendChild(role);
  card.appendChild(text);
  card.appendChild(meta);
  row.appendChild(card);

  if (message.role === "assistant" && evidenceToggle?.checked && message.evidence?.length) {
    row.appendChild(createEvidencePanel(message.evidence));
  }

  return row;
}

function createEvidencePanel(items) {
  const panel = document.createElement("section");
  panel.className = "evidence-panel";

  const title = document.createElement("h4");
  title.textContent = "Evidence";
  panel.appendChild(title);

  const list = document.createElement("div");
  list.className = "evidence-list";

  items.forEach((item) => {
    const box = document.createElement("article");
    box.className = "evidence-item";

    const strong = document.createElement("strong");
    strong.textContent = item.title || item.type || "참고 정보";

    const url = document.createElement("span");
    url.className = "evidence-url";
    url.textContent = item.source_url || "";

    const summary = document.createElement("p");
    summary.textContent = item.summary || "";

    box.appendChild(strong);
    if (item.source_url) {
      box.appendChild(url);
    }
    if (item.summary) {
      box.appendChild(summary);
    }

    (item.snippets || []).slice(0, 2).forEach((snippet) => {
      const extra = document.createElement("div");
      extra.className = "evidence-snippet";
      extra.textContent = snippet;
      box.appendChild(extra);
    });

    list.appendChild(box);
  });

  panel.appendChild(list);
  return panel;
}

function createWarningPanel(warnings) {
  const panel = document.createElement("section");
  panel.className = "warning-panel";

  const title = document.createElement("h4");
  title.textContent = "Warning";
  panel.appendChild(title);

  const list = document.createElement("div");
  list.className = "warning-list";
  warnings.forEach((warning) => {
    const item = document.createElement("div");
    item.className = "warning-item";
    item.textContent = warning;
    list.appendChild(item);
  });

  panel.appendChild(list);
  return panel;
}

function appendLocalMessage(role, text, extra = {}) {
  const chat = getActiveChat();
  const message = {
    id: uid("msg"),
    role,
    text,
    ts: nowIso(),
    pending: false,
    evidence: [],
    warnings: [],
    ...extra,
  };
  chat.messages.push(message);
  chat.updatedAt = nowIso();
  if (role === "user" && (chat.title === "새 대화" || !chat.title)) {
    chat.title = deriveTitle(text);
  }
  persistWorkspace();
  renderChat();
  renderSidebar();
  return message;
}

function setPendingAssistant(text = "생각 중...") {
  return appendLocalMessage("assistant", text, { pending: true });
}

function resolvePendingAssistant(payload) {
  const chat = getActiveChat();
  const pending = [...chat.messages].reverse().find((item) => item.role === "assistant" && item.pending);
  if (!pending) {
    appendLocalMessage("assistant", payload.reply, {
      evidence: payload.evidence || [],
      warnings: payload.warnings || [],
    });
    return;
  }
  pending.pending = false;
  pending.text = payload.reply || "";
  pending.ts = nowIso();
  pending.evidence = payload.evidence || [];
  pending.warnings = payload.warnings || [];
  chat.updatedAt = nowIso();
  persistWorkspace();
  renderChat();
  renderSidebar();
}

function buildApiHistory(chat) {
  return chat.messages
    .filter((message) => !message.pending && (message.role === "user" || message.role === "assistant"))
    .slice(-MAX_API_HISTORY)
    .map((message) => ({
      role: message.role,
      content: message.text,
    }));
}

async function sendMessage(chat, message, history) {
  const payload = {
    message,
    session_id: chat.sessionId || undefined,
    persona_id: "persona1",
    response_mode: evidenceToggle?.checked ? "answer_with_evidence" : "answer",
    history,
  };

  const resp = await fetch("/api/chat", {
    method: "POST",
    headers: buildAuthHeaders(),
    body: JSON.stringify(payload),
  });

  if (!resp.ok) {
    if (resp.status === 401) {
      openApiKeyDialog();
    }
    const err = await resp.text();
    throw new Error(err || "요청 실패");
  }

  return resp.json();
}

async function checkServerHealth() {
  try {
    const resp = await fetch("/api/health", { method: "GET" });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    const data = await resp.json();
    setServerBadge("ok", `온라인 · ${data.llm_provider || "unknown"}`);
  } catch (_error) {
    setServerBadge("error", "오프라인");
  }
}

function openApiKeyDialog() {
  const current = getApiKey();
  if (apiKeyInput) {
    apiKeyInput.value = current;
  }

  if (apiKeyDialog && typeof apiKeyDialog.showModal === "function") {
    apiKeyDialog.showModal();
    return;
  }

  const entered = window.prompt("API 키를 입력하세요:", current);
  if (entered === null) {
    return;
  }
  if (!entered.trim()) {
    localStorage.removeItem(API_KEY_STORAGE);
    return;
  }
  localStorage.setItem(API_KEY_STORAGE, entered.trim());
}

function saveApiKeyFromInput(event) {
  if (event) {
    event.preventDefault();
  }
  const value = (apiKeyInput?.value || "").trim();
  if (!value) {
    localStorage.removeItem(API_KEY_STORAGE);
  } else {
    localStorage.setItem(API_KEY_STORAGE, value);
  }
  if (apiKeyDialog?.open) {
    apiKeyDialog.close();
  }
}

function openAuthDialog() {
  hideStatusBox(authStatus);
  if (authUsernameInput) {
    authUsernameInput.value = "";
  }
  if (authPasswordInput) {
    authPasswordInput.value = "";
  }
  if (authDialog?.showModal) {
    authDialog.showModal();
  }
}

function handleAuthRedirectMessage() {
  const params = new URLSearchParams(window.location.search);
  if (params.get("auth") === "success") {
    window.history.replaceState({}, "", window.location.pathname);
    window.setTimeout(() => window.alert("로그인이 완료되었습니다."), 0);
    return;
  }
  if (params.get("auth_error")) {
    const code = params.get("auth_error");
    window.history.replaceState({}, "", window.location.pathname);
    window.setTimeout(() => window.alert(`외부 로그인에 실패했습니다. (${code})`), 0);
  }
}

async function handleAuthSubmit(action) {
  const username = String(authUsernameInput?.value || "").trim();
  const password = String(authPasswordInput?.value || "");
  if (!username || !password) {
    setStatusBox(authStatus, "error", "아이디와 비밀번호를 모두 입력해 주세요.");
    return;
  }

  const previousWorkspace = cloneWorkspace(workspace);
  if (authLoginSubmitBtn) {
    authLoginSubmitBtn.disabled = true;
  }
  if (authRegisterBtn) {
    authRegisterBtn.disabled = true;
  }
  setStatusBox(authStatus, "loading", action === "register" ? "회원가입 중..." : "로그인 중...");

  try {
    const payload = await submitAuthAction(action, username, password);
    applyAuthPayload(payload);
    replaceWorkspaceForCurrentOwner(previousWorkspace);
    workspaceHydrated = false;
    await hydrateWorkspace();
    if (authDialog?.open) {
      authDialog.close();
    }
  } catch (error) {
    setStatusBox(authStatus, "error", `오류: ${error.message}`);
  } finally {
    if (authLoginSubmitBtn) {
      authLoginSubmitBtn.disabled = false;
    }
    if (authRegisterBtn) {
      authRegisterBtn.disabled = false;
    }
  }
}

async function handleLogout() {
  try {
    await logoutAuthSession();
    applyAuthPayload({ authenticated: false, user: null });
    replaceWorkspaceForCurrentOwner();
    workspaceHydrated = false;
    await hydrateWorkspace();
  } catch (error) {
    window.alert(`로그아웃 실패: ${error.message}`);
  }
}

function openFolderDialog(mode) {
  folderDialogMode = mode;
  renderFolderOptions();

  if (folderDialogTitle) {
    folderDialogTitle.textContent = mode === "create" ? "새 폴더 만들기" : "폴더로 이동";
  }
  if (folderDialogDescription) {
    folderDialogDescription.textContent =
      mode === "create"
        ? "새 폴더 이름을 입력해 주세요."
        : "기존 폴더 이름을 입력하거나 새 폴더 이름을 적어 주세요.";
  }
  if (folderNameInput) {
    const chat = getActiveChat();
    const folder = chat?.folderId ? getFolderById(chat.folderId) : null;
    folderNameInput.value = mode === "move" && folder ? folder.name : "";
  }
  if (folderDialog?.showModal) {
    folderDialog.showModal();
  }
}

function createFolderIfNeeded(name) {
  const normalized = String(name || "").trim();
  if (!normalized) {
    return null;
  }
  let folder = workspace.folders.find(
    (item) => item.name.toLowerCase() === normalized.toLowerCase()
  );
  if (!folder) {
    folder = createFolder(normalized);
    workspace.folders.push(folder);
  }
  return folder;
}

function submitFolderDialog(event) {
  event.preventDefault();
  const name = (folderNameInput?.value || "").trim();
  if (!name) {
    return;
  }

  if (folderDialogMode === "create") {
    createFolderIfNeeded(name);
  } else {
    const chat = getActiveChat();
    if (!chat) {
      return;
    }
    const folder = createFolderIfNeeded(name);
    if (folder) {
      chat.folderId = folder.id;
      chat.updatedAt = nowIso();
    }
  }

  persistWorkspace();
  renderWorkspace();
  folderDialog.close();
}

function removeCurrentChatFromFolder() {
  const chat = getActiveChat();
  if (!chat) {
    return;
  }
  chat.folderId = null;
  chat.updatedAt = nowIso();
  persistWorkspace();
  renderWorkspace();
}

function createNewChat() {
  const chat = createChat();
  workspace.chats.push(chat);
  workspace.activeChatId = chat.id;
  persistWorkspace();
  renderWorkspace();
  messageInput?.focus();
}

async function resetCurrentChat() {
  const chat = getActiveChat();
  if (!chat) {
    return;
  }
  const confirmed = window.confirm("현재 대화의 서버 세션과 로컬 메시지를 초기화할까요?");
  if (!confirmed) {
    return;
  }

  if (chat.sessionId) {
    try {
      await fetch("/api/reset", {
        method: "POST",
        headers: buildAuthHeaders(),
        body: JSON.stringify({ session_id: chat.sessionId }),
      });
    } catch (_error) {
      // ignore
    }
  }

  chat.sessionId = "";
  chat.messages = [];
  chat.title = "새 대화";
  chat.updatedAt = nowIso();
  persistWorkspace();
  renderWorkspace();
}

function deleteCurrentChat() {
  const chat = getActiveChat();
  if (!chat) {
    return;
  }
  const confirmed = window.confirm(`'${chat.title}' 대화를 삭제할까요?`);
  if (!confirmed) {
    return;
  }

  workspace.chats = workspace.chats.filter((item) => item.id !== chat.id);
  if (!workspace.chats.length) {
    const replacement = createChat();
    workspace.chats.push(replacement);
    workspace.activeChatId = replacement.id;
  } else {
    workspace.activeChatId = workspace.chats[0].id;
  }
  persistWorkspace();
  renderWorkspace();
}

function autoResizeTextarea() {
  if (!messageInput) {
    return;
  }
  messageInput.style.height = "0px";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 220)}px`;
}

async function handleSubmit(event) {
  event.preventDefault();
  const chat = getActiveChat();
  const message = (messageInput?.value || "").trim();
  if (!chat || !message) {
    return;
  }

  const history = buildApiHistory(chat);
  messageInput.value = "";
  autoResizeTextarea();

  appendLocalMessage("user", message);
  setPendingAssistant();
  setSidebarOpen(false);

  try {
    const data = await sendMessage(chat, message, history);
    chat.sessionId = data.session_id || chat.sessionId;
    persistWorkspace();
    resolvePendingAssistant(data);
    updateSessionBadge();
  } catch (error) {
    resolvePendingAssistant({
      reply: `오류: ${error.message}`,
      evidence: [],
      warnings: [],
    });
  }
}

function initializeEvidenceToggle() {
  const saved = localStorage.getItem(EVIDENCE_TOGGLE_STORAGE);
  if (evidenceToggle) {
    evidenceToggle.checked = saved === "1";
    evidenceToggle.addEventListener("change", () => {
      localStorage.setItem(EVIDENCE_TOGGLE_STORAGE, evidenceToggle.checked ? "1" : "0");
      renderChat();
    });
  }
}

if (chatForm) {
  chatForm.addEventListener("submit", handleSubmit);
}

if (messageInput) {
  messageInput.addEventListener("input", autoResizeTextarea);
  messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      chatForm?.requestSubmit();
    }
  });
}

if (newChatBtn) {
  newChatBtn.addEventListener("click", createNewChat);
}

if (newFolderBtn) {
  newFolderBtn.addEventListener("click", () => openFolderDialog("create"));
}

if (moveToFolderBtn) {
  moveToFolderBtn.addEventListener("click", () => openFolderDialog("move"));
}

if (removeFromFolderBtn) {
  removeFromFolderBtn.addEventListener("click", removeCurrentChatFromFolder);
}

if (deleteChatBtn) {
  deleteChatBtn.addEventListener("click", deleteCurrentChat);
}

if (chatSearchInput) {
  chatSearchInput.addEventListener("input", renderSidebar);
}

if (resetBtn) {
  resetBtn.addEventListener("click", resetCurrentChat);
}

if (apiKeyBtn) {
  apiKeyBtn.addEventListener("click", openApiKeyDialog);
}

if (loginBtn) {
  loginBtn.addEventListener("click", openAuthDialog);
}

const authCloseBtn = document.getElementById("authCloseBtn");
if (authCloseBtn) {
  authCloseBtn.addEventListener("click", () => {
    if (authDialog?.open) authDialog.close();
  });
}

const userAvatarBtn = document.getElementById("userAvatarBtn");
const userDropdown = document.getElementById("userDropdown");
if (userAvatarBtn && userDropdown) {
  userAvatarBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    userDropdown.hidden = !userDropdown.hidden;
  });
  document.addEventListener("click", () => {
    if (!userDropdown.hidden) userDropdown.hidden = true;
  });
}

if (logoutBtn) {
  logoutBtn.addEventListener("click", handleLogout);
}

if (apiKeyDialog) {
  const form = apiKeyDialog.querySelector("form");
  form?.addEventListener("submit", saveApiKeyFromInput);
}

if (apiKeyClearBtn) {
  apiKeyClearBtn.addEventListener("click", () => {
    localStorage.removeItem(API_KEY_STORAGE);
    if (apiKeyInput) {
      apiKeyInput.value = "";
    }
  });
}

if (folderDialog) {
  const form = folderDialog.querySelector("form");
  form?.addEventListener("submit", submitFolderDialog);
}

if (folderDialogCancelBtn) {
  folderDialogCancelBtn.addEventListener("click", () => folderDialog?.close());
}

if (authForm) {
  authForm.addEventListener("submit", (event) => {
    event.preventDefault();
    handleAuthSubmit("login");
  });
}

if (authRegisterBtn) {
  authRegisterBtn.addEventListener("click", () => handleAuthSubmit("register"));
}

if (sidebarToggleBtn) {
  sidebarToggleBtn.addEventListener("click", () => {
    setSidebarOpen(!sidebar.classList.contains("open"));
  });
}

document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => {
    messageInput.value = button.dataset.prompt || "";
    autoResizeTextarea();
    messageInput.focus();
  });
});

async function tryLoadReviewerWorkspace() {
  const params = new URLSearchParams(window.location.search);
  const token = params.get("reviewer");
  if (!token) return false;

  try {
    const res = await fetch(`/api/reviewer/seed?token=${encodeURIComponent(token)}`);
    if (!res.ok) return false;
    const data = await res.json();
    if (!data?.ok || !data.workspace) return false;

    workspace = normalizeWorkspace(data.workspace);
    saveWorkspaceLocal();
    workspaceHydrated = true;
    renderWorkspace();

    // Remove token from URL without page reload so it's not accidentally shared
    const cleanUrl = window.location.pathname;
    window.history.replaceState({}, "", cleanUrl);

    const banner = document.createElement("div");
    banner.style.cssText =
      "position:fixed;top:0;left:0;right:0;z-index:9999;background:#1a6b3c;color:#fff;" +
      "padding:8px 16px;font-size:13px;text-align:center;font-family:sans-serif;";
    banner.textContent =
      "Reviewer demo mode — pre-seeded workspace loaded. Try the \"AIRU Demo\" folder or start a new chat.";
    document.body.prepend(banner);
    return true;
  } catch (_err) {
    return false;
  }
}

async function initializeApp() {
  initializeEvidenceToggle();
  getClientId();
  renderAuthState();
  renderWorkspace();
  renderAuthProviders();
  autoResizeTextarea();
  try {
    const providersPayload = await fetchAuthProviders();
    authProviders = Array.isArray(providersPayload?.providers) ? providersPayload.providers : [];
    renderAuthProviders();
  } catch (error) {
    console.warn(error.message);
  }
  try {
    await refreshAuthState();
    replaceWorkspaceForCurrentOwner();
  } catch (error) {
    console.warn(error.message);
  }
  const reviewerLoaded = await tryLoadReviewerWorkspace();
  if (!reviewerLoaded) {
    await hydrateWorkspace();
  }
  handleAuthRedirectMessage();
  await checkServerHealth();
  window.setInterval(checkServerHealth, 30000);
}

async function cleanupLegacyServiceWorkers() {
  if ("serviceWorker" in navigator) {
    try {
      const regs = await navigator.serviceWorker.getRegistrations();
      await Promise.all(regs.map((reg) => reg.unregister()));
    } catch (_error) {
      // ignore
    }
  }
  if ("caches" in window) {
    try {
      const keys = await window.caches.keys();
      await Promise.all(keys.map((key) => window.caches.delete(key)));
    } catch (_error) {
      // ignore
    }
  }
}

cleanupLegacyServiceWorkers();
initializeApp();
