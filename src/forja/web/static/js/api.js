// Cliente HTTP + SSE para a API local do Forja

async function request(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `Erro HTTP ${response.status}`);
  }
  return data;
}

export const api = {
  getConfig: () => request("/api/config"),
  saveKeys: (keys) =>
    request("/api/config/keys", { method: "PUT", body: JSON.stringify({ keys }) }),
  saveModels: (models, defaults) =>
    request("/api/config/models", {
      method: "PUT",
      body: JSON.stringify({ models, defaults }),
    }),

  getTopics: () => request("/api/topics"),
  detectTopics: (description) =>
    request("/api/topics/detect", {
      method: "POST",
      body: JSON.stringify({ description }),
    }),

  listQuestions: () => request("/api/questions"),
  getQuestion: (name) => request(`/api/questions/${encodeURIComponent(name)}`),
  saveQuestionFiles: (name, payload) =>
    request(`/api/questions/${encodeURIComponent(name)}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  validateQuestion: (name) =>
    request(`/api/questions/${encodeURIComponent(name)}/validate`, {
      method: "POST",
    }),
  generateQuestion: (payload) =>
    request("/api/questions/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  fixQuestion: (name, payload) =>
    request(`/api/questions/${encodeURIComponent(name)}/fix`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  subscribeJob(jobId, onEvent, onError) {
    const source = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events`);
    source.onmessage = (evt) => {
      try {
        const parsed = JSON.parse(evt.data);
        onEvent(parsed);
        if (parsed.stage === "done" || parsed.stage === "error") {
          source.close();
        }
      } catch (err) {
        console.error("Erro ao ler evento SSE:", err);
      }
    };
    source.onerror = () => {
      source.close();
      if (onError) onError();
    };
    return source;
  },
};
