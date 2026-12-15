"use strict";
// The PA-Packet app. Everything shown comes from the API; text is always added as text nodes, never as HTML.
// Buttons a role may not use are hidden, but the server checks every action itself.
// The API's own identifiers (record IDs and types, criterion keys, codes, file and run names) stay in links and
// requests; the page shows people's words for them.

const view = document.getElementById("view");
let ME = null;
let OPTIONS = null;
let pollTimer = null;
let PENDING_POLICY = null; // Claude's reading of pasted policy text, waiting for the editor

const LABEL = {
  met: "Met", not_met: "Not met", insufficient: "Insufficient",
  meets_criteria: "Meets criteria", does_not_meet: "Does not meet criteria", needs_more_information: "Needs more information",
  approved: "Approved", sent_back: "Sent back", in_review: "In review", not_reviewed: "Not reviewed", no_draft: "No draft yet",
  admin: "Admin", staff: "Staff", reviewer: "Reviewer", viewer: "Viewer",
  draft: "Draft", discarded: "Discarded", active: "Active", completed: "Completed", stopped: "Stopped",
  "in-progress": "In progress", "on-hold": "On hold", cancelled: "Cancelled", revoked: "Cancelled",
  "entered-in-error": "Removed", resolved: "Resolved", inactive: "Inactive", remission: "In remission",
  recurrence: "Came back", automatic: "Automatic", female: "Female", male: "Male", other: "Other", unknown: "Unknown",
};
const MEDICINE_STATUS = { active: "Still taking", completed: "Finished", stopped: "Stopped early" };
const ACTION = {
  login: "Signed in", login_failed: "Failed sign-in", logout: "Signed out", account_saved: "Account saved on the server",
  password_changed: "Changed own password", user_added: "Added a user", role_changed: "Changed a role",
  user_disabled: "Disabled a user", user_enabled: "Enabled a user", password_reset: "Reset a password",
  create_patient: "Created a patient", load_sample_patient: "Loaded a sample patient", add_record: "Added a record",
  edit_record: "Edited a record", remove_record: "Removed a record (entered in error)", create_request: "Created a request",
  open_case: "Opened a packet", open_packet: "Opened a packet", run_agent: "Asked Claude to draft",
  agent_finished: "Claude finished drafting", review_answer: "Reviewed an answer", approve_packet: "Approved a packet",
  send_back_packet: "Sent a packet back", print_packet: "Printed or saved the packet as PDF",
  export_packet: "Exported the packet as FHIR",
  save_policy_draft: "Saved a policy draft", approve_policy: "Approved a policy version", discard_policy: "Discarded a policy draft",
  policy_from_text: "Asked Claude to draft rules from policy text", label_test_case: "Labelled a test case",
  remove_test_case: "Removed a test case", eval_started: "Started an evaluation run", eval_stopped: "Stopped an evaluation run",
  eval_finished: "Evaluation run finished",
  two_step_on: "Turned on two-step sign-in", two_step_off: "Turned off two-step sign-in",
  two_step_required: "Required two-step sign-in", two_step_not_required: "Stopped requiring two-step sign-in",
  two_step_reset: "Reset two-step sign-in", backup_made: "Made a backup", backup_failed: "Backup failed",
  backup_restored: "Restored a backup", import_test_patient: "Copied a patient from a hospital test system",
};
// record kinds in words: [one, many, icon]
const TYPE = {
  Patient: ["Patient", "Patients", "user"],
  Condition: ["Diagnosis", "Diagnoses", "stethoscope"],
  Encounter: ["Visit", "Visits", "calendar"],
  MedicationRequest: ["Medicine", "Medicines", "pill"],
  Procedure: ["Therapy or procedure", "Therapies and procedures", "activity"],
  Observation: ["Measurement", "Vital signs and measurements", "gauge"],
  DocumentReference: ["Doctor's note", "Doctor's notes", "file-text"],
  ServiceRequest: ["Order", "Orders", "clipboard"],
  FamilyMemberHistory: ["Family history", "Family history", "users"],
};
const EVIDENCE_TYPES = ["Condition", "Encounter", "MedicationRequest", "Procedure", "Observation", "DocumentReference",
  "FamilyMemberHistory"];

// ---------- icons (Lucide-style line icons, 24px grid, drawn as SVG nodes) ----------

const ICONS = {
  "file-check": ["M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z", "M14 2v4a2 2 0 0 0 2 2h4", "m9 15 2 2 4-4"],
  "file-text": ["M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z", "M14 2v4a2 2 0 0 0 2 2h4", "M10 9H8", "M16 13H8", "M16 17H8"],
  users: ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "c:9,7,4", "M22 21v-2a4 4 0 0 0-3-3.87", "M16 3.13a4 4 0 0 1 0 7.75"],
  user: ["M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2", "c:12,7,4"],
  "user-plus": ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "c:9,7,4", "M19 8v6", "M22 11h-6"],
  book: ["M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z", "M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"],
  chart: ["M3 3v18h18", "M18 17V9", "M13 17V5", "M8 17v-3"],
  history: ["M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8", "M3 3v5h5", "M12 7v5l4 2"],
  shield: ["M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"],
  archive: ["r:2,3,20,5,1", "M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8", "M10 12h4"],
  "log-out": ["M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4", "m16 17 5-5-5-5", "M21 12H9"],
  menu: ["M4 6h16", "M4 12h16", "M4 18h16"],
  x: ["M18 6 6 18", "m6 6 12 12"],
  plus: ["M12 5v14", "M5 12h14"],
  search: ["c:11,11,8", "m21 21-4.3-4.3"],
  "chevron-left": ["m15 18-6-6 6-6"],
  "chevron-down": ["m6 9 6 6 6-6"],
  "arrow-right": ["M5 12h14", "m12 5 7 7-7 7"],
  printer: ["M6 9V2h12v7", "M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2", "r:6,14,12,8,1"],
  check: ["M20 6 9 17l-5-5"],
  "check-circle": ["c:12,12,10", "m9 12 2 2 4-4"],
  "x-circle": ["c:12,12,10", "m15 9-6 6", "m9 9 6 6"],
  help: ["c:12,12,10", "M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3", "M12 17h.01"],
  clock: ["c:12,12,10", "M12 6v6l4 2"],
  circle: ["c:12,12,9"],
  alert: ["m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3", "M12 9v4", "M12 17h.01"],
  info: ["c:12,12,10", "M12 16v-4", "M12 8h.01"],
  lock: ["r:3,11,18,11,2", "M7 11V7a5 5 0 0 1 10 0v4"],
  external: ["M15 3h6v6", "M10 14 21 3", "M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"],
  refresh: ["M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8", "M21 3v5h-5", "M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16", "M8 16H3v5"],
  calendar: ["r:3,4,18,18,2", "M16 2v4", "M8 2v4", "M3 10h18"],
  pill: ["m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z", "m8.5 8.5 7 7"],
  activity: ["M22 12h-4l-3 9L9 3l-3 9H2"],
  stethoscope: ["M4.8 2.3A.3.3 0 1 0 5 2H4a2 2 0 0 0-2 2v5a6 6 0 0 0 6 6 6 6 0 0 0 6-6V4a2 2 0 0 0-2-2h-1a.2.2 0 1 0 .3.3",
    "M8 15v1a6 6 0 0 0 6 6 6 6 0 0 0 6-6v-4", "c:20,10,2"],
  gauge: ["m12 14 4-4", "M3.34 19a10 10 0 1 1 17.32 0"],
  clipboard: ["r:8,2,8,4,1", "M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"],
  pencil: ["M21.17 6.81a1 1 0 0 0-3.99-3.99L3.84 16.17a2 2 0 0 0-.5.83l-1.32 4.35a.5.5 0 0 0 .62.62l4.35-1.32a2 2 0 0 0 .83-.5z"],
  trash: ["M3 6h18", "M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6", "M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"],
  download: ["M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4", "m7 10 5 5 5-5", "M12 15V3"],
  beaker: ["M4.5 3h15", "M6 3v16a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V3", "M6 14h12"],
  undo: ["M9 14 4 9l5-5", "M4 9h10.5a5.5 5.5 0 0 1 0 11H11"],
  key: ["m15.5 7.5 2.3 2.3a1 1 0 0 0 1.4 0l2.1-2.1a1 1 0 0 0 0-1.4L19 4", "m21 2-9.6 9.6", "c:7.5,15.5,5.5"],
  play: ["m6 3 14 9-14 9z"],
};

function icon(name, cls = "icon") {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2,
    "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false", class: cls })) svg.setAttribute(k, v);
  for (const part of ICONS[name] || ICONS.circle) {
    const [kind, nums] = part.startsWith("c:") ? ["circle", part.slice(2).split(",")] : part.startsWith("r:") ? ["rect", part.slice(2).split(",")] : ["path", null];
    const el = document.createElementNS(ns, kind);
    if (kind === "path") el.setAttribute("d", part);
    else if (kind === "circle") ["cx", "cy", "r"].forEach((k, i) => el.setAttribute(k, nums[i]));
    else ["x", "y", "width", "height", "rx"].forEach((k, i) => el.setAttribute(k, nums[i]));
    svg.append(el);
  }
  return svg;
}

// ---------- helpers ----------

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat(Infinity)) if (c != null && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
}
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "");
const nice = (s) => (s == null || s === "" ? "" : LABEL[s] || cap(String(s).replace(/[-_]+/g, " ")));
const title = (key) => cap(String(key || "").replace(/_+/g, " "));          // a criterion's short name
const svc = (s) => String(s || "").replace(/\s*\(CPT [^)]*\)\s*$/, "");      // service names without the billing code
const num = (n) => Number(n || 0).toLocaleString();
const plural = (n, one, many = `${one}s`) => `${num(n)} ${n === 1 ? one : many}`;
const CHIP_ICON = { met: "check", meets_criteria: "check-circle", approved: "check-circle", not_met: "x", does_not_meet: "x-circle",
  sent_back: "undo", insufficient: "help", needs_more_information: "help", in_review: "clock", running: "clock", not_reviewed: "circle" };
const chip = (value, text) => h("span", { class: `chip ${value || "none"}` },
  CHIP_ICON[value] ? icon(CHIP_ICON[value]) : null, text || nice(value) || "No answer");
const when = (iso) => (iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "");
const day = (iso) => (iso ? new Date(`${String(iso).slice(0, 10)}T00:00:00Z`).toLocaleDateString([], { dateStyle: "medium", timeZone: "UTC" }) : "");
const pct = (x) => (x == null ? "–" : `${Math.round(x * 1000) / 10}%`);
const can = (perm) => !!ME && ME.can.includes(perm);
// a new password, or two-step sign-in an admin requires, comes before anything else
const gated = () => ME.must_change || (ME.two_step_required && !ME.two_step);
// replaceChildren neither flattens arrays nor skips nulls
const show = (...nodes) => view.replaceChildren(...nodes.flat(Infinity).filter((n) => n != null && n !== false));
const facts = (pairs) => h("dl", { class: "facts" }, pairs.filter((p) => p && p[1] != null && p[1] !== "")
  .map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
const tile = (name, tone = "") => h("span", { class: `tile ${tone}` }, icon(name));
const btnIcon = (name, text, attrs = {}) => h(attrs.href ? "a" : "button", { type: attrs.href ? null : "button", ...attrs,
  class: `btn ${attrs.class || ""}`.trim() }, icon(name), text);
const busyLabel = (button, text) => button.replaceChildren(h("span", { class: "spinner", "aria-hidden": "true" }), text);
const modelName = (m) => {
  const parts = String(m || "").replace(/^claude-/, "").replace(/-\d{8}$/, "").split("-").filter(Boolean);
  return parts.length ? `Claude ${cap(parts.shift())}${parts.length ? ` ${parts.join(".")}` : ""}` : "Claude";
};
const runTitle = (name) => {
  const m = String(name).match(/^eval-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/);
  return m ? `Run of ${when(`${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:00`)}` : cap(String(name).replace(/[-_]+/g, " "));
};
const ago = (n) => (n == null ? null : n === 0 ? "the day of the request" : n > 0 ? `${plural(n, "day")} before the request`
  : `${plural(-n, "day")} after the request`);

// Record summaries in words. A summary's own fields are what Claude saw; only their names are translated.
const typeOf = (ref) => String(ref || "").split("/")[0];
const kindOf = (ref) => TYPE[typeOf(ref)]?.[0] || "Record";
const recTitle = (rec) => rec.name || rec.type || rec.relationship || kindOf(rec.id);
const DATE_KEYS = ["date", "onset", "start", "authored", "recorded"];
const recDateKey = (rec) => DATE_KEYS.find((k) => rec[k]);
const recLabel = (rec) => [recTitle(rec), day(rec[recDateKey(rec)])].filter(Boolean).join(", ");
const REF = /\b(Patient|Condition|Encounter|MedicationRequest|Procedure|Observation|DocumentReference|ServiceRequest|FamilyMemberHistory)\/[A-Za-z0-9.-]+(?: \(([^)]*)\))?/g;
// Text from the server or from Claude, with record IDs turned into what they are.
function clean(text, records = {}) {
  if (/cannot reach the FHIR server/i.test(text)) return "The patient record server was not answering.";
  return String(text ?? "").replace(REF, (m, type, inner) => {
    const rec = records[m.split(" ")[0]];
    if (rec && !rec.missing) return recLabel(rec);
    if (inner && inner !== "not found") return inner;
    const k = TYPE[type][0].toLowerCase();
    return `${/^[aeiou]/.test(k) ? "an" : "a"} ${k} record`;
  }).replace(/\d{4}-\d{2}-\d{2}/g, (m) => (Number.isNaN(Date.parse(m)) ? m : day(m)));
}

function recordFacts(rec) {
  const dated = (k, label) => (rec[k] ? [label, [day(rec[k]), ago(rec[`${k}_days_before_request`])].filter(Boolean).join(" · ")] : null);
  const reasons = (rec.reasons || []).map((r) => clean(r)).join("; ");
  switch (typeOf(rec.id)) {
    case "Condition": return [["Status", nice(rec.clinical_status)], dated("onset", "Started"), dated("abated", "Ended"), dated("recorded", "Recorded")];
    case "Encounter": return [["Kind", rec.type], dated("date", "Date"), ["How", rec.in_person ? "In person" : "Phone or video"], ["Reason", reasons]];
    case "MedicationRequest": return [["Status", MEDICINE_STATUS[rec.status] || nice(rec.status)], dated("authored", "Prescribed"),
      ["Dose", (rec.dosage || []).join("; ")], ["For", reasons]];
    case "Procedure": return [["Status", nice(rec.status)], dated("start", "Started"), dated("end", "Ended"), ["For", reasons]];
    case "Observation": return [["Value", rec.value], ["Parts", (rec.components || []).join("; ")], dated("date", "Measured")];
    case "DocumentReference": return [["Kind", rec.type], dated("date", "Date")];
    case "ServiceRequest": return [["Status", nice(rec.status)], dated("authored", "Ordered"), ["For", reasons]];
    case "FamilyMemberHistory": return [["Relative", rec.relationship], ["Conditions", (rec.conditions || []).join(", ")]];
    default: return [];
  }
}

// One piece of evidence: a record, opened in place.
function recordItem(rec) {
  if (rec.missing) {
    return h("div", { class: "evidence missing" }, icon("alert"),
      h("div", {}, h("strong", {}, `A cited ${kindOf(rec.id).toLowerCase()} record cannot be shown`), h("div", { class: "small" }, cap(rec.missing))));
  }
  const key = recDateKey(rec);
  return h("details", { class: "evidence" },
    h("summary", {}, h("span", { class: "tile" }, icon(TYPE[typeOf(rec.id)]?.[2] || "file-text")),
      h("span", { class: "evidence-main" }, h("strong", {}, recTitle(rec)),
        h("span", { class: "muted small" }, [kindOf(rec.id), key && day(rec[key]), key && ago(rec[`${key}_days_before_request`])].filter(Boolean).join(" · "))),
      icon("chevron-down", "icon chev")),
    h("div", { class: "evidence-body" }, facts(recordFacts(rec)),
      rec.preview && !rec.text ? h("p", { class: "muted small spaced" }, rec.preview) : null,
      rec.text ? h("p", { class: "note-text" }, rec.text) : null));
}

function notice(kind, heading, ...body) {
  const ic = { warn: "alert", error: "alert", info: "info", ok: "check-circle" }[kind];
  return h("div", { class: `alert ${kind}`, role: kind === "error" ? "alert" : null }, icon(ic),
    h("div", {}, heading ? h("strong", {}, heading) : null, body));
}

function emptyState(ic, heading, text, ...actions) {
  return h("div", { class: "card empty" }, tile(ic), h("h2", {}, heading), text ? h("p", {}, text) : null,
    actions.filter(Boolean).length ? h("div", { class: "toolbar" }, actions) : null);
}

function pageHead({ back, title: heading, sub, actions = [] }) {
  return h("div", { class: "page-head" },
    h("div", {}, back ? h("a", { class: "crumb", href: back[0] }, icon("chevron-left", "icon sm"), back[1]) : null,
      h("h1", { tabindex: -1 }, heading), sub ? h("div", { class: "sub" }, sub) : null),
    actions.filter(Boolean).length ? h("div", { class: "toolbar" }, actions) : null);
}

// A table that turns into labelled cards on small screens.
function tableCard(headers, rows, emptyText = "Nothing here yet.") {
  const tbody = h("tbody", {});
  const card = h("div", { class: "card table-card" }, h("table", {},
    h("thead", {}, h("tr", {}, headers.map((t) => h("th", { scope: "col" }, t)))), tbody));
  card.setRows = (list, empty = emptyText) => {
    tbody.replaceChildren(...list);
    for (const tr of list) [...tr.children].forEach((td, i) => td.setAttribute("data-label", headers[i] || ""));
    if (!list.length) tbody.append(h("tr", {}, h("td", { colspan: headers.length, class: "empty-cell" }, empty)));
  };
  card.setRows(rows || []);
  return card;
}
const rowLink = (href) => ({ class: "clickable", onclick: (e) => { if (!e.target.closest("a, button, select, input, label")) location.hash = href; } });

async function api(path, body) {
  let res;
  try {
    res = await fetch(path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("Cannot reach PA-Packet. Check your connection, then try again.");
  }
  if (res.status === 401) {
    location.href = "/login";
    throw new Error("Your session ended. Sign in again.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(clean(data.error) || "Something went wrong. Try again.");
  return data;
}

function toast(text, kind = "error") {
  const t = h("div", { class: `toast ${kind}`, role: kind === "error" ? "alert" : "status" },
    icon(kind === "error" ? "alert" : kind === "ok" ? "check-circle" : "info"), h("p", {}, text),
    h("button", { class: "icon-btn", type: "button", "aria-label": "Dismiss", onclick: () => leave() }, icon("x", "icon sm")));
  const leave = () => { t.classList.add("leaving"); setTimeout(() => t.remove(), 200); }; // leaves the way it came in
  document.getElementById("toasts").append(t);
  setTimeout(leave, kind === "error" ? 10000 : 5000);
}

function confirmDialog({ title: heading, text, ok = "Continue", danger = false }) {
  return new Promise((resolve) => {
    let yes = false;
    const dlg = h("dialog", { class: "dialog", "aria-labelledby": "cf-title", "aria-describedby": "cf-text" },
      h("h2", { id: "cf-title" }, heading), h("p", { id: "cf-text", class: "intro" }, text),
      h("div", { class: "dialog-actions" },
        h("button", { class: "btn", type: "button", onclick: () => dlg.close() }, "Cancel"),
        h("button", { class: `btn primary${danger ? " danger" : ""}`, type: "button", onclick: () => { yes = true; dlg.close(); } }, ok)));
    dlg.addEventListener("close", () => { dlg.remove(); resolve(yes); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

function describe(e, names = {}) {
  const d = e.detail || {};
  const note = d.note ? ` · “${d.note}”` : "";
  const of = (ref) => (names[ref] ? ` · ${names[ref]}` : "");
  switch (e.action) {
    case "review_answer":
      return `${title(d.criterion)}: ${LABEL[d.status]}` +
        (d.status !== d.claude_status ? ` (Claude said ${LABEL[d.claude_status] || "nothing"})` : "") + note;
    case "approve_packet": case "send_back_packet":
      return `Outcome: ${nice(d.outcome)}${note}` + (d.self_entered ? " · this person also entered this patient's chart" : "");
    case "agent_finished": return [d.error ? `Failed: ${clean(d.error)}` : `Draft: ${nice(d.decision)}`, runCost(d)].filter(Boolean).join(" · ");
    case "run_agent": return [modelName(d.model), d.pa_needed && `prior authorization ${PA_NEEDED[d.pa_needed] || d.pa_needed}${d.payer ? ` (${d.payer})` : ""}`,
      d.anyway && "drafted anyway"].filter(Boolean).join(" · ");
    case "create_request": return svc(d.name) + of(d.patient);
    case "add_record": case "edit_record": return `${kindOf(d.record)}: ${d.name || "unnamed"}${of(d.patient)}`;
    case "remove_record": return `${kindOf(d.record)}: ${svc(d.name) || "unnamed"}${of(d.patient)} · reason: “${d.reason}”`;
    case "create_patient": case "load_sample_patient": return names[d.patient] || "";
    case "import_test_patient":
      return `${names[d.patient] ? `${names[d.patient]} · ` : ""}from the ${String(d.source || "").replace(/\s+Patient\/\S+$/, "")} · ${plural(d.records, "record")}`;
    case "user_added": return `${d.user} as ${LABEL[d.role]}`;
    case "role_changed": return `${d.user}: ${LABEL[d.from]} to ${LABEL[d.to]}`;
    case "user_disabled": case "user_enabled": case "password_reset":
    case "two_step_required": case "two_step_not_required": case "two_step_reset": return d.user;
    case "backup_made": return `${plural(d.records, "record")}${d.by === "automatic" ? " · automatic" : ""}`;
    case "backup_failed": return clean(d.error);
    case "backup_restored": return `${plural(d.records, "record")} · what was there before was backed up first`;
    case "login_failed": return d.reason ? cap(d.reason) : "";
    case "save_policy_draft": case "approve_policy": case "discard_policy":
      return `${svc(d.service)} · version ${d.version}` + (d.self_approved ? " · the approver also wrote this version" : "");
    case "policy_from_text": return `${num(d.chars)} characters from “${d.source}” · ${d.quotes_found} of ${d.criteria} quotes found word for word`;
    case "label_test_case": return `${d.summary} · ` + Object.entries(d.labels || {}).map(([k, v]) => `${title(k)}: ${LABEL[v]}`).join(", ");
    case "eval_started": return `${plural(d.cases, "test case")} with ${modelName(d.model)}`;
    case "eval_finished": return d.error ? `Failed: ${clean(d.error)}` : `${num(d.scored)} scored · ` +
      (d.not_scored ? `${num(d.not_scored)} not scored · ` : "") +  // older runs left failures out of the score
      (d.failed || d.not_run ? `${num(d.failed)} failed and ${num(d.not_run)} not reached, counted wrong · ` : "") +
      `${pct(d.accuracy)} of answers right${d.stopped ? " · stopped early" : ""}`;
    default: return "";
  }
}

// A list of checkboxes, showing the suggested ones first; "Show all" reveals the rest with a filter.
function checklist(id, f, chosen) {
  const picked = new Set(chosen);
  const items = f.options.map(([v, label, kind], i) => {
    const cb = h("input", { type: "checkbox", id: `${id}-${i}`, value: v });
    cb.checked = picked.has(v);
    return { v, cb, text: `${label} ${kind || ""}`.toLowerCase(),
      row: h("label", { class: "check-row", for: cb.id }, cb, h("span", {}, label, kind ? h("span", { class: "kind" }, ` · ${kind}`) : null)) };
  });
  const suggested = new Set([...picked, ...(f.suggested || [])]);
  let all = !items.some((it) => suggested.has(it.v));
  const list = h("div", { class: "checklist", id, role: "group" });
  const filter = h("input", { type: "search", placeholder: "Filter records", "aria-label": "Filter records", autocomplete: "off",
    onkeydown: (e) => { if (e.key === "Enter") e.preventDefault(); } });
  const render = () => {
    const q = filter.value.trim().toLowerCase();
    list.replaceChildren(...items.filter((it) => (all || suggested.has(it.v) || it.cb.checked) && (!q || it.text.includes(q))).map((it) => it.row));
    if (!list.childNodes.length) list.append(h("p", { class: "muted small check-row" }, items.length ? "No records match." : "This chart has no records."));
  };
  const more = h("button", { class: "btn link small", type: "button", onclick: () => {
    all = true; more.hidden = true; filter.hidden = false; render(); filter.focus();
  } }, `Show all ${items.length} records`);
  more.hidden = all || items.length <= suggested.size;
  filter.hidden = !all || items.length < 8;
  filter.addEventListener("input", render);
  render();
  const box = h("div", { class: "stack-sm" }, filter, list, more);
  box.getValue = () => items.filter((it) => it.cb.checked).map((it) => it.v);
  return box;
}

// A modal form. fields: [{name, label, kind, options, required, help, default, showIf, step, suggested}]
function formDialog({ title: heading, intro, fields, values = {}, submit = "Save", busy, onSubmit, onChange, wide }) {
  const dlg = h("dialog", { class: `dialog${wide ? " wide" : ""}`, "aria-labelledby": "dlg-title" });
  const err = h("div", { class: "alert error", role: "alert", hidden: true });
  const inputs = {};
  const rows = {};
  for (const f of fields) {
    if (f.kind === "section") { rows[f.name] = h("h3", { class: "dialog-section" }, f.label); continue; }
    const id = `f-${f.name}`;
    const help = f.help ? h("div", { class: "help", id: `${id}-help` }, f.help) : null;
    let input;
    if (f.kind === "select") input = h("select", { id }, f.options.map(([v, l]) => h("option", { value: v }, l)));
    else if (f.kind === "textarea") input = h("textarea", { id, rows: 7 });
    else if (f.kind === "checkbox") input = h("input", { id, type: "checkbox" });
    else if (f.kind === "checklist") input = checklist(id, f, values[f.name] || []);
    else {
      input = h("input", { id, type: f.kind || "text", step: f.step, autocomplete: f.autocomplete || "off", inputmode: f.inputmode,
        max: f.kind === "date" ? OPTIONS?.today : null });
    }
    if (help && f.kind !== "checklist") input.setAttribute("aria-describedby", help.id);
    const v = values[f.name] ?? f.default;
    if (f.kind === "checkbox") input.checked = !!v; else if (v != null && f.kind !== "checklist") input.value = v;
    inputs[f.name] = input;
    rows[f.name] = f.kind === "checkbox" ? h("div", { class: "field check" }, input, h("label", { for: id }, f.label))
      : f.kind === "checklist" ? h("fieldset", { class: "field plain" }, h("legend", {}, f.label), help, input)
        : h("div", { class: "field" }, h("label", { for: id }, f.label, f.required ? null : h("span", { class: "optional" }, " (optional)")),
          input, help);
  }
  const current = () => Object.fromEntries(Object.entries(inputs).map(([k, el]) =>
    [k, el.getValue ? el.getValue() : el.type === "checkbox" ? el.checked : el.value]));
  const sync = () => { for (const f of fields) if (f.showIf) rows[f.name].hidden = !f.showIf(current()); };
  const save = h("button", { class: "btn primary", type: "submit" }, submit);
  const form = h("form", {
    onchange: (e) => { if (e.target.id?.startsWith("f-")) onChange?.(inputs, e.target.id.slice(2)); sync(); },
    onsubmit: async (e) => {
      e.preventDefault();
      save.disabled = true;
      busyLabel(save, busy || submit);
      err.hidden = true;
      try {
        await onSubmit(current());
        dlg.close();
      } catch (x) {
        err.replaceChildren(icon("alert"), h("div", {}, x.message));
        err.hidden = false;
        save.disabled = false;
        save.textContent = submit;
        err.scrollIntoView({ block: "nearest" });
      }
    },
  }, h("h2", { id: "dlg-title" }, heading), intro ? h("div", { class: "intro" }, intro) : null,
  fields.map((f) => rows[f.name]), err,
  h("div", { class: "dialog-actions" }, h("button", { class: "btn", type: "button", onclick: () => dlg.close() }, "Cancel"), save));
  sync();
  dlg.append(form);
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
  const first = inputs[fields.find((f) => f.kind !== "section")?.name];
  (first?.getValue ? first.querySelector("input") : first)?.focus();  // not a link in the intro
  return dlg;
}

function infoDialog(heading, ...body) {
  const dlg = h("dialog", { class: "dialog", "aria-labelledby": "info-title" },
    h("h2", { id: "info-title" }, heading), body,
    h("div", { class: "dialog-actions" }, h("button", { class: "btn primary", type: "button", onclick: () => dlg.close() }, "Done")));
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
}

const PA_NEEDED = { yes: "needed", no: "not needed", unknown: "unknown" };
// time, tokens and API-equivalent cost of one Claude run, from the agent_finished audit entry
const runCost = (d) => [d.wait_seconds != null && `waited ${Math.round(d.wait_seconds)} s`,
  d.run_seconds != null && `ran ${Math.round(d.run_seconds)} s`,
  d.input_tokens != null && `${num(d.input_tokens)} tokens in, ${num(d.output_tokens)} out`,
  d.cost_usd != null && `$${Number(d.cost_usd).toFixed(3)} at API prices`].filter(Boolean).join(" · ");
const draftChip = (p) => (p.queue ? chip("running", p.queue.state === "drafting" ? "Drafting" : "Waiting for Claude")
  : p.draft_error ? chip("does_not_meet", "Draft failed") : chip(p.draft_decision || "no_draft"));
const bar = (fraction, label) => {
  const fill = h("span", {});
  fill.style.width = `${Math.round((fraction || 0) * 100)}%`;
  return h("div", { class: "bar", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100,
    "aria-valuenow": Math.round((fraction || 0) * 100), "aria-label": label || null }, fill);
};
const born = (p) => [nice(p.gender), p.birth_date && `born ${day(p.birth_date)}`].filter(Boolean).join(" · ");

// ---------- packets ----------

async function showPackets() {
  const { packets } = await api("/api/packets");
  document.title = "Packets · PA-Packet";
  const count = (...s) => packets.filter((p) => s.includes(p.status)).length;
  const stat = (label, n, ic, tone) => h("div", { class: "card stat" }, tile(ic, tone),
    h("div", {}, h("div", { class: "n" }, n), h("div", { class: "label" }, label)));
  const newRequest = can("edit_chart") ? btnIcon("plus", "New request", { href: "#/patients", class: "primary" }) : null;
  if (!packets.length) {
    return show(pageHead({ title: "Prior-authorization packets", actions: [newRequest] }),
      emptyState("file-check", "No packets yet", "A packet starts as a request on a patient's chart. Open a patient and create a request.",
        newRequest));
  }
  const search = h("input", { type: "search", placeholder: "Search by patient name", "aria-label": "Search by patient name" });
  const select = (label, options) => h("select", { "aria-label": label }, options.map(([v, l]) => h("option", { value: v }, l)));
  const status = select("Review status", [["", "All review states"], ["no_draft", "No draft yet"], ["not_reviewed", "Not reviewed"],
    ["in_review", "In review"], ["approved", "Approved"], ["sent_back", "Sent back"]]);
  const kind = select("Kind", [["", "All packets"], ["new", "Not test cases"], ["test", "Test cases"]]);
  const service = select("Service", [["", "All services"], ...OPTIONS.services.map(([v, l]) => [v, svc(l)])]);
  const table = tableCard(["Patient", "Service", "Requested", "Claude's draft", "Citation check", "Review"]);
  const render = () => {
    const q = search.value.trim().toLowerCase();
    const rows = packets.filter((p) => (!status.value || p.status === status.value)
      && (!kind.value || (kind.value === "test") === p.test_case) && (!service.value || p.cpt === service.value)
      && (!q || (p.patient.name || "").toLowerCase().includes(q)));
    table.setRows(rows.map((p) => {
      const href = `#/packet/${p.id}`;
      return h("tr", rowLink(href),
        h("td", {}, h("a", { href, class: "row-title" }, p.patient.name && p.patient.name !== "?" ? p.patient.name : "Unknown patient"),
          h("span", { class: "sub" }, born(p.patient), p.test_case ? h("span", { class: "chip none xs" }, icon("beaker"), "Test case") : null)),
        h("td", {}, svc(p.service)),
        h("td", { class: "num" }, day(p.date)),
        h("td", {}, draftChip(p)),
        h("td", {}, !p.draft_decision ? h("span", { class: "muted" }, "Not drafted") : p.citation_problems
          ? chip("not_met", plural(p.citation_problems, "problem")) : chip("met", "All verified")),
        h("td", {}, chip(p.status)));
    }), "No packets match your search and filters.");
  };
  for (const el of [search, status, kind, service]) el.addEventListener("input", render);
  render();
  show(
    pageHead({ title: "Prior-authorization packets", sub: `${plural(packets.length, "packet")}. Create new ones from a patient's chart.`,
      actions: [newRequest] }),
    h("div", { class: "stats" },
      stat("Drafted by Claude", `${packets.length - count("no_draft")} of ${packets.length}`, "file-check"),
      stat("Waiting for review", count("not_reviewed", "in_review"), "clock", "warn"),
      stat("Approved", count("approved"), "check-circle", "ok"), stat("Sent back", count("sent_back"), "undo", "no")),
    h("div", { class: "filters", role: "search" }, h("div", { class: "input-icon" }, icon("search"), search), service, status, kind),
    table);
}

// ---------- one packet ----------

const list = (items) => h("ul", { class: "plain-list" }, items.map((i) => h("li", {}, i)));
const ruleRows = (c) => [
  c.counts ? ["What counts", c.counts] : null,
  c.red_flags ? ["Red flags", list(c.red_flags)] : null,
  c.findings ? ["Findings that count", list(c.findings)] : null,
  ["Met", c.met], ["Not met", c.not_met], ["Insufficient", c.insufficient],
  c.source_quote ? ["From the source", `“${c.source_quote}”`] : null].filter(Boolean);
const ruleList = (c) => h("dl", { class: "rule-list" }, ruleRows(c).map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));

function rulesDetail(c) {
  return h("details", { class: "more" }, h("summary", {}, icon("book", "icon sm"), "What the policy counts as met, not met or insufficient"),
    ruleList(c));
}

function reviewBlock(c, answer, reviewed, ctx) {
  const box = h("div", { class: "review" });
  const summary = () => h("div", { class: "reviewed" }, icon("check-circle"),
    h("strong", {}, reviewed.status === answer.status ? "Confirmed" : "Changed to"), chip(reviewed.status),
    h("span", { class: "muted small" }, `by ${reviewed.by} · ${when(reviewed.at)}`),
    reviewed.note ? h("span", { class: "small" }, `“${reviewed.note}”`) : null,
    ctx.locked ? null : h("button", { class: "btn link small", type: "button", onclick: showForm }, "Change"));
  function showForm() {
    const current = reviewed?.status ?? answer.status;
    const note = h("textarea", { id: `note-${c.id}`, rows: 3, placeholder: "Required if you change Claude's answer." });
    note.value = reviewed?.note || "";
    const err = h("div", { class: "alert error", role: "alert", hidden: true });
    const save = h("button", { class: "btn primary", type: "submit" }, "Confirm");
    const label = () => (form.querySelector("input:checked")?.value === answer.status ? "Confirm Claude's answer" : "Save my answer");
    const form = h("form", {
      onchange: () => { save.textContent = label(); },
      onsubmit: async (e) => {
        e.preventDefault();
        const status = form.querySelector("input:checked")?.value;
        save.disabled = true;
        busyLabel(save, "Saving");
        try {
          await api(`/api/packets/${ctx.id}/review`, { draft: ctx.draft.id, criterion: c.id, status, note: note.value });
          await showPacket(ctx.id);
        } catch (x) { err.replaceChildren(icon("alert"), h("div", {}, x.message)); err.hidden = false; save.disabled = false; save.textContent = label(); }
      },
    },
    h("fieldset", { class: "plain" }, h("legend", {}, "Your answer"),
      h("div", { class: "seg" }, [["met", "check"], ["not_met", "x"], ["insufficient", "help"]].map(([s, ic]) => h("label", {},
        h("input", { type: "radio", name: `status-${c.id}`, value: s, checked: current === s }), icon(ic, "icon sm"), h("span", {}, LABEL[s]))))),
    h("div", { class: "field" }, h("label", { for: note.id }, "Note", h("span", { class: "optional" }, " (needed when you change the answer)")), note),
    err,
    h("div", { class: "toolbar" }, save,
      reviewed ? h("button", { class: "btn", type: "button", onclick: () => box.replaceChildren(summary()) }, "Cancel") : null));
    save.textContent = label();
    box.replaceChildren(form);
  }
  if (reviewed) box.append(summary());
  else if (!ctx.locked) showForm();
  return box;
}

function criterionCard(c, i, ctx) {
  const answer = ctx.draft.answers[c.id] || { status: null, citations: [], reason: "", problems: ["Claude gave no answer"] };
  const reviewed = ctx.review.answers[c.id];
  return h("section", { class: "card criterion", "aria-labelledby": `q-${c.id}` },
    h("div", { class: "criterion-head" },
      h("div", {}, h("span", { class: "eyebrow" }, `${i + 1} · ${title(c.id)}`), h("h2", { id: `q-${c.id}` }, c.question)),
      reviewed ? chip(reviewed.status) : chip("not_reviewed", "To review")),
    h("div", { class: "claude" },
      h("div", { class: "claude-head" }, h("span", { class: "who" }, "Claude's answer"), chip(answer.status)),
      answer.reason ? h("p", {}, ctx.clean(answer.reason)) : null,
      answer.problems.length ? notice("warn", "Citation check failed", `${answer.problems.map(ctx.clean).join("; ")}. ` +
        "This answer counts as insufficient until you review it.") : null,
      h("p", { class: "evidence-label" }, answer.citations.length ? `Evidence · ${plural(answer.citations.length, "record")}` : "No records cited"),
      answer.citations.map((ref) => recordItem(ctx.records[ref] || { id: ref, missing: "it was not loaded" }))),
    rulesDetail(c),
    can("review") ? reviewBlock(c, answer, reviewed, ctx) : null);
}

function decisionSection(ctx) {
  const dec = ctx.review.decision;
  if (dec) {
    const approved = dec.action === "approve_packet";
    return h("section", { class: "card", "aria-labelledby": "decide-h" }, h("h2", { id: "decide-h" }, "Decision"),
      notice(approved ? "ok" : "error", `${approved ? "Approved" : "Sent back"} by ${dec.by} · ${when(dec.at)}`,
        h("div", { class: "chips spaced" }, chip(dec.outcome)), dec.note ? h("p", { class: "spaced" }, `“${dec.note}”`) : null),
      approved ? h("p", { class: "muted small" }, "This demo does not send anything to an insurer.") : null);
  }
  if (!can("review")) {
    return h("section", { class: "card" }, h("h2", {}, "Decision"), h("p", { class: "muted" }, "Not decided yet. Your role can read packets but not review them."));
  }
  const total = Object.keys(ctx.draft.answers).length;
  const done = Object.keys(ctx.review.answers).length;
  const ready = total > 0 && done === total;
  const note = h("textarea", { id: "decision-note", rows: 3, placeholder: "Required when sending back." });
  const err = h("div", { class: "alert error", role: "alert", hidden: true });
  const act = async (action, button) => {
    const approve = action === "approve_packet";
    const ok = await confirmDialog(approve
      ? { title: "Approve this packet?", text: "It is marked ready to submit and can no longer be changed. Nothing is sent to an insurer.", ok: "Approve packet" }
      : { title: "Send this packet back?", text: "It is marked as sent back with your note and can no longer be changed.", ok: "Send back", danger: true });
    if (!ok) return;
    button.disabled = true;
    try {
      await api(`/api/packets/${ctx.id}/decision`, { draft: ctx.draft.id, action, note: note.value });
      toast(approve ? "Packet approved." : "Packet sent back.", "ok");
      await showPacket(ctx.id);
    } catch (x) { err.replaceChildren(icon("alert"), h("div", {}, x.message)); err.hidden = false; button.disabled = false; }
  };
  return h("section", { class: "card", "aria-labelledby": "decide-h" },
    h("h2", { id: "decide-h" }, "Decision"),
    h("div", { class: "progress" }, h("span", { class: "num" }, `${done} of ${total} answers reviewed`), bar(total ? done / total : 0, "Answers reviewed")),
    ready ? h("p", {}, "Outcome of your reviewed answers: ", chip(ctx.review.outcome))
      : h("p", { class: "muted" }, "Review every answer to decide."),
    h("div", { class: "field" }, h("label", { for: "decision-note" }, "Note for the record"), note), err,
    h("div", { class: "decision-actions" },
      btnIcon("check", "Approve packet", { class: "primary", disabled: !ready || ctx.stale, onclick: (e) => act("approve_packet", e.currentTarget) }),
      btnIcon("undo", "Send back", { class: "danger", disabled: !ready, onclick: (e) => act("send_back_packet", e.currentTarget) })),
    h("p", { class: "muted small spaced" }, "Approving marks the packet ready to submit. Nothing is sent anywhere."));
}

function draftButton(d, primary) {
  if (!can("draft") || d.removed) return null;
  const notNeeded = d.coverage?.pa_needed === "no";
  const label = d.queue ? (d.queue.state === "drafting" ? "Drafting" : "Waiting for Claude") : notNeeded ? "Draft anyway" : d.draft ? "Ask Claude to redraft" : "Ask Claude to draft";
  return btnIcon(d.draft ? "refresh" : "play", label, {
    class: primary && !notNeeded ? "primary" : "small", disabled: !!d.queue,
    onclick: async (e) => {
      const button = e.currentTarget;
      const ok = await confirmDialog({ title: notNeeded ? "Draft a packet that is not needed?" : d.draft ? "Ask Claude to redraft?" : "Ask Claude to draft?", ok: "Ask Claude",
        text: (notNeeded ? `The coverage check says no prior authorization is needed: ${d.coverage.why} Draft only if you know the insurer needs one. ` : "") +
          "Claude drafts this packet on your Claude plan: about half a minute once it starts. Reviews of an older draft stay in the activity log." });
      if (!ok) return;
      button.disabled = true;
      try { await api(`/api/packets/${d.id}/run`, notNeeded ? { anyway: true } : {}); await showPacket(d.id); } catch (x) { toast(x.message); button.disabled = false; }
    },
  });
}

function recordsBrowser(id) {
  const type = h("select", { "aria-label": "Kind of record" }, [...EVIDENCE_TYPES, "ServiceRequest"].map((t) => h("option", { value: t }, TYPE[t][1])));
  const contains = h("input", { type: "search", placeholder: "Contains, for example back or temperature", "aria-label": "Contains" });
  const out = h("div", { "aria-live": "polite" });
  const load = async (e) => {
    e?.preventDefault();
    out.replaceChildren(h("p", { class: "muted small toolbar" }, h("span", { class: "spinner" }), "Loading records"));
    try {
      const r = await api(`/api/packets/${id}/records?type=${encodeURIComponent(type.value)}&contains=${encodeURIComponent(contains.value)}`);
      out.replaceChildren(h("p", { class: "muted small spaced" }, `${plural(r.total, "record")}, newest first${r.truncated ? ". Only the newest 200 are shown: narrow the search." : ""}`),
        ...r.records.map((rec) => {
          const el = recordItem(rec);
          if (typeOf(rec.id) === "DocumentReference") {
            el.addEventListener("toggle", async () => {
              if (!el.open || el.dataset.loaded) return;
              el.dataset.loaded = "1";
              const body = el.querySelector(".evidence-body");
              try {
                const n = await api(`/api/packets/${id}/note?id=${encodeURIComponent(rec.id)}`);
                body.append(h("p", { class: "note-text" }, n.text));
              } catch (x) { body.append(notice("error", null, x.message)); }
            });
          }
          return el;
        }));
    } catch (x) { out.replaceChildren(notice("error", null, x.message)); }
  };
  return h("details", { class: "card records-browser spaced", ontoggle: (e) => { if (e.currentTarget.open && !out.childNodes.length) load(); } },
    h("summary", {}, tile("search"), h("span", { class: "evidence-main" }, h("strong", {}, "All records Claude could see"),
      h("span", { class: "muted small" }, "Check any answer yourself")), icon("chevron-down", "icon chev")),
    h("form", { class: "filters", onsubmit: load }, type, h("div", { class: "input-icon" }, icon("search"), contains),
      h("button", { class: "btn", type: "submit" }, "Show")), out);
}

function testCaseCard(d) {
  const tc = d.test_case;
  const crit = d.policy.criteria;
  const policyMoved = d.policy.version !== d.current_policy_version;
  const labelOf = (ref) => (d.records[ref] && !d.records[ref].missing ? recLabel(d.records[ref]) : clean(ref));
  const label = async (e) => {
    const button = e.currentTarget;
    const original = [...button.childNodes];
    button.disabled = true;
    busyLabel(button, "Loading the chart");
    try {
      const found = (await Promise.all(EVIDENCE_TYPES.map((t) => api(`/api/packets/${d.id}/records?type=${t}`)))).flatMap((r) => r.records);
      const options = found.map((rec) => [rec.id, recLabel(rec), kindOf(rec.id)]);
      const known = new Set(options.map(([v]) => v));
      for (const c of crit) {
        for (const ref of tc?.expected[c.id]?.citations || []) if (!known.has(ref)) { known.add(ref); options.push([ref, labelOf(ref), "no longer on the chart"]); }
      }
      formDialog({
        title: tc ? "Change the test-case labels" : "Make this packet a test case", wide: true,
        intro: "Give the correct answer to each question and the records that show it. The evaluation scores Claude against these labels. The patient's chart is locked while the test case exists.",
        fields: [{ name: "summary", label: "What this case tests (one line)", required: true },
          ...crit.flatMap((c, i) => [
            { name: `${c.id}__head`, kind: "section", label: `${i + 1}. ${c.question}` },
            { name: `${c.id}__status`, label: ["Correct answer", h("span", { class: "visually-hidden" }, ` to question ${i + 1}`)], kind: "select", required: true,
              options: [["", "Choose"], ["met", "Met"], ["not_met", "Not met"], ["insufficient", "Insufficient"]] },
            { name: `${c.id}__cites`, label: ["Records that show it", h("span", { class: "visually-hidden" }, ` for question ${i + 1}`)], kind: "checklist",
              options, suggested: d.draft?.answers?.[c.id]?.citations || [], help: "Needed when the answer is met or not met. Claude's citations are listed first." }])],
        values: Object.fromEntries([["summary", tc?.summary || ""], ...crit.flatMap((c) => [
          [`${c.id}__status`, tc?.expected[c.id]?.status || d.review.answers[c.id]?.status || ""],
          [`${c.id}__cites`, tc?.expected[c.id]?.citations || d.draft?.answers?.[c.id]?.citations || []]])]),
        submit: tc ? "Save labels" : "Make test case",
        onSubmit: async (v) => {
          await api(`/api/packets/${d.id}/test-case`, { summary: v.summary, expected: Object.fromEntries(crit.map((c) =>
            [c.id, { status: v[`${c.id}__status`], citations: v[`${c.id}__cites`] }])) });
          toast("Test-case labels saved.", "ok");
          await showPacket(d.id);
        },
      });
    } catch (x) { toast(x.message); }
    button.disabled = false;
    button.replaceChildren(...original);
  };
  const remove = async () => {
    if (!await confirmDialog({ title: "Remove this test case?", ok: "Remove test case", danger: true,
      text: "Its labels stay in the activity log and the patient's chart is unlocked." })) return;
    try { await api(`/api/packets/${d.id}/test-case/remove`, {}); await showPacket(d.id); } catch (x) { toast(x.message); }
  };
  const canLabel = can("review") && !d.removed && (!tc || tc.source === "app");
  return h("section", { class: "card" }, h("h2", {}, "Test case"),
    tc ? [h("p", { class: "small" }, tc.summary),
      h("ul", { class: "label-list" }, crit.map((c) => {
        const cites = tc.expected[c.id]?.citations || [];
        return h("li", {}, h("div", { class: "label-line" }, h("span", {}, title(c.id)), chip(tc.expected[c.id]?.status)),
          cites.length ? h("div", { class: "muted small" }, cites.map(labelOf).join("; ")) : null);
      })),
      h("p", { class: "muted small" }, tc.source === "app" ? `Labelled by ${tc.labeled_by} · ${when(tc.labeled_at)}` : "A built-in test case. It cannot be changed here.")]
      : h("p", { class: "muted small" }, "Not a test case. A test case lets the evaluation score Claude on this packet."),
    canLabel && policyMoved ? h("p", { class: "muted small" }, "Ask Claude to redraft under the current policy before labelling.") : null,
    canLabel && !policyMoved ? h("div", { class: "toolbar spaced" },
      btnIcon("beaker", tc ? "Change labels" : "Make this a test case", { class: "small", onclick: label }),
      tc ? btnIcon("trash", "Remove", { class: "small danger", onclick: remove }) : null) : null);
}

function packetSide(d) {
  const counts = Object.entries(d.request.record_counts || {}).filter(([t, n]) => n && t !== "ServiceRequest")
    .map(([t, n]) => `${num(n)} ${(n === 1 ? TYPE[t]?.[0] : TYPE[t]?.[1])?.toLowerCase() || "records"}`).join(", ");
  const draft = d.draft;
  const names = { [d.patient.ref]: d.patient.name };
  return h("aside", { class: "side", "aria-label": "About this packet" },
    h("section", { class: "card" }, h("h2", {}, "Patient and request"), facts([
      ["Patient", d.patient.name], ["Sex", nice(d.patient.gender)], ["Born", day(d.patient.birth_date)],
      ["Service", svc(d.request.name)], ["Requested", day(d.request.authored)], ["Order", nice(d.request.status)], ["On the chart", counts]]),
    h("a", { href: `#/patient/${d.patient.id}`, class: "side-link" }, "Open the patient's chart", icon("arrow-right", "icon sm"))),
    coverageCard(d),
    h("section", { class: "card" }, h("h2", {}, "Coverage policy"), facts([["Service", svc(d.policy.service)],
      ["Version", d.policy.version === d.current_policy_version ? `Version ${d.policy.version} (in force)`
        : `Version ${d.policy.version}. Version ${d.current_policy_version} is now in force.`]]),
    h("a", { href: `#/policy/${d.policy.cpt}/${d.policy.version}`, class: "side-link" }, "Read the rules", icon("arrow-right", "icon sm"))),
    testCaseCard(d),
    h("section", { class: "card" }, h("h2", {}, "Claude's draft"),
      draft && !draft.error ? facts([["By", modelName(draft.model)], ["Created", when(draft.created)],
        ["Took", draft.seconds != null ? `${Math.round(draft.seconds)} seconds${draft.turns ? `, ${plural(draft.turns, "step")}` : ""}` : null],
        ["Tokens", draft.usage ? `${num(draft.usage.input_tokens)} in, ${num(draft.usage.output_tokens)} out` : null],
        ["Cost", draft.usage?.cost_usd != null ? `$${Number(draft.usage.cost_usd).toFixed(3)} at API prices (your plan is not billed per packet)` : null]])
        : h("p", { class: "muted small" }, "No usable draft yet."),
      h("div", { class: "spaced" }, draftButton(d))),
    h("section", { class: "card" }, h("h2", {}, "Activity"),
      d.audit.length ? h("ol", { class: "timeline" }, d.audit.map((e) => h("li", {},
        h("strong", {}, ACTION[e.action] || nice(e.action)), h("span", { class: "muted" }, `${e.username || "System"} · ${when(e.at)}`),
        describe(e, names) ? h("div", {}, describe(e, names)) : null)))
        : h("p", { class: "muted small" }, "Nothing yet.")));
}

// The CRD-style check: does the patient's insurer need prior authorization for this order?
function coverageCard(d) {
  const c = d.coverage;
  if (!c) return null;
  return h("section", { class: "card" }, h("h2", {}, "Prior authorization"), facts([
    ["Needed", cap(PA_NEEDED[c.pa_needed])], ["Insurer", c.payer ? `${c.payer} (newest claim, ${day(c.claim_date)})` : "None on file"],
    ["Reviewed by", c.reviewed_by], ["Rule", c.source]]),
  h("p", { class: "small muted spaced" }, c.why),
  h("a", { href: `/api/packets/${encodeURIComponent(d.id)}/coverage-check`, download: `coverage-check-${d.id}.json`, class: "side-link" },
    "Download the CRD reply (CDS Hooks)", icon("download", "icon sm")));
}

async function showPacket(id, opened = false) {
  clearTimeout(pollTimer);
  const d = await api(`/api/packets/${encodeURIComponent(id)}${opened ? "?opened=1" : ""}`);
  if (location.hash !== `#/packet/${id}`) return;
  const patient = d.patient.name || "Unnamed patient";
  document.title = `${patient} · ${svc(d.request.name)} · PA-Packet`;
  const ctx = { id, draft: d.draft, review: d.review, records: d.records, stale: d.stale,
    locked: !!d.review.decision || d.removed, clean: (t) => clean(t, d.records) };
  const main = h("div", {});
  if (d.removed) main.append(notice("error", "This request was removed from the chart", "It was marked as entered in error."));
  if (d.queue) {
    main.append(h("div", { class: "alert info", role: "status" }, h("span", { class: "spinner" }),
      h("div", {}, d.queue.state === "drafting" ? "Claude is drafting this packet. This page updates by itself."
        : `Waiting for Claude: ${plural(d.queue.ahead, "packet")} ahead. This page updates by itself.`)));
  }
  if (d.stale && !d.review.decision) main.append(notice("warn", clean(d.stale), "Ask Claude to redraft before approving."));
  if (d.coverage?.pa_needed === "no" && !d.draft) main.append(notice("info", "No prior authorization needed", d.coverage.why));
  if (!d.draft) {
    main.append(emptyState("file-text", "Claude has not drafted this packet yet",
      "Claude reads the chart, answers every question in the coverage policy and cites the records behind each answer.", draftButton(d, true)));
  } else if (d.draft.error) {
    main.append(h("div", { class: "card" }, notice("error", "Claude's draft failed", clean(d.draft.error)),
      d.draft.reply ? h("details", { class: "more" }, h("summary", {}, "Show Claude's reply"), h("p", { class: "note-text" }, clean(d.draft.reply))) : null,
      h("div", { class: "spaced" }, draftButton(d, true))));
  } else {
    main.append(...d.policy.criteria.map((c, i) => criterionCard(c, i, ctx)), decisionSection(ctx));
  }
  main.append(recordsBrowser(id));
  show(
    pageHead({ back: ["#/", "Packets"], title: patient,
      sub: [h("span", {}, `${svc(d.request.name)} · requested ${day(d.request.request_date)}`),
        d.draft?.decision ? h("span", { class: "toolbar" }, h("span", { class: "small" }, "Claude's draft:"), chip(d.draft.decision)) : null,
        d.test_case ? h("span", { class: "chip none" }, icon("beaker"), "Test case") : null],
      actions: [d.draft?.answers ? btnIcon("download", "Export as FHIR", { href: `/api/packets/${encodeURIComponent(id)}/questionnaire-response`,
        download: `packet-${id}.json`, title: "A FHIR QuestionnaireResponse (Da Vinci DTR shape), for a payer or EHR" }) : null,
      btnIcon("printer", "Print or save as PDF", { href: `#/print/${id}` })] }),
    h("div", { class: "case-layout" }, main, packetSide(d)));
  if (d.queue) pollTimer = setTimeout(() => showPacket(id).catch(() => {}), 4000);
}

// ---------- patients ----------

const KIND = { "test case": ["lock", "Test case, locked"], sample: ["users", "Sample patient"], "test system": ["download", "Hospital test system"],
  "created in app": ["pencil", "Entered here"], other: ["user", "Other"] };
const kindChip = (kind) => h("span", { class: "chip none" }, icon(KIND[kind]?.[0] || "user"), KIND[kind]?.[1] || nice(kind));

async function showPatients() {
  document.title = "Patients · PA-Packet";
  const search = h("input", { type: "search", placeholder: "Search by name", "aria-label": "Search by name" });
  const table = tableCard(["Name", "Sex", "Born", "Source"]);
  const load = async (e) => {
    e?.preventDefault();
    table.setRows([h("tr", {}, h("td", { colspan: 4, class: "empty-cell" }, h("span", { class: "toolbar" }, h("span", { class: "spinner" }), "Searching")))]);
    try {
      const { patients } = await api(`/api/patients?q=${encodeURIComponent(search.value)}`);
      table.setRows(patients.map((p) => h("tr", rowLink(`#/patient/${p.id}`),
        h("td", {}, h("a", { href: `#/patient/${p.id}`, class: "row-title" }, p.name || "Unnamed patient")), h("td", {}, nice(p.gender)),
        h("td", { class: "num" }, day(p.birth_date)), h("td", {}, kindChip(p.kind)))),
      search.value ? "No patients match that name." : "No patients yet. Add a sample patient or create one.");
    } catch (x) { table.setRows([], x.message); }
  };
  const newPatient = () => formDialog({
    title: "New patient", submit: "Create patient",
    intro: "A made-up person for testing. Never enter a real person's information.",
    fields: [
      { name: "given", label: "First name", required: true, autocomplete: "off" },
      { name: "family", label: "Last name", required: true },
      { name: "gender", label: "Sex", kind: "select", required: true, options: [["female", "Female"], ["male", "Male"], ["other", "Other"], ["unknown", "Unknown"]] },
      { name: "birth_date", label: "Birth date", kind: "date", required: true },
      { name: "synthetic", label: "This is a made-up patient, not a real person.", kind: "checkbox" }],
    onSubmit: async (v) => { const p = await api("/api/patients", v); location.hash = `#/patient/${p.id}`; },
  });
  const sample = async (e) => {
    const button = e.currentTarget;
    const original = [...button.childNodes];
    button.disabled = true;
    busyLabel(button, "Loading a sample patient (up to a minute)");
    try { const p = await api("/api/patients/sample", {}); location.hash = `#/patient/${p.id}`; } catch (x) {
      toast(x.message); button.disabled = false; button.replaceChildren(...original);
    }
  };
  show(
    pageHead({ title: "Patients", sub: "Open a patient to see the chart, add records and create a prior-authorization request.",
      actions: can("edit_chart") ? [btnIcon("download", "Copy from a hospital test system", { onclick: testSystemDialog }),
        btnIcon("users", "Add a sample patient", { onclick: sample }), btnIcon("user-plus", "New patient", { class: "primary", onclick: newPatient })] : [] }),
    h("form", { class: "filters", role: "search", onsubmit: load }, h("div", { class: "input-icon" }, icon("search"), search),
      h("button", { class: "btn", type: "submit" }, "Search")),
    table);
  await load();
}

const choices = (type, other) => [...OPTIONS.choices[type], ...(other ? [["other", "Other (type the name)"]] : [])];
const recordTitle = (s) => s.name || s.type || s.relationship || kindOf(s.id);
const own = (chart, type) => [["", "None"], ...chart.sections[type].filter((r) => !r.removed)
  .map((r) => [r.summary.id, [recordTitle(r.summary), day(r.summary.date || r.summary.onset || r.summary.recorded)].filter(Boolean).join(" · ")])];

const SECTIONS = [
  { type: "Condition", title: "Diagnoses", add: "Add diagnosis", fields: () => [
    { name: "code", label: "Condition", kind: "select", options: choices("Condition", true), required: true },
    { name: "text", label: "Name of the condition", required: true, showIf: (v) => v.code === "other" },
    { name: "onset", label: "Started on", kind: "date" },
    { name: "abated", label: "Ended on", kind: "date", help: "Leave empty if the patient still has it." },
    { name: "recorded", label: "Recorded on", kind: "date", required: true, default: OPTIONS.today }] },
  { type: "Encounter", title: "Visits", add: "Add visit", fields: (c) => [
    { name: "date", label: "Visit date", kind: "date", required: true, default: OPTIONS.today },
    { name: "virtual", label: "Phone or video visit (not in person)", kind: "checkbox" },
    { name: "kind", label: "Visit type", kind: "select", options: choices("Encounter"), required: true },
    { name: "reason", label: "Reason for the visit", kind: "select", options: own(c, "Condition") }] },
  { type: "MedicationRequest", title: "Medicines", add: "Add medicine", fields: (c) => [
    { name: "code", label: "Medicine", kind: "select", options: choices("MedicationRequest", true), required: true },
    { name: "text", label: "Name of the medicine", required: true, showIf: (v) => v.code === "other" },
    { name: "dose", label: "Dose", required: true, default: OPTIONS.doses[OPTIONS.choices.MedicationRequest[0][0]] },
    { name: "date", label: "Prescribed on", kind: "date", required: true, default: OPTIONS.today },
    { name: "status", label: "Status", kind: "select", required: true, options: [["active", "Still taking"], ["completed", "Finished"], ["stopped", "Stopped early"]] },
    { name: "reason", label: "Prescribed for", kind: "select", options: own(c, "Condition") }],
  onChange: (inputs, name) => { if (name === "code" && OPTIONS.doses[inputs.code.value]) inputs.dose.value = OPTIONS.doses[inputs.code.value]; } },
  { type: "Procedure", title: "Therapies and procedures", add: "Add therapy", fields: (c) => [
    { name: "code", label: "Therapy or procedure", kind: "select", options: choices("Procedure", true), required: true },
    { name: "text", label: "Name", required: true, showIf: (v) => v.code === "other" },
    { name: "start", label: "Started on", kind: "date", required: true },
    { name: "end", label: "Ended on", kind: "date", help: "Leave empty if it is still going." },
    { name: "reason", label: "For", kind: "select", options: own(c, "Condition") }] },
  { type: "Observation", title: "Vital signs", add: "Add measurement", fields: (c) => [
    { name: "code", label: "Measurement", kind: "select", required: true,
      options: OPTIONS.choices.Observation.map(([k, l]) => [k, `${l} (${OPTIONS.units[k]})`]) },
    { name: "value", label: "Value", kind: "number", step: "any", required: true },
    { name: "date", label: "Measured on", kind: "date", required: true, default: OPTIONS.today },
    { name: "encounter", label: "During visit", kind: "select", options: own(c, "Encounter") }] },
  { type: "DocumentReference", title: "Doctor's notes", add: "Add note", wide: true, fields: (c) => [
    { name: "date", label: "Note date", kind: "date", required: true, default: OPTIONS.today },
    { name: "encounter", label: "Visit", kind: "select", options: own(c, "Encounter") },
    { name: "text", label: "Note", kind: "textarea", required: true }] },
  { type: "FamilyMemberHistory", title: "Family history", readOnly: true },
];

function recordLine(type, s) {
  const reasons = (s.reasons || []).map((r) => clean(r)).join(", ");
  switch (type) {
    case "Condition": return [s.onset ? `Started ${day(s.onset)}` : `Recorded ${day(s.recorded)}`, s.abated ? `ended ${day(s.abated)}` : null, nice(s.clinical_status)];
    case "Encounter": return [day(s.date), s.in_person ? "In person" : "Phone or video", reasons ? `for ${reasons}` : null];
    case "MedicationRequest": return [`Prescribed ${day(s.authored)}`, MEDICINE_STATUS[s.status] || nice(s.status), (s.dosage || []).join("; ")];
    case "Procedure": return [`Started ${day(s.start)}`, s.end ? `ended ${day(s.end)}` : "ongoing"];
    case "Observation": return [day(s.date), s.value];
    case "DocumentReference": return [day(s.date), s.preview];
    case "FamilyMemberHistory": return [s.relationship, (s.conditions || []).join(", ")];
    default: return [];
  }
}

async function showPatient(pid) {
  const c = await api(`/api/patients/${encodeURIComponent(pid)}`);
  if (location.hash !== `#/patient/${pid}`) return;
  const p = c.patient;
  const name = p.name || "Unnamed patient";
  const editable = can("edit_chart") && !p.locked;
  document.title = `${name} · PA-Packet`;
  const refresh = () => showPatient(pid);
  const post = (path, body) => api(`/api/patients/${encodeURIComponent(pid)}${path}`, body);
  const newRequest = () => formDialog({
    title: "New prior-authorization request", submit: "Create request",
    fields: [
      { name: "service", label: "Service", kind: "select", options: OPTIONS.services.map(([v, l]) => [v, svc(l)]), required: true,
        help: "Services with an approved coverage policy." },
      { name: "date", label: "Request date", kind: "date", required: true, default: OPTIONS.today,
        help: "Every “days before” in the policy counts back from this date." },
      { name: "reason", label: "For", kind: "select", options: own(c, "Condition") }],
    onSubmit: async (v) => { const r = await post("/records", { type: "ServiceRequest", form: v }); location.hash = `#/packet/${r.id.split("/")[1]}`; },
  });
  const removeDialog = (what, path) => formDialog({
    title: `Remove ${what}`, submit: "Mark as entered in error",
    intro: "The record stays in the chart's history, marked as a mistake, and Claude no longer sees it.",
    fields: [{ name: "reason", label: "Why is this a mistake?", required: true }],
    onSubmit: async (v) => { await post(path, v); toast("Marked as entered in error.", "ok"); await refresh(); } });
  const row = (sec, r) => h("li", { class: `rec-row${r.removed ? " removed" : ""}` },
    h("div", {}, h("strong", {}, recordTitle(r.summary)),
      h("div", { class: "meta" }, recordLine(sec.type, r.summary).filter(Boolean).join(" · "))),
    editable && !r.removed ? h("div", { class: "toolbar" },
      r.editable ? btnIcon("pencil", "Edit", { class: "small quiet", "aria-label": `Edit ${recordTitle(r.summary)}`, onclick: () => formDialog({
        title: `Edit ${recordTitle(r.summary)}`, fields: sec.fields(c), values: r.form, onChange: sec.onChange, wide: sec.wide,
        intro: "Saving keeps the old version in the record's history.",
        onSubmit: async (v) => { await post(`/records/${r.summary.id}`, { form: v }); toast("Saved.", "ok"); await refresh(); } }) }) : null,
      btnIcon("trash", "Remove", { class: "small quiet danger", "aria-label": `Remove ${recordTitle(r.summary)}`,
        onclick: () => removeDialog(recordTitle(r.summary), `/records/${r.summary.id}/remove`) })) : null);
  const section = (sec) => {
    const rows = c.sections[sec.type] || [];
    const live = rows.filter((r) => !r.removed);
    const removed = rows.filter((r) => r.removed);
    if (sec.readOnly && !rows.length) return null;
    const ul = h("ul", { class: "rec-list" }, live.slice(0, 15).map((r) => row(sec, r)));
    const more = live.length > 15 ? h("button", { class: "btn link small spaced", type: "button", onclick: (e) => {
      ul.replaceChildren(...live.map((r) => row(sec, r))); e.currentTarget.remove();
    } }, `Show all ${live.length}`) : null;
    return h("section", { class: `card chart-section${sec.wide ? " wide" : ""}`, "aria-labelledby": `s-${sec.type}` },
      h("div", { class: "card-head" }, h("h2", { id: `s-${sec.type}` }, sec.title, h("span", { class: "muted" }, ` · ${live.length}`)),
        editable && !sec.readOnly ? btnIcon("plus", sec.add, { class: "small", onclick: () => formDialog({
          title: sec.add, fields: sec.fields(c), onChange: sec.onChange, submit: "Add", wide: sec.wide,
          onSubmit: async (v) => { await post("/records", { type: sec.type, form: v }); toast("Added.", "ok"); await refresh(); } }) }) : null),
      live.length ? ul : h("p", { class: "muted small" }, "None recorded."), more,
      removed.length ? h("details", { class: "more" }, h("summary", {}, `Removed as entered in error · ${removed.length}`),
        h("ul", { class: "rec-list" }, removed.map((r) => row(sec, r)))) : null);
  };
  const requests = h("section", { class: "card chart-section wide", "aria-labelledby": "s-req" },
    h("div", { class: "card-head" }, h("h2", { id: "s-req" }, "Prior-authorization requests"),
      editable ? btnIcon("plus", "New request", { class: "small primary", onclick: newRequest }) : null),
    c.requests.length ? h("ul", { class: "rec-list" }, c.requests.map((r) => h("li", { class: `rec-row${r.removed ? " removed" : ""}` },
      h("div", {}, r.removed ? h("strong", {}, svc(r.name)) : h("a", { href: `#/packet/${r.packet}`, class: "row-title" }, svc(r.name)),
        h("div", { class: "meta" }, `Requested ${day(r.authored)}${r.removed ? " · removed" : ""}`)),
      r.removed ? null : h("div", { class: "toolbar" }, chip(r.draft_decision || "no_draft"), chip(r.status),
        editable ? btnIcon("trash", "Remove", { class: "small quiet danger", "aria-label": `Remove the request for ${svc(r.name)}`,
          onclick: () => removeDialog("this request", `/records/ServiceRequest/${r.packet}/remove`) }) : null))))
      : h("p", { class: "muted small" }, "None yet. A request starts a prior-authorization packet."));
  show(
    pageHead({ back: ["#/patients", "Patients"], title: name, sub: [h("span", {}, born(p)), kindChip(p.kind)] }),
    p.locked ? notice("info", "This chart is locked", "It belongs to a test case, so it stays as it was labelled and the evaluation stays valid.") : null,
    !p.locked && !can("edit_chart") ? notice("info", null, "Your role can read charts but not change them.") : null,
    h("div", { class: "chart-grid" }, requests, SECTIONS.map(section)));
}

// ---------- coverage policies ----------

const ruleText = (expr) => String(expr || "").replace(/\b([a-z0-9_]+) is met\b/g, (m, id) => `“${title(id)}” is met`)
  .replace(/\bAND\b/g, "and").replace(/\bOR\b/g, "or");

async function showPolicies() {
  const { policies } = await api("/api/policies");
  document.title = "Coverage policies · PA-Packet";
  const fromText = () => formDialog({
    title: "Draft rules from policy text", submit: "Ask Claude to draft", busy: "Claude is reading the text (about a minute)", wide: true,
    intro: "Paste the section of a real insurer policy or clinical guideline for one service. Claude turns only that text into a checklist, and every rule must quote the sentence it comes from. Nothing is saved until you save it as a draft, and an admin must approve it before Claude uses it. This uses your Claude plan.",
    fields: [
      { name: "source_name", label: "Source: insurer or publisher, document, version or date", required: true },
      { name: "source_url", label: "Link to the source", kind: "url", required: true },
      { name: "text", label: "Policy text", kind: "textarea", required: true }],
    onSubmit: async (v) => { PENDING_POLICY = await api("/api/policies/from-text", v); location.hash = "#/policy-edit/new"; },
  });
  const table = tableCard(["Service", "Procedure code", "In force", "Draft", "Versions"]);
  table.setRows(policies.map((p) => {
    const inForce = p.versions.find((v) => v.version === p.active);
    const href = `#/policy/${p.cpt}/${p.active || p.latest}`;
    return h("tr", rowLink(href),
      h("td", {}, h("a", { href, class: "row-title" }, svc(p.service))), h("td", { class: "num" }, p.cpt),
      h("td", {}, inForce ? [chip("approved", `Version ${p.active}`), h("span", { class: "sub" },
        `Approved by ${inForce.approved_by} · ${when(inForce.approved_at)}`)] : chip("none", "None approved")),
      h("td", {}, p.draft ? h("a", { href: `#/policy/${p.cpt}/${p.draft}`, class: "row-title" }, chip("in_review", `Version ${p.draft}`)) : h("span", { class: "muted" }, "None")),
      h("td", { class: "num" }, p.versions.length));
  }), "No coverage policies yet.");
  show(
    pageHead({ title: "Coverage policies", sub: "The rules Claude answers for each service. Claude only uses an approved version. Every change is a new version, and each packet keeps the version it was judged under.",
      actions: can("edit_policy") ? [btnIcon("file-text", "Draft from policy text", { onclick: fromText }),
        btnIcon("plus", "New service", { href: "#/policy-edit/new", class: "primary" })] : [] }),
    table);
}

const versionChip = (x, active) => (x.version === active ? chip("approved", "In force")
  : x.status === "draft" ? chip("in_review", "Draft") : x.status === "approved" ? chip("none", "Replaced") : chip("sent_back", "Discarded"));

async function showPolicy(cpt, version) {
  const v = await api(`/api/policies/${encodeURIComponent(cpt)}/${version}`);
  if (location.hash !== `#/policy/${cpt}/${version}`) return;
  const p = v.policy;
  document.title = `${svc(p.service)}, version ${version} · PA-Packet`;
  const draft = v.versions.find((x) => x.status === "draft");
  const act = async (path, question, ok, danger) => {
    if (!await confirmDialog({ title: ok, text: question, ok, danger })) return;
    try { await api(`/api/policies/${encodeURIComponent(cpt)}/${version}/${path}`, {}); toast(`${ok}: done.`, "ok"); await showPolicy(cpt, version); } catch (x) { toast(x.message); }
  };
  const isDraft = v.status === "draft";
  show(
    pageHead({ back: ["#/policies", "Coverage policies"], title: svc(p.service),
      sub: [h("span", {}, `Procedure code ${p.cpt} · version ${v.version}`), versionChip(v, v.active)],
      actions: [
        btnIcon("download", "FHIR Questionnaire", { href: `/api/policies/${encodeURIComponent(cpt)}/${version}/questionnaire`,
          download: `questionnaire-${cpt}-v${version}.json`, title: "This version as a FHIR Questionnaire (Da Vinci DTR shape)" }),
        isDraft && can("edit_policy") ? btnIcon("pencil", "Edit draft", { href: `#/policy-edit/${cpt}` }) : null,
        isDraft && can("edit_policy") ? btnIcon("trash", "Discard", { class: "danger", onclick: () => act("discard",
          "The draft stays in the version history.", "Discard draft", true) }) : null,
        isDraft && can("approve_policy") ? btnIcon("check", "Approve", { class: "primary", onclick: () => act("approve",
          "Claude will use this version for every new draft of this service. Packets drafted under an older version must be redrafted before they can be approved.", "Approve version") }) : null,
        !draft && can("edit_policy") && v.status !== "discarded" ? btnIcon("plus", "Start a new version", { href: `#/policy-edit/${cpt}/${version}` }) : null] }),
    isDraft ? notice("warn", "This is a draft", "Claude does not use it until an admin approves it.") : null,
    !isDraft && draft ? notice("info", null, "Version ", h("a", { href: `#/policy/${cpt}/${draft.version}` }, String(draft.version)), " is a draft waiting for approval.") : null,
    h("div", { class: "case-layout" },
      h("div", {},
        h("section", { class: "card criterion" }, h("h2", {}, "When a packet meets this policy"), h("p", { class: "rule-sentence" }, ruleText(p.approve_if)),
          h("p", { class: "muted small" }, "Each answer is met, not met or insufficient. When the rule fails, the outcome is “needs more information” if insufficient answers could still make it pass, otherwise “does not meet criteria”.")),
        p.criteria.map((c, i) => h("section", { class: "card criterion" },
          h("span", { class: "eyebrow" }, `${i + 1} · ${title(c.id)}`), h("h2", {}, c.question), ruleList(c)))),
      h("aside", { class: "side", "aria-label": "About this version" },
        h("section", { class: "card" }, h("h2", {}, "About this version"), facts([
          ["Written by", (v.authors || []).join(", ")], ["Created", when(v.created_at)], ["Edited", when(v.edited_at)],
          ["Approved by", v.approved_by], ["Approved", when(v.approved_at)], ["Discarded by", v.discarded_by]]),
        p.note ? h("p", { class: "small muted spaced" }, p.note) : null),
        h("section", { class: "card" }, h("h2", {}, "Sources"), h("ul", { class: "link-list small" }, p.sources.map((src) =>
          h("li", {}, h("a", { href: src.url, target: "_blank", rel: "noopener noreferrer" }, icon("external", "icon sm"), src.name,
            h("span", { class: "visually-hidden" }, " (opens in a new tab)")))))),
        h("section", { class: "card" }, h("h2", {}, "Versions"), h("ol", { class: "timeline" }, [...v.versions].reverse().map((x) => h("li", {},
          h("div", { class: "toolbar" }, x.version === v.version ? h("strong", {}, `Version ${x.version}`) : h("a", { href: `#/policy/${cpt}/${x.version}` }, `Version ${x.version}`),
            versionChip(x, v.active)), h("div", { class: "muted" }, x.approved_by ? `Approved by ${x.approved_by}`
            : `By ${(x.authors || []).join(", ")}`))))))));
}

async function showPolicyEditor(cpt, from) {
  let pol, base = null, quotes = null, heading;
  if (cpt === "new") {
    const pending = PENDING_POLICY;
    PENDING_POLICY = null;
    pol = pending?.policy || { sources: [{}], criteria: [{}] };
    quotes = pending?.quotes || null;
    heading = pending ? "Check the rules Claude drafted" : "New service";
  } else {
    const p = (await api("/api/policies")).policies.find((x) => x.cpt === cpt);
    if (!p) throw new Error("There is no such policy.");
    if (from && p.draft) throw new Error(`Version ${p.draft} is already a draft. Edit or discard it first.`);
    const version = from ? Number(from) : p.draft;
    if (!version) throw new Error("This policy has no draft to edit.");
    pol = (await api(`/api/policies/${encodeURIComponent(cpt)}/${version}`)).policy;
    base = from ? p.latest : p.draft;
    heading = from ? `New version of ${svc(pol.service)}` : `Edit draft version ${p.draft}`;
  }
  const arr = (x) => (Array.isArray(x) ? x : []);
  document.title = `${heading} · PA-Packet`;
  let n = 0;
  const control = (tag, value, attrs = {}) => {
    const el = h(tag, { id: `pe-${n++}`, ...(tag === "input" ? { type: "text" } : { rows: 3 }), ...attrs });
    el.value = value ?? "";
    return el;
  };
  const field = (label, el, help, optional) => {
    const helpEl = help ? h("div", { class: "help", id: `${el.id}-help` }, help) : null;
    if (helpEl) el.setAttribute("aria-describedby", helpEl.id);
    return h("div", { class: "field" }, h("label", { for: el.id }, label, optional ? h("span", { class: "optional" }, " (optional)") : null), el, helpEl);
  };

  const cptEl = control("input", pol.cpt, { disabled: cpt !== "new", class: "narrow-input", inputmode: "text" });
  const serviceEl = control("input", pol.service);
  const noteEl = control("textarea", pol.note);
  const ruleEl = control("input", pol.approve_if);

  const sources = [];
  const sourceBox = h("div", {});
  const addSource = (src = {}) => {
    const row = { name: control("input", src.name), url: control("input", src.url, { type: "url" }) };
    row.el = h("div", { class: "source-row" }, field("Source name", row.name), field("Link", row.url),
      btnIcon("trash", "Remove", { class: "danger", "aria-label": "Remove this source", onclick: () => { sources.splice(sources.indexOf(row), 1); row.el.remove(); } }));
    sources.push(row);
    sourceBox.append(row.el);
  };
  arr(pol.sources).forEach(addSource);

  const crits = [];
  const critBox = h("div", {});
  const addCriterion = (c = {}) => {
    const listKey = c.red_flags ? "red_flags" : "findings";
    const row = {
      listKey, id: control("input", c.id), question: control("input", c.question),
      counts: control("textarea", c.counts), list: control("textarea", arr(c[listKey]).join("\n"), { rows: 4 }),
      met: control("textarea", c.met), not_met: control("textarea", c.not_met), insufficient: control("textarea", c.insufficient),
      quote: control("textarea", c.source_quote),
    };
    const found = quotes && c.id in quotes ? quotes[c.id] : null;
    row.el = h("fieldset", { class: "card criterion-edit" },
      h("legend", {}, "Question"),
      found === true ? notice("ok", null, "The quote below was found word for word in the text you pasted.") : null,
      found === false ? notice("error", "Check this rule", "The quote below was not found in the text you pasted. Check this rule against the source before saving.") : null,
      field("Short name", row.id, "Lowercase letters, digits and _, like pain_duration. The approval rule below refers to the question by this name."),
      field("Question", row.question),
      field("What counts", row.counts, "For example, which treatments count.", true),
      field(listKey === "red_flags" ? "Red flags, one per line" : "Findings that count, one per line", row.list, null, true),
      field("The answer is met when…", row.met), field("The answer is not met when…", row.not_met),
      field("The answer is insufficient when…", row.insufficient),
      field("Quote from the source", row.quote, "The sentence in the source this rule rests on.", true),
      btnIcon("trash", "Remove question", { class: "small danger", onclick: () => { crits.splice(crits.indexOf(row), 1); row.el.remove(); } }));
    crits.push(row);
    critBox.append(row.el);
  };
  (arr(pol.criteria).length ? arr(pol.criteria) : [{}]).forEach((c) => addCriterion(c && typeof c === "object" ? c : {}));

  const val = (el) => el.value.trim();
  const collect = () => ({
    cpt: val(cptEl), service: val(serviceEl), note: val(noteEl), approve_if: val(ruleEl),
    sources: sources.map((r) => ({ name: val(r.name), url: val(r.url) })).filter((x) => x.name || x.url),
    criteria: crits.map((r) => {
      const c = { id: val(r.id), question: val(r.question), counts: val(r.counts), met: val(r.met), not_met: val(r.not_met),
        insufficient: val(r.insufficient), source_quote: val(r.quote) };
      c[r.listKey] = r.list.value.split("\n").map((x) => x.trim()).filter(Boolean);
      return c;
    }),
  });
  const err = h("div", { class: "alert error", role: "alert", hidden: true });
  const save = h("button", { class: "btn primary", type: "submit" }, "Save draft");
  const form = h("form", { class: "narrow-form", onsubmit: async (e) => {
    e.preventDefault();
    save.disabled = true;
    busyLabel(save, "Saving");
    err.hidden = true;
    try {
      const policy = collect();
      if (cpt === "new") {
        const ex = (await api("/api/policies")).policies.find((x) => x.cpt === policy.cpt.toUpperCase());
        if (ex?.draft) throw new Error(`Version ${ex.draft} of the ${svc(ex.service)} policy is already a draft. Finish or discard it first.`);
        base = ex ? ex.latest : null; // a known procedure code: this becomes its next version
      }
      const r = await api("/api/policies", { policy, base_version: base });
      toast("Draft saved. An admin must approve it before Claude uses it.", "ok");
      location.hash = `#/policy/${r.cpt}/${r.version}`;
    } catch (x) {
      err.replaceChildren(icon("alert"), h("div", {}, x.message));
      err.hidden = false;
      save.disabled = false;
      save.textContent = "Save draft";
      err.scrollIntoView({ block: "center" });
    }
  } },
  h("section", { class: "card" }, h("h2", {}, "Service"),
    field("Procedure code (CPT)", cptEl, cpt === "new" ? "The billing code on the request; it picks this policy." : null),
    field("Service name", serviceEl, "Shown on requests, like “MRI knee without contrast”."),
    field("Note", noteEl, "What the policy leaves out, and where its rules come from.", true)),
  h("section", { class: "card spaced" }, h("h2", {}, "Sources"),
    h("p", { class: "muted small" }, "Rules must come from a real insurer policy or clinical guideline. Never invent them."),
    sourceBox, btnIcon("plus", "Add source", { class: "small", onclick: () => addSource() })),
  h("h2", { class: "section-title" }, "Questions"), critBox,
  btnIcon("plus", "Add question", { class: "small", onclick: () => addCriterion() }),
  h("section", { class: "card spaced" }, h("h2", {}, "Approval rule"),
    field("Approve when", ruleEl, "Short names with “is met”, joined by AND and OR, with brackets. Example: xray is met AND (exam_findings is met OR conservative_care is met)")),
  err,
  h("div", { class: "toolbar spaced" }, save, h("a", { class: "btn", href: "#/policies" }, "Cancel")),
  h("p", { class: "muted small spaced" }, "Saving makes a draft. Claude does not use it until an admin approves it."));
  show(pageHead({ back: ["#/policies", "Coverage policies"], title: heading,
    sub: quotes ? "Claude drafted these rules from the text you pasted. Read every rule against the source and correct it before saving." : null }),
  form);
}

// ---------- evaluation ----------

function casesTable(cases) {
  return tableCard(["Test case", "Service", "Correct answers", "Labelled by"], cases.map((c) => h("tr", {},
    h("td", {}, h("a", { href: `#/packet/${c.request.split("/")[1]}`, class: "row-title" }, c.summary || "Test case")),
    h("td", {}, svc(c.service) || "A service with no policy in force", h("span", { class: "sub" }, `Labels for version ${c.policy.version}`),
      c.policy_changed ? notice("warn", null, "The policy has a newer version: check these labels.") : null),
    h("td", {}, h("div", { class: "chips" }, Object.entries(c.expected).map(([k, e]) => chip(e.status, `${title(k)}: ${LABEL[e.status]}`)))),
    h("td", {}, c.labeled_by || h("span", { class: "muted" }, "Built in")))), "None yet.");
}

async function showEval() {
  clearTimeout(pollTimer);
  const { runs, running, cases } = await api("/api/eval");
  if (location.hash !== "#/eval") return;
  document.title = "Evaluation · PA-Packet";
  const caseById = Object.fromEntries(cases.map((c) => [c.id, c]));
  const appCases = cases.filter((c) => c.source === "app");
  const fileCases = cases.filter((c) => c.source === "file");
  const which = h("select", { "aria-label": "Test cases to run" }, [["all", `All test cases (${cases.length})`],
    ["app", `Made in the app (${appCases.length})`], ["file", `Built in (${fileCases.length})`]]
    .map(([v, l]) => h("option", { value: v }, l)));
  const start = async (e) => {
    const button = e.currentTarget;
    const n = { all: cases.length, app: appCases.length, file: fileCases.length }[which.value];
    if (!await confirmDialog({ title: "Start an evaluation run?", ok: "Start run",
      text: `Claude answers ${plural(n, "test case")}, two at a time, on your Claude plan: about ${plural(Math.max(1, Math.round(n * 0.4)), "minute")}. Drafts made from a packet's own page are kept.` })) return;
    button.disabled = true;
    try { await api("/api/eval/start", { cases: which.value }); } catch (x) { toast(x.message); }
    await showEval();
  };
  const stop = async () => { try { await api("/api/eval/stop", {}); } catch (x) { toast(x.message); } await showEval(); };
  const runner = running
    ? h("section", { class: "card", role: "status" }, h("div", { class: "card-head" }, h("h2", { class: "toolbar" }, h("span", { class: "spinner" }), "Evaluation running")),
      h("div", { class: "progress" }, h("span", { class: "num" }, `${running.done} of ${running.total} test cases answered`), bar(running.done / running.total, "Test cases answered")),
      h("p", { class: "muted small" }, `Started by ${running.by}. This page updates by itself.`),
      running.stopping ? h("p", { class: "muted small" }, "Stopping: cases already started will finish, then the run is scored.")
        : can("run_eval") ? btnIcon("x", "Stop", { class: "small danger", onclick: stop }) : null)
    : can("run_eval") ? h("section", { class: "card" }, h("h2", {}, "Run the evaluation"),
      h("p", { class: "muted" }, "Claude answers each test case as it would a real packet, and every answer is scored against the hand labels: right when the answer matches and it cites a labelled record, with no citation problems."),
      h("div", { class: "filters" }, which, btnIcon("play", "Start run", { class: "primary", onclick: start }))) : null;

  const mistakes = h("div", {});
  const cites = (n) => (n ? `Cites ${plural(n, "record")}` : "No records cited");
  const showMistakes = (run) => mistakes.replaceChildren(
    h("h2", { class: "section-title" }, `Wrong answers in ${runTitle(run.run).toLowerCase().startsWith("run") ? "this run" : runTitle(run.run)}`,
      h("span", { class: "count" }, `· ${run.wrong.length}`)),
    run.wrong.length ? tableCard(["Test case", "Question", "Hand label", "Claude"], run.wrong.map((w) => h("tr", {},
      h("td", {}, h("a", { href: `#/packet/${w.request ? w.request.split("/")[1] : `${w.case}-mri`}`, class: "row-title" }, caseById[w.case]?.summary || "Test case")),
      h("td", {}, title(w.criterion)),
      h("td", {}, chip(w.expected.status), h("span", { class: "sub" }, cites(w.expected.citations.length))),
      h("td", {}, w.got.error ? h("span", { class: "small" }, clean(w.got.error)) : [chip(w.got.status),
        h("span", { class: "sub" }, cites((w.got.citations || []).length)),
        (w.got.problems || []).length ? h("span", { class: "sub" }, w.got.problems.map((t) => clean(t)).join("; ")) : null,
        w.got.reason ? h("span", { class: "sub" }, clean(w.got.reason)) : null]))))
      : h("p", { class: "muted" }, "None: every scored answer was right."));
  show(
    pageHead({ title: "Evaluation", sub: "Claude's answers scored against hand-labelled test cases. Mark any packet as a test case from its page." }),
    runner,
    h("h2", { class: "section-title" }, "Runs", h("span", { class: "count" }, `· ${runs.length}`)),
    runs.length ? h("div", { class: "runs" }, runs.map((r) => h("section", { class: "card" },
      h("div", { class: "card-head" }, h("h2", {}, runTitle(r.run))),
      h("p", { class: "muted small" }, `${modelName(r.model)} · saved ${when(r.saved)}`),
      h("div", { class: "big" }, pct(r.answers.accuracy)),
      h("p", { class: "small" }, `${r.answers.correct} of ${r.answers.total} answers right · decisions ${r.decisions.correct} of ${r.decisions.total} (${pct(r.decisions.accuracy)})`),
      r.usage ? h("p", { class: "muted small" }, `Claude's time ${plural(Math.round(r.usage.seconds / 60), "minute")} in all · ` +
        `${num(r.usage.input_tokens)} tokens in, ${num(r.usage.output_tokens)} out` +
        (r.usage.cost_usd != null ? ` · $${Number(r.usage.cost_usd).toFixed(2)} at API prices` : "")) : null,
      h("p", { class: "muted small" }, `Answers with citation problems: ${r.answers_with_citation_problems}` +
        ((r.failed || []).length ? ` · Claude failed on ${plural(r.failed.length, "case")}` : "") +
        ((r.not_run || []).length ? ` · ${plural(r.not_run.length, "case")} not reached` : "") +
        ((r.failed || []).length + (r.not_run || []).length ? " (counted wrong; start the run again to finish it)" : "") +
        ((r.not_scored || []).length ? ` · ${plural(r.not_scored.length, "case")} not scored (scored before failures counted)` : "")),
      Object.entries(r.by_criterion).map(([c, t]) => h("div", { class: "crit-score" }, h("span", {}, title(c)),
        h("span", { class: "num muted" }, `${t.correct} of ${t.total}`), bar(t.accuracy, title(c)))),
      h("button", { class: "btn small spaced", type: "button", onclick: () => { showMistakes(r); mistakes.querySelector("h2").scrollIntoView({ behavior: "smooth", block: "start" }); } },
        "Show wrong answers"))))
      : emptyState("chart", "No runs yet", "Start a run to see how often Claude's answers match the hand labels."),
    mistakes,
    h("h2", { class: "section-title" }, "Test cases made in the app", h("span", { class: "count" }, `· ${appCases.length}`)),
    appCases.length ? casesTable(appCases) : h("p", { class: "muted" }, "None yet. Open a packet and choose “Make this a test case”."),
    h("details", { class: "card records-browser spaced" }, h("summary", {}, tile("beaker"), h("span", { class: "evidence-main" },
      h("strong", {}, `Built-in test cases · ${fileCases.length}`), h("span", { class: "muted small" }, "Read-only; their charts are locked")),
    icon("chevron-down", "icon chev")), casesTable(fileCases)));
  if (runs.length) showMistakes(runs[0]);
  if (running) pollTimer = setTimeout(() => showEval().catch(() => {}), 5000);
}

// ---------- print / PDF ----------

function printRecord(rec) {
  if (rec.missing) return h("div", { class: "print-evidence" }, h("strong", {}, `A cited ${kindOf(rec.id).toLowerCase()} record cannot be shown`), ` · ${rec.missing}`);
  return h("div", { class: "print-evidence" }, h("div", {}, h("strong", {}, recTitle(rec)), h("span", { class: "muted small" }, ` · ${kindOf(rec.id)}`)),
    facts(recordFacts(rec)), rec.text ? h("p", { class: "note-text" }, rec.text) : null);
}

async function showPrint(id) {
  const d = await api(`/api/packets/${encodeURIComponent(id)}?print=1`);
  if (location.hash !== `#/print/${id}`) return;
  document.title = `Prior-authorization packet · ${d.patient.name} · ${svc(d.request.name)}`; // browsers use the title as the PDF file name
  const dec = d.review.decision;
  const answers = d.draft?.answers || {};
  const final = (c) => d.review.answers[c.id];
  const outcome = dec ? dec.outcome : d.review.outcome || d.draft?.decision;
  const cleanText = (t) => clean(t, d.records);
  const label = (ref) => (d.records[ref] && !d.records[ref].missing ? recLabel(d.records[ref]) : clean(ref));
  const names = { [d.patient.ref]: d.patient.name };
  const stamp = dec ? (dec.action === "approve_packet" ? ["ok", `Approved by ${dec.by} · ${when(dec.at)}`]
    : ["no", `Sent back by ${dec.by} · ${when(dec.at)}`]) : ["draft", "Not approved: draft for review"];
  show(
    h("div", { class: "toolbar no-print" }, btnIcon("chevron-left", "Back to the packet", { href: `#/packet/${id}` }),
      btnIcon("printer", "Print or save as PDF", { class: "primary", onclick: () => window.print() }),
      h("span", { class: "muted small" }, "To get a PDF, choose “Save as PDF” as the printer.")),
    h("article", { class: "print-doc" },
      h("p", { class: "print-banner" }, "SYNTHETIC TEST DATA · not a real patient · research demo, not medical or billing advice"),
      h("div", { class: "print-head" }, h("div", {}, h("h1", { tabindex: -1 }, "Prior-authorization packet"),
        h("p", { class: "muted" }, svc(d.request.name))), h("p", { class: `stamp ${stamp[0]}` }, stamp[1])),
      h("div", { class: "print-grid" },
        h("section", {}, h("h2", {}, "Patient"), facts([["Name", d.patient.name], ["Sex", nice(d.patient.gender)],
          ["Born", day(d.patient.birth_date)]])),
        h("section", {}, h("h2", {}, "Request"), facts([["Service", svc(d.request.name)], ["Request date", day(d.request.request_date)],
          ["Order", nice(d.request.status)], ["Policy", `${svc(d.policy.service)}, version ${d.policy.version}`],
          ["Outcome", outcome ? nice(outcome) : "No draft yet"]]))),
      d.stale && !dec ? notice("warn", clean(d.stale), "Ask Claude to redraft before approving.") : null,
      !d.draft || d.draft.error ? h("p", {}, "Claude has not drafted this packet yet.") : [
        h("h2", {}, "Answers"),
        h("table", { class: "print-table" }, h("thead", {}, h("tr", {}, ["Question", "Answer", "Reviewed by", "Evidence"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, d.policy.criteria.map((c) => h("tr", {}, h("td", {}, c.question),
            h("td", {}, chip(final(c)?.status || answers[c.id]?.status), final(c) && final(c).status !== answers[c.id]?.status
              ? h("div", { class: "small muted" }, `Claude said ${LABEL[answers[c.id]?.status] || "nothing"}`) : null),
            h("td", { class: "small" }, final(c) ? `${final(c).by} · ${when(final(c).at)}` : "Not reviewed"),
            h("td", { class: "small" }, (answers[c.id]?.citations || []).map(label).join("; ") || "–"))))),
        d.policy.criteria.map((c, i) => h("section", { class: "print-crit" },
          h("h3", {}, `${i + 1}. ${c.question}`),
          h("p", {}, "Answer: ", chip(final(c)?.status || answers[c.id]?.status), final(c)?.note ? ` · reviewer's note: “${final(c).note}”` : ""),
          answers[c.id]?.reason ? h("p", { class: "small" }, h("strong", {}, "Claude's reason: "), cleanText(answers[c.id].reason)) : null,
          (answers[c.id]?.problems || []).length ? notice("error", "Citation check failed", answers[c.id].problems.map(cleanText).join("; ")) : null,
          (answers[c.id]?.citations || []).map((ref) => printRecord(d.records[ref] || { id: ref, missing: "it was not loaded" })))),
      ],
      h("h2", {}, "Decision"),
      dec ? h("p", {}, `${dec.action === "approve_packet" ? "Approved" : "Sent back"} by ${dec.by} on ${when(dec.at)}. Outcome: `, chip(dec.outcome),
        dec.note ? ` · “${dec.note}”` : "") : h("p", {}, "Not decided yet."),
      h("h2", {}, "Activity"),
      h("ol", { class: "print-audit small" }, [...d.audit].reverse().map((e) => h("li", {}, `${when(e.at)} · ${e.username || "System"} · ${ACTION[e.action] || nice(e.action)}`,
        describe(e, names) ? ` · ${describe(e, names)}` : ""))),
      h("p", { class: "muted small spaced" }, `Printed by ${ME.username} on ${when(new Date().toISOString())} from PA-Packet. ` +
        `Sources of the policy: ${d.policy.sources.map((src) => src.name).join("; ")}. This demo does not send anything to an insurer.`)));
}

// ---------- audit log ----------

async function showAudit() {
  const { events, packets = {}, patients = {} } = await api("/api/audit");
  document.title = "Activity log · PA-Packet";
  const search = h("input", { type: "search", placeholder: "Search people, actions and details", "aria-label": "Search the log" });
  const about = (e) => {
    const d = e.detail || {};
    if (e.case_id && packets[e.case_id]) {
      const p = packets[e.case_id];
      return h("a", { href: `#/packet/${e.case_id}` }, [p.patient, svc(p.service)].filter(Boolean).join(" · ") || "Packet");
    }
    if (e.case_id) return h("span", { class: "muted" }, "A removed or earlier packet");
    if (d.cpt && d.version) return h("a", { href: `#/policy/${d.cpt}/${d.version}` }, `${svc(d.service) || "Coverage policy"}, version ${d.version}`);
    return h("span", { class: "muted" }, "–");
  };
  const rows = events.map((e) => {
    const text = describe(e, patients);
    const tr = h("tr", {},
      h("td", { class: "num small" }, when(e.at)), h("td", {}, e.username || "System"), h("td", {}, ACTION[e.action] || nice(e.action)),
      h("td", {}, about(e)), h("td", { class: "small" }, text));
    tr.dataset.text = `${e.username || "system"} ${ACTION[e.action] || ""} ${text} ${tr.children[3].textContent}`.toLowerCase();
    return tr;
  });
  const table = tableCard(["Time", "User", "Action", "About", "Details"]);
  const render = () => {
    const q = search.value.trim().toLowerCase();
    table.setRows(rows.filter((tr) => !q || tr.dataset.text.includes(q)), q ? "Nothing in the log matches." : "The log is empty.");
  };
  search.addEventListener("input", render);
  render();
  show(
    pageHead({ title: "Activity log", sub: "Every sign-in, chart change, Claude run, review and decision, newest first. The log cannot be edited or deleted." }),
    h("div", { class: "filters", role: "search" }, h("div", { class: "input-icon" }, icon("search"), search),
      h("span", { class: "muted small" }, events.length >= 1000 ? "Showing the newest 1,000 entries." : plural(events.length, "entry", "entries"))),
    table);
}

// Search a hospital record system's public test server and copy one of its made-up patients.
function testSystemDialog() {
  const q = h("input", { id: "ts-q", type: "search", autocomplete: "off", spellcheck: "false", "aria-describedby": "ts-help" });
  const err = h("div", { class: "alert error", role: "alert", hidden: true });
  const results = h("div", { class: "spaced", "aria-live": "polite" });
  const find = btnIcon("search", "Search", { class: "primary", type: "submit" });
  const buttons = () => results.querySelectorAll("button");
  const fail = (x) => { err.replaceChildren(icon("alert"), h("div", {}, x.message)); err.hidden = false; };
  const copy = async (p, button) => {
    for (const b of buttons()) b.disabled = true;
    err.hidden = true;
    busyLabel(button, "Copying (up to two minutes)");
    try {
      const local = await api("/api/test-system/import", { id: p.id });
      dlg.close();
      toast(`${local.name || "The patient"} was copied.`, "ok");
      location.hash = `#/patient/${local.id}`;
    } catch (x) {
      fail(x);
      for (const b of buttons()) b.disabled = false;
      button.textContent = "Copy";
    }
  };
  const search = async (e) => {
    e.preventDefault();
    err.hidden = true; find.disabled = true;
    results.replaceChildren(h("p", { class: "muted toolbar" }, h("span", { class: "spinner" }), "Searching the test server"));
    try {
      const { patients } = await api(`/api/test-system/patients?q=${encodeURIComponent(q.value.trim())}`);
      results.replaceChildren(patients.length ? h("ul", { class: "rec-list" }, patients.map((p) => h("li", { class: "rec-row" },
        h("div", {}, h("strong", {}, p.name || "Unnamed test patient"), h("div", { class: "meta" }, born(p))),
        h("button", { class: "btn small", type: "button", "aria-label": `Copy ${p.name || "this patient"}`, onclick: (ev) => copy(p, ev.currentTarget) }, "Copy"))))
        : h("p", { class: "muted" }, "No test patients match."));
    } catch (x) { results.replaceChildren(); fail(x); }
    find.disabled = false;
  };
  const dlg = h("dialog", { class: "dialog", "aria-labelledby": "ts-title" }, h("form", { onsubmit: search },
    h("h2", { id: "ts-title" }, "Copy a patient from a hospital test system"),
    h("p", { class: "intro" }, "Searches Oracle Health's public test server, which holds made-up test patients only, " +
      "and copies one into this app with their conditions, visits, procedures, medicines, measurements and plain-text notes. " +
      "Like a sample patient's, the copied records cannot be edited, only marked as entered in error. The name you type is " +
      "sent to that server, so never type a real person's name."),
    h("div", { class: "field" }, h("label", { for: "ts-q" }, "Name"), q, h("div", { class: "help", id: "ts-help" }, "For example: smart, peters")),
    err, h("div", { class: "toolbar" }, find), results,
    h("div", { class: "dialog-actions" }, h("button", { class: "btn", type: "button", onclick: () => dlg.close() }, "Close"))));
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
}

// ---------- backups ----------

async function showBackups() {
  const d = await api("/api/backups");
  document.title = "Backups · PA-Packet";
  const newest = d.backups[0];
  const failed = d.last_failure && (!newest || d.last_failure.at > newest.created);
  const size = (n) => (n > 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.ceil(n / 1024)} KB`);
  const now = btnIcon("archive", "Back up now", { class: "primary", onclick: async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    busyLabel(b, "Backing up (about a minute)");
    try { await api("/api/backups", {}); toast("Backup made.", "ok"); } catch (x) { toast(x.message); }
    await showBackups();
  } });
  show(pageHead({ title: "Backups", sub: "Everything the app keeps, in one file: patient records, accounts and the activity log, policies, " +
      `test cases, Claude's drafts and evaluation runs. The app makes one a day while it runs; the newest ${d.keep} are kept.`, actions: [now] }),
    failed ? notice("error", `The last automatic backup failed (${when(d.last_failure.at)})`, `${clean(d.last_failure.error)} It is tried again every hour.`) : null,
    !newest ? notice("warn", "There is no backup yet", "Make one now.") : null,
    tableCard(["Made", "By", "Records", "Size"], d.backups.map((b, i) => h("tr", {},
      h("td", {}, h("strong", {}, when(b.created)), i === 0 ? h("span", { class: "chip brand tag" }, "Newest") : null),
      h("td", {}, nice(b.by)), h("td", { class: "num" }, num(b.total_records)), h("td", { class: "num" }, size(b.size)))), "No backups yet."),
    h("div", { class: "card spaced" }, h("h2", {}, "Restoring a backup"),
      h("p", {}, "A restore puts every record and file back as they were when the backup was made. It runs on the server while the app is stopped, " +
        "and it first backs up what is there now, so a restore can itself be undone. Whoever runs the server does it; the steps are in the operations guide that comes with PA-Packet."),
      h("p", { class: "muted small" }, "Backups are kept on the server's own disk, so they do not survive that disk failing. Copy them somewhere else regularly.")));
}

// ---------- users and account ----------

const initials = (name) => String(name || "?").replace(/[^A-Za-z0-9]/g, "").slice(0, 2) || "?";

async function showUsers() {
  const { users } = await api("/api/users");
  document.title = "Users · PA-Packet";
  const roleOptions = [["admin", "Admin"], ["staff", "Staff"], ["reviewer", "Reviewer"], ["viewer", "Viewer"]];
  const tempShown = (heading, name, temp) => infoDialog(heading,
    h("p", {}, `Give this temporary password to ${name}. They must choose a new one when they first sign in. It is not shown again.`),
    h("p", { class: "temp-password" }, temp));
  const act = async (username, body, done) => {
    try {
      const r = await api(`/api/users/${encodeURIComponent(username)}`, body);
      if (r.temp_password) tempShown("Password reset", username, r.temp_password); else if (done) toast(done, "ok");
    } catch (x) { toast(x.message); }
    await showUsers();
  };
  const ask = async (opts, ...args) => { if (await confirmDialog(opts)) act(...args); };
  const add = () => formDialog({
    title: "Add a user", submit: "Add user",
    fields: [{ name: "username", label: "Username", required: true, help: "2 to 32 lowercase letters, digits, _ . or -" },
      { name: "role", label: "Role", kind: "select", options: roleOptions, required: true, default: "reviewer",
        help: "Staff enter charts and requests. Reviewers review and decide. Viewers can only read. Admins can do everything." }],
    onSubmit: async (v) => { const r = await api("/api/users", v); await showUsers(); tempShown("User added", r.username, r.temp_password); },
  });
  show(
    pageHead({ title: "Users", sub: "Staff enter charts and requests; reviewers review and decide; viewers can only read. " +
      "Two-step sign-in asks for a code from an authenticator app as well as the password.",
    actions: [btnIcon("user-plus", "Add a user", { class: "primary", onclick: add })] }),
    tableCard(["User", "Role", "Status", "Two-step sign-in", ""], users.map((u) => {
      const self = u.username === ME.username;
      const role = h("select", { "aria-label": `Role of ${u.username}`, disabled: self,
        onchange: (e) => act(u.username, { action: "role", role: e.currentTarget.value }, `${u.username} is now ${LABEL[e.currentTarget.value]}.`) },
      roleOptions.map(([v, l]) => h("option", { value: v }, l)));
      role.value = u.role;
      return h("tr", {},
        h("td", {}, h("span", { class: "toolbar" }, h("span", { class: "avatar", "aria-hidden": "true" }, initials(u.username)),
          h("strong", {}, u.username), self ? h("span", { class: "muted small" }, "(you)") : null)),
        h("td", {}, role),
        h("td", {}, u.disabled ? chip("sent_back", "Disabled") : u.must_change ? chip("in_review", "Must set password") : chip("approved", "Active")),
        h("td", {}, u.two_step ? chip("approved", u.two_step_required ? "On, required" : "On") : u.two_step_required ? chip("in_review", "Required, not set up") : chip("none", "Off")),
        h("td", { class: "actions" }, h("div", { class: "toolbar" },
          h("button", { class: "btn small", type: "button", onclick: () => ask({ title: `Reset the password for ${u.username}?`, ok: "Reset password",
            text: "They get a temporary password and must choose a new one when they next sign in." }, u.username, { action: "reset_password" }) }, "Reset password"),
          h("button", { class: "btn small", type: "button", onclick: () => act(u.username, { action: u.two_step_required ? "allow_without_two_step" : "require_two_step" },
            u.two_step_required ? "Two-step sign-in is no longer required." : "Two-step sign-in is now required.") },
          u.two_step_required ? "Stop requiring two-step" : "Require two-step"),
          u.two_step && !self ? h("button", { class: "btn small", type: "button", onclick: () => ask({ title: `Reset two-step sign-in for ${u.username}?`, ok: "Reset two-step",
            text: "Use this when they lost their phone. They are signed out and set up their authenticator app again." }, u.username, { action: "reset_two_step" }, "Two-step sign-in was reset.") }, "Reset two-step") : null,
          self ? null : u.disabled ? h("button", { class: "btn small", type: "button", onclick: () => act(u.username, { action: "enable" }, `${u.username} can sign in again.`) }, "Enable")
            : h("button", { class: "btn small danger", type: "button", onclick: () => ask({ title: `Disable ${u.username}?`, ok: "Disable", danger: true,
              text: "They are signed out and cannot sign in until an admin enables the account again." }, u.username, { action: "disable" }, `${u.username} was disabled.`) }, "Disable"))));
    })));
}

function showAccount() {
  document.title = "My account · PA-Packet";
  const current = h("input", { id: "pw-current", type: "password", autocomplete: "current-password" });
  const next = h("input", { id: "pw-new", type: "password", autocomplete: "new-password", "aria-describedby": "pw-help" });
  const again = h("input", { id: "pw-again", type: "password", autocomplete: "new-password" });
  const msg = h("div", { role: "alert" });
  const submit = h("button", { class: "btn primary", type: "submit" }, "Change password");
  const say = (kind, text) => { msg.className = `alert ${kind}`; msg.replaceChildren(icon(kind === "ok" ? "check-circle" : "alert"), h("div", {}, text)); };
  const form = h("form", { class: "card", onsubmit: async (e) => {
    e.preventDefault();
    if (next.value !== again.value) { say("error", "The new passwords differ."); again.focus(); return; }
    submit.disabled = true;
    try {
      await api("/api/account/password", { current: current.value, new: next.value });
      const wasGated = gated();
      ME.must_change = false;
      form.reset();
      if (wasGated) { toast("Password changed.", "ok"); location.hash = "#/"; showAccount(); return; }
      say("ok", "Password changed. Other sessions of your account were signed out.");
    } catch (x) { say("error", x.message); }
    submit.disabled = false;
  } },
  h("h2", {}, "Change password"),
  h("div", { class: "field" }, h("label", { for: current.id }, ME.must_change ? "Temporary password" : "Current password"), current),
  h("div", { class: "field" }, h("label", { for: next.id }, "New password"), next, h("div", { class: "help", id: "pw-help" }, "10 or more characters.")),
  h("div", { class: "field" }, h("label", { for: again.id }, "New password again"), again),
  msg, submit);
  show(pageHead({ title: "My account", sub: [h("span", { class: "avatar", "aria-hidden": "true" }, initials(ME.username)), h("span", {}, `${ME.username} · ${LABEL[ME.role]}`)] }),
    ME.must_change ? notice("warn", "Choose your own password", "Do this before you continue.") : null,
    h("div", { class: "two-col" }, form, ME.must_change ? null : twoStepCard()));
}

function twoStepCard() {
  const confirmSetup = (r) => formDialog({
    title: "Add PA-Packet to your authenticator app", submit: "Turn on",
    intro: ["In the app, add an account with a setup key and enter this key:",
      h("span", { class: "setup-key" }, r.secret.match(/.{1,4}/g).join(" ")),
      `Account: PA-Packet (${ME.username}), time-based. Then type the 6-digit code the app shows. On a computer that has an authenticator app, `,
      h("a", { href: r.uri }, "this link"), " may add it for you."],
    fields: [{ name: "code", label: "6-digit code", required: true, autocomplete: "one-time-code", inputmode: "numeric" }],
    onSubmit: async (v) => {
      await api("/api/account/two-step/confirm", v);
      const wasGated = gated();
      ME.two_step = true;
      toast("Two-step sign-in is on.", "ok");
      if (wasGated) location.hash = "#/"; else showAccount();
    },
  });
  const turnOn = () => formDialog({
    title: "Turn on two-step sign-in", submit: "Next",
    intro: "Signing in will also need a 6-digit code from an authenticator app on your phone, such as Google Authenticator, Microsoft Authenticator or 1Password.",
    fields: [{ name: "password", label: "Your password", kind: "password", required: true, autocomplete: "current-password" }],
    onSubmit: async (v) => confirmSetup(await api("/api/account/two-step", v)),
  });
  const turnOff = () => formDialog({
    title: "Turn off two-step sign-in", submit: "Turn off",
    fields: [{ name: "password", label: "Your password", kind: "password", required: true, autocomplete: "current-password" },
      { name: "code", label: "6-digit code from your app", required: true, autocomplete: "one-time-code", inputmode: "numeric" }],
    onSubmit: async (v) => { await api("/api/account/two-step/off", v); ME.two_step = false; toast("Two-step sign-in is off.", "ok"); showAccount(); },
  });
  return h("section", { class: "card" },
    h("div", { class: "card-head" }, h("h2", {}, "Two-step sign-in"), ME.two_step ? chip("approved", "On") : chip("none", "Off")),
    h("p", { class: "muted" }, ME.two_step ? "Signing in needs your password and a code from your authenticator app."
      : "With it on, signing in needs your password and a 6-digit code from an authenticator app on your phone."),
    ME.two_step_required && !ME.two_step ? notice("warn", "Required for your account", "An admin requires two-step sign-in. Set it up to continue.") : null,
    !ME.two_step ? btnIcon("key", "Turn on", { class: "primary", onclick: turnOn })
      : ME.two_step_required ? h("p", { class: "muted small" }, "An admin requires it, so it stays on. If you lose your phone, ask an admin to reset it.")
        : h("button", { class: "btn", type: "button", onclick: turnOff }, "Turn off"));
}

function notFound() {
  document.title = "Page not found · PA-Packet";
  show(h("h1", { class: "visually-hidden", tabindex: -1 }, "Page not found"),
    emptyState("help", "Page not found", "There is no page at this address, or your role cannot open it.",
      btnIcon("arrow-right", "Go to the packets", { href: "#/", class: "primary" })));
}

// ---------- navigation ----------

const menuButton = document.getElementById("menu");
function setNav(open, focus) {
  document.body.classList.toggle("nav-open", open);
  menuButton.setAttribute("aria-expanded", String(open));
  menuButton.setAttribute("aria-label", open ? "Close menu" : "Open menu");
  if (open) document.querySelector(".app-nav a:not([hidden])")?.focus();
  else if (focus) menuButton.focus();
}
menuButton.addEventListener("click", () => setNav(!document.body.classList.contains("nav-open"), true));
document.getElementById("scrim").addEventListener("click", () => setNav(false, true));
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && document.body.classList.contains("nav-open")) setNav(false, true); });

const skeleton = () => h("div", { class: "skeleton", role: "status" }, h("span", { class: "visually-hidden" }, "Loading"),
  h("div", { class: "sk title" }), h("div", { class: "sk line" }), h("div", { class: "sk block" }), h("div", { class: "sk block" }));

async function route() {
  clearTimeout(pollTimer);
  for (const d of document.querySelectorAll("dialog")) d.close();
  setNav(false);
  if (gated() && location.hash !== "#/account") { location.hash = "#/account"; return; }
  const hash = location.hash || "#/";
  const packet = hash.match(/^#\/packet\/([A-Za-z0-9.-]+)$/);
  const print = hash.match(/^#\/print\/([A-Za-z0-9.-]+)$/);
  const patient = hash.match(/^#\/patient\/([A-Za-z0-9.-]+)$/);
  const policy = hash.match(/^#\/policy\/([0-9A-Z]{5})\/([0-9]+)$/);
  const editor = hash.match(/^#\/policy-edit\/(new|[0-9A-Z]{5})(?:\/([0-9]+))?$/);
  const name = packet || print ? "packets" : patient ? "patients" : policy || editor ? "policies" : (hash.slice(2) || "packets");
  for (const a of document.querySelectorAll("[data-route]")) {
    if (a.dataset.route === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  view.replaceChildren(skeleton());
  window.scrollTo(0, 0);
  try {
    if (packet) await showPacket(packet[1], true);
    else if (print) await showPrint(print[1]);
    else if (patient) await showPatient(patient[1]);
    else if (policy) await showPolicy(policy[1], Number(policy[2]));
    else if (editor && can("edit_policy")) await showPolicyEditor(editor[1], editor[2]);
    else if (name === "policies") await showPolicies();
    else if (name === "patients") await showPatients();
    else if (name === "eval") await showEval();
    else if (name === "audit") await showAudit();
    else if (name === "users" && can("manage_users")) await showUsers();
    else if (name === "backups" && can("backup")) await showBackups();
    else if (name === "account") showAccount();
    else if (name === "packets") await showPackets();
    else notFound();
    view.querySelector("h1")?.focus({ preventScroll: true });
  } catch (x) {
    show(h("h1", { class: "visually-hidden", tabindex: -1 }, "This page could not load"),
      emptyState("alert", "This page could not load", x.message, btnIcon("refresh", "Try again", { class: "primary", onclick: route })));
    view.querySelector("h1")?.focus({ preventScroll: true });
  }
}

document.getElementById("signout").addEventListener("click", async () => {
  await api("/api/logout", {}).catch(() => {});
  location.href = "/";
});

(async () => {
  for (const el of document.querySelectorAll("[data-icon]")) el.replaceWith(icon(el.dataset.icon));
  try {
    ME = await api("/api/me");
    if (!gated()) OPTIONS = await api("/api/options");
  } catch (x) {
    show(h("h1", { class: "visually-hidden" }, "PA-Packet could not start"),
      emptyState("alert", "PA-Packet could not start", x.message, btnIcon("refresh", "Try again", { class: "primary", onclick: () => location.reload() })));
    return;
  }
  document.getElementById("who-name").textContent = ME.username;
  document.getElementById("who-role").textContent = LABEL[ME.role];
  document.getElementById("avatar").textContent = initials(ME.username);
  for (const a of document.querySelectorAll("[data-perm]")) a.hidden = !can(a.dataset.perm);
  window.addEventListener("hashchange", async () => {
    if (!OPTIONS && !gated()) OPTIONS = await api("/api/options");
    route();
  });
  route();
})();
