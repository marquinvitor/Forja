// Estado compartilhado leve e utilitários de interface

export const state = {
  config: null,
  topics: [],
  questions: [],
  activeView: "generate",
  selectedQuestion: null,
};

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function showToast(message, tone = "neutral") {
  const stack = document.getElementById("toast-stack");
  if (!stack) return;
  const el = document.createElement("div");
  el.className = `toast ${tone === "ok" ? "is-ok" : tone === "err" ? "is-err" : ""}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4200);
}

export function formatShortModel(modelId) {
  if (!modelId) return "—";
  const parts = String(modelId).split("/");
  return parts[parts.length - 1];
}

export function formatDate(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return d.toLocaleDateString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function statusBadgeHtml(status) {
  if (status === "approved") {
    return '<span class="badge badge-ok">Aprovada</span>';
  }
  if (status === "failed") {
    return '<span class="badge badge-err">Com erro</span>';
  }
  return '<span class="badge badge-warn">Pendente</span>';
}
