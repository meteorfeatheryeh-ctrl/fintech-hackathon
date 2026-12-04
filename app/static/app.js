const messagesEl = document.getElementById("messages");
const form = document.getElementById("chatForm");
const input = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const typing = document.getElementById("typing");
const summaryBtn = document.getElementById("summaryBtn");
const resetBtn = document.getElementById("resetBtn");
const summaryModal = document.getElementById("summaryModal");
const summaryContent = document.getElementById("summaryContent");
const copySummaryBtn = document.getElementById("copySummaryBtn");
const closeModalBtn = document.getElementById("closeModalBtn");
const closeModalFooterBtn = document.getElementById("closeModalFooterBtn");
const modalBackdrop = document.getElementById("modalBackdrop");
const quickChips = document.querySelectorAll(".chip");

// 1. Conversation History (in-memory only)
const history = [];
let latestSummaryJson = "";

const INITIAL_GREETING =
  "您好！這裡是銀行 AI 交易安全客服。系統偵測到您剛才有一筆金額 NT$ 185,000 的轉帳交易，為保障您的資金安全已暫緩執行。\n\n想先向您簡單確認：請問這筆款項的主要用途是什麼呢？您與收款人是如何認識的？";

const TRANSACTION_CONTEXT = {
  transaction_id: "TXN-2026-089412",
  amount: "NT$ 185,000",
  recipient_bank: "範例商業銀行 (822)",
  recipient_account: "****-****-4921",
  trigger_reason: "大額非常用帳戶轉帳，系統暫緩執行",
};

// 2. Display Message
function addMessage(role, text, isError = false) {
  const row = document.createElement("div");
  row.className = `message-row ${role}${isError ? " error" : ""}`;

  const meta = document.createElement("div");
  meta.className = "message-meta";
  meta.textContent = role === "user" ? "客戶" : "AI 交易安全客服";

  const bubble = document.createElement("div");
  bubble.className = "message-bubble";
  bubble.textContent = text;

  row.appendChild(meta);
  row.appendChild(bubble);
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function setLoading(isLoading) {
  typing.classList.toggle("hidden", !isLoading);
  input.disabled = isLoading;
  sendBtn.disabled = isLoading;
  summaryBtn.disabled = isLoading;
}

// 3. Initialize / Reset Conversation
function initChat() {
  history.length = 0;
  latestSummaryJson = "";
  messagesEl.innerHTML = "";
  history.push({ role: "assistant", content: INITIAL_GREETING });
  addMessage("assistant", INITIAL_GREETING);
  input.focus();
}

// 4. Send Message to FastAPI Backend
async function sendMessage(text) {
  const trimmed = text.trim();
  if (!trimmed) return;

  addMessage("user", trimmed);
  history.push({ role: "user", content: trimmed });
  input.value = "";
  autoResizeInput();
  setLoading(true);

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        messages: history,
        transaction_context: TRANSACTION_CONTEXT,
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "伺服器回應異常，請稍後再試。");
    }

    history.push({ role: "assistant", content: data.reply });
    addMessage("assistant", data.reply);
  } catch (err) {
    addMessage("assistant", `系統提示：${err.message}`, true);
  } finally {
    setLoading(false);
    input.focus();
  }
}

// 5. Generate Case Summary for Human Review
function getRiskBadgeClass(riskLevel) {
  const text = String(riskLevel || "");
  if (text.includes("高")) return "risk-pill risk-high";
  if (text.includes("中")) return "risk-pill risk-medium";
  return "risk-pill risk-low";
}

function renderSummary(summary) {
  latestSummaryJson = JSON.stringify(summary, null, 2);
  summaryContent.innerHTML = "";

  const grid = document.createElement("div");
  grid.className = "summary-grid";

  const addField = (label, value, fullWidth = false, isRisk = false) => {
    const field = document.createElement("div");
    field.className = `summary-field${fullWidth ? " full" : ""}`;

    const labelEl = document.createElement("div");
    labelEl.className = "summary-label";
    labelEl.textContent = label;
    field.appendChild(labelEl);

    const valEl = document.createElement("div");
    valEl.className = "summary-value";
    if (isRisk) {
      const pill = document.createElement("span");
      pill.className = getRiskBadgeClass(value);
      pill.textContent = value || "待判讀";
      valEl.appendChild(pill);
    } else if (Array.isArray(value)) {
      if (value.length === 0) {
        valEl.textContent = "無明顯異常訊號";
      } else {
        const ul = document.createElement("ul");
        ul.className = "flag-list";
        value.forEach((item) => {
          const li = document.createElement("li");
          li.textContent = item;
          ul.appendChild(li);
        });
        valEl.appendChild(ul);
      }
    } else {
      valEl.textContent = value || "未提供";
    }

    field.appendChild(valEl);
    grid.appendChild(field);
  };

  addField("風險等級", summary.risk_level, false, true);
  addField("疑似詐騙情境", summary.suspected_fraud_type);
  addField("交易用途", summary.transaction_purpose);
  addField("與收款人關係", summary.recipient_relationship);
  addField("偵測之風險訊號", summary.red_flags || [], true);
  addField("對話重點摘要", summary.customer_responses_summary, true);
  addField("建議人工處置", summary.recommended_action, true);
  addField("真人審核備註", summary.human_review_note, true);

  summaryContent.appendChild(grid);

  const jsonLabel = document.createElement("div");
  jsonLabel.className = "summary-label";
  jsonLabel.textContent = "原始 JSON（可供系統串接或複製）";
  summaryContent.appendChild(jsonLabel);

  const pre = document.createElement("pre");
  pre.className = "raw-json";
  pre.textContent = latestSummaryJson;
  summaryContent.appendChild(pre);
}

async function handleSummary() {
  const hasUserMessage = history.some((m) => m.role === "user");
  if (!hasUserMessage) {
    alert("請先與 AI 客服進行至少一輪對話，再產生人工審核摘要。");
    return;
  }

  summaryModal.classList.remove("hidden");
  summaryContent.innerHTML = "<p>正在分析完整對話並生成案件摘要，請稍候…</p>";
  copySummaryBtn.disabled = true;

  try {
    const response = await fetch("/api/summary", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        messages: history,
        transaction_context: TRANSACTION_CONTEXT,
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "無法產生案件摘要。");
    }

    renderSummary(data.summary);
    copySummaryBtn.disabled = false;
  } catch (err) {
    summaryContent.innerHTML = `<p style="color:#b42318;">摘要生成失敗：${err.message}</p>`;
  }
}

function closeModal() {
  summaryModal.classList.add("hidden");
}

function autoResizeInput() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 130)}px`;
}

// 6. Event Listeners
form.addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage(input.value);
});

input.addEventListener("input", autoResizeInput);

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    if (!sendBtn.disabled) {
      sendMessage(input.value);
    }
  }
});

quickChips.forEach((chip) => {
  chip.addEventListener("click", () => {
    if (!sendBtn.disabled) {
      sendMessage(chip.dataset.text || "");
    }
  });
});

summaryBtn.addEventListener("click", handleSummary);
resetBtn.addEventListener("click", initChat);
closeModalBtn.addEventListener("click", closeModal);
closeModalFooterBtn.addEventListener("click", closeModal);
modalBackdrop.addEventListener("click", closeModal);

copySummaryBtn.addEventListener("click", async () => {
  if (!latestSummaryJson) return;
  try {
    await navigator.clipboard.writeText(latestSummaryJson);
    const original = copySummaryBtn.textContent;
    copySummaryBtn.textContent = "已複製！";
    setTimeout(() => {
      copySummaryBtn.textContent = original;
    }, 1800);
  } catch {
    alert("瀏覽器未授權剪貼簿存取，請手動複製下方 JSON。");
  }
});

// Start chat on page load
initChat();
