// Abas "Tutor" e "Materiais" na mesma página: trocar de aba não recarrega nada, então a conversa
// (inclusive uma resposta chegando) e os envios de PDF em andamento continuam vivos.

const TABS = [
  { id: "tutor", hash: "", title: document.title, skip: { href: "#question", text: "Ir para o campo de pergunta" } },
  { id: "materiais", hash: "#materiais", title: "Materiais — AcodeAI", skip: { href: "#file", text: "Ir para o formulário de envio" } },
];

const $ = (selector) => document.querySelector(selector);
const tablist = $(".tabs");
const newChat = $("#new-chat");
const skip = $(".skip");
const scrollTop = {}; // posição de rolagem de cada aba, para voltar de onde parou

for (const tab of TABS) {
  tab.button = $(`#tab-${tab.id}`);
  tab.panel = $(`#view-${tab.id}`);
}

let current = TABS[0].id;

/** "#materiais" abre Materiais; vazio ou "#tutor" abre o Tutor; outras âncoras (ex.: "#question") não trocam de aba. */
function tabFromHash(hash) {
  if (hash === "#materiais") return "materiais";
  if (hash === "" || hash === "#tutor") return "tutor";
  return null;
}

function select(id, { focus = false, push = false } = {}) {
  const next = TABS.find((tab) => tab.id === id);
  if (!next) return;

  if (next.id !== current) scrollTop[current] = window.scrollY;

  for (const tab of TABS) {
    const selected = tab === next;
    tab.button.setAttribute("aria-selected", String(selected));
    tab.button.tabIndex = selected ? 0 : -1;
    tab.panel.hidden = !selected;
  }
  delete document.documentElement.dataset.tab; // a partir daqui, quem manda é o atributo `hidden`

  newChat.hidden = next.id !== "tutor";
  document.title = next.title;
  skip.setAttribute("href", next.skip.href);
  skip.textContent = next.skip.text;
  if (focus) next.button.focus();

  if (push && next.id !== current) {
    history.pushState(null, "", next.hash || `${location.pathname}${location.search}`);
  }
  if (next.id !== current) window.scrollTo({ top: scrollTop[next.id] ?? 0, behavior: "auto" });
  current = next.id;
}

for (const tab of TABS) {
  tab.button.addEventListener("click", () => select(tab.id, { push: true }));
}

// Setas, Home e End movem entre as abas (padrão WAI-ARIA para abas com ativação automática).
tablist.addEventListener("keydown", (event) => {
  const index = TABS.findIndex((tab) => tab.id === current);
  const moves = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: TABS.length - 1 };
  if (!(event.key in moves)) return;
  event.preventDefault();
  select(TABS[(moves[event.key] + TABS.length) % TABS.length].id, { focus: true, push: true });
});

// Botão voltar/avançar do navegador e links "#materiais" (ex.: "Área do professor" no rodapé).
window.addEventListener("hashchange", () => {
  const id = tabFromHash(location.hash);
  if (id) select(id);
});

select(tabFromHash(location.hash) ?? "tutor");
