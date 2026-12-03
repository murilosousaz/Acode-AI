// Lógica da fila de envio de PDFs (aba "Materiais"). Sem DOM: roda no navegador e no Node (testes).

import { ApiError } from "./api.js";

export const DEFAULT_MAX_MB = 200;

/**
 * Erros que valem para a fila inteira (chave errada, servidor fora do ar...).
 * Continuar com os próximos arquivos só repetiria a mesma falha, então a fila para.
 */
export const BATCH_ABORT_KINDS = new Set(["unauthorized", "not_found", "network", "unavailable"]);

export function formatSize(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
}

const normalize = (text) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

export function isPdf(file) {
  return file.type === "application/pdf" || /\.pdf$/i.test(file.name);
}

/** Identifica "o mesmo arquivo" (mesmo nome e tamanho) para não entrar duas vezes na fila. */
export function fileKey(file) {
  return `${file.name}|${file.size}`;
}

/** Devolve o motivo (curto, em português) de o arquivo não poder entrar na fila, ou null se está ok. */
export function checkFile(file, maxMb = DEFAULT_MAX_MB) {
  if (!isPdf(file)) return "não é um PDF";
  if (file.size === 0) return "está vazio";
  if (file.size > maxMb * 1024 * 1024) return `passa do limite de ${maxMb} MB (tem ${formatSize(file.size)})`;
  return null;
}

/**
 * Convenção dos scripts de ingestão em lote: "Fisica_Cinematica.pdf" → matéria Fisica,
 * título "Fisica Cinematica". Sem matéria reconhecida, `subject` volta "".
 */
export function suggestFromName(name, subjects) {
  const base = name.replace(/\.pdf$/i, "");
  const first = normalize(base.split("_")[0]);
  const match = subjects.find((s) => s.value && normalize(s.value) === first);
  return { subject: match?.value ?? "", title: base.replace(/_/g, " ").trim().slice(0, 200) };
}

/**
 * Envia os itens (os que ainda não estão "done") um de cada vez, na ordem.
 *
 * Um de cada vez de propósito: cada PDF gera embeddings no servidor (trabalho pesado, com Ollama
 * local), e enviar vários juntos só faria todos demorarem mais e estourarem o timeout.
 *
 * Item: { status: "waiting" | "uploading" | "done" | "error", error, chunks, ... } — é alterado no lugar.
 *  - upload(item) → Promise do resultado da API ({ chunks_created, title }); pode lançar ApiError.
 *  - onChange(item) é chamado a cada mudança de status (para a interface se redesenhar).
 *  - shouldStop() é consultado antes de cada arquivo ("parar depois deste").
 * Erro de um arquivo não derruba os outros, exceto os de BATCH_ABORT_KINDS.
 */
export async function processQueue(items, { upload, onChange = () => {}, shouldStop = () => false }) {
  const summary = { done: 0, failed: 0, chunks: 0, stopped: false, abortedBy: null, remaining: 0 };
  const todo = items.filter((item) => item.status !== "done");

  for (const item of todo) {
    item.status = "waiting";
    item.error = null;
    onChange(item);
  }

  for (const item of todo) {
    if (shouldStop()) {
      summary.stopped = true;
      break;
    }

    item.status = "uploading";
    onChange(item);

    try {
      const result = await upload(item);
      item.status = "done";
      item.chunks = result?.chunks_created ?? 0;
      summary.done += 1;
      summary.chunks += item.chunks;
      onChange(item);
    } catch (error) {
      const apiError = error instanceof ApiError ? error : new ApiError("server");
      item.status = "error";
      item.error = { kind: apiError.kind, title: apiError.title, hint: apiError.hint };
      summary.failed += 1;
      onChange(item);
      if (BATCH_ABORT_KINDS.has(apiError.kind)) {
        summary.abortedBy = item.error;
        break;
      }
    }
  }

  summary.remaining = items.filter((item) => item.status === "waiting").length;
  return summary;
}
