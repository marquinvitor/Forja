// Ponto de entrada da interface web do Forja

import { api } from "./api.js";
import { escapeHtml, formatShortModel, showToast, state } from "./state.js";
import { initGenerateDefaults, renderGenerateView } from "./views/generate.js";
import { renderLibraryView, selectQuestion } from "./views/library.js";
import { renderSettingsView } from "./views/settings.js";

const views = {
  generate: document.getElementById("view-generate"),
  library: document.getElementById("view-library"),
  settings: document.getElementById("view-settings"),
};

function updateSidebarStatus() {
  const cfg = state.config;
  if (!cfg) return;

  const ktDot = document.getElementById("toolchain-dot");
  const ktText = document.getElementById("toolchain-text");
  if (ktDot && ktText) {
    ktDot.className = `status-dot ${cfg.toolchain.kotlin_ready ? "is-ok" : "is-err"}`;
    ktText.textContent = cfg.toolchain.kotlin_ready ? "Kotlin e Java prontos" : "kotlinc/java ausente";
    ktText.title = cfg.toolchain.message;
  }

  const repoDot = document.getElementById("repo-dot");
  const repoText = document.getElementById("repo-text");
  if (repoDot && repoText) {
    repoDot.className = `status-dot ${cfg.defaults.repo_available ? "is-ok" : "is-warn"}`;
    repoText.textContent = cfg.defaults.repo_available
      ? "Repositório arcade ativo"
      : "Usando cache de padrões";
    repoText.title = cfg.defaults.repo_path;
  }

  const summary = document.getElementById("sidebar-models-summary");
  if (summary && cfg.models) {
    summary.innerHTML = `
      <div class="mini-line"><span>Designer</span><span class="mini-model">${escapeHtml(formatShortModel(cfg.models.designer.model))}</span></div>
      <div class="mini-line"><span>Especialista</span><span class="mini-model">${escapeHtml(formatShortModel(cfg.models.specialist.model))}</span></div>
      <div class="mini-line"><span>Auditor</span><span class="mini-model">${escapeHtml(formatShortModel(cfg.models.auditor.model))}</span></div>
    `;
  }

  const failedBadge = document.getElementById("nav-failed-badge");
  if (failedBadge) {
    const failedCount = state.questions.filter((q) => q.status === "failed").length;
    failedBadge.hidden = failedCount === 0;
    failedBadge.textContent = String(failedCount);
  }
}

const callbacks = {
  navigate(viewName) {
    state.activeView = viewName;
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.view === viewName);
    });
    Object.entries(views).forEach(([name, el]) => {
      el?.classList.toggle("is-active", name === viewName);
    });
    renderActiveView();
  },

  async refreshQuestions() {
    const data = await api.listQuestions();
    state.questions = data.questions || [];
    updateSidebarStatus();
  },

  onConfigUpdated() {
    initGenerateDefaults();
    updateSidebarStatus();
  },

  async openQuestionInLibrary(questionName) {
    callbacks.navigate("library");
    if (questionName) {
      await selectQuestion(questionName, views.library, callbacks);
    }
  },
};

function renderActiveView() {
  if (state.activeView === "generate") {
    renderGenerateView(views.generate, callbacks);
  } else if (state.activeView === "library") {
    renderLibraryView(views.library, callbacks);
  } else if (state.activeView === "settings") {
    renderSettingsView(views.settings, callbacks);
  }
}

async function bootstrap() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => callbacks.navigate(btn.dataset.view));
  });

  try {
    const [config, topicsData, questionsData] = await Promise.all([
      api.getConfig(),
      api.getTopics(),
      api.listQuestions(),
    ]);
    state.config = config;
    state.topics = topicsData.topics || [];
    state.questions = questionsData.questions || [];
    initGenerateDefaults();
    updateSidebarStatus();
    renderActiveView();
  } catch (err) {
    showToast(`Falha ao carregar interface: ${err.message}`, "err");
  }
}

bootstrap();
