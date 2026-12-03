import assert from "node:assert/strict";
import test from "node:test";

import { ApiError } from "../../frontend/assets/js/api.js";
import { BATCH_ABORT_KINDS, checkFile, fileKey, formatSize, processQueue, suggestFromName } from "../../frontend/assets/js/upload-queue.js";

const SUBJECTS = [
  { value: "Fisica", label: "Física" },
  { value: "Historia", label: "História" },
];
const file = (name, size = 10, type = "application/pdf") => ({ name, size, type, lastModified: 1 });
const item = (name) => ({ id: name, title: name, status: "waiting", error: null, chunks: 0 });

test("formatSize usa KB e MB com vírgula", () => {
  assert.equal(formatSize(100), "1 KB");
  assert.equal(formatSize(2048), "2 KB");
  assert.equal(formatSize(1.5 * 1024 * 1024), "1,5 MB");
});

test("checkFile recusa não-PDF, vazio e grande demais", () => {
  assert.equal(checkFile(file("a.pdf")), null);
  assert.equal(checkFile(file("a.PDF", 5, "")), null); // extensão basta
  assert.equal(checkFile(file("a.txt", 5, "text/plain")), "não é um PDF");
  assert.equal(checkFile(file("a.pdf", 0)), "está vazio");
  assert.match(checkFile(file("a.pdf", 201 * 1024 * 1024)), /limite de 200 MB/);
  assert.equal(checkFile(file("a.pdf", 3 * 1024 * 1024), 2), "passa do limite de 2 MB (tem 3,0 MB)");
});

test("fileKey distingue nome e tamanho", () => {
  assert.notEqual(fileKey(file("a.pdf", 1)), fileKey(file("a.pdf", 2)));
  assert.notEqual(fileKey(file("a.pdf", 1)), fileKey(file("b.pdf", 1)));
  assert.equal(fileKey(file("a.pdf", 1)), fileKey(file("a.pdf", 1)));
});

test("suggestFromName segue a convenção Materia_Titulo.pdf", () => {
  assert.deepEqual(suggestFromName("Fisica_Cinematica.pdf", SUBJECTS), { subject: "Fisica", title: "Fisica Cinematica" });
  assert.equal(suggestFromName("História_Era_Vargas.PDF", SUBJECTS).subject, "Historia"); // acento e caixa
  assert.deepEqual(suggestFromName("apostila.pdf", SUBJECTS), { subject: "", title: "apostila" });
  assert.equal(suggestFromName(`${"x".repeat(300)}.pdf`, SUBJECTS).title.length, 200);
});

test("processQueue envia na ordem, um por vez", async () => {
  const items = ["a", "b", "c"].map(item);
  const order = [];
  let running = 0;
  let maxRunning = 0;
  const summary = await processQueue(items, {
    upload: async (it) => {
      running += 1;
      maxRunning = Math.max(maxRunning, running);
      await new Promise((r) => setTimeout(r, 5));
      order.push(it.id);
      running -= 1;
      return { chunks_created: 3 };
    },
  });
  assert.deepEqual(order, ["a", "b", "c"]);
  assert.equal(maxRunning, 1);
  assert.deepEqual({ done: summary.done, failed: summary.failed, chunks: summary.chunks }, { done: 3, failed: 0, chunks: 9 });
  assert.ok(items.every((i) => i.status === "done" && i.chunks === 3));
});

test("erro de um arquivo não derruba os outros", async () => {
  const items = ["a", "b", "c"].map(item);
  const summary = await processQueue(items, {
    upload: async (it) => {
      if (it.id === "b") throw new ApiError("not_pdf");
      return { chunks_created: 1 };
    },
  });
  assert.deepEqual(items.map((i) => i.status), ["done", "error", "done"]);
  assert.equal(items[1].error.title, "Isso não é um PDF");
  assert.equal(summary.abortedBy, null);
  assert.equal(summary.failed, 1);
});

test("chave errada (ou servidor fora) para a fila e deixa o resto aguardando", async () => {
  for (const kind of BATCH_ABORT_KINDS) {
    const items = ["a", "b", "c"].map(item);
    let calls = 0;
    const summary = await processQueue(items, {
      upload: async () => {
        calls += 1;
        throw new ApiError(kind);
      },
    });
    assert.equal(calls, 1, kind);
    assert.deepEqual(items.map((i) => i.status), ["error", "waiting", "waiting"], kind);
    assert.equal(summary.abortedBy.kind, kind);
    assert.equal(summary.remaining, 2);
  }
});

test("shouldStop pausa antes do próximo arquivo", async () => {
  const items = ["a", "b", "c"].map(item);
  let stop = false;
  const summary = await processQueue(items, {
    upload: async () => {
      stop = true; // "parar" clicado durante o primeiro
      return { chunks_created: 2 };
    },
    shouldStop: () => stop,
  });
  assert.deepEqual(items.map((i) => i.status), ["done", "waiting", "waiting"]);
  assert.equal(summary.stopped, true);
  assert.equal(summary.remaining, 2);
});

test("reenviar pula os concluídos e tenta de novo os que falharam", async () => {
  const items = ["a", "b"].map(item);
  items[0].status = "done";
  items[1].status = "error";
  items[1].error = { kind: "server", title: "x", hint: "y" };
  const sent = [];
  const summary = await processQueue(items, {
    upload: async (it) => {
      sent.push(it.id);
      return { chunks_created: 4 };
    },
  });
  assert.deepEqual(sent, ["b"]);
  assert.equal(items[1].error, null);
  assert.equal(summary.done, 1);
});

test("exceção que não é ApiError vira erro genérico de servidor", async () => {
  const items = [item("a")];
  await processQueue(items, {
    upload: async () => {
      throw new TypeError("boom");
    },
  });
  assert.equal(items[0].error.kind, "server");
});
