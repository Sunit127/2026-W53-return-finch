const $ = (selector) => document.querySelector(selector);
const key = "return-finch";
if (location.hash) {
  sessionStorage.setItem(key, location.hash.slice(1));
  history.replaceState(null, "", location.pathname);
}

async function api(path, method = "GET", body) {
  const headers = {
    Authorization: "Bearer " + (sessionStorage.getItem(key) || ""),
  };
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch("/api/" + path, {
    method,
    headers,
    body: JSON.stringify(body),
  });
  const result = await res.json();
  if (!res.ok) throw Error(result.error);
  return result;
}

function escapeText(value) {
  const node = document.createElement("span");
  node.textContent = value;
  return node.innerHTML;
}

function report(error) {
  const out =
    document.querySelector("dialog[open] [role=alert]") || $("#error");
  out.textContent = error.message || "Check your local server and try again.";
}

function showDialog(id) {
  $(id + " [role=alert]").textContent = "";
  $(id).showModal();
}

document.querySelectorAll("[data-close]").forEach((button) => {
  button.onclick = () => button.closest("dialog").close();
});
const dialog = $("#editor");
const form = $("form");
const inputs = form.elements;
const stages = ["To return", "Awaiting refund", "Refunded"];
const tabs = ["All", ...stages];
const money = (cents) =>
  (cents / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });
const asDate = (day) => new Date(day + "T00:00:00Z");
const format = (day, options) =>
  asDate(day).toLocaleDateString("en-US", { timeZone: "UTC", ...options });
const today = () => {
  const d = new Date();
  return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};
const stage = (r) => (!r.sent ? 0 : r.received === null ? 1 : 2);
let selected = 0;
let editing;
let state;

function row(r) {
  const s = stage(r);
  const days = (asDate(r.deadline) - asDate(today())) / 86400000;
  const urgency =
    days < 0
      ? "Overdue"
      : days === 0
        ? "Due today"
        : days === 1
          ? "Due tomorrow"
          : "Due in " + days + " days";
  const status = [urgency, "Awaiting refund", "Refunded"][s];
  const detail = s === 0 ? "Due " + r.deadline : "Returned " + r.sent;
  const short = s === 2 && r.received < r.cents;
  const day = r.sent || r.deadline;
  return `<article class="row">
    <div class="tile ${!s && days <= 2 ? "urgent" : ""}" aria-hidden="true"><small>${format(day, { month: "short" })}</small>${day.slice(-2)}</div>
    <div class="details"><strong>${escapeText(r.item)}</strong>
    <div class="sub">${escapeText(r.shop)} · ${r.method} · ${detail}</div>
    ${r.note ? '<div class="sub">' + escapeText(r.note) + "</div>" : ""}</div>
    <div class="money"><strong>${money(r.received ?? r.cents)}</strong>
    <div class="sub ${!s && days <= 2 ? "urgent" : ""}">${status}${short ? " · " + money(r.cents - r.received) + " short" : ""}</div></div>
    <div class="actions"><button class="ghost" data-id="${r.id}" aria-label="Edit ${r.id}">Edit</button>
    ${s < 2 ? '<button data-next="yes" data-id="' + r.id + '">' + (s ? "Log refund" : "Mark returned") + "</button>" : ""}</div></article>`;
}

function render() {
  const { rows, pending, refunded, difference } = state;
  const open = rows.filter((r) => !r.sent);
  const due = open.filter(
    (r) => asDate(r.deadline) - asDate(today()) <= 7 * 86400000,
  ).length;
  $("#total").textContent =
    money(open.reduce((sum, r) => sum + r.cents, 0)) + " to return";
  $("#summary").innerHTML =
    `<span><b>${due}</b> due within 7 days or overdue</span><span><b>${money(pending)}</b> awaiting refund</span><span><b>${money(refunded)}</b> received</span>${difference ? "<span>" + money(difference) + " shortfall</span>" : ""}`;
  $("nav").innerHTML = tabs
    .map(
      (tab, i) =>
        `<button aria-pressed="${selected === i}" data-tab="${i}">${tab} · ${rows.filter((r) => !i || stage(r) === i - 1).length}</button>`,
    )
    .join("");
  $("#list").innerHTML =
    rows
      .filter((r) => !selected || stage(r) === selected - 1)
      .sort((a, b) => stage(a) - stage(b))
      .map(row)
      .join("") ||
    (rows.length
      ? '<div class="empty">No returns in this view.</div>'
      : '<div class="empty">Add a purchase to start tracking its deadline.<br><button id="sample">Try 5 sample returns</button></div>');
}

async function update(path, method, body) {
  $("#error").textContent = "";
  try {
    state = await api(path, method, body);
    dialog.close();
    if (method && method !== "DELETE") selected = 0;
    render();
  } catch (e) {
    report(e);
  }
}

function sync() {
  const s = inputs.stage.selectedIndex;
  $("#when").hidden = inputs.sent.disabled = !s;
  $("#actual").hidden = inputs.paid.disabled = s !== 2;
  if (s && !inputs.sent.value) inputs.sent.value = today();
  if (s === 2 && !inputs.paid.value) inputs.paid.value = inputs.amount.value;
}

function edit(r, next = false) {
  editing = r?.id;
  form.reset();
  $("#title").textContent = next
    ? r.sent
      ? "Log refund"
      : "Mark returned"
    : r
      ? "Edit return"
      : "New return";
  $("#remove").hidden = !r;
  if (r) {
    for (const name of ["item", "shop", "method", "deadline", "note", "sent"])
      inputs.namedItem(name).value = r[name] ?? "";
    inputs.amount.value = (r.cents / 100).toFixed(2);
    if (r.received !== null) inputs.paid.value = (r.received / 100).toFixed(2);
    inputs.stage.selectedIndex = stage(r) + Number(next);
  }
  inputs.sent.max = today();
  sync();
  showDialog("#editor");
}

inputs.stage.onchange = sync;
$("#add").onclick = () => edit();
$("nav").onclick = (e) => {
  if (e.target.dataset.tab === undefined) return;
  selected = Number(e.target.dataset.tab);
  render();
  $("nav button[aria-pressed=true]").focus();
};
$("#list").onclick = (e) => {
  if (e.target.id === "sample") update("sample", "POST", {});
  const { id, next } = e.target.dataset;
  if (id)
    edit(
      state.rows.find((r) => r.id === Number(id)),
      !!next,
    );
};
$("#remove").onclick = () => {
  if (confirm("Delete this return permanently?"))
    update("returns/" + editing, "DELETE");
};
form.onsubmit = (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  data.sent = data.sent || null;
  data.cents = Math.round(Number(data.amount) * 100);
  data.received = data.paid ? Math.round(Number(data.paid) * 100) : null;
  update(
    editing ? "returns/" + editing : "returns",
    editing ? "PUT" : "POST",
    data,
  );
};
update("returns");
