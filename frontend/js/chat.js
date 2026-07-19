// Storefront chat client: WebSocket transport to /ws/chat (PRD 11), a demo
// persona picker backed by GET /api/users (see backend/app/main.py for why
// this replaces real auth in a demo storefront), and a HITL confirmation
// toast wired to POST /api/chat/resume for the human-in-the-loop interrupt
// (PRD 8.1/8.7).
const API_BASE = window.location.origin.includes("localhost") || window.location.hostname === "127.0.0.1"
  ? "http://localhost:8000"
  : window.location.origin;
const WS_BASE = API_BASE.replace(/^http/, "ws");

const sessionId = crypto.randomUUID();
let socket = null;
let reconnectAttempts = 0;

const chatWindow = document.getElementById("chat-window");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const connectionStatus = document.getElementById("connection-status");
const personaSelect = document.getElementById("persona-select");
const trajectoryList = document.getElementById("trajectory-list");
const suggestionList = document.getElementById("suggestion-list");
const hitlToastContainer = document.getElementById("hitl-toast-container");
const productDetailModalEl = document.getElementById("product-detail-modal");
const productDetailTitle = document.getElementById("product-detail-title");
const productDetailBody = document.getElementById("product-detail-body");
const productDetailModal = new bootstrap.Modal(productDetailModalEl);

const CATEGORY_ICONS = { smartphone: "📱", laptop: "💻" };

function currentUser() {
  const option = personaSelect.options[personaSelect.selectedIndex];
  return option ? { user_id: option.value, user_name: option.textContent } : { user_id: null, user_name: null };
}

function appendMessage(role, text) {
  const bubble = document.createElement("div");
  bubble.className = `chat-message ${role}`;
  if (role === "assistant") {
    // Assistant text ultimately comes from an LLM response, so it's
    // rendered as markdown (marked) then sanitized (DOMPurify) before ever
    // touching innerHTML -- a prompt-injected answer shouldn't be able to
    // inject a script tag just because the guardrails node let it through.
    bubble.innerHTML = DOMPurify.sanitize(marked.parse(text));
  } else {
    bubble.textContent = text;
  }
  chatWindow.appendChild(bubble);
  chatWindow.scrollTop = chatWindow.scrollHeight;
  return bubble;
}

function renderProductCards(products) {
  if (!products || products.length === 0) return;

  const grid = document.createElement("div");
  grid.className = "product-grid";

  for (const product of products) {
    const card = document.createElement("div");
    card.className = "product-card";
    card.innerHTML = `
      <div class="product-card-image">${CATEGORY_ICONS[product.category] || "🛍️"}</div>
      <div class="product-card-body">
        <div class="product-card-brand">${escapeHtml(product.brand)}</div>
        <div class="product-card-title">${escapeHtml(product.model_name)}</div>
        <div class="product-card-price">$${product.price.toFixed(2)}</div>
        ${
          product.rating
            ? `<div class="product-card-rating">⭐ ${product.rating.toFixed(1)}</div>`
            : ""
        }
        ${
          product.explanation
            ? `<div class="product-card-explanation">${escapeHtml(product.explanation)}</div>`
            : ""
        }
        <button type="button" class="product-card-btn" data-product-id="${product.product_id}">
          Lihat Detail
        </button>
      </div>
    `;
    grid.appendChild(card);
  }

  chatWindow.appendChild(grid);
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

async function openProductDetail(productId) {
  productDetailTitle.textContent = "Loading…";
  productDetailBody.innerHTML = '<div class="text-secondary small">Loading…</div>';
  productDetailModal.show();

  try {
    const response = await fetch(`${API_BASE}/api/products/${productId}`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const product = await response.json();

    productDetailTitle.textContent = `${product.brand} ${product.model_name}`;
    const specRows = Object.entries(product.specs || {})
      .map(([key, value]) => `<tr><th class="text-secondary small fw-normal">${escapeHtml(key)}</th><td>${escapeHtml(String(value))}</td></tr>`)
      .join("");

    productDetailBody.innerHTML = `
      <div class="d-flex justify-content-between align-items-start mb-2">
        <span class="fs-4 fw-bold" style="color:#ee4d2d">$${product.price.toFixed(2)}</span>
        ${product.rating ? `<span class="badge text-bg-warning-subtle text-dark">⭐ ${product.rating.toFixed(1)}</span>` : ""}
      </div>
      <p>${escapeHtml(product.description)}</p>
      <table class="table table-sm mb-2">${specRows}</table>
      <div class="small text-secondary">
        ${product.stock_quantity > 0 ? `${product.stock_quantity} in stock` : "Out of stock"}
      </div>
    `;
  } catch (err) {
    productDetailTitle.textContent = "Product";
    productDetailBody.innerHTML = `<div class="text-danger small">Could not load this product: ${err}</div>`;
  }
}

chatWindow.addEventListener("click", (event) => {
  const button = event.target.closest(".product-card-btn");
  if (!button) return;
  openProductDetail(button.dataset.productId);
});

function setTrajectory(nodes) {
  trajectoryList.innerHTML = "";
  for (const node of nodes) {
    const li = document.createElement("li");
    li.textContent = node;
    trajectoryList.appendChild(li);
  }
}

function showHitlToast(proposal, sessionIdForResume) {
  const el = document.createElement("div");
  el.className = "toast align-items-center text-bg-warning border-0";
  el.setAttribute("role", "alert");
  el.innerHTML = `
    <div class="d-flex">
      <div class="toast-body">
        Save this as a long-term preference?<br />
        <strong>${proposal.preference_type}: ${proposal.preference_value}</strong>
        <div class="mt-2 d-flex gap-2">
          <button type="button" class="btn btn-sm btn-dark" data-action="approve">Save</button>
          <button type="button" class="btn btn-sm btn-outline-dark" data-action="reject">Not now</button>
        </div>
      </div>
    </div>
  `;
  hitlToastContainer.appendChild(el);
  const toast = new bootstrap.Toast(el, { autohide: false });
  toast.show();

  el.querySelector('[data-action="approve"]').addEventListener("click", () => {
    resumeHitl(proposal.preference_id, true, sessionIdForResume);
    toast.hide();
  });
  el.querySelector('[data-action="reject"]').addEventListener("click", () => {
    resumeHitl(proposal.preference_id, false, sessionIdForResume);
    toast.hide();
  });
}

async function resumeHitl(preferenceId, approved, sessionIdForResume) {
  try {
    const response = await fetch(`${API_BASE}/api/chat/resume`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionIdForResume, preference_id: preferenceId, approved }),
    });
    const data = await response.json();
    appendMessage("assistant", data.answer);
    renderProductCards(data.products);
    setTrajectory(data.trajectory || []);
  } catch (err) {
    appendMessage("system", `Could not save your preference decision: ${err}`);
  }
}

function connect() {
  socket = new WebSocket(`${WS_BASE}/ws/chat`);

  socket.addEventListener("open", () => {
    connectionStatus.textContent = "connected";
    connectionStatus.className = "badge text-bg-success";
    reconnectAttempts = 0;
  });

  socket.addEventListener("close", () => {
    connectionStatus.textContent = "disconnected";
    connectionStatus.className = "badge text-bg-danger";
    reconnectAttempts += 1;
    setTimeout(connect, Math.min(1000 * reconnectAttempts, 5000));
  });

  socket.addEventListener("error", () => socket.close());

  socket.addEventListener("message", (event) => {
    const data = JSON.parse(event.data);

    if (data.type === "progress") {
      const nodes = [...trajectoryList.children].map((li) => li.textContent);
      setTrajectory([...nodes, data.node]);
      return;
    }

    if (data.type === "error") {
      appendMessage("system", `Error: ${data.detail}`);
      return;
    }

    if (data.type === "answer") {
      appendMessage("assistant", data.answer);
      renderProductCards(data.products);
      setTrajectory(data.trajectory || []);
      if (data.pending_confirmation && data.proposed_preference) {
        showHitlToast(data.proposed_preference, data.session_id || sessionId);
      }
    }
  });
}

function sendMessage(message) {
  const { user_id, user_name } = currentUser();
  appendMessage("user", message);
  setTrajectory([]);

  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ session_id: sessionId, message, user_id, user_name }));
  } else {
    appendMessage("system", "Not connected yet — reconnecting…");
  }
}

async function loadPersonas() {
  try {
    const response = await fetch(`${API_BASE}/api/users`);
    const users = await response.json();
    personaSelect.innerHTML = "";
    for (const user of users) {
      const option = document.createElement("option");
      option.value = user.user_id;
      option.textContent = user.name;
      personaSelect.appendChild(option);
    }
  } catch (err) {
    appendMessage("system", "Could not load demo shopper personas — is the backend running and seeded?");
  }
}

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = chatInput.value.trim();
  if (!message) return;
  sendMessage(message);
  chatInput.value = "";
});

suggestionList.addEventListener("click", (event) => {
  const button = event.target.closest(".suggestion");
  if (!button) return;
  chatInput.value = button.textContent.trim();
  chatInput.focus();
});

loadPersonas();
connect();
appendMessage("system", "Ask about products, your order history, or ask for a recommendation.");
