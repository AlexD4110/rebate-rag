"use strict";

// State, rendering and API calls. Eligibility is decided by the server, never here.
const STATE = { START: 0, FIND_FORM: 1, ASK_FORM: 2, FIND_RESULTS: 3, ASK_ANSWER: 4 };
const VERDICTS = {
  qualifies: "You qualify on income",
  may_qualify: "You may qualify",
  over_limit: "Your income is over the limit",
};
const STATUSES = { open: "Open", waitlist: "Waitlist", fully_reserved: "Fully reserved", closed: "Closed" };
const OUTSIDE = "Rebate RAG only covers homes with PG&E service for now, so there are no programs to show.";
const NO_MATCH = "No programs in our list match your home right now.";

const $ = (selector) => document.querySelector(selector);
const page = $(".page");
const form = $("#find-form");
const zip = $("#zip");
const utility = $("#utility");
const submit = form.querySelector("[type=submit]");
let utilityChosen = false;

async function api(path, body) {
  const options = body
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    : {};
  const response = await fetch(path, options);
  if (!response.ok) {
    throw Object.assign(new Error(`${path} returned ${response.status}`), { status: response.status });
  }
  return response.json();
}

function show(state, focus) {
  page.dataset.state = state;
  const dark = state === STATE.FIND_FORM || state === STATE.FIND_RESULTS;
  const light = state === STATE.ASK_FORM || state === STATE.ASK_ANSWER;
  for (const [panel, wide] of [[$(".panel-dark"), dark], [$(".panel-light"), light]]) {
    panel.classList.toggle("is-wide", wide);
    panel.querySelector(".cover").hidden = wide;
    // A Close button exists to users only while a panel is open.
    panel.querySelector(".close").hidden = !wide;
  }
  if (focus) focus.focus();
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function card(program) {
  const off = program.status === "fully_reserved" || program.status === "closed";
  const item = element("li", undefined, off ? "card is-off" : "card");
  const head = element("div", undefined, "card-head");
  head.append(element("h3", program.name), element("span", STATUSES[program.status], `badge badge-${program.status}`));
  item.append(head, element("p", program.summary), element("p", VERDICTS[program.verdict], "verdict"));
  for (const reason of program.reasons) item.append(element("p", reason));
  const foot = element("div", undefined, "card-foot");
  if (program.link.url.startsWith("https://")) {
    const link = element("a", program.link.label);
    link.href = program.link.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    foot.append(link);
  }
  foot.append(element("span", program.date_text));
  item.append(foot);
  return item;
}

function render(result) {
  const size = $("#size").value;
  const band = $("#band").selectedOptions[0].textContent;
  $("#summary").textContent = `${size} ${size === "1" ? "person" : "people"}, ${band}, ZIP ${zip.value}`;
  const message = !result.in_territory ? OUTSIDE : result.programs.length === 0 ? NO_MATCH : "";
  $("#notice").textContent = message;
  $("#notice").hidden = !message;
  $("#cards").replaceChildren(...result.programs.map(card));
}

function safeLink(url, label) {
  if (!url || !url.startsWith("https://")) return element("span", label);
  const link = element("a", label);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

// Model text is untrusted: it only ever reaches the page as text nodes.
function answerNodes(text, citations) {
  const known = new Set(citations.map((c) => String(c.n)));
  return text.split(/(\[\d+\])/).map((part) => {
    const match = /^\[(\d+)\]$/.exec(part);
    if (!match || !known.has(match[1])) return document.createTextNode(part);
    const link = element("a", part);
    link.href = `#source-${match[1]}`;
    return link;
  });
}

function renderAnswer(question, result) {
  $("#asked").textContent = question;
  $("#notices").replaceChildren(...result.notices.map((text) => element("li", text)));
  $("#answer").replaceChildren(...answerNodes(result.answer, result.citations));
  const official = $("#official");
  official.hidden = result.answerable || !result.official_url;
  official.replaceChildren(safeLink(result.official_url, "Go to the official program page"));
  $("#to-form").hidden = !result.use_form;
  $("#sources").hidden = result.citations.length === 0;
  $("#sources ol").replaceChildren(...result.citations.map((c) => {
    const item = element("li");
    item.id = `source-${c.n}`;
    const title = c.page ? `${c.title}, page ${c.page}` : c.title;
    item.append(`[${c.n}] `, safeLink(c.url, title), element("span", `${c.publisher}. ${c.date_text}`));
    return item;
  }));
}

async function ask(question) {
  const button = $("#ask-form [type=submit]");
  if (button.disabled) return;
  const missing = question.trim().length < 3;
  $("#question-error").hidden = !missing;
  if (missing) return $("#question").focus();
  $("#ask-form .form-error").hidden = true;
  button.disabled = true;
  button.textContent = $("#ask-status").textContent = "Finding an answer";
  try {
    const result = await api("/api/ask", { question, utility: utility.value });
    renderAnswer(question.trim(), result);
    if (Number(page.dataset.state) === STATE.ASK_FORM) show(STATE.ASK_ANSWER, $("#asked"));
  } catch (error) {
    console.error(error);
    const failed = $("#ask-form .form-error");
    failed.dataset.usual ??= failed.textContent;
    failed.textContent = error.status === 429
      ? "This demo has reached its question limit for now. Please try again later."
      : failed.dataset.usual;
    failed.hidden = false;
  } finally {
    button.disabled = false;
    button.textContent = "Get an answer";
    $("#ask-status").textContent = "";
  }
}

$("#ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  ask($("#question").value);
});
$("#again").addEventListener("click", () => show(STATE.ASK_FORM, $("#ask-form h2")));
$("#to-form").addEventListener("click", () => show(STATE.FIND_FORM, $(".panel-dark .view-form h2")));

function zipIsValid() {
  return /^\d{5}$/.test(zip.value);
}

function markZip(invalid) {
  $("#zip-error").hidden = !invalid;
  zip.setAttribute("aria-invalid", String(invalid));
}

utility.addEventListener("change", () => { utilityChosen = true; });

zip.addEventListener("input", async () => {
  if (!zipIsValid()) return;
  markZip(false);
  const asked = zip.value;
  try {
    const guess = (await api("/api/utility", { zip: asked })).utility;
    if (guess && !utilityChosen && zip.value === asked) utility.value = guess;
  } catch (error) {
    console.error(error); // Only a convenience; the visitor can pick the utility.
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  markZip(!zipIsValid());
  if (!zipIsValid()) return zip.focus();
  $("#find-form .form-error").hidden = true;
  submit.disabled = true;
  submit.textContent = $("#status").textContent = "Checking programs";
  try {
    const result = await api("/api/programs", {
      zip: zip.value,
      utility: utility.value,
      household_size: Number($("#size").value),
      income_band: $("#band").value,
    });
    render(result);
    // The visitor may have switched sides while waiting.
    if (Number(page.dataset.state) === STATE.FIND_FORM) show(STATE.FIND_RESULTS, $(".view-results h2"));
  } catch (error) {
    console.error(error);
    $("#find-form .form-error").hidden = false;
  } finally {
    submit.disabled = false;
    submit.textContent = "Show my programs";
    $("#status").textContent = "";
  }
});

for (const cover of document.querySelectorAll(".cover")) {
  cover.addEventListener("click", () => {
    const find = cover.dataset.open === "find";
    show(find ? STATE.FIND_FORM : STATE.ASK_FORM, cover.parentElement.querySelector(".view-form h2"));
  });
}
for (const close of document.querySelectorAll(".close")) {
  close.addEventListener("click", () => {
    const cover = close.parentElement.querySelector(".cover");
    show(STATE.START, null);
    cover.focus();
  });
}
$("#edit").addEventListener("click", () => show(STATE.FIND_FORM, $(".panel-dark .view-form h2")));

show(STATE.START, null);

api("/api/meta").then((meta) => {
  $("#band").replaceChildren(...meta.income_bands.map((band) => new Option(band.label, band.id)));
  const date = new Date(`${meta.last_refreshed}T00:00:00`);
  const long = date.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
  $("#refreshed").textContent = `Data last refreshed ${long}`;
  $("#samples ul").replaceChildren(...meta.sample_questions.map((question) => {
    const button = element("button", question, "link");
    button.type = "button";
    button.addEventListener("click", () => {
      $("#question").value = question;
      ask(question);
    });
    const item = element("li");
    item.append(button);
    return item;
  }));
  $("#samples").hidden = meta.sample_questions.length === 0;
}).catch((error) => {
  console.error(error);
  $("#find-form .form-error").hidden = false;
});
