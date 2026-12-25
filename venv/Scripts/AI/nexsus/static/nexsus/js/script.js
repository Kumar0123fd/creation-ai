let activeSessionId = null;
let sessionsCache = [];

function getCsrfToken() {
  return document.querySelector("[name=csrfmiddlewaretoken]")?.value || "";
}

/* --- Bootstrap Side Dropdown (dropend) for History --- */
function openHistoryMenu(event) {
  if (event) event.stopPropagation();
  const toggleBtn = document.getElementById("historyToggleBtn");
  const menu = document.getElementById("historyMenu");
  if (!toggleBtn || !menu) return;

  toggleBtn.setAttribute("aria-expanded", "true");
  menu.classList.add("show");
}

function closeHistoryMenu() {
  const toggleBtn = document.getElementById("historyToggleBtn");
  const menu = document.getElementById("historyMenu");
  if (!toggleBtn || !menu) return;

  toggleBtn.setAttribute("aria-expanded", "false");
  menu.classList.remove("show");
}

function renderHistory(list) {
  const container = document.getElementById("historyList");
  if (!container) return;

  container.innerHTML = "";
  if (!list.length) {
    container.innerHTML = '<div class="small text-secondary px-2 py-1">No saved chats yet</div>';
    return;
  }

  list.forEach((item) => {
    const row = document.createElement("div");
    row.className = "d-flex align-items-center justify-content-between gap-1 px-1";

    const openBtn = document.createElement("button");
    openBtn.type = "button";
    openBtn.className = "dropdown-item text-light rounded small text-truncate py-1 px-2";
    openBtn.innerText = item.title;
    openBtn.onclick = () => handleChat("open", item.id);

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn btn-sm btn-outline-danger py-0 px-1 flex-shrink-0";
    delBtn.title = "Delete chat";
    delBtn.innerHTML = '<i class="bi bi-trash"></i>';
    delBtn.onclick = (e) => handleChat("delete", item.id, e);

    row.appendChild(openBtn);
    row.appendChild(delBtn);
    container.appendChild(row);
  });
}

function filterHistory() {
  const box = document.getElementById("searchBox");
  const query = (box?.value || "").toLowerCase().trim();
  if (!query) {
    renderHistory(sessionsCache);
    return;
  }
  renderHistory(sessionsCache.filter((s) => (s.title || "").toLowerCase().includes(query)));
}

/* --- Single-Function Chat & History Controller --- */
async function handleChat(action = "send", sessionId = null, event = null) {
  if (event) event.stopPropagation();

  const log = document.getElementById("chatLog");
  const input = document.getElementById("chatInput");
  const historyList = document.getElementById("historyList");

  if (action === "new") {
    activeSessionId = null;
    if (log) {
      log.innerHTML = `
        <div id="chatWelcome" class="bubble-ai">
          <div class="fw-bold text-info mb-1">Welcome to Nexsus!</div>
          <div class="small">
            Ask any study doubt or topic you want to learn today.
          </div>
        </div>
      `;
    }
    return;
  }

  const fd = new FormData();
  fd.append("action", action);

  let aiDiv = null;
  if (action === "send") {
    const text = (input?.value || "").trim();
    if (!text) return;

    document.getElementById("chatWelcome")?.remove();
    if (input) input.value = "";

    const userDiv = document.createElement("div");
    userDiv.className = "bubble-user";
    userDiv.innerText = text;
    log?.appendChild(userDiv);

    aiDiv = document.createElement("div");
    aiDiv.className = "bubble-ai";
    aiDiv.innerText = "Thinking...";
    log?.appendChild(aiDiv);
    if (log) log.scrollTop = log.scrollHeight;

    fd.append("prompt", text);
    fd.append("language", document.getElementById("langSelect")?.value || "English");
    if (activeSessionId) fd.append("session_id", activeSessionId);
  }

  if ((action === "open" || action === "delete") && sessionId) {
    fd.append("session_id", sessionId);
  }

  let data = {};
  try {
    const res = await fetch("/api/chat/", {
      method: "POST",
      headers: { "X-CSRFToken": getCsrfToken() },
      body: fd,
    });
    if (!res.ok && action !== "send") return;
    data = await res.json();
  } catch (err) {
    if (aiDiv) aiDiv.innerText = "Could not reach the server.";
    return;
  }

  if (action === "send") {
    if (data.session_id) {
      const isNew = !activeSessionId;
      activeSessionId = data.session_id;
      if (isNew) handleChat("list");
    }
    if (aiDiv) aiDiv.innerText = data.reply || data.error || "No response";
    if (log) log.scrollTop = log.scrollHeight;
  } else if (action === "list" && historyList) {
    sessionsCache = data.sessions || [];
    filterHistory();
  } else if (action === "open" && log) {
    activeSessionId = data.session_id;
    log.innerHTML = "";
    (data.messages || []).forEach((m) => {
      const div = document.createElement("div");
      div.className = m.sender === "user" ? "bubble-user" : "bubble-ai";
      div.innerText = m.text;
      log.appendChild(div);
    });
    log.scrollTop = log.scrollHeight;
    closeHistoryMenu();
  } else if (action === "delete") {
    if (String(activeSessionId) === String(sessionId)) {
      handleChat("new");
    }
    handleChat("list");
  }
}

/* --- Login, Sign Up & Logout --- */
function showError(text) {
  const box = document.getElementById("msgBox");
  if (!box) return;
  box.innerText = text;
  box.classList.remove("d-none");
}

function hideError() {
  const box = document.getElementById("msgBox");
  if (!box) return;
  box.innerText = "";
  box.classList.add("d-none");
}

function openSignup(event) {
  if (event) event.preventDefault();
  hideError();
  document.getElementById("loginBox")?.classList.add("d-none");
  document.getElementById("signupBox")?.classList.remove("d-none");
  const hint = document.getElementById("pageHint");
  if (hint) hint.innerText = "Create a free student account.";
}

function openLogin(event) {
  if (event) event.preventDefault();
  hideError();
  document.getElementById("signupBox")?.classList.add("d-none");
  document.getElementById("loginBox")?.classList.remove("d-none");
  const hint = document.getElementById("pageHint");
  if (hint) hint.innerText = "Login to your account or continue as guest.";
}

async function doLogin(event) {
  if (event) event.preventDefault();
  hideError();

  const username = document.getElementById("loginName")?.value.trim() || "";
  const password = document.getElementById("loginPass")?.value || "";

  if (!username || !password) {
    showError("Please enter both username and password.");
    return;
  }

  const res = await fetch("/api/login/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": getCsrfToken(),
    },
    body: JSON.stringify({ username, password }),
  });

  const data = await res.json();
  if (res.ok) {
    window.location.href = data.redirect_url || "/";
  } else {
    showError(data.error || "Wrong username or password.");
  }
}

async function doSignup(event) {
  if (event) event.preventDefault();
  hideError();

  const username = document.getElementById("signupName")?.value.trim() || "";
  const password = document.getElementById("signupPass")?.value || "";
  const confirm_password = document.getElementById("signupPassAgain")?.value || "";

  if (username.length < 3) {
    showError("Username must be at least 3 characters.");
    return;
  }
  if (password.length < 8) {
    showError("Password must be at least 8 characters.");
    return;
  }
  if (password !== confirm_password) {
    showError("Passwords do not match.");
    return;
  }

  const res = await fetch("/api/signup/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": getCsrfToken(),
    },
    body: JSON.stringify({ username, password, confirm_password }),
  });

  const data = await res.json();
  if (res.ok) {
    window.location.href = data.redirect_url || "/";
  } else {
    showError(data.error || "Could not sign up.");
  }
}

async function logoutUser() {
  const res = await fetch("/api/logout/", {
    method: "POST",
    headers: { "X-CSRFToken": getCsrfToken() },
  });
  let redirectUrl = "/auth/";
  try {
    const data = await res.json();
    if (data.redirect_url) redirectUrl = data.redirect_url;
  } catch (_) {
    // Redirect to /auth/ even if response is empty
  }
  window.location.href = redirectUrl;
}

document.addEventListener("DOMContentLoaded", () => {
  handleChat("list");
  const chatInput = document.getElementById("chatInput");
  chatInput?.addEventListener("input", () => {
    if (chatInput.value.trim()) {
      document.getElementById("chatWelcome")?.remove();
    }
  });
  chatInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      handleChat("send");
    }
  });
});