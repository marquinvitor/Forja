// Visão "Biblioteca & Auditoria": inspeção de erros, edição manual, validação offline e reexecução de auditoria

import { api } from "../api.js";
import { escapeHtml, formatDate, showToast, state, statusBadgeHtml } from "../state.js";

const local = {
  filter: "all", // all | failed | approved
  search: "",
  detail: null,
  activeTab: "diagnostic", // diagnostic | readme | shell | main | metadata
  editReadme: "",
  editShell: "",
  dirty: false,
  validating: false,
  lastValidation: null,
  fixAttempts: 3,
  fixingJobId: null,
  fixEvents: [],
};

export async function selectQuestion(name, container, callbacks) {
  state.selectedQuestion = name;
  local.lastValidation = null;
  local.fixEvents = [];
  local.dirty = false;
  local.fixAttempts = state.config?.defaults?.max_attempts || 3;

  try {
    local.detail = await api.getQuestion(name);
    local.editReadme = local.detail.readme || "";
    local.editShell = local.detail.shell_kt || "";
    local.activeTab = local.detail.status === "failed" || local.detail.diagnostic ? "diagnostic" : "readme";
  } catch (err) {
    showToast(err.message, "err");
    local.detail = null;
  }

  renderLibraryView(container, callbacks);
}

export function renderLibraryView(container, callbacks) {
  const filtered = state.questions.filter((q) => {
    if (local.filter === "failed" && q.status !== "failed") return false;
    if (local.filter === "approved" && q.status !== "approved") return false;
    if (local.search.trim()) {
      const term = local.search.trim().toLowerCase();
      return (
        q.name.toLowerCase().includes(term) ||
        (q.title || "").toLowerCase().includes(term) ||
        (q.prompt || "").toLowerCase().includes(term)
      );
    }
    return true;
  });

  const failedCount = state.questions.filter((q) => q.status === "failed").length;

  const listHtml = filtered.length
    ? filtered
        .map((q) => {
          const selected = state.selectedQuestion === q.name ? "is-selected" : "";
          return `
            <button type="button" class="question-item ${selected}" data-qname="${escapeHtml(q.name)}">
              <div class="question-item-top">
                <span class="question-item-name">${escapeHtml(q.name)}</span>
                ${statusBadgeHtml(q.status)}
              </div>
              <div class="question-item-meta">
                <span>${q.test_count} teste${q.test_count === 1 ? "" : "s"}</span>
                <span>${escapeHtml(formatDate(q.updated_at))}</span>
              </div>
            </button>
          `;
        })
        .join("")
    : `<div class="empty-state"><p>Nenhuma questão encontrada neste filtro.</p></div>`;

  container.innerHTML = `
    <header class="page-header">
      <div>
        <h1>Biblioteca &amp; Auditoria</h1>
        <p class="page-subtitle">Inspecione erros, valide offline no compilador Kotlin ou reexecute o ciclo de auditoria em questões reprovadas.</p>
      </div>
      <div class="actions-bar">
        <button type="button" class="btn btn-sm" id="lib-refresh-btn">Atualizar lista</button>
      </div>
    </header>

    <div class="library-grid">
      <div class="card">
        <div class="card-body form-stack" style="padding:14px; gap:10px; border-bottom:1px solid var(--border-subtle);">
          <div class="filter-tabs">
            <button type="button" class="filter-tab ${local.filter === "all" ? "is-active" : ""}" data-filter="all">Todas (${state.questions.length})</button>
            <button type="button" class="filter-tab ${local.filter === "failed" ? "is-active" : ""}" data-filter="failed">Com erro (${failedCount})</button>
            <button type="button" class="filter-tab ${local.filter === "approved" ? "is-active" : ""}" data-filter="approved">Aprovadas</button>
          </div>
          <input type="text" id="lib-search" placeholder="Filtrar por nome ou tema..." value="${escapeHtml(local.search)}" />
        </div>
        <div class="question-list" id="lib-question-list">${listHtml}</div>
      </div>

      <div class="card" id="lib-detail-pane">
        ${renderDetailPane()}
      </div>
    </div>
  `;

  bindLibraryEvents(container, callbacks);
}

function renderDetailPane() {
  if (!local.detail) {
    return `
      <div class="empty-state">
        <h3>Selecione uma questão</h3>
        <p>Escolha uma questão à esquerda para ler os arquivos, diagnosticar falhas de compilação/testes ou rodar novamente o ciclo de auditoria.</p>
      </div>
    `;
  }

  const d = local.detail;
  const isBusy = Boolean(local.fixingJobId) || local.validating;

  return `
    <div class="card-header" style="flex-wrap:wrap; align-items:flex-start;">
      <div class="card-title-group">
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
          <h2>${escapeHtml(d.title || d.name)}</h2>
          ${statusBadgeHtml(d.status)}
        </div>
        <p style="font-family:var(--font-mono); font-size:0.77rem;">${escapeHtml(d.name)} · ${d.test_count} casos de teste</p>
      </div>

      <div class="actions-bar">
        <button type="button" class="btn btn-sm" id="lib-validate-btn" ${isBusy ? "disabled" : ""}>
          ${local.validating ? '<span class="spinner"></span> Validando...' : "Validar offline"}
        </button>

        <div class="inline-attempts" title="Número máximo de rodadas de auditoria e autocorreção">
          <span>Tentativas</span>
          <input type="number" id="lib-fix-attempts" min="1" max="10" value="${escapeHtml(local.fixAttempts)}" ${isBusy ? "disabled" : ""} />
        </div>

        <button type="button" class="btn btn-primary btn-sm" id="lib-fix-btn" ${isBusy ? "disabled" : ""}>
          ${local.fixingJobId ? '<span class="spinner"></span> Auditando...' : "Reexecutar auditoria"}
        </button>

        ${
          local.dirty
            ? `<button type="button" class="btn btn-sm" id="lib-save-btn" ${isBusy ? "disabled" : ""}>Salvar edições</button>`
            : ""
        }
      </div>
    </div>

    ${
      local.fixEvents.length
        ? `<div class="card-body" style="border-bottom:1px solid var(--border-subtle); background:#fcfbf8;">
             <div style="font-size:0.8rem; font-weight:600; margin-bottom:8px; color:var(--ink-secondary);">Ciclo de reauditoria</div>
             <div class="live-log" style="max-height:210px;">
               ${local.fixEvents
                 .map((evt) => {
                   const cls =
                     evt.stage === "error" || evt.stage === "attempt_failed"
                       ? "is-error"
                       : evt.stage === "done"
                       ? "is-done"
                       : "";
                   return `<div class="log-entry ${cls}"><div class="log-stage">${escapeHtml(evt.stage)}</div><div>${escapeHtml(evt.message)}</div></div>`;
                 })
                 .join("")}
             </div>
           </div>`
        : ""
    }

    <div class="tab-bar">
      <button type="button" class="tab-btn ${local.activeTab === "diagnostic" ? "is-active" : ""}" data-tab="diagnostic">
        Diagnóstico ${d.diagnostic ? "•" : ""}
      </button>
      <button type="button" class="tab-btn ${local.activeTab === "readme" ? "is-active" : ""}" data-tab="readme">README.md</button>
      <button type="button" class="tab-btn ${local.activeTab === "shell" ? "is-active" : ""}" data-tab="shell">shell.kt</button>
      <button type="button" class="tab-btn ${local.activeTab === "main" ? "is-active" : ""}" data-tab="main">main.kt</button>
      <button type="button" class="tab-btn ${local.activeTab === "metadata" ? "is-active" : ""}" data-tab="metadata">Metadados</button>
    </div>

    <div class="card-body">
      ${renderActiveTabContent(d)}
    </div>
  `;
}

function renderActiveTabContent(d) {
  if (local.activeTab === "diagnostic") {
    return renderDiagnosticTab(d);
  }

  if (local.activeTab === "readme") {
    return `
      <div class="form-stack">
        <div class="field-hint">Você pode ajustar o enunciado ou os casos de teste manualmente e depois clicar em <strong>Salvar edições</strong> → <strong>Validar offline</strong> ou <strong>Reexecutar auditoria</strong>.</div>
        <textarea class="code-editor" id="lib-edit-readme">${escapeHtml(local.editReadme)}</textarea>
      </div>
    `;
  }

  if (local.activeTab === "shell") {
    return `
      <div class="form-stack">
        <div class="field-hint">Esqueleto entregue ao aluno (classes com <code>TODO(...)</code> e função <code>main</code> completa). Editável antes de reauditar.</div>
        <textarea class="code-editor" id="lib-edit-shell">${escapeHtml(local.editShell)}</textarea>
      </div>
    `;
  }

  if (local.activeTab === "main") {
    if (!d.main_kt) {
      return `<div class="info-box">Ainda não há <code>src/kt/main.kt</code> salvo para esta questão. Use <strong>Reexecutar auditoria</strong> para que o Auditor gere e valide uma solução.</div>`;
    }
    return `<pre class="code-block">${escapeHtml(d.main_kt)}</pre>`;
  }

  // metadata
  const meta = d.metadata;
  const promptSection = d.prompt
    ? `<div class="field"><label>Prompt original</label><div class="info-box">${escapeHtml(d.prompt)}</div></div>`
    : "";

  if (!meta) {
    return `
      <div class="form-stack">
        ${promptSection}
        <div class="info-box">Nenhum <code>metadata.json</code> registrado ainda para esta questão (questões geradas antes da refatoração não possuem metadados de custo).</div>
      </div>
    `;
  }

  const costs = meta.costs || {};
  const cost = costs.cost_usd != null ? `$${Number(costs.cost_usd).toFixed(6)} USD` : "—";
  const models = meta.models_used || {};
  const byModelEntries = Object.entries(costs.by_model || {});
  const byModelHtml = byModelEntries.length
    ? `
      <div style="margin-top:8px;">
        <h3 style="margin-bottom:8px;">Consumo por modelo</h3>
        <div class="check-list">
          ${byModelEntries
            .map(
              ([modelName, item]) => `
                <div class="check-row">
                  <code>${escapeHtml(modelName)}</code>
                  <span>${item.prompt_tokens ?? 0} in / ${item.completion_tokens ?? 0} out · ${item.calls ?? 0} chamada(s) · <strong>$${Number(item.cost_usd || 0).toFixed(6)}</strong></span>
                </div>
              `
            )
            .join("")}
        </div>
      </div>
    `
    : "";

  return `
    <div class="form-stack">
      ${promptSection}
      <div class="check-list">
        <div class="check-row"><span>Aprovada</span><strong>${meta.approved ? "Sim" : "Não"}</strong></div>
        <div class="check-row"><span>Pass@1</span><strong>${meta.pass_at_1 ? "Sim" : "Não"}</strong></div>
        <div class="check-row"><span>Tentativas usadas</span><strong>${meta.attempts_used ?? "—"}</strong></div>
        <div class="check-row"><span>Tempo total</span><strong>${meta.elapsed_seconds ?? "—"}s</strong></div>
        <div class="check-row"><span>Tokens (entrada / saída / total)</span><strong>${costs.prompt_tokens ?? 0} / ${costs.completion_tokens ?? 0} / ${costs.total_tokens ?? 0}</strong></div>
        <div class="check-row"><span>Custo estimado (${costs.calls ?? 0} chamadas)</span><strong>${cost}</strong></div>
        <div class="check-row"><span>Tópicos</span><strong>${escapeHtml((meta.topics || []).join(", ") || "—")}</strong></div>
        <div class="check-row"><span>Designer</span><code>${escapeHtml(models.designer || "—")}</code></div>
        <div class="check-row"><span>Especialista</span><code>${escapeHtml(models.specialist || "—")}</code></div>
        <div class="check-row"><span>Auditor</span><code>${escapeHtml(models.auditor || "—")}</code></div>
      </div>
      ${byModelHtml}
    </div>
  `;
}

function renderDiagnosticTab(d) {
  const parts = [];

  if (local.lastValidation) {
    const v = local.lastValidation;
    const testRows = (v.main_execution?.test_results || [])
      .map(
        (tr) => `
          <div class="check-row">
            <div>
              <strong>#${tr.index} ${escapeHtml(tr.name)}</strong>
              ${tr.detail ? `<pre class="code-block" style="margin-top:8px; max-height:180px;">${escapeHtml(tr.detail)}</pre>` : ""}
            </div>
            <span class="badge ${tr.passed ? "badge-ok" : "badge-err"}">${tr.passed ? "Passou" : "Falhou"}</span>
          </div>
        `
      )
      .join("");

    parts.push(`
      <div class="${v.valid ? "ok-box" : "diagnostic-box"}">
        <strong>${v.valid ? "Validação offline aprovada em todas as etapas." : "Validação offline encontrou falhas:"}</strong>
        ${!v.valid && v.diagnostic ? `<div style="margin-top:8px;">${escapeHtml(v.diagnostic)}</div>` : ""}
      </div>
    `);

    if (testRows) {
      parts.push(`<div class="check-list" style="margin-top:14px;">${testRows}</div>`);
    }
  } else if (d.diagnostic) {
    parts.push(`
      <div class="form-stack">
        <div class="field-hint">Diagnóstico salvo em <code>diagnostico_final.txt</code>. Ajuste o limite de tentativas acima e clique em <strong>Reexecutar auditoria</strong> para tentar corrigir automaticamente.</div>
        <div class="diagnostic-box">${escapeHtml(d.diagnostic)}</div>
      </div>
    `);
  } else {
    parts.push(
      `<div class="ok-box">Nenhum diagnóstico de erro registrado em disco. Clique em <strong>Validar offline</strong> para recompilar e testar todos os casos agora.</div>`
    );
  }

  // Checagens estáticas rápidas
  const checks = d.checks || {};
  const rl = checks.readme_lint;
  const sk = checks.skeleton_check;
  parts.push(`
    <div style="margin-top:18px;">
      <h3 style="margin-bottom:10px;">Checagens estruturais rápidas</h3>
      <div class="check-list">
        <div class="check-row">
          <div>
            <strong>README.md</strong>
            ${rl && !rl.valid ? `<div style="color:var(--err); font-size:0.8rem; margin-top:4px;">${escapeHtml(rl.issues.join(" "))}</div>` : ""}
          </div>
          <span class="badge ${rl?.valid ? "badge-ok" : "badge-err"}">${rl?.valid ? `OK (${rl.test_count} testes)` : "Revisar"}</span>
        </div>
        <div class="check-row">
          <div>
            <strong>Esqueleto (shell.kt)</strong>
            ${sk && !sk.valid ? `<div style="color:var(--err); font-size:0.8rem; margin-top:4px; white-space:pre-wrap;">${escapeHtml(sk.message)}</div>` : ""}
          </div>
          <span class="badge ${sk?.valid ? "badge-ok" : "badge-err"}">${sk?.valid ? "Conforme" : "Violação"}</span>
        </div>
        <div class="check-row">
          <strong>Domínio de main.kt sem print/println</strong>
          <span class="badge ${checks.main_has_domain_println ? "badge-err" : "badge-ok"}">${checks.main_has_domain_println ? "Encontrado" : "Limpo"}</span>
        </div>
      </div>
    </div>
  `);

  return parts.join("");
}

function bindLibraryEvents(container, callbacks) {
  container.querySelector("#lib-refresh-btn")?.addEventListener("click", async () => {
    await callbacks.refreshQuestions();
    if (state.selectedQuestion) {
      await selectQuestion(state.selectedQuestion, container, callbacks);
    } else {
      renderLibraryView(container, callbacks);
    }
    showToast("Lista de questões atualizada.");
  });

  container.querySelectorAll(".filter-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      local.filter = btn.dataset.filter;
      renderLibraryView(container, callbacks);
    });
  });

  container.querySelector("#lib-search")?.addEventListener("input", (e) => {
    local.search = e.target.value;
    renderLibraryView(container, callbacks);
    const input = container.querySelector("#lib-search");
    if (input) {
      input.focus();
      input.setSelectionRange(local.search.length, local.search.length);
    }
  });

  container.querySelector("#lib-question-list")?.addEventListener("click", (e) => {
    const btn = e.target.closest(".question-item");
    if (!btn) return;
    selectQuestion(btn.dataset.qname, container, callbacks);
  });

  container.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      local.activeTab = btn.dataset.tab;
      renderLibraryView(container, callbacks);
    });
  });

  container.querySelector("#lib-edit-readme")?.addEventListener("input", (e) => {
    local.editReadme = e.target.value;
    if (!local.dirty) {
      local.dirty = true;
      renderLibraryView(container, callbacks);
      const area = container.querySelector("#lib-edit-readme");
      area?.focus();
    }
  });

  container.querySelector("#lib-edit-shell")?.addEventListener("input", (e) => {
    local.editShell = e.target.value;
    if (!local.dirty) {
      local.dirty = true;
      renderLibraryView(container, callbacks);
      const area = container.querySelector("#lib-edit-shell");
      area?.focus();
    }
  });

  container.querySelector("#lib-fix-attempts")?.addEventListener("change", (e) => {
    local.fixAttempts = Math.max(1, Math.min(10, Number(e.target.value) || 3));
  });

  container.querySelector("#lib-save-btn")?.addEventListener("click", async () => {
    if (!local.detail) return;
    try {
      local.detail = await api.saveQuestionFiles(local.detail.name, {
        readme: local.editReadme,
        shell_kt: local.editShell,
      });
      local.dirty = false;
      await callbacks.refreshQuestions();
      renderLibraryView(container, callbacks);
      showToast("Edições salvas em disco.", "ok");
    } catch (err) {
      showToast(err.message, "err");
    }
  });

  container.querySelector("#lib-validate-btn")?.addEventListener("click", async () => {
    if (!local.detail || local.validating) return;
    // Se houver edições não salvas, salva antes de validar
    if (local.dirty) {
      await api.saveQuestionFiles(local.detail.name, {
        readme: local.editReadme,
        shell_kt: local.editShell,
      });
      local.dirty = false;
    }

    local.validating = true;
    local.activeTab = "diagnostic";
    renderLibraryView(container, callbacks);

    try {
      local.lastValidation = await api.validateQuestion(local.detail.name);
      await callbacks.refreshQuestions();
      local.detail = await api.getQuestion(local.detail.name);
      showToast(
        local.lastValidation.valid
          ? "Validação offline aprovada!"
          : "Validação offline encontrou falhas.",
        local.lastValidation.valid ? "ok" : "err"
      );
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      local.validating = false;
      renderLibraryView(container, callbacks);
    }
  });

  container.querySelector("#lib-fix-btn")?.addEventListener("click", async () => {
    if (!local.detail || local.fixingJobId) return;
    if (local.dirty) {
      await api.saveQuestionFiles(local.detail.name, {
        readme: local.editReadme,
        shell_kt: local.editShell,
      });
      local.dirty = false;
    }

    const qName = local.detail.name;
    local.fixEvents = [];
    local.lastValidation = null;
    local.activeTab = "diagnostic";

    try {
      const started = await api.fixQuestion(qName, { max_attempts: local.fixAttempts });
      local.fixingJobId = started.job_id;
      renderLibraryView(container, callbacks);

      api.subscribeJob(
        started.job_id,
        async (evt) => {
          local.fixEvents.push(evt);
          if (evt.stage === "done") {
            local.fixingJobId = null;
            await callbacks.refreshQuestions();
            local.detail = await api.getQuestion(qName);
            local.editReadme = local.detail.readme || "";
            local.editShell = local.detail.shell_kt || "";
            const approved = Boolean(evt.result?.approved);
            showToast(
              approved
                ? `Questão '${qName}' corrigida e aprovada na auditoria!`
                : `Reauditoria concluída sem aprovação total em '${qName}'.`,
              approved ? "ok" : "err"
            );
          } else if (evt.stage === "error") {
            local.fixingJobId = null;
            showToast(evt.error || evt.message, "err");
          }
          if (state.activeView === "library") {
            renderLibraryView(container, callbacks);
          }
        },
        () => {
          if (local.fixingJobId) {
            local.fixingJobId = null;
            renderLibraryView(container, callbacks);
          }
        }
      );
    } catch (err) {
      showToast(err.message, "err");
    }
  });
}
