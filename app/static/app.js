"use strict";
const $ = (id) => document.getElementById(id);
let ui = localStorage.getItem("pramaan-ui") === "hi" ? "hi" : "en";
let examples = {};
let board = null;
let status = null; // [string key, ...arguments], kept so it can be redrawn in the other language
const cards = new Set();

const ICONS = {
  VERIFIED: "M6 14.5l5 5L22 8.5",
  MISATTRIBUTED: "M8 8l12 12M20 8L8 20",
  NOT_FOUND: "M12.5 6a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13M17.5 17.5L23 23",
  CANNOT_VERIFY: "M10 11a4 4 0 1 1 5.5 3.7c-1 .5-1.5 1.2-1.5 2.3M14 21.5v.1",
};

function t(key, ...args) {
  const value = STRINGS[ui][key];
  return typeof value === "function" ? value(...args) : value;
}

/** Text always goes in as text, never as HTML: claims and judgments are not ours. */
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c != null));
  return node;
}

function translate(root) {
  for (const node of root.querySelectorAll("[data-t]")) node.textContent = t(node.dataset.t);
}

async function api(path, body) {
  const options = body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const reply = await fetch(path, options);
  if (!reply.ok) {
    const detail = (await reply.json().catch(() => ({}))).detail;
    throw new Error(["no_key", "model_unavailable"].includes(detail) ? detail : "failed");
  }
  return reply.json();
}

function say(...message) {
  status = message[0] ? message : null;
  $("status").textContent = status ? t(...status) : "";
}

/* ---- Verify ---- */

function addCard(claim = "", citation = "") {
  const node = $("claim").content.firstElementChild.cloneNode(true);
  const card = {
    node,
    claim: node.querySelector("textarea"),
    citation: node.querySelector("input"),
    button: node.querySelector(".check"),
    answer: node.querySelector(".answer"),
    state: "waiting", // waiting, checking, done, or a message key
    result: null,
    edited: false,
  };
  card.claim.value = claim;
  card.citation.value = citation;
  const onEdit = () => {
    if (card.state === "checking" || card.edited || !card.result) return;
    card.edited = true;
    drawCard(card);
  };
  card.claim.addEventListener("input", onEdit);
  card.citation.addEventListener("input", onEdit);
  card.button.addEventListener("click", () => check(card));
  node.querySelector(".remove").addEventListener("click", () => {
    cards.delete(card);
    node.remove();
    $("claims-head").hidden = !cards.size;
    $("text").focus();
  });
  cards.add(card);
  $("claims").append(node);
  $("claims-head").hidden = false;
  translate(node);
  drawCard(card);
  return card;
}

function setCards(found) {
  cards.clear();
  $("claims").replaceChildren();
  $("claims-head").hidden = true;
  for (const c of found) addCard(c.claim, c.citation);
}

async function check(card) {
  if (card.state === "checking") return;
  const claim = card.claim.value.trim();
  const citation = card.citation.value.trim();
  card.result = null;
  card.edited = false;
  if (!claim || !citation) {
    card.state = "fillBoth";
    drawCard(card);
    (claim ? card.citation : card.claim).focus();
    return;
  }
  card.state = "checking";
  drawCard(card);
  try {
    const hindi = (claim.match(/[\u0900-\u097f]/g) || []).length > (claim.match(/[a-z]/gi) || []).length;
    const verdict = await api("/verify", { claim, citation, lang: hindi ? "hi" : "en" });
    let evidence = null;
    if (verdict.case_id) {
      const query = new URLSearchParams({ case_id: verdict.case_id, citation });
      if (verdict.para_no != null) query.set("para_no", verdict.para_no);
      evidence = await api(`/evidence?${query}`).catch(() => "failed");
    }
    card.result = { verdict, evidence, lang: hindi ? "hi" : "en" };
    card.state = "done";
    card.edited = claim !== card.claim.value.trim() || citation !== card.citation.value.trim();
  } catch (error) {
    card.state = STRINGS.en[error.message] ? error.message : "failed";
  }
  drawCard(card);
}

function drawCard(card) {
  const busy = card.state === "checking";
  card.button.disabled = busy;
  card.button.textContent = t(card.state === "waiting" || busy ? "check" : "recheck");
  if (!card.result) {
    card.answer.replaceChildren(el("p", { className: card.state === "waiting" ? "quiet" : "" }, t(card.state)));
    return;
  }
  const { verdict, evidence, lang } = card.result;
  const [name, meaning] = t(verdict.verdict);
  const heading = el("h3", { className: "verdict" }, icon(verdict.verdict), name);
  heading.style.color = `var(--${verdict.verdict})`;
  const body = el(
    "div",
    { className: card.edited ? "stale" : "" },
    heading,
    el("p", { className: "meaning" }, meaning),
    el("p", { lang }, verdict.reason),
    ...paragraphs(verdict, evidence),
    checks(verdict),
  );
  card.answer.replaceChildren(...(card.edited ? [el("p", { className: "note" }, t("edited"))] : []), body);
}

function icon(name) {
  const box = el("span");
  box.innerHTML = `<svg viewBox="0 0 28 28" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="${ICONS[name]}"/></svg>`;
  return box.firstChild;
}

function paragraphs(verdict, evidence) {
  if (!evidence) return [];
  if (evidence === "failed") return [el("p", {}, t("paraFailed"))];
  const { found, cited, cited_para } = evidence;
  const shown = [];
  if (found) {
    const label = found.para_no === cited_para ? "citedPara" : "evidencePara";
    shown.push(paragraph(found, t(label, found.para_no), verdict.evidence));
  }
  if (cited && cited.para_no !== found?.para_no) {
    shown.push(paragraph(cited, t("citedPara", cited_para), ""));
  }
  if (cited_para != null && !cited) shown.push(el("p", {}, t("noPara", cited_para)));
  return shown;
}

function paragraph(record, label, quote) {
  const text = el("blockquote", { lang: "en", tabIndex: 0 });
  text.setAttribute("aria-label", label);
  const at = quote ? findQuote(record.text, quote) : null;
  if (at) {
    text.append(record.text.slice(0, at[0]), el("mark", {}, record.text.slice(...at)), record.text.slice(at[1]));
  } else {
    // The quote matched only approximately, so show it above the paragraph.
    if (quote) text.append(el("mark", {}, quote), el("br"), el("br"));
    text.append(record.text);
  }
  return el(
    "div",
    { className: "para" },
    el("h3", {}, label),
    text,
    el("p", { className: "quiet", lang: "en" }, `${record.title}, ${record.citation}`),
  );
}

/** Where the quote sits in the text, ignoring spacing, case and curly quotes. */
function findQuote(text, quote) {
  const words = quote.trim().split(/\s+/).map((word) =>
    word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/["“”]/g, '["“”]').replace(/['‘’]/g, "['‘’]"),
  );
  const match = new RegExp(words.join("\\s+"), "i").exec(text);
  return match && [match.index, match.index + match[0].length];
}

function checks(verdict) {
  if (!verdict.case_id || !verdict.confidence) return null; // no model was asked
  return el(
    "ul",
    { className: "checks" },
    el("li", {}, t(verdict.quote_ok ? "quoteOk" : "quoteBad")),
    verdict.speaker && el("li", {}, t("speaker")[verdict.speaker]),
    el("li", {}, t("confidence", Math.round(verdict.confidence * 100))),
  );
}

async function findCitations() {
  const text = $("text").value;
  if (!text.trim()) {
    say("pasteFirst");
    $("text").focus();
    return;
  }
  try {
    const found = await api("/extract", { text });
    setCards(found);
    say(found.length ? "foundN" : "foundNone", found.length);
  } catch {
    say("failed");
  }
}

$("paste").addEventListener("submit", (event) => {
  event.preventDefault();
  findCitations();
});
for (const lang of ["en", "hi"]) {
  $(`example-${lang}`).addEventListener("click", () => {
    $("text").value = examples[lang];
    findCitations();
  });
}
$("blank").addEventListener("click", () => {
  say();
  addCard().claim.focus();
});
$("check-all").addEventListener("click", async () => {
  $("check-all").disabled = true;
  // One at a time, to stay inside the model's free limits.
  for (const card of [...cards]) if (cards.has(card)) await check(card);
  $("check-all").disabled = false;
});

/* ---- Break the Machine ---- */

const percent = (x) => Math.round(x * 100);

function drawBoard() {
  if (!board) return;
  if (board === "failed" || !board.systems.length) {
    $("board").replaceChildren(el("p", { className: "note" }, t(board === "failed" ? "failed" : "noResults")));
    return;
  }
  const lang = document.querySelector("#filter input:checked").value;
  const systems = board.systems.map((s) => ({ name: `${s.system} (${t("splits")[s.split] ?? s.split})`, ...s.scores[lang] })).filter((s) => s.items);
  if (!systems.length) {
    $("board").replaceChildren(el("p", { className: "note" }, t("noLang")));
    return;
  }
  const most = Math.max(...systems.map((s) => s.items));
  const columns = [["catch", "catch"], ["falseAlarm", "false_alarm"], ["precision", "precision"], ["abstain", "abstain"]];
  const table = el(
    "table",
    {},
    el("thead", {}, el("tr", {}, head(t("system"), "col"), ...columns.map(([label]) => head(t(label), "col")))),
    el("tbody", {}, ...systems.map((s) => el("tr", {}, head(s.name, "row"), ...columns.map(([, key]) => cell(s[key]))))),
  );
  $("board").replaceChildren(
    ...(most < 100 ? [el("p", { className: "note" }, t("few", most))] : []),
    el("div", { className: "scroll", tabIndex: 0 }, table),
    el("h2", {}, t("attacksTitle")),
    el("p", {}, t("attacksIntro")),
    el("div", { className: "charts" }, ...board.attacks.map((kind) => chart(kind, systems))),
  );
}

function head(text, scope) {
  return el("th", { scope }, text);
}

function cell(rate) {
  if (!rate) return el("td", {}, "–", el("small", {}, t("none")));
  return el(
    "td",
    {},
    `${percent(rate.rate)}%`,
    el("small", {}, t("ofN", rate.hits, rate.total)),
    el("small", {}, t("range", percent(rate.low), percent(rate.high))),
  );
}

function chart(kind, systems) {
  const [name, meaning] = t("attacks")[kind];
  const bars = systems.map((s) => {
    const rate = s.broken[kind];
    const value = rate ? `${percent(rate.rate)}% (${t("ofN", rate.hits, rate.total)})` : t("none");
    const bar = el("div", { className: "bar" }, el("div", {}, el("span", {}, s.name), el("span", {}, value)));
    if (rate) {
      const fill = el("div", { className: "fill" });
      const range = el("div", { className: "range" });
      fill.style.width = `${rate.rate * 100}%`;
      range.style.left = `${rate.low * 100}%`;
      range.style.width = `${(rate.high - rate.low) * 100}%`;
      bar.title = `${s.name}: ${value}, ${t("range", percent(rate.low), percent(rate.high))}`;
      bar.append(el("div", { className: "track" }, fill, range));
    }
    return bar;
  });
  return el("div", {}, el("h3", {}, name), el("p", { className: "quiet" }, meaning), ...bars);
}

$("filter").addEventListener("change", drawBoard);

/* ---- Tabs and language ---- */

const tabs = [$("tab-verify"), $("tab-bench")];

function openTab(tab) {
  for (const other of tabs) {
    const on = other === tab;
    other.setAttribute("aria-selected", on);
    other.tabIndex = on ? 0 : -1;
    $(other.getAttribute("aria-controls")).hidden = !on;
  }
  history.replaceState(null, "", tab === tabs[1] ? "#bench" : "#");
  if (tab === tabs[1]) {
    api("/leaderboard").catch(() => "failed").then((data) => {
      board = data;
      drawBoard();
    });
  }
}

for (const tab of tabs) {
  tab.addEventListener("click", () => openTab(tab));
  tab.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    const other = tabs[1 - tabs.indexOf(tab)];
    openTab(other);
    other.focus();
  });
}

function setLanguage(lang) {
  ui = lang;
  localStorage.setItem("pramaan-ui", lang);
  document.documentElement.lang = lang;
  for (const button of document.querySelectorAll("[data-ui]")) {
    button.setAttribute("aria-pressed", button.dataset.ui === lang);
  }
  document.querySelector("[role=tablist]").setAttribute("aria-label", t("tabs"));
  translate(document);
  if (status) say(...status);
  cards.forEach(drawCard);
  drawBoard();
}

for (const button of document.querySelectorAll("[data-ui]")) {
  button.addEventListener("click", () => setLanguage(button.dataset.ui));
}

setLanguage(ui);
openTab(location.hash === "#bench" ? tabs[1] : tabs[0]);
api("/examples").then((data) => {
  examples = data.texts;
  $("made-up").hidden = !data.made_up;
  for (const lang of ["en", "hi"]) $(`example-${lang}`).hidden = !examples[lang];
}, () => say("failed"));
