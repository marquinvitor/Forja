// Visão "Modelos & Chaves": gerenciamento de API keys multiproviders, modelos por agente e padrões

import { api } from "../api.js";
import { escapeHtml, showToast, state } from "../state.js";

const AGENT_META = [
  {
    key: "designer",
    tag: "Agente 1",
    title: "Designer Instrucional",
    desc: "Cria a história, regras de negócio, comandos e casos de teste iniciais.",
  },
  {
    key: "specialist",
    tag: "Agente 2",
    title: "Especialista em POO Kotlin",
    desc: "Escreve o README.md padronizado, o esqueleto shell.kt e aplica correções.",
  },
  {
    key: "auditor",
    tag: "Agente 3",
    title: "Auditor Técnico de Qualidade",
    desc: "Implementa a solução de referência (main.kt) para validar com kotlinc e testes.",
  },
];

export function renderSettingsView(container, callbacks) {
  const cfg = state.config;
  if (!cfg) {
    container.innerHTML = `<div class="empty-state"><p>Carregando configurações...</p></div>`;
    return;
  }

  const keyProviders = (cfg.providers || []).filter((p) => p.requires_key);

  const providersHtml = keyProviders
    .map(
      (p) => `
      <div class="card provider-card" data-provider="${escapeHtml(p.id)}">
        <div class="provider-top">
          <div>
            <div class="provider-name">${escapeHtml(p.name)}</div>
            <div class="provider-env">${escapeHtml(p.env_var)}</div>
          </div>
          <span class="badge ${p.configured ? "badge-ok" : ""}">
            ${p.configured ? "Configurada" : "Não definida"}
          </span>
        </div>
        <div class="key-input-group">
          <input
            type="password"
            class="provider-key-input"
            data-provider="${escapeHtml(p.id)}"
            placeholder="${p.configured ? escapeHtml(p.masked_key) : "Cole a chave de API aqui..."}"
            autocomplete="off"
          />
          <button type="button" class="btn btn-sm toggle-key-vis" title="Mostrar/ocultar">Ver</button>
          ${
            p.configured
              ? `<button type="button" class="btn btn-quiet btn-sm clear-key-btn" data-provider="${escapeHtml(p.id)}" title="Remover chave salva">Limpar</button>`
              : ""
          }
        </div>
      </div>
    `
    )
    .join("");

  const agentsHtml = AGENT_META.map((meta) => {
    const modelCfg = cfg.models[meta.key];
    const providerId = modelCfg.provider || "google";
    const providerOptions = (cfg.providers || [])
      .map(
        (p) =>
          `<option value="${escapeHtml(p.id)}" ${p.id === providerId ? "selected" : ""}>${escapeHtml(p.name)}</option>`
      )
      .join("");

    const activeProvider = (cfg.providers || []).find((p) => p.id === providerId);
    const presetModels = activeProvider?.models || [];
    const presetOptions = [
      `<option value="">— Escolher preset —</option>`,
      ...presetModels.map(
        (m) =>
          `<option value="${escapeHtml(m.id)}" ${m.id === modelCfg.model ? "selected" : ""}>${escapeHtml(m.label)}</option>`
      ),
    ].join("");

    return `
      <div class="card agent-card" data-agent="${escapeHtml(meta.key)}">
        <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px;">
          <div>
            <div class="agent-role-tag">${escapeHtml(meta.tag)}</div>
            <h3 style="margin-top:2px;">${escapeHtml(meta.title)}</h3>
          </div>
          <span class="badge ${modelCfg.provider_ready ? "badge-ok" : "badge-warn"}">
            ${modelCfg.provider_ready ? "Pronto" : "Sem chave"}
          </span>
        </div>
        <p style="font-size:0.81rem; color:var(--ink-secondary);">${escapeHtml(meta.desc)}</p>

        <div class="field">
          <label>Provedor</label>
          <select class="agent-provider-select" data-agent="${escapeHtml(meta.key)}">
            ${providerOptions}
          </select>
        </div>

        <div class="field">
          <label>Modelos sugeridos</label>
          <select class="agent-preset-select" data-agent="${escapeHtml(meta.key)}">
            ${presetOptions}
          </select>
        </div>

        <div class="field">
          <label>Identificador do modelo (LiteLLM)</label>
          <input
            type="text"
            class="agent-model-input"
            data-agent="${escapeHtml(meta.key)}"
            value="${escapeHtml(modelCfg.model)}"
            style="font-family:var(--font-mono); font-size:0.82rem;"
          />
          <span class="field-hint">Ex.: gemini/..., openai/..., anthropic/..., ollama/...</span>
        </div>

        <div class="field">
          <label>
            <span>Temperatura</span>
            <span class="field-hint">0 = preciso · 1 = criativo</span>
          </label>
          <div class="range-row">
            <input
              type="range"
              class="agent-temp-range"
              data-agent="${escapeHtml(meta.key)}"
              min="0"
              max="1.5"
              step="0.05"
              value="${escapeHtml(modelCfg.temperature)}"
            />
            <span class="range-val" id="temp-val-${escapeHtml(meta.key)}">${Number(modelCfg.temperature).toFixed(2)}</span>
          </div>
        </div>

        <div class="field">
          <label>Limite de tokens de saída</label>
          <input
            type="number"
            class="agent-tokens-input"
            data-agent="${escapeHtml(meta.key)}"
            min="1024"
            max="128000"
            step="1000"
            value="${escapeHtml(modelCfg.max_tokens)}"
          />
        </div>
      </div>
    `;
  }).join("");

  const def = cfg.defaults;

  container.innerHTML = `
    <header class="page-header">
      <div>
        <h1>Modelos &amp; Chaves</h1>
        <p class="page-subtitle">Configure chaves de API por provedor (salvas localmente em <code>.env</code>) e escolha o modelo ideal para cada agente.</p>
      </div>
    </header>

    <div class="settings-stack">
      <section class="form-stack">
        <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px;">
          <div>
            <h2>Chaves de API dos provedores</h2>
            <p class="field-hint">As chaves ficam armazenadas apenas localmente no arquivo <code>.env</code> (ignorado pelo Git). Deixe em branco para manter a chave atual.</p>
          </div>
          <button type="button" class="btn btn-primary btn-sm" id="save-keys-btn">Salvar chaves no .env</button>
        </div>
        <div class="providers-grid">${providersHtml}</div>
      </section>

      <section class="form-stack">
        <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px;">
          <div>
            <h2>Modelos por agente</h2>
            <p class="field-hint">Combine provedores diferentes se desejar (ex.: Gemini no Designer, Claude ou GPT no Especialista).</p>
          </div>
          <button type="button" class="btn btn-primary btn-sm" id="save-models-btn">Salvar modelos e padrões</button>
        </div>
        <div class="agents-grid">${agentsHtml}</div>
      </section>

      <section class="card">
        <div class="card-header">
          <div class="card-title-group">
            <h2>Padrões da oficina</h2>
            <p>Salvos em <code>forja.toml</code> e aplicados como padrão nas novas gerações e auditorias.</p>
          </div>
        </div>
        <div class="card-body form-stack">
          <div class="field-row">
            <div class="field">
              <label for="def-max-attempts">Máx. tentativas padrão (auditoria)</label>
              <input type="number" id="def-max-attempts" min="1" max="10" value="${escapeHtml(def.max_attempts)}" />
            </div>
            <div class="field">
              <label for="def-min-tests">Mínimo de casos de teste</label>
              <input type="number" id="def-min-tests" min="1" max="20" value="${escapeHtml(def.min_test_cases)}" />
            </div>
            <div class="field">
              <label for="def-activity-type">Tipo de atividade padrão</label>
              <select id="def-activity-type">
                <option value="TRAIN" ${def.activity_type === "TRAIN" ? "selected" : ""}>TRAIN</option>
                <option value="INFO" ${def.activity_type === "INFO" ? "selected" : ""}>INFO</option>
                <option value="CHALLENGE" ${def.activity_type === "CHALLENGE" ? "selected" : ""}>CHALLENGE</option>
              </select>
            </div>
          </div>

          <div class="field-row">
            <div class="field">
              <label for="def-repo-path">Repositório arcade (exemplos de referência)</label>
              <input type="text" id="def-repo-path" value="${escapeHtml(def.repo_path)}" style="font-family:var(--font-mono); font-size:0.82rem;" />
            </div>
            <div class="field">
              <label for="def-output-dir">Pasta de saída das questões</label>
              <input type="text" id="def-output-dir" value="${escapeHtml(def.output_dir)}" style="font-family:var(--font-mono); font-size:0.82rem;" />
            </div>
          </div>
        </div>
      </section>
    </div>
  `;

  bindSettingsEvents(container, callbacks);
}

function bindSettingsEvents(container, callbacks) {
  // Mostrar/ocultar senha
  container.querySelectorAll(".toggle-key-vis").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = btn.parentElement.querySelector(".provider-key-input");
      if (!input) return;
      const isPwd = input.type === "password";
      input.type = isPwd ? "text" : "password";
      btn.textContent = isPwd ? "Ocultar" : "Ver";
    });
  });

  // Limpar chave salva
  container.querySelectorAll(".clear-key-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const pid = btn.dataset.provider;
      try {
        state.config = await api.saveKeys({ [pid]: "" });
        callbacks.onConfigUpdated();
        renderSettingsView(container, callbacks);
        showToast("Chave removida do .env.");
      } catch (err) {
        showToast(err.message, "err");
      }
    });
  });

  // Salvar chaves
  container.querySelector("#save-keys-btn")?.addEventListener("click", async () => {
    const keys = {};
    let changed = 0;
    container.querySelectorAll(".provider-key-input").forEach((input) => {
      const val = input.value.trim();
      if (val) {
        keys[input.dataset.provider] = val;
        changed++;
      }
    });
    if (!changed) {
      showToast("Digite pelo menos uma nova chave antes de salvar.");
      return;
    }
    try {
      state.config = await api.saveKeys(keys);
      callbacks.onConfigUpdated();
      renderSettingsView(container, callbacks);
      showToast("Chaves salvas com segurança em .env.", "ok");
    } catch (err) {
      showToast(err.message, "err");
    }
  });

  // Troca de provedor -> atualiza lista de presets do agente
  container.querySelectorAll(".agent-provider-select").forEach((select) => {
    select.addEventListener("change", () => {
      const role = select.dataset.agent;
      const providerId = select.value;
      const provider = (state.config.providers || []).find((p) => p.id === providerId);
      const presetSelect = container.querySelector(`.agent-preset-select[data-agent="${role}"]`);
      const modelInput = container.querySelector(`.agent-model-input[data-agent="${role}"]`);
      if (!presetSelect || !provider) return;

      const models = provider.models || [];
      presetSelect.innerHTML = [
        `<option value="">— Escolher preset —</option>`,
        ...models.map((m) => `<option value="${escapeHtml(m.id)}">${escapeHtml(m.label)}</option>`),
      ].join("");

      if (models.length > 0 && modelInput) {
        presetSelect.value = models[0].id;
        modelInput.value = models[0].id;
      }
    });
  });

  // Escolha de preset -> preenche o input LiteLLM
  container.querySelectorAll(".agent-preset-select").forEach((select) => {
    select.addEventListener("change", () => {
      const role = select.dataset.agent;
      const modelInput = container.querySelector(`.agent-model-input[data-agent="${role}"]`);
      if (select.value && modelInput) {
        modelInput.value = select.value;
      }
    });
  });

  // Slider de temperatura
  container.querySelectorAll(".agent-temp-range").forEach((range) => {
    range.addEventListener("input", () => {
      const out = container.querySelector(`#temp-val-${range.dataset.agent}`);
      if (out) out.textContent = Number(range.value).toFixed(2);
    });
  });

  // Salvar modelos e padrões
  container.querySelector("#save-models-btn")?.addEventListener("click", async () => {
    const modelsPayload = {};
    for (const meta of AGENT_META) {
      const role = meta.key;
      const modelVal = container.querySelector(`.agent-model-input[data-agent="${role}"]`)?.value.trim();
      const tempVal = Number(container.querySelector(`.agent-temp-range[data-agent="${role}"]`)?.value);
      const tokVal = Number(container.querySelector(`.agent-tokens-input[data-agent="${role}"]`)?.value);
      modelsPayload[role] = {
        model: modelVal,
        temperature: tempVal,
        max_tokens: tokVal,
      };
    }

    const defaultsPayload = {
      max_attempts: Number(container.querySelector("#def-max-attempts")?.value) || 3,
      min_test_cases: Number(container.querySelector("#def-min-tests")?.value) || 5,
      activity_type: container.querySelector("#def-activity-type")?.value || "TRAIN",
      repo_path: container.querySelector("#def-repo-path")?.value.trim(),
      output_dir: container.querySelector("#def-output-dir")?.value.trim(),
    };

    try {
      state.config = await api.saveModels(modelsPayload, defaultsPayload);
      callbacks.onConfigUpdated();
      await callbacks.refreshQuestions();
      renderSettingsView(container, callbacks);
      showToast("Modelos e padrões salvos em forja.toml.", "ok");
    } catch (err) {
      showToast(err.message, "err");
    }
  });
}
