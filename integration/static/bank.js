"use strict";

const el = id => document.getElementById(id);
const stages = ["home", "entry", "risk", "verify", "outcome", "support"];
const form = el("transfer-form");
const behavior = {pastes: 0, switches: 0, motion: "未測試"};
let cancelMotion = () => {};
const state = {stage: "home", mode: null, tx: null, voice: null, nfc: null, busy: false};
const demo = {
  recipient: "星球道具社", account: "DEMO-0200", amount: "200",
  currency: "TWD", purpose: "吃飯", intent: "transfer", designated: "false",
};
const payeeProfiles = {
  normal: {holdMinutes: 1280, asymRatio: 1.2, dormantSurge: 1.3, structuringPct: 0, nightPct: 4, graylist: false},
  flagged: {holdMinutes: 3, asymRatio: 11, dormantSurge: 38, structuringPct: 25, nightPct: 45, graylist: false},
};
const statusLabels = {
  match: "一致", mismatch: "不一致", needs_confirmation: "待確認", bank_form_missing: "表單缺少資料",
};
const reasons = {
  mismatch: "口述內容和轉帳資料不一致，請核對有差異的欄位。",
  needs_confirmation: "部分口述資料需要再次確認。",
  voice_error: "目前無法完成語音驗證，交易維持待確認。",
  held: "這筆非約定轉帳觸發暫定的高風險規則。",
  nfc: "此筆交易需要完成 NFC 展示驗證。",
};

function element(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

function goto(stage) {
  if (state.stage === "entry" && stage !== "entry") cancelMotion();
  state.stage = stage;
  stages.forEach(id => { el(id).hidden = id !== stage; });
  const step = stage === "support" ? 3 : stages.indexOf(stage);
  document.querySelectorAll(".steps span").forEach((item, index) => {
    if (index === step) item.setAttribute("aria-current", "step");
    else item.removeAttribute("aria-current");
  });
  alertUser("");
  window.scrollTo(0, 0);
}

function alertUser(message) {
  el("alert").textContent = message;
  el("alert").hidden = !message;
}

async function api(path, data, options = {}) {
  const multipart = data instanceof FormData;
  const response = await fetch(path, {
    method: data ? "POST" : "GET",
    headers: data && !multipart ? {"Content-Type": "application/json"} : undefined,
    body: data ? (multipart ? data : JSON.stringify(data)) : undefined,
    ...options,
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "請檢查輸入欄位。");
  return result;
}

const txPath = suffix => "/api/transactions/" + state.tx.id + suffix;

function begin(prefill = false) {
  form.reset();
  if (prefill) Object.entries(demo).forEach(([key, value]) => { form.elements[key].value = value; });
  behavior.pastes = 0;
  behavior.switches = 0;
  behavior.motion = "未測試";
  el("motion-status").textContent = "選用 · 只記錄是否收到方向感測資料";
  goto("entry");
}

el("start").onclick = () => begin();
el("preset").onclick = () => begin(true);
el("home-back").onclick = () => goto("home");
el("restart").onclick = () => goto("home");
el("review-reset").onclick = () => { if (!state.busy) begin(); };
form.addEventListener("paste", () => { behavior.pastes += 1; });
document.addEventListener("visibilitychange", () => {
  if (document.hidden && state.stage === "entry") behavior.switches += 1;
});

el("motion-test").onclick = async () => {
  const button = el("motion-test");
  const setStatus = value => {
    behavior.motion = value;
    el("motion-status").textContent = value;
  };
  button.disabled = true;
  try {
    if (!window.DeviceOrientationEvent) return setStatus("裝置不支援");
    if (typeof DeviceOrientationEvent.requestPermission === "function"
        && await DeviceOrientationEvent.requestPermission() !== "granted") {
      return setStatus("未取得感測權限");
    }
    if (state.stage !== "entry") return;
    setStatus("正在收集方向事件…");
    await new Promise(resolve => {
      const listener = event => {
        if (Number.isFinite(event.beta)) finish("已收到方向事件");
      };
      const timer = setTimeout(() => finish("未偵測到方向事件"), 3000);
      function finish(value) {
        clearTimeout(timer);
        window.removeEventListener("deviceorientation", listener);
        cancelMotion = () => {};
        setStatus(value);
        resolve();
      }
      cancelMotion = () => finish("測試未完成");
      window.addEventListener("deviceorientation", listener);
    });
  } catch {
    setStatus("裝置感測無法使用");
  } finally {
    button.disabled = false;
  }
};

function renderRisk(rows) {
  el("risk-grid").replaceChildren(...rows.map(([title, value, detail]) => {
    const card = document.createElement("article");
    card.append(element("h3", title), element("strong", value), element("p", detail));
    return card;
  }));
}

function decision(models, payee, policy, designated) {
  if (!models.forest || !models.payer) return "review";
  const high = models.forest.high || models.payer.high || payee >= policy.payee_high;
  if (high && !designated) return "held";
  if (high) return "voice_nfc";
  return designated ? "complete" : "voice";
}

form.onsubmit = async event => {
  event.preventDefault();
  if (state.busy || !state.mode) return;
  state.busy = true;
  try {
    const input = Object.fromEntries(new FormData(form));
    const designated = input.designated === "true";
    const accountProfile = payeeProfiles[el("payee-profile").value];
    const signals = {...behavior};
    state.tx = Object.freeze(await api("/api/transactions", {
      ...input, recipient: input.recipient.trim(), purpose: input.purpose.trim(), designated,
    }));
    state.voice = null;
    state.nfc = null;
    el("nfc-frame").removeAttribute("src");
    el("nfc-frame").hidden = true;
    goto("risk");
    el("risk-next").disabled = true;
    el("risk-grid").replaceChildren();
    el("risk-note").textContent = "正在分析虛構交易與行為樣本…";
    const payee = evaluateAccount(accountProfile).riskScore;
    let models = {forest: null, payer: null};
    try { models = await api(txPath("/risk")); }
    catch { /* Missing scores route to manual review. */ }
    renderRisk([
      ["交易風險", models.forest ? models.forest.score.toFixed(1) + " / 100" : "資料不足",
        "Random Forest · PaySim 模型與虛構餘額"],
      ["發款端行為", models.payer ? models.payer.score + " / 100" : "資料不足",
        "Autoencoder · 模擬基線與本筆金額"],
      ["收款帳戶", payee + " / 100", "加權 Z-Score + Sigmoid · 模擬帳戶資料"],
      ["操作行為", `貼上 ${signals.pastes} 次 · 切換 ${signals.switches} 次`,
        `方向感測：${signals.motion} · 僅供觀察`],
    ]);
    state.route = decision(models, payee, state.policy, designated);
    el("risk-note").textContent = {
      held: "此筆非約定轉帳需要暫緩。",
      review: "部分分析無法完成，請進一步確認。",
      voice_nfc: "本筆交易需要語音及 NFC 展示驗證。",
      voice: "請核對本筆交易的語音意圖。",
      complete: "本筆交易符合模擬流程的完成條件。",
    }[state.route];
    el("policy").textContent = `暫定展示規則 · 收款端達 ${state.policy.payee_high} 分或任一模型標記高風險時，非約定轉帳暫緩，約定轉帳需語音及 NFC 驗證。`;
    el("risk-next").disabled = false;
  } catch (error) {
    alertUser(error.message);
  } finally {
    state.busy = false;
  }
};

function snapshot() {
  const {recipient, account, amount, currency, purpose, designated} = state.tx;
  const fields = [["收款對象", recipient], ["收款帳號", account], ["金額", currency + " " + amount],
    ["目的", purpose], ["收款設定", designated ? "約定收款人" : "非約定收款人"], ["交易類型", "轉帳"]];
  el("snapshot").replaceChildren(...fields.map(([key, value]) => {
    const pair = document.createElement("div");
    pair.append(element("dt", key), element("dd", value));
    return pair;
  }));
}

el("risk-next").onclick = () => {
  if (state.route === "held") return outcome("模擬交易暫緩", reasons.held, "held");
  if (state.route === "review") return outcome("需要追加確認", "風險資料不足，可請客服或人工協助。", "needs_confirmation");
  if (state.route === "complete") return outcome("模擬交易完成", "適用低風險約定轉帳的暫定展示規則。");
  snapshot();
  el("review-reason").textContent = el("risk-note").textContent;
  el("voice-result").replaceChildren();
  el("voice-form").reset();
  el("nfc-status").textContent = "本機整合使用模擬感應。Web NFC 硬體需在相容裝置上另行驗收。";
  el("nfc-section").hidden = state.route !== "voice_nfc";
  el("complete").disabled = true;
  goto("verify");
};

function displayVoice(data) {
  const result = data.verification;
  if (!result || !["match", "mismatch", "needs_confirmation"].includes(result.overall_status)
      || result.transaction_authorized !== false || !Array.isArray(result.comparisons)) {
    throw new Error("無法驗證語音服務的回應。");
  }
  state.voice = result.overall_status;
  const notice = element("p", statusLabels[state.voice] + " · " + result.reason, "notice");
  notice.dataset.result = state.voice;
  const table = document.createElement("table");
  const heading = table.createTHead().insertRow();
  ["欄位", "口述", "表單", "結果"].forEach(title => heading.append(element("th", title)));
  const rows = table.createTBody();
  result.comparisons.forEach(item => {
    const row = rows.insertRow();
    [item.label, item.spoken ?? "—", item.bank_form ?? "—", statusLabels[item.status] ?? "待確認"]
      .forEach(value => { row.insertCell().textContent = value; });
  });
  const purpose = data.transaction_intent?.purpose;
  el("voice-result").replaceChildren(notice, element("p", "逐字稿：" + (data.transcript || "—")),
    element("p", "口述用途：" + (purpose || "待確認")), table);
}

async function runVoice(path, data) {
  if (state.busy) return;
  state.busy = true;
  state.voice = null;
  el("complete").disabled = true;
  el("voice-result").textContent = "正在核對語音…";
  el("verify").querySelectorAll("button, input").forEach(control => { control.disabled = true; });
  try {
    displayVoice(await api(path, data, {signal: AbortSignal.timeout(195000)}));
  } catch (error) {
    state.voice = "voice_error";
    el("voice-result").textContent = reasons.voice_error + " " + error.message;
  } finally {
    state.busy = false;
    el("verify").querySelectorAll("button, input").forEach(control => { control.disabled = false; });
    updateComplete();
  }
}

function updateComplete() {
  el("complete").disabled = state.busy || !state.voice;
}

document.querySelectorAll("[data-scenario]").forEach(button => {
  button.onclick = () => runVoice(txPath("/voice/mock?scenario=" + button.dataset.scenario), {});
});
el("voice-form").onsubmit = event => {
  event.preventDefault();
  runVoice(txPath("/voice"), new FormData(event.currentTarget));
};
el("nfc-open").onclick = () => {
  const frame = el("nfc-frame");
  frame.hidden = false;
  frame.src = "/prototypes/nfc?integration=1";
};
window.addEventListener("message", event => {
  const frame = el("nfc-frame");
  if (event.origin !== location.origin || event.source !== frame.contentWindow || state.stage !== "verify") return;
  if (event.data?.type === "finfinity:nfc-ready") {
    frame.contentWindow.postMessage({type: "finfinity:transaction", account: state.tx.account,
      amount: state.tx.currency + " " + state.tx.amount, designated: state.tx.designated}, location.origin);
  }
  if (event.data?.type === "finfinity:nfc-result") {
    state.nfc = event.data.passed === true;
    el("nfc-status").textContent = (event.data.simulated ? "模擬感應" : "Web NFC 原型") +
      (state.nfc ? "成功。" : "未通過，請重試或尋求協助。");
  }
});
el("complete").onclick = () => {
  if (state.voice === "mismatch") return outcome("模擬交易暫緩", reasons.mismatch, "mismatch");
  if (state.voice !== "match") return outcome("需要追加確認", reasons[state.voice], state.voice);
  if (state.route === "voice_nfc" && !state.nfc) return outcome("需要追加確認", reasons.nfc, "nfc");
  outcome("模擬交易完成", "已完成本筆交易所需的展示檢查。");
};

function outcome(title, description, reason) {
  state.helpReason = reason;
  el("outcome-title").textContent = title;
  el("outcome-text").textContent = description;
  el("outcome-help").hidden = !reason;
  goto("outcome");
}
function openSupport() {
  state.previous = state.stage;
  const why = state.stage === "outcome" ? state.helpReason : state.voice === "match" ? "nfc" : state.voice;
  state.helpReason = why || "needs_confirmation";
  el("support-context").textContent = `${state.tx.currency} ${state.tx.amount} · ${reasons[state.helpReason]}`;
  el("support-answer").textContent = "";
  goto("support");
}
el("support-open").onclick = openSupport;
el("outcome-help").onclick = openSupport;
el("support-back").onclick = () => goto(state.previous);
el("human").onclick = () => { el("support-answer").textContent = "已進入人工協助展示。請保留交易摘要，交由模擬專員或分行確認。"; };
document.querySelectorAll("[data-help]").forEach(button => {
  button.onclick = async () => {
    if (state.busy) return;
    state.busy = true;
    const target = state.tx.id;
    el("support-answer").textContent = "正在查詢下一步…";
    try {
      const result = await api(txPath("/support"), {reason: state.helpReason, question: button.dataset.help});
      if (state.stage === "support" && state.tx.id === target) el("support-answer").textContent = result.reply;
    } catch (error) {
      if (state.stage === "support" && state.tx.id === target) el("support-answer").textContent = error.message;
    } finally {
      state.busy = false;
    }
  };
});

api("/api/config").then(config => {
  state.mode = config.mode;
  state.policy = config.policy;
  el("mode").textContent = config.mode === "mock" ? "Mock 語音及客服" : "真實語音及客服 API";
  el("mock-controls").hidden = config.mode !== "mock";
  el("voice-form").hidden = config.mode !== "live";
}).catch(() => alertUser("本機整合服務無法載入，請重新整理。"));
