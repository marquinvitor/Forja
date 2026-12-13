// Visão "Nova questão": entrada do professor, detecção de tópicos e acompanhamento ao vivo

import { api } from "../api.js";
import { escapeHtml, formatShortModel, showToast, state } from "../state.js";

const local = {
  prompt: "",
  name: "",
  activityType: "TRAIN",
  maxAttempts: 3,
  selectedTopics: new Set(),
  prereqs: [],
  manualTopics: false,
  runningJobId: null,
  events: [],
  finalReport: null,
  jobError: "",
  detectTimer: null,
};

function computePrereqsFromSelection() {
  const catalogMap = new Map(state.topics.map((t) => [t.id, t]));
  const seen = new Set(local.selectedTopics);
  const prereqs = [];
  for (const tid of local.selectedTopics) {
    const info = catalogMap.get(tid);
    if (!info) continue;
    for (const req of info.prerequisitos_transitivos || []) {
      if (!seen.has(req)) {
        seen.add(req);
        prereqs.push(req);
      }
    }
  }
  local.prereqs = prereqs;
}

export function initGenerateDefaults() {
  if (state.config?.defaults) {
    local.activityType = state.config.defaults.activity_type || "TRAIN";
    local.maxAttempts = state.config.defaults.max_attempts || 3;
  }
}

export function renderGenerateView(container, callbacks) {
  const models = state.config?.models || {};
  const missingKeyRoles = ["designer", "specialist", "auditor"].filter(
    (role) => models[role] && !models[role].provider_ready
  );

  const topicsHtml = state.topics
    .map((t) => {
      const isSelected = local.selectedTopics.has(t.id);
      const isPrereq = !isSelected && local.prereqs.includes(t.id);
      const cls = isSelected ? "is-selected" : isPrereq ? "is-prereq" : "";
      const title = isPrereq ? "Pré-requisito transitivo incluído automaticamente" : t.titulo;
      return `<button type="button" class="topic-chip ${cls}" data-topic="${escapeHtml(t.id)}" title="${escapeHtml(title)}">${escapeHtml(t.titulo)}${isPrereq ? " (pré-req.)" : ""}</button>`;
    })
    .join("");

  container.innerHTML = `
    <header class="page-header">
      <div>
        <h1>Nova questão</h1>
        <p class="page-subtitle">Descreva o contexto e os conceitos de POO desejados. O Forja gera o enunciado, o esqueleto e audita a solução no compilador Kotlin.</p>
      </div>
      <div class="actions-bar">
        <button type="button" class="btn btn-quiet btn-sm" id="gen-open-settings">Ajustar modelos e chaves</button>
      </div>
    </header>

    ${
      missingKeyRoles.length
        ? `<div class="info-box" style="margin-bottom:18px; border-color:var(--warn-border); background:var(--warn-soft); color:var(--warn);">
             Há agente(s) sem chave de API configurada (${escapeHtml(missingKeyRoles.join(", "))}). Acesse <strong>Modelos &amp; Chaves</strong> para informar a chave do provedor escolhido.
           </div>`
        : ""
    }

    <div class="generate-grid">
      <form class="card" id="generate-form">
        <div class="card-header">
          <div class="card-title-group">
            <h2>Especificação da atividade</h2>
            <p>Informe o tema, regras principais e os tópicos que a turma deve praticar.</p>
          </div>
        </div>
        <div class="card-body form-stack">
          <div class="field">
            <label for="gen-prompt">Descrição da questão</label>
            <textarea
              id="gen-prompt"
              placeholder="Ex.: 3 classes, com encapsulamento, mapas e exceções, no contexto de uma biblioteca de bairro que controla empréstimos de livros para sócios com limite máximo por pessoa."
              ${local.runningJobId ? "disabled" : ""}
            >${escapeHtml(local.prompt)}</textarea>
            <span class="field-hint">Quanto mais claras as classes e restrições de domínio, mais preciso será o enunciado e os casos de teste.</span>
          </div>

          <div class="field-row">
            <div class="field">
              <label for="gen-name">Pasta de saída</label>
              <input
                type="text"
                id="gen-name"
                value="${escapeHtml(local.name)}"
                placeholder="ex: biblioteca_bairro"
                ${local.runningJobId ? "disabled" : ""}
              />
            </div>

            <div class="field">
              <label for="gen-type">Tipo de atividade</label>
              <select id="gen-type" ${local.runningJobId ? "disabled" : ""}>
                <option value="TRAIN" ${local.activityType === "TRAIN" ? "selected" : ""}>[TRAIN] Treino guiado</option>
                <option value="INFO" ${local.activityType === "INFO" ? "selected" : ""}>[INFO] Conceitual</option>
                <option value="CHALLENGE" ${local.activityType === "CHALLENGE" ? "selected" : ""}>[CHALLENGE] Desafio</option>
              </select>
            </div>

            <div class="field">
              <label for="gen-attempts">Máx. tentativas de auditoria</label>
              <input
                type="number"
                id="gen-attempts"
                min="1"
                max="10"
                value="${escapeHtml(local.maxAttempts)}"
                ${local.runningJobId ? "disabled" : ""}
              />
            </div>
          </div>

          <div class="field">
            <label>
              <span>Tópicos de POO</span>
              <span class="field-hint">${local.manualTopics ? "Seleção manual" : "Detecção automática ativa (clique para ajustar)"}</span>
            </label>
            <div class="topic-chips" id="gen-topic-chips">${topicsHtml}</div>
          </div>

          <div class="actions-bar" style="padding-top:6px;">
            <button type="submit" class="btn btn-primary" id="gen-submit-btn" ${local.runningJobId ? "disabled" : ""}>
              ${local.runningJobId ? '<span class="spinner"></span> Gerando e auditando...' : "Gerar questão"}
            </button>
            <button type="button" class="btn btn-quiet" id="gen-clear-btn" ${local.runningJobId ? "disabled" : ""}>Limpar</button>
          </div>
        </div>
      </form>

      <div class="form-stack">
        <div class="card">
          <div class="card-header">
            <div class="card-title-group">
              <h3>Agentes configurados</h3>
              <p>Cada papel pode usar um provedor e modelo distintos.</p>
            </div>
          </div>
          <div class="card-body form-stack" style="gap:10px;">
            ${renderAgentSummaryRow("Designer", models.designer)}
            ${renderAgentSummaryRow("Especialista", models.specialist)}
            ${renderAgentSummaryRow("Auditor", models.auditor)}
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div class="card-title-group">
              <h3>Diário da execução</h3>
              <p>${local.runningJobId ? "Acompanhamento em tempo real do pipeline." : "Os passos da geração e da auditoria aparecerão aqui."}</p>
            </div>
            ${local.runningJobId ? '<span class="badge badge-accent"><span class="spinner"></span> Em andamento</span>' : ""}
          </div>
          <div class="card-body">
            ${renderExecutionPanel()}
          </div>
        </div>
      </div>
    </div>
  `;

  // Eventos
  container.querySelector("#gen-open-settings")?.addEventListener("click", () => {
    callbacks.navigate("settings");
  });

  const promptEl = container.querySelector("#gen-prompt");
  promptEl?.addEventListener("input", (e) => {
    local.prompt = e.target.value;
    if (!local.manualTopics) {
      clearTimeout(local.detectTimer);
      local.detectTimer = setTimeout(async () => {
        try {
          const res = await api.detectTopics(local.prompt);
          local.selectedTopics = new Set(res.topics || []);
          local.prereqs = res.prerequisites || [];
          updateTopicChipsDom(container);
        } catch {
          // silencia erro transitório de digitação
        }
      }, 280);
    }
  });

  container.querySelector("#gen-name")?.addEventListener("input", (e) => {
    local.name = e.target.value;
  });
  container.querySelector("#gen-type")?.addEventListener("change", (e) => {
    local.activityType = e.target.value;
  });
  container.querySelector("#gen-attempts")?.addEventListener("change", (e) => {
    local.maxAttempts = Math.max(1, Math.min(10, Number(e.target.value) || 3));
  });

  container.querySelector("#gen-topic-chips")?.addEventListener("click", (e) => {
    const btn = e.target.closest(".topic-chip");
    if (!btn || local.runningJobId) return;
    const tid = btn.dataset.topic;
    local.manualTopics = true;
    if (local.selectedTopics.has(tid)) {
      local.selectedTopics.delete(tid);
    } else {
      local.selectedTopics.add(tid);
    }
    computePrereqsFromSelection();
    updateTopicChipsDom(container);
  });

  container.querySelector("#gen-clear-btn")?.addEventListener("click", () => {
    local.prompt = "";
    local.name = "";
    local.selectedTopics = new Set();
    local.prereqs = [];
    local.manualTopics = false;
    local.events = [];
    local.finalReport = null;
    local.jobError = "";
    renderGenerateView(container, callbacks);
  });

  container.querySelector("#gen-open-result")?.addEventListener("click", () => {
    const folderName = local.finalReport?.paths?.folder
      ? String(local.finalReport.paths.folder).split("/").pop()
      : local.name;
    callbacks.openQuestionInLibrary(folderName);
  });

  container.querySelector("#generate-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (local.runningJobId) return;
    if (!local.prompt.trim()) {
      showToast("Escreva a descrição da questão antes de gerar.", "err");
      return;
    }

    local.events = [];
    local.finalReport = null;
    local.jobError = "";

    try {
      const payload = {
        prompt: local.prompt.trim(),
        name: local.name.trim() || "questao",
        activity_type: local.activityType,
        max_attempts: local.maxAttempts,
        topics: local.selectedTopics.size > 0 ? Array.from(local.selectedTopics) : null,
      };
      const started = await api.generateQuestion(payload);
      local.runningJobId = started.job_id;
      local.name = started.target;
      renderGenerateView(container, callbacks);

      api.subscribeJob(
        started.job_id,
        async (evt) => {
          local.events.push(evt);
          if (evt.stage === "done") {
            local.runningJobId = null;
            local.finalReport = evt.result || null;
            await callbacks.refreshQuestions();
            if (local.finalReport?.approved) {
              showToast(`Questão '${local.name}' gerada e aprovada na auditoria.`, "ok");
            } else {
              showToast(
                `Questão '${local.name}' salva com pendências. Você pode reexecutar a auditoria na Biblioteca.`,
                "err"
              );
            }
          } else if (evt.stage === "error") {
            local.runningJobId = null;
            local.jobError = evt.error || evt.message || "Erro desconhecido";
            showToast(local.jobError, "err");
          }
          if (state.activeView === "generate") {
            renderGenerateView(container, callbacks);
          }
        },
        () => {
          if (local.runningJobId) {
            local.runningJobId = null;
            renderGenerateView(container, callbacks);
          }
        }
      );
    } catch (err) {
      showToast(err.message, "err");
    }
  });
}

function updateTopicChipsDom(container) {
  const chipsWrap = container.querySelector("#gen-topic-chips");
  if (!chipsWrap) return;
  for (const btn of chipsWrap.querySelectorAll(".topic-chip")) {
    const tid = btn.dataset.topic;
    const isSelected = local.selectedTopics.has(tid);
    const isPrereq = !isSelected && local.prereqs.includes(tid);
    btn.classList.toggle("is-selected", isSelected);
    btn.classList.toggle("is-prereq", isPrereq);
    const info = state.topics.find((t) => t.id === tid);
    if (info) {
      btn.textContent = info.titulo + (isPrereq ? " (pré-req.)" : "");
    }
  }
}

function renderAgentSummaryRow(label, cfg) {
  if (!cfg) return "";
  const statusBadge = cfg.provider_ready
    ? `<span class="badge badge-ok">${escapeHtml(cfg.provider)}</span>`
    : `<span class="badge badge-warn">sem chave</span>`;
  return `
    <div class="check-row">
      <div>
        <div style="font-weight:500;">${escapeHtml(label)}</div>
        <div style="font-family:var(--font-mono); font-size:0.76rem; color:var(--ink-secondary);">${escapeHtml(formatShortModel(cfg.model))} · temp ${cfg.temperature}</div>
      </div>
      ${statusBadge}
    </div>
  `;
}

function renderExecutionPanel() {
  if (!local.events.length && !local.finalReport && !local.jobError) {
    return `<div class="info-box">Defina a descrição ao lado e clique em <strong>Gerar questão</strong> para acompanhar cada tentativa de compilação e teste em tempo real.</div>`;
  }

  const logHtml = local.events
    .map((evt) => {
      const cls =
        evt.stage === "error" || evt.stage === "attempt_failed"
          ? "is-error"
          : evt.stage === "done"
          ? "is-done"
          : "";
      const diagHtml = evt.diagnostic
        ? `<pre class="code-block" style="margin-top:8px; max-height:140px;">${escapeHtml(evt.diagnostic)}</pre>`
        : "";
      return `
        <div class="log-entry ${cls}">
          <div class="log-stage">${escapeHtml(evt.stage)}</div>
          <div>${escapeHtml(evt.message)}</div>
          ${diagHtml}
        </div>
      `;
    })
    .join("");

  let summaryHtml = "";
  if (local.finalReport) {
    const r = local.finalReport;
    const cost = r.costs?.cost_usd != null ? `$${Number(r.costs.cost_usd).toFixed(5)} USD` : "—";
    const tokens = r.costs?.total_tokens ?? 0;
    summaryHtml = `
      <div class="${r.approved ? "ok-box" : "diagnostic-box"}" style="margin-top:12px;">
        <strong>${r.approved ? "Questão aprovada na auditoria técnica." : "Limite de tentativas atingido com erros."}</strong>
        <div style="margin-top:6px; font-family:var(--font-sans); font-size:0.83rem;">
          Tentativas: ${r.attempts_used} · Tempo: ${r.elapsed_seconds}s · Custo: ${cost} (${tokens} tokens)
        </div>
        ${!r.approved && r.diagnostic ? `<div style="margin-top:8px;">${escapeHtml(r.diagnostic)}</div>` : ""}
      </div>
      <div class="actions-bar" style="margin-top:12px;">
        <button type="button" class="btn btn-primary btn-sm" id="gen-open-result">
          ${r.approved ? "Inspecionar questão na Biblioteca" : "Abrir na Biblioteca e reauditar"}
        </button>
      </div>
    `;
  } else if (local.jobError) {
    summaryHtml = `<div class="diagnostic-box" style="margin-top:12px;">${escapeHtml(local.jobError)}</div>`;
  }

  return `<div class="live-log">${logHtml}</div>${summaryHtml}`;
}
