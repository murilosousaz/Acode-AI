// Aba "Materiais": envia PDFs de contexto para o banco vetorial (POST /api/v1/documents), em fila.

import { createClient } from "./api.js";
import { FALLBACK_SUBJECTS } from "./content.js";
import { h } from "./dom.js";
import { DEFAULT_MAX_MB, checkFile, fileKey, formatSize, processQueue, suggestFromName } from "./upload-queue.js";

const config = window.ACODEAI ?? {};
const client = createClient({ baseUrl: config.apiBase ?? "" });
const MAX_MB = config.maxUploadMb ?? DEFAULT_MAX_MB;

const $ = (selector) => document.querySelector(selector);
const el = {
  panel: $("#view-materiais"),
  form: $("#upload"),
  key: $("#key"),
  file: $("#file"),
  drop: $("#drop"),
  dropTitle: $("#drop-title"),
  rejected: $("#rejected"),
  queueBox: $("#queue-box"),
  queueCount: $("#queue-count"),
  queue: $("#queue"),
  bulk: $("#bulk-subject"),
  clearDone: $("#clear-done"),
  status: $("#status"),
  submit: $("#submit"),
  stop: $("#stop"),
  badge: $("#tab-badge"),
};

const state = {
  subjects: FALLBACK_SUBJECTS,
  items: [], // { id, file, subject, title, status, error, chunks }
  nextId: 1,
  busy: false,
  stopRequested: false,
  run: null, // { items, total } da rodada em andamento
  startedAt: 0,
  timer: null,
};
const rows = new Map(); // id -> { li, subject, title, stateText, msg, remove }

const plural = (n, one, many) => (n === 1 ? one : many);

// ------------------------------------------------------------------ matérias
function fillSubjects(select, placeholder, value) {
  select.replaceChildren(h("option", { value: "" }, placeholder), ...state.subjects.map((s) => h("option", { value: s.value }, s.label)));
  select.value = state.subjects.some((s) => s.value === value) ? value : "";
}

function refreshSubjects() {
  fillSubjects(el.bulk, "Escolher…", "");
  for (const item of state.items) fillSubjects(rows.get(item.id).subject, "Escolha a matéria", item.subject);
}

async function loadSubjects() {
  refreshSubjects();
  try {
    state.subjects = await client.listSubjects();
    refreshSubjects();
  } catch {
    /* fica com a lista embutida */
  }
}

// ------------------------------------------------------------------ mensagens
function clearStatus() {
  el.status.replaceChildren();
}

function showMessage(kind, title, hint, ...extra) {
  const isError = kind === "error";
  const cls = { error: "error", ok: "result", note: "note" }[kind];
  el.status.replaceChildren(
    h(
      "div",
      { class: cls, role: isError ? "alert" : null },
      h("p", { class: isError ? "error-title" : "" }, title),
      hint ? h("p", { class: isError ? "error-hint" : "" }, hint) : null,
      ...extra,
    ),
  );
}

function showProgress(text) {
  el.status.replaceChildren(
    h("div", { class: "typing" }, h("span", { class: "dots", "aria-hidden": "true" }, h("i"), h("i"), h("i")), h("p", {}, text)),
  );
}

function showRejected(rejected) {
  if (rejected.length === 0) return el.rejected.replaceChildren();
  const title =
    rejected.length === 1 ? `“${rejected[0].name}” não foi adicionado` : `${rejected.length} arquivos não foram adicionados`;
  el.rejected.replaceChildren(
    h(
      "div",
      { class: "error", role: "alert" },
      h("p", { class: "error-title" }, title),
      h("ul", { class: "q-rejected" }, rejected.map((r) => h("li", {}, rejected.length === 1 ? `Motivo: ${r.reason}.` : `${r.name}: ${r.reason}.`))),
    ),
  );
}

// ------------------------------------------------------------------ fila (linhas)
function createRow(item) {
  const subjectId = `subject-${item.id}`;
  const titleId = `title-${item.id}`;

  const subject = h("select", {
    id: subjectId,
    onchange: () => {
      item.subject = subject.value;
      subject.removeAttribute("aria-invalid");
    },
  });
  const title = h("input", {
    id: titleId,
    type: "text",
    maxlength: 200,
    value: item.title,
    placeholder: "Ex.: Cinemática - Cap. 1",
    oninput: () => {
      item.title = title.value;
      title.removeAttribute("aria-invalid");
    },
  });
  const stateText = h("span", { class: "q-state" });
  const remove = h("button", { class: "btn-link q-remove", type: "button", "aria-label": `Tirar ${item.file.name} da lista`, onclick: () => removeItem(item.id) }, "Tirar da lista");
  const msg = h("p", { class: "q-msg" });

  const li = h(
    "li",
    { class: "q-item" },
    h("div", { class: "q-head" }, h("span", { class: "q-name" }, item.file.name), h("span", { class: "q-size" }, formatSize(item.file.size)), stateText, remove),
    h(
      "div",
      { class: "q-fields" },
      h("div", {}, h("label", { for: subjectId }, "Matéria"), subject),
      h("div", {}, h("label", { for: titleId }, "Título (é o nome que o aluno vê nas fontes)"), title),
    ),
    msg,
  );

  const row = { li, subject, title, stateText, msg, remove };
  rows.set(item.id, row);
  fillSubjects(subject, "Escolha a matéria", item.subject);
  return row;
}

function updateRow(item) {
  const row = rows.get(item.id);
  if (!row) return;
  row.li.dataset.status = item.status;

  const locked = state.busy || item.status === "done";
  row.subject.disabled = locked;
  row.title.disabled = locked;
  row.remove.disabled = state.busy;

  row.stateText.textContent = {
    waiting: "Aguardando",
    uploading: "Enviando e indexando…",
    done: `✓ Indexado · ${item.chunks} ${plural(item.chunks, "trecho", "trechos")}`,
    error: "Falhou",
  }[item.status];
  row.msg.textContent = item.status === "error" && item.error ? `${item.error.title}. ${item.error.hint}` : "";
}

function removeItem(id) {
  if (state.busy) return;
  const index = state.items.findIndex((item) => item.id === id);
  if (index === -1) return;
  rows.get(id).li.remove();
  rows.delete(id);
  state.items.splice(index, 1);
  render();

  // O botão clicado sumiu: devolve o foco ao vizinho (ou à área de envio) para não "perder" o teclado.
  const neighbor = state.items[index] ?? state.items[index - 1];
  (neighbor ? rows.get(neighbor.id).remove : el.file).focus();
}

// ------------------------------------------------------------------ resumo da fila
const pendingItems = () => state.items.filter((item) => item.status !== "done");

function render() {
  const total = state.items.length;
  const bytes = state.items.reduce((sum, item) => sum + item.file.size, 0);
  const done = total - pendingItems().length;

  el.queueBox.hidden = total === 0;
  el.queueCount.textContent = total === 0 ? "" : `${total} ${plural(total, "arquivo", "arquivos")} · ${formatSize(bytes)}${done ? ` · ${done} já ${plural(done, "indexado", "indexados")}` : ""}`;
  el.clearDone.hidden = done === 0 || state.busy;
  el.bulk.disabled = state.busy;

  const pending = pendingItems().length;
  el.submit.disabled = state.busy;
  el.submit.textContent = state.busy ? "Enviando…" : pending > 0 ? `Enviar e indexar (${pending})` : "Enviar e indexar";
  el.stop.hidden = !state.busy;
  el.drop.classList.toggle("disabled", state.busy);
  el.file.disabled = state.busy;
  el.drop.classList.toggle("has-file", total > 0);
  el.dropTitle.textContent = total > 0 ? "Adicionar mais PDFs (escolha ou arraste até aqui)" : "Escolha PDFs ou arraste até aqui";

  for (const item of state.items) updateRow(item);
}

// ------------------------------------------------------------------ adicionar arquivos
function addFiles(fileList) {
  const files = Array.from(fileList ?? []); // copia antes de limpar o input (a lista é "viva")
  el.file.value = "";
  if (files.length === 0) return;

  if (state.busy) {
    return showRejected([{ name: "", reason: "aguarde o envio terminar para adicionar mais arquivos" }]);
  }
  clearStatus();

  const known = new Set(state.items.map((item) => fileKey(item.file)));
  const rejected = [];
  for (const file of files) {
    const reason = checkFile(file, MAX_MB) ?? (known.has(fileKey(file)) ? "já está na lista" : null);
    if (reason) {
      rejected.push({ name: file.name, reason });
      continue;
    }
    known.add(fileKey(file));

    const suggestion = suggestFromName(file.name, state.subjects);
    const item = { id: state.nextId++, file, subject: suggestion.subject, title: suggestion.title, status: "waiting", error: null, chunks: 0 };
    state.items.push(item);
    el.queue.append(createRow(item).li);
  }
  showRejected(rejected);
  render();
}

// ------------------------------------------------------------------ envio
function validate() {
  if (!el.key.value.trim()) return { field: el.key, message: "Digite a chave de administrador." };

  const pending = pendingItems();
  if (pending.length === 0) return { field: el.file, message: "Escolha pelo menos um arquivo PDF." };

  for (const [field, message] of [
    ["subject", "Escolha a matéria"],
    ["title", "Informe o título"],
  ]) {
    const missing = pending.filter((item) => !item[field].trim());
    if (missing.length === 0) continue;
    for (const item of missing) rows.get(item.id)[field].setAttribute("aria-invalid", "true");
    const text =
      missing.length === 1
        ? `${message} de “${missing[0].file.name}”.`
        : `${message} de ${missing.length} arquivos (estão marcados na lista).`;
    return { field: rows.get(missing[0].id)[field], message: text };
  }
  return null;
}

function tick() {
  const current = state.items.find((item) => item.status === "uploading");
  if (!current) return;
  const seconds = Math.floor((Date.now() - state.startedAt) / 1000);
  rows.get(current.id).stateText.textContent = `Enviando e indexando… ${seconds}s`;
}

function onProgress(item) {
  updateRow(item);
  const finished = state.run.items.filter((i) => i.status === "done" || i.status === "error").length;
  const position = Math.min(finished + 1, state.run.total);
  el.badge.replaceChildren(h("span", { class: "sr-only" }, "enviando "), `${position}/${state.run.total}`);

  if (item.status === "uploading") {
    state.startedAt = Date.now();
    showProgress(`Enviando ${position} de ${state.run.total}: “${item.title.trim()}”. Mantenha esta página aberta.`);
    rows.get(item.id).li.scrollIntoView({ block: "nearest", behavior: "auto" });
  }
}

async function onSubmit(event) {
  event.preventDefault();
  if (state.busy) return;
  showRejected([]);

  const problem = validate();
  if (problem) {
    showMessage("error", "Falta um dado", problem.message);
    problem.field.focus?.();
    return;
  }

  const apiKey = el.key.value.trim();
  state.run = { items: pendingItems(), total: pendingItems().length };
  state.busy = true;
  state.stopRequested = false;
  el.stop.disabled = false;
  el.stop.textContent = "Parar depois deste arquivo";
  el.badge.hidden = false;
  render();
  state.timer = setInterval(tick, 1000);

  const summary = await processQueue(state.items, {
    upload: (item) => client.uploadDocument({ file: item.file, subject: item.subject, title: item.title.trim(), apiKey }),
    onChange: onProgress,
    shouldStop: () => state.stopRequested,
  });

  clearInterval(state.timer);
  state.busy = false;
  state.run = null;
  el.badge.hidden = true;
  render();
  finish(summary);
  if (!document.activeElement || document.activeElement === document.body) el.submit.focus({ preventScroll: true });
}

function finish(summary) {
  const { done, failed, chunks, remaining } = summary;
  const doneBefore = `${done} ${plural(done, "arquivo já foi indexado", "arquivos já foram indexados")}`;

  if (summary.abortedBy) {
    showMessage("error", summary.abortedBy.title, `${summary.abortedBy.hint}${done ? ` (${doneBefore} antes do erro.)` : ""}`);
    if (summary.abortedBy.kind === "unauthorized") el.key.focus();
    return;
  }
  if (summary.stopped) {
    const head = done ? `${done} ${plural(done, "arquivo indexado", "arquivos indexados")}` : "Nenhum arquivo indexado ainda";
    showMessage("note", "Envio pausado", `${head}; ${remaining} ${plural(remaining, "continua", "continuam")} na lista. Clique em “Enviar e indexar” para continuar.`);
    return;
  }
  if (failed > 0) {
    showMessage(
      "error",
      done ? `${done} ${plural(done, "indexado", "indexados")}, ${failed} com problema` : `${failed} ${plural(failed, "arquivo não foi indexado", "arquivos não foram indexados")}`,
      "Veja o motivo em cada arquivo, corrija e clique em “Enviar e indexar” de novo. Os que já deram certo não são reenviados.",
    );
    return;
  }

  const first = state.items.find((item) => item.status === "done");
  const text =
    done === 1
      ? `“${first.title.trim()}” foi dividido em ${chunks} ${plural(chunks, "trecho", "trechos")} e já pode ser usado nas respostas.`
      : `${done} materiais foram divididos em ${chunks} trechos e já podem ser usados nas respostas.`;
  showMessage("ok", done === 1 ? "Material indexado!" : "Materiais indexados!", text, h("div", { class: "error-actions" }, h("button", { class: "btn-soft", type: "button", onclick: startAnother }, "Enviar mais materiais")));
}

function clearDone() {
  for (const item of state.items.filter((i) => i.status === "done")) {
    rows.get(item.id).li.remove();
    rows.delete(item.id);
  }
  state.items = pendingItems();
  render();
}

function startAnother() {
  clearDone();
  clearStatus();
  el.file.focus();
}

// ------------------------------------------------------------------ eventos
el.file.addEventListener("change", () => addFiles(el.file.files));
el.form.addEventListener("submit", onSubmit);
el.clearDone.addEventListener("click", () => {
  clearDone();
  clearStatus();
});
el.stop.addEventListener("click", () => {
  state.stopRequested = true;
  el.stop.disabled = true;
  el.stop.textContent = "Vai parar depois deste arquivo…";
});
el.bulk.addEventListener("change", () => {
  if (!el.bulk.value) return;
  for (const item of pendingItems()) {
    item.subject = el.bulk.value;
    rows.get(item.id).subject.value = el.bulk.value;
    rows.get(item.id).subject.removeAttribute("aria-invalid");
  }
  el.bulk.value = "";
});

// Arrastar: vale em qualquer ponto da aba (soltar um PDF fora da área abriria o arquivo e sairia da página).
const hasFiles = (event) => Array.from(event.dataTransfer?.types ?? []).includes("Files");
for (const type of ["dragenter", "dragover"]) {
  el.panel.addEventListener(type, (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
    if (!state.busy) el.drop.classList.add("over");
  });
}
el.panel.addEventListener("dragleave", (event) => {
  if (!el.panel.contains(event.relatedTarget)) el.drop.classList.remove("over");
});
el.panel.addEventListener("drop", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  el.drop.classList.remove("over");
  addFiles(event.dataTransfer.files);
});

// Fechar a página no meio de um envio interrompe o arquivo atual: avisa antes.
window.addEventListener("beforeunload", (event) => {
  if (!state.busy) return;
  event.preventDefault();
  event.returnValue = "";
});

loadSubjects();
render();
