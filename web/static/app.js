"use strict";
// The PA-Packet app. Everything shown comes from the API; text is always added as text nodes, never as HTML.
// Buttons a role may not use are hidden, but the server checks every action itself.

const view = document.getElementById("view");
let ME = null;
let OPTIONS = null;
let pollTimer = null;
let PENDING_POLICY = null; // Claude's reading of pasted policy text, waiting for the editor

const LABEL = {
  met: "Met", not_met: "Not met", insufficient: "Insufficient",
  meets_criteria: "Meets criteria", does_not_meet: "Does not meet criteria", needs_more_information: "Needs more information",
  approved: "Approved", sent_back: "Sent back", in_review: "In review", not_reviewed: "Not reviewed", no_draft: "No draft yet",
  active: "Still taking", completed: "Finished", stopped: "Stopped early",
  admin: "Admin", staff: "Staff", reviewer: "Reviewer", viewer: "Viewer",
  draft: "Draft", discarded: "Discarded",
};
const ACTION = {
  login: "Signed in", login_failed: "Failed sign-in", logout: "Signed out", account_saved: "Account saved (command line)",
  password_changed: "Changed own password", user_added: "Added a user", role_changed: "Changed a role",
  user_disabled: "Disabled a user", user_enabled: "Enabled a user", password_reset: "Reset a password",
  create_patient: "Created a patient", load_sample_patient: "Loaded a sample patient", add_record: "Added a record",
  edit_record: "Edited a record", remove_record: "Removed a record (entered in error)", create_request: "Created a request",
  open_case: "Opened packet", open_packet: "Opened packet", run_agent: "Asked Claude to draft",
  agent_finished: "Claude finished drafting", review_answer: "Reviewed an answer", approve_packet: "Approved packet",
  send_back_packet: "Sent packet back", print_packet: "Printed or saved the packet as PDF",
  save_policy_draft: "Saved a policy draft", approve_policy: "Approved a policy version", discard_policy: "Discarded a policy draft",
  policy_from_text: "Asked Claude to draft rules from policy text", label_test_case: "Labelled a test case",
  remove_test_case: "Removed a test case", eval_started: "Started an evaluation run", eval_stopped: "Stopped an evaluation run",
  eval_finished: "Evaluation run finished",
  two_step_on: "Turned on two-step sign-in", two_step_off: "Turned off two-step sign-in",
  two_step_required: "Required two-step sign-in", two_step_not_required: "Stopped requiring two-step sign-in",
  two_step_reset: "Reset two-step sign-in", backup_made: "Made a backup", backup_failed: "Backup failed",
  backup_restored: "Restored a backup", import_test_patient: "Copied a patient from a hospital test system",
};
const RECORD_TYPES = ["Condition", "Encounter", "MedicationRequest", "Procedure", "Observation", "DocumentReference",
  "ServiceRequest", "FamilyMemberHistory"];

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
const chip = (value, text) => h("span", { class: `chip ${value || "none"}` }, text || LABEL[value] || value || "No answer");
const when = (iso) => (iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "");
const pct = (x) => (x == null ? "–" : `${Math.round(x * 1000) / 10}%`);
const can = (perm) => !!ME && ME.can.includes(perm);
// a new password, or two-step sign-in an admin requires, comes before anything else
const gated = () => ME.must_change || (ME.two_step_required && !ME.two_step);
// replaceChildren neither flattens arrays nor skips nulls
const show = (...nodes) => view.replaceChildren(...nodes.flat(Infinity).filter((n) => n != null && n !== false));
const facts = (pairs) => h("dl", { class: "facts" }, pairs.filter(([, v]) => v != null && v !== "")
  .map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
const head = (title, sub, ...actions) => h("div", { class: "page-head" },
  h("div", {}, h("h1", { tabindex: -1 }, title), sub ? h("p", { class: "muted" }, sub) : null),
  actions.length ? h("div", { class: "toolbar" }, actions) : null);

async function api(path, body) {
  let res;
  try {
    res = await fetch(path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("Cannot reach the PA-Packet server. Check that it is running, then try again.");
  }
  if (res.status === 401) {
    location.href = "/login";
    throw new Error("Signed out.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `${res.status} ${res.statusText}`);
  return data;
}

function describe(e) {
  const d = e.detail || {};
  const note = d.note ? ` · “${d.note}”` : "";
  switch (e.action) {
    case "review_answer":
      return `${d.criterion}: ${LABEL[d.status]}` +
        (d.status !== d.claude_status ? ` (Claude said ${LABEL[d.claude_status] || "nothing"})` : "") + note;
    case "approve_packet": case "send_back_packet":
      return `Outcome: ${LABEL[d.outcome] || d.outcome}${note}` +
        (d.self_entered ? " · this person also entered this patient's chart" : "");
    case "agent_finished": return d.error ? `Failed: ${d.error}` : `Draft: ${LABEL[d.decision] || d.decision}`;
    case "run_agent": return `Model: ${d.model}`;
    case "add_record": case "edit_record": case "create_request": return `${d.record} (${d.name}) · ${d.patient}`;
    case "remove_record": return `${d.record} (${d.name}) · reason: “${d.reason}”`;
    case "create_patient": case "load_sample_patient": return d.patient + (d.source ? ` from ${d.source}` : "");
    case "user_added": return `${d.user} as ${LABEL[d.role]}`;
    case "role_changed": return `${d.user}: ${LABEL[d.from]} → ${LABEL[d.to]}`;
    case "user_disabled": case "user_enabled": case "password_reset":
    case "two_step_required": case "two_step_not_required": case "two_step_reset": return d.user;
    case "backup_made": return `${d.file} · ${d.records} records${d.by === "automatic" ? " · automatic" : ""}`;
    case "backup_failed": return d.error;
    case "backup_restored": return `${d.file} · ${d.records} records · what was there before is in ${d.safety}`;
    case "import_test_patient": return `${d.patient} from ${d.source} · ${d.records} records`;
    case "login_failed": return d.reason || "";
    case "save_policy_draft": case "approve_policy": case "discard_policy":
      return `${d.service} · version ${d.version}` + (d.self_approved ? " · the approver also wrote this version" : "");
    case "policy_from_text": return `${d.chars} characters from “${d.source}” · ${d.quotes_found} of ${d.criteria} quotes found word for word`;
    case "label_test_case": return `${d.summary} · ` + Object.entries(d.labels || {}).map(([k, v]) => `${k}: ${LABEL[v]}`).join(", ");
    case "eval_started": return `${d.run}: ${d.cases} test cases (${d.which}) with ${d.model}`;
    case "eval_stopped": return d.run;
    case "eval_finished": return d.error ? `${d.run} failed: ${d.error}` : `${d.run}: ${d.scored} scored, ${d.not_scored} not scored · ` +
      `${pct(d.accuracy)} of answers right${d.stopped ? " · stopped early" : ""}`;
    default: return "";
  }
}

// A modal form. fields: [{name, label, kind, options, required, help, default, showIf, step}]
function formDialog({ title, intro, fields, values = {}, submit = "Save", busy, onSubmit, onChange }) {
  const dlg = h("dialog", { class: "dialog", "aria-labelledby": "dlg-title" });
  const err = h("div", { class: "alert error", role: "alert", hidden: true });
  const inputs = {};
  const rows = {};
  for (const f of fields) {
    const id = `f-${f.name}`;
    let input;
    if (f.kind === "select") input = h("select", { id }, f.options.map(([v, l]) => h("option", { value: v }, l)));
    else if (f.kind === "textarea") input = h("textarea", { id, rows: 7 });
    else if (f.kind === "checkbox") input = h("input", { id, type: "checkbox" });
    else {
      input = h("input", { id, type: f.kind || "text", step: f.step, autocomplete: f.autocomplete || "off",
        max: f.kind === "date" ? OPTIONS?.today : null });
    }
    const v = values[f.name] ?? f.default;
    if (f.kind === "checkbox") input.checked = !!v; else if (v != null) input.value = v;
    inputs[f.name] = input;
    rows[f.name] = f.kind === "checkbox"
      ? h("div", { class: "field check" }, input, h("label", { for: id }, f.label))
      : h("div", { class: "field" }, h("label", { for: id }, f.label, f.required ? null : h("span", { class: "muted small" }, " (optional)")),
        input, f.help ? h("div", { class: "muted small" }, f.help) : null);
  }
  const current = () => Object.fromEntries(Object.entries(inputs).map(([k, el]) => [k, el.type === "checkbox" ? el.checked : el.value]));
  const sync = () => { for (const f of fields) if (f.showIf) rows[f.name].hidden = !f.showIf(current()); };
  const save = h("button", { class: "btn primary", type: "submit" }, submit);
  const form = h("form", {
    onchange: (e) => { onChange?.(inputs, e.target.id.slice(2)); sync(); },
    onsubmit: async (e) => {
      e.preventDefault();
      save.disabled = true;
      if (busy) save.replaceChildren(h("span", { class: "spinner" }), ` ${busy}`);
      err.hidden = true;
      try {
        await onSubmit(current());
        dlg.close();
      } catch (x) { err.textContent = x.message; err.hidden = false; save.disabled = false; save.textContent = submit; }
    },
  }, h("h2", { id: "dlg-title" }, title), intro ? h("p", { class: "muted small" }, intro) : null,
  fields.map((f) => rows[f.name]), err,
  h("div", { class: "toolbar" }, save, h("button", { class: "btn", type: "button", onclick: () => dlg.close() }, "Cancel")));
  sync();
  dlg.append(form);
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
  inputs[fields[0]?.name]?.focus();  // not a link in the intro
  return dlg;
}

function infoDialog(title, ...body) {
  const dlg = h("dialog", { class: "dialog", "aria-labelledby": "info-title" },
    h("h2", { id: "info-title" }, title), body,
    h("div", { class: "toolbar" }, h("button", { class: "btn primary", type: "button", onclick: () => dlg.close() }, "Done")));
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
}

const draftChip = (p) => (p.queue ? chip("running", p.queue.state === "drafting" ? "Drafting…" : "Waiting for Claude")
  : p.draft_error ? chip("does_not_meet", "Draft failed") : chip(p.draft_decision || "no_draft"));

// ---------- packets ----------

async function showPackets() {
  const { packets } = await api("/api/packets");
  document.title = "Packets · PA-Packet";
  const count = (...s) => packets.filter((p) => s.includes(p.status)).length;
  const stat = (label, n) => h("div", { class: "card stat" }, h("div", { class: "n" }, n), h("div", { class: "muted small" }, label));
  const search = h("input", { type: "search", placeholder: "Search patient or request", "aria-label": "Search" });
  const status = h("select", { "aria-label": "Review status" }, [["", "All review states"], ["no_draft", "No draft yet"],
    ["not_reviewed", "Not reviewed"], ["in_review", "In review"], ["approved", "Approved"], ["sent_back", "Sent back"]]
    .map(([v, l]) => h("option", { value: v }, l)));
  const kind = h("select", { "aria-label": "Kind" }, [["", "All packets"], ["new", "Not test cases"], ["test", "Test cases"]]
    .map(([v, l]) => h("option", { value: v }, l)));
  const service = h("select", { "aria-label": "Service" }, [["", "All services"], ...OPTIONS.services]
    .map(([v, l]) => h("option", { value: v }, l)));
  const tbody = h("tbody", {});
  const render = () => {
    const q = search.value.trim().toLowerCase();
    const rows = packets.filter((p) => (!status.value || p.status === status.value)
      && (!kind.value || (kind.value === "test") === p.test_case) && (!service.value || p.cpt === service.value)
      && (!q || p.id.toLowerCase().includes(q) || (p.patient.name || "").toLowerCase().includes(q)));
    tbody.replaceChildren(...rows.map((p) => h("tr", { class: "clickable", onclick: () => { location.hash = `#/packet/${p.id}`; } },
      h("td", {}, h("a", { href: `#/packet/${p.id}`, class: "mono" }, p.id), p.test_case ? h("div", { class: "muted small" }, "test case") : null),
      h("td", {}, p.patient.name, h("div", { class: "muted small" }, `${p.patient.gender || ""} · born ${p.patient.birth_date || "?"}`)),
      h("td", { class: "small" }, p.service),
      h("td", { class: "small" }, p.date),
      h("td", {}, draftChip(p)),
      h("td", {}, !p.draft_decision ? "–" : p.citation_problems
        ? chip("not_met", `${p.citation_problems} problem${p.citation_problems > 1 ? "s" : ""}`) : chip("met", "All verified")),
      h("td", {}, chip(p.status)))));
    if (!rows.length) tbody.append(h("tr", {}, h("td", { colspan: 7, class: "muted" }, "No packets match.")));
  };
  for (const el of [search, status, kind, service]) el.addEventListener("input", render);
  render();
  view.replaceChildren(
    head("Prior-authorization packets", `${packets.length} packets · create new ones from a patient's chart`,
      can("edit_chart") ? h("a", { class: "btn primary", href: "#/patients" }, "New request") : null),
    h("div", { class: "stats" },
      stat("Drafted by Claude", `${packets.length - count("no_draft")}/${packets.length}`),
      stat("Waiting for review", count("not_reviewed", "in_review")), stat("Approved", count("approved")), stat("Sent back", count("sent_back"))),
    h("div", { class: "toolbar" }, search, service, status, kind),
    h("div", { class: "card table-card" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Request", "Patient", "Service", "Requested", "Claude's draft", "Citation check", "Review"]
        .map((t) => h("th", { scope: "col" }, t)))), tbody)));
}

// ---------- one packet ----------

function recordDetails(rec) {
  if (rec.missing) return h("div", { class: "alert error small" }, h("span", { class: "mono" }, rec.id), ` · ${rec.missing}`);
  const daysKey = Object.keys(rec).find((k) => k.endsWith("_days_before_request"));
  const skip = new Set(["id", "text", "preview", "name", "type"]);
  const rows = Object.entries(rec).filter(([k, v]) => !skip.has(k) && v != null && !(Array.isArray(v) && !v.length))
    .map(([k, v]) => [k.replaceAll("_", " "), Array.isArray(v) ? v.join("; ") : String(v)]);
  return h("details", { class: "record" },
    h("summary", {}, h("span", { class: "mono" }, rec.id), h("strong", {}, rec.name || rec.type || rec.relationship || ""),
      daysKey ? h("span", { class: "muted small" }, `${rec[daysKey]} days before request`) : null),
    h("div", {}, facts(rows), rec.preview && !rec.text ? h("p", { class: "muted small" }, rec.preview) : null,
      rec.text ? h("p", { class: "note-text" }, rec.text) : null));
}

const list = (items) => h("ul", { class: "plain-list" }, items.map((i) => h("li", {}, i)));
const ruleRows = (c) => [
  c.counts ? ["What counts", c.counts] : null,
  c.red_flags ? ["Red flags", list(c.red_flags)] : null,
  c.findings ? ["Findings that count", list(c.findings)] : null,
  ["Met", c.met], ["Not met", c.not_met], ["Insufficient", c.insufficient],
  c.source_quote ? ["From the source", `“${c.source_quote}”`] : null].filter(Boolean);
const ruleList = (c) => h("dl", { class: "rule-list" }, ruleRows(c).map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));

function rulesDetail(c) {
  return h("details", { class: "rules-detail" }, h("summary", {}, "What the policy counts as met, not met, insufficient"), ruleList(c));
}

function reviewBlock(c, answer, reviewed, ctx) {
  const box = h("div", { class: "review" });
  const summary = () => h("div", { class: "reviewed" },
    h("span", {}, reviewed.status === answer.status ? "✓ Confirmed" : "Changed to"), chip(reviewed.status),
    h("span", { class: "muted small" }, `by ${reviewed.by} · ${when(reviewed.at)}`),
    reviewed.note ? h("span", { class: "small" }, `“${reviewed.note}”`) : null,
    ctx.locked ? null : h("button", { class: "btn link small", type: "button", onclick: showForm }, "Change"));
  function showForm() {
    const current = reviewed?.status ?? answer.status;
    const note = h("textarea", { id: `note-${c.id}`, placeholder: "Required if you change Claude's answer." });
    note.value = reviewed?.note || "";
    const err = h("div", { class: "alert error", role: "alert", hidden: true });
    const save = h("button", { class: "btn primary small", type: "submit" }, "Confirm");
    const form = h("form", {
      onchange: () => { save.textContent = form.querySelector("input:checked")?.value === answer.status ? "Confirm" : "Save change"; },
      onsubmit: async (e) => {
        e.preventDefault();
        const status = form.querySelector("input:checked")?.value;
        save.disabled = true;
        try {
          await api(`/api/packets/${ctx.id}/review`, { draft: ctx.draft.id, criterion: c.id, status, note: note.value });
          await showPacket(ctx.id);
        } catch (x) { err.textContent = x.message; err.hidden = false; save.disabled = false; }
      },
    },
    h("fieldset", { class: "plain" }, h("legend", { class: "small" }, h("strong", {}, "Your answer")),
      h("div", { class: "seg" }, ["met", "not_met", "insufficient"].map((s) => h("label", {},
        h("input", { type: "radio", name: `status-${c.id}`, value: s, checked: current === s }), h("span", {}, LABEL[s]))))),
    h("label", { for: note.id, class: "small" }, "Note"), note, err,
    h("div", { class: "toolbar" }, save,
      reviewed ? h("button", { class: "btn small", type: "button", onclick: () => box.replaceChildren(summary()) }, "Cancel") : null));
    save.textContent = current === answer.status ? "Confirm" : "Save change";
    box.replaceChildren(form);
  }
  if (reviewed) box.append(summary());
  else if (!ctx.locked) showForm();
  return box;
}

function criterionCard(c, ctx) {
  const answer = ctx.draft.answers[c.id] || { status: null, citations: [], reason: "", problems: ["no answer"] };
  const reviewed = ctx.review.answers[c.id];
  return h("section", { class: "card criterion", "aria-labelledby": `q-${c.id}` },
    h("div", { class: "criterion-head" },
      h("div", {}, h("h2", { id: `q-${c.id}` }, c.question), h("span", { class: "id" }, c.id)),
      reviewed ? chip(reviewed.status) : chip("not_reviewed", "To review")),
    h("div", { class: "claude" },
      h("div", { class: "who" }, "Claude's answer"),
      h("div", {}, chip(answer.status), " ", answer.reason),
      answer.problems.length ? h("div", { class: "alert warn" }, h("strong", {}, "Citation check failed: "),
        answer.problems.join("; "), ". This answer counts as insufficient until you review it.") : null,
      answer.citations.length
        ? answer.citations.map((ref) => recordDetails(ctx.records[ref] || { id: ref, missing: "not loaded" }))
        : h("p", { class: "muted small" }, "No records cited.")),
    rulesDetail(c),
    can("review") ? reviewBlock(c, answer, reviewed, ctx) : null);
}

function decisionSection(ctx) {
  const dec = ctx.review.decision;
  if (dec) {
    const approved = dec.action === "approve_packet";
    return h("div", { class: `alert ${approved ? "ok" : "error"}`, role: "status" },
      h("strong", {}, approved ? "Approved" : "Sent back"), ` by ${dec.by} · ${when(dec.at)}. Outcome: `, chip(dec.outcome),
      dec.note ? ` · “${dec.note}”` : "", approved ? h("div", { class: "small" }, "This demo does not send anything to an insurer.") : null);
  }
  if (!can("review")) return h("p", { class: "muted" }, "Not decided yet. Your role can read packets but not review them.");
  const total = Object.keys(ctx.draft.answers).length;
  const done = Object.keys(ctx.review.answers).length;
  const ready = total > 0 && done === total;
  const note = h("textarea", { id: "decision-note", placeholder: "Note for the record. Required when sending back." });
  const err = h("div", { class: "alert error", role: "alert", hidden: true });
  const act = async (action, button) => {
    button.disabled = true;
    try {
      await api(`/api/packets/${ctx.id}/decision`, { draft: ctx.draft.id, action, note: note.value });
      await showPacket(ctx.id);
    } catch (x) { err.textContent = x.message; err.hidden = false; button.disabled = false; }
  };
  return h("section", { class: "card", "aria-labelledby": "decide-h" },
    h("h2", { id: "decide-h" }, "Decision"),
    ready ? h("p", {}, "Outcome of your reviewed answers: ", chip(ctx.review.outcome))
      : h("p", { class: "muted" }, `Review every answer first: ${done} of ${total} done.`),
    h("label", { for: "decision-note", class: "small" }, "Note"), note, err,
    h("div", { class: "toolbar" },
      h("button", { class: "btn primary", type: "button", disabled: !ready || ctx.stale, onclick: (e) => act("approve_packet", e.currentTarget) }, "Approve packet"),
      h("button", { class: "btn danger", type: "button", disabled: !ready, onclick: (e) => act("send_back_packet", e.currentTarget) }, "Send back")),
    h("p", { class: "muted small" }, "Approving marks the packet ready to submit. Nothing is sent anywhere."));
}

function draftButton(d) {
  if (!can("draft") || d.removed) return null;
  const label = d.queue ? (d.queue.state === "drafting" ? "Drafting…" : "Waiting for Claude") : d.draft ? "Ask Claude to redraft" : "Ask Claude to draft";
  return h("button", {
    class: "btn small", type: "button", disabled: !!d.queue,
    onclick: async (e) => {
      const button = e.currentTarget;
      if (!confirm("Claude will draft this packet on your Claude plan (about half a minute once it starts). Reviews of an older draft stay in the audit log. Continue?")) return;
      button.disabled = true;
      try { await api(`/api/packets/${d.id}/run`, {}); await showPacket(d.id); } catch (x) { alert(x.message); button.disabled = false; }
    },
  }, label);
}

function recordsBrowser(id) {
  const type = h("select", { "aria-label": "Record type" }, RECORD_TYPES.map((t) => h("option", { value: t }, t)));
  const contains = h("input", { type: "search", placeholder: "Contains, e.g. back or temperature", "aria-label": "Contains" });
  const out = h("div", {});
  const load = async (e) => {
    e?.preventDefault();
    out.replaceChildren(h("p", { class: "muted small" }, h("span", { class: "spinner" }), " Loading…"));
    try {
      const r = await api(`/api/packets/${id}/records?type=${encodeURIComponent(type.value)}&contains=${encodeURIComponent(contains.value)}`);
      out.replaceChildren(h("p", { class: "muted small" }, `${r.total} record${r.total === 1 ? "" : "s"}, newest first${r.truncated ? ` · ${r.truncated}` : ""}`),
        ...r.records.map((rec) => {
          const el = recordDetails(rec);
          if (rec.id.startsWith("DocumentReference/")) {
            el.addEventListener("toggle", async () => {
              if (!el.open || el.dataset.loaded) return;
              el.dataset.loaded = "1";
              try {
                const n = await api(`/api/packets/${id}/note?id=${encodeURIComponent(rec.id)}`);
                el.lastChild.append(h("p", { class: "note-text" }, n.text));
              } catch (x) { el.lastChild.append(h("div", { class: "alert error" }, x.message)); }
            });
          }
          return el;
        }));
    } catch (x) { out.replaceChildren(h("div", { class: "alert error" }, x.message)); }
  };
  return h("details", { class: "card", ontoggle: (e) => { if (e.currentTarget.open && !out.childNodes.length) load(); } },
    h("summary", {}, h("strong", {}, "All records Claude could see"), h("span", { class: "muted small" }, " · check any answer yourself")),
    h("form", { class: "toolbar", onsubmit: load }, type, contains, h("button", { class: "btn small", type: "submit" }, "Show")), out);
}

const splitIds = (text) => text.split(/[\s,]+/).filter(Boolean);

function testCaseCard(d) {
  const tc = d.test_case;
  const crit = d.policy.criteria;
  const policyMoved = d.policy.version !== d.current_policy_version;
  const label = () => formDialog({
    title: tc ? "Change the test-case labels" : "Make this packet a test case",
    intro: "Give the correct answer to each question and the records that show it. The evaluation scores Claude against these labels. The patient's chart is locked while the test case exists.",
    fields: [{ name: "summary", label: "What this case tests (one line)", required: true },
      ...crit.flatMap((c) => [
        { name: `${c.id}__status`, label: `${c.id}: correct answer`, kind: "select", required: true,
          options: [["", "Choose"], ["met", "Met"], ["not_met", "Not met"], ["insufficient", "Insufficient"]] },
        { name: `${c.id}__cites`, label: `${c.id}: records that show it`,
          help: "Record IDs separated by commas, like Condition/abc. Needed for met and not met." }])],
    values: Object.fromEntries([["summary", tc?.summary || ""], ...crit.flatMap((c) => [
      [`${c.id}__status`, tc?.expected[c.id]?.status || d.review.answers[c.id]?.status || ""],
      [`${c.id}__cites`, (tc?.expected[c.id]?.citations || d.draft?.answers?.[c.id]?.citations || []).join(", ")]])]),
    submit: tc ? "Save labels" : "Make test case",
    onSubmit: async (v) => {
      await api(`/api/packets/${d.id}/test-case`, { summary: v.summary, expected: Object.fromEntries(crit.map((c) =>
        [c.id, { status: v[`${c.id}__status`], citations: splitIds(v[`${c.id}__cites`]) }])) });
      await showPacket(d.id);
    },
  });
  const remove = async () => {
    if (!confirm("Remove this test case? Its labels stay in the audit log and the chart is unlocked.")) return;
    try { await api(`/api/packets/${d.id}/test-case/remove`, {}); await showPacket(d.id); } catch (x) { alert(x.message); }
  };
  const canLabel = can("review") && !d.removed && (!tc || tc.source === "app");
  return h("section", { class: "card" }, h("h2", {}, "Test case"),
    tc ? [h("p", { class: "small" }, tc.summary),
      h("dl", { class: "facts" }, crit.map((c) => [h("dt", { class: "mono" }, c.id), h("dd", {}, chip(tc.expected[c.id]?.status),
        h("div", { class: "mono small" }, (tc.expected[c.id]?.citations || []).join(", ")))])),
      h("p", { class: "muted small" }, tc.source === "app" ? `Labelled by ${tc.labeled_by} · ${when(tc.labeled_at)}` : "From eval/cases.json (change it there).")]
      : h("p", { class: "muted small" }, "Not a test case."),
    canLabel && policyMoved ? h("p", { class: "muted small" }, "Ask Claude to redraft under the current policy before labelling.") : null,
    canLabel && !policyMoved ? h("div", { class: "toolbar" },
      h("button", { class: "btn small", type: "button", onclick: label }, tc ? "Change labels" : "Make this a test case"),
      tc ? h("button", { class: "btn small danger", type: "button", onclick: remove }, "Remove") : null) : null);
}

function packetSide(d) {
  const counts = Object.entries(d.request.record_counts || {}).filter(([, n]) => n).map(([t, n]) => `${n} ${t}`).join(", ");
  const draft = d.draft;
  return h("aside", { class: "side" },
    h("section", { class: "card" }, h("h2", {}, "Patient and request"), facts([
      ["Patient", d.patient.name], ["Sex", d.patient.gender], ["Born", d.patient.birth_date], ["Order", d.request.name],
      ["Requested", d.request.authored], ["Status", d.request.status], ["Records", counts]]),
    h("a", { href: `#/patient/${d.patient.id}`, class: "small" }, "Open the patient's chart →")),
    h("section", { class: "card" }, h("h2", {}, "Policy"), facts([["Service", d.policy.service],
      ["Version", d.policy.version === d.current_policy_version ? `${d.policy.version} (in force)`
        : `${d.policy.version} (version ${d.current_policy_version} is now in force)`]]),
    h("a", { href: `#/policy/${d.policy.cpt}/${d.policy.version}`, class: "small" }, "Read the rules →")),
    testCaseCard(d),
    h("section", { class: "card" }, h("h2", {}, "Draft"),
      draft && !draft.error ? facts([["By", `Claude (${draft.model})`], ["Run", draft.run], ["Created", when(draft.created)],
        ["Turns", draft.turns], ["Took", draft.seconds != null ? `${draft.seconds} s` : null]])
        : h("p", { class: "muted small" }, "No usable draft yet."),
      draftButton(d)),
    h("section", { class: "card" }, h("h2", {}, "Audit trail"),
      d.audit.length ? h("ol", { class: "timeline" }, d.audit.map((e) => h("li", {},
        h("strong", {}, ACTION[e.action] || e.action), " ", h("span", { class: "muted" }, `${e.username || "system"} · ${when(e.at)}`),
        describe(e) ? h("div", { class: "small" }, describe(e)) : null)))
        : h("p", { class: "muted small" }, "Nothing yet.")));
}

async function showPacket(id, opened = false) {
  clearTimeout(pollTimer);
  const d = await api(`/api/packets/${encodeURIComponent(id)}${opened ? "?opened=1" : ""}`);
  if (location.hash !== `#/packet/${id}`) return;
  document.title = `${id} · PA-Packet`;
  const ctx = { id, draft: d.draft, review: d.review, records: d.records, stale: d.stale,
    locked: !!d.review.decision || d.removed };
  const main = h("div", {});
  if (d.removed) main.append(h("div", { class: "alert error" }, "This request was removed from the chart (entered in error)."));
  if (d.queue) {
    main.append(h("div", { class: "alert info", role: "status" }, h("span", { class: "spinner" }),
      d.queue.state === "drafting" ? " Claude is drafting this packet. This page updates by itself."
        : ` Waiting for Claude: ${d.queue.ahead} packet${d.queue.ahead === 1 ? "" : "s"} ahead. This page updates by itself.`));
  }
  if (d.stale && !d.review.decision) {
    main.append(h("div", { class: "alert warn" }, h("strong", {}, `${d.stale} `), "Ask Claude to redraft before approving."));
  }
  if (!d.draft) {
    main.append(h("div", { class: "card empty" }, h("p", {}, "Claude has not drafted this packet yet."), draftButton(d)));
  } else if (d.draft.error) {
    main.append(h("div", { class: "card" }, h("div", { class: "alert error" }, d.draft.error),
      d.draft.reply ? h("pre", { class: "note-text" }, d.draft.reply) : null));
  } else {
    main.append(...d.policy.criteria.map((c) => criterionCard(c, ctx)), decisionSection(ctx));
  }
  main.append(recordsBrowser(id));
  view.replaceChildren(
    h("div", { class: "page-head" }, h("div", {},
      h("a", { href: "#/", class: "small" }, "← All packets"),
      h("h1", { tabindex: -1 }, `${d.patient.name} · ${d.request.name}`),
      h("p", { class: "muted" }, `${d.request.id} · request date ${d.request.request_date}`)),
    h("div", { class: "toolbar" },
      d.draft?.decision ? h("div", {}, h("span", { class: "muted small" }, "Claude's draft: "), chip(d.draft.decision)) : null,
      h("a", { class: "btn small", href: `#/print/${id}` }, "Print or save as PDF"))),
    h("div", { class: "case-layout" }, main, packetSide(d)));
  if (d.queue) pollTimer = setTimeout(() => showPacket(id).catch(() => {}), 4000);
}

// ---------- patients ----------

async function showPatients() {
  document.title = "Patients · PA-Packet";
  const search = h("input", { type: "search", placeholder: "Search by name", "aria-label": "Search by name" });
  const tbody = h("tbody", {});
  const load = async (e) => {
    e?.preventDefault();
    tbody.replaceChildren(h("tr", {}, h("td", { colspan: 4, class: "muted" }, "Loading…")));
    const { patients } = await api(`/api/patients?q=${encodeURIComponent(search.value)}`);
    tbody.replaceChildren(...patients.map((p) => h("tr", { class: "clickable", onclick: () => { location.hash = `#/patient/${p.id}`; } },
      h("td", {}, h("a", { href: `#/patient/${p.id}` }, p.name || p.id)), h("td", {}, p.gender || ""),
      h("td", {}, p.birth_date || ""), h("td", {}, chip(p.locked ? "none" : "in_review", p.kind)))));
    if (!patients.length) tbody.append(h("tr", {}, h("td", { colspan: 4, class: "muted" }, "No patients match.")));
  };
  const newPatient = () => formDialog({
    title: "New patient", submit: "Create patient",
    intro: "A made-up person for testing. Never enter a real person's information.",
    fields: [
      { name: "given", label: "First name", required: true },
      { name: "family", label: "Last name", required: true },
      { name: "gender", label: "Sex", kind: "select", required: true, options: [["female", "Female"], ["male", "Male"], ["other", "Other"], ["unknown", "Unknown"]] },
      { name: "birth_date", label: "Birth date", kind: "date", required: true },
      { name: "synthetic", label: "This is a made-up patient, not a real person.", kind: "checkbox" }],
    onSubmit: async (v) => { const p = await api("/api/patients", v); location.hash = `#/patient/${p.id}`; },
  });
  const sample = async (e) => {
    const button = e.currentTarget;
    button.disabled = true;
    button.textContent = "Loading a sample patient… (up to a minute the first time)";
    try { const p = await api("/api/patients/sample", {}); location.hash = `#/patient/${p.id}`; } catch (x) {
      alert(x.message); button.disabled = false; button.textContent = "Add a sample patient";
    }
  };
  view.replaceChildren(
    head("Patients", "Open a patient to see the chart, add records and create a prior-authorization request.",
      can("edit_chart") ? h("button", { class: "btn primary", type: "button", onclick: newPatient }, "New patient") : null,
      can("edit_chart") ? h("button", { class: "btn", type: "button", onclick: sample }, "Add a sample patient") : null,
      can("edit_chart") ? h("button", { class: "btn", type: "button", onclick: testSystemDialog }, "Copy from a hospital test system") : null),
    h("form", { class: "toolbar", onsubmit: load }, search, h("button", { class: "btn small", type: "submit" }, "Search")),
    h("div", { class: "card table-card" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Name", "Sex", "Born", "Kind"].map((t) => h("th", { scope: "col" }, t)))), tbody)));
  await load();
}

const choices = (type, other) => [...OPTIONS.choices[type], ...(other ? [["other", "Other (type the name)"]] : [])];
const recordTitle = (s) => s.name || s.type || s.relationship || s.id;
const own = (chart, type) => [["", "None"], ...chart.sections[type].filter((r) => !r.removed)
  .map((r) => [r.summary.id, `${recordTitle(r.summary)} · ${r.summary.date || r.summary.onset || r.summary.recorded || ""}`])];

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
  { type: "DocumentReference", title: "Doctor's notes", add: "Add note", fields: (c) => [
    { name: "date", label: "Note date", kind: "date", required: true, default: OPTIONS.today },
    { name: "encounter", label: "Visit", kind: "select", options: own(c, "Encounter") },
    { name: "text", label: "Note", kind: "textarea", required: true }] },
  { type: "FamilyMemberHistory", title: "Family history", readOnly: true },
];

function recordLine(type, s) {
  switch (type) {
    case "Condition": return [s.onset ? `started ${s.onset}` : `recorded ${s.recorded}`, s.abated ? `ended ${s.abated}` : null, s.clinical_status];
    case "Encounter": return [s.date, s.in_person ? "in person" : "phone/video", s.reasons?.length ? `for ${s.reasons.join(", ")}` : null];
    case "MedicationRequest": return [`prescribed ${s.authored}`, LABEL[s.status] || s.status, (s.dosage || []).join("; ")];
    case "Procedure": return [`started ${s.start}`, s.end ? `ended ${s.end}` : "ongoing"];
    case "Observation": return [s.date, s.value];
    case "DocumentReference": return [s.date, s.preview];
    case "FamilyMemberHistory": return [s.relationship, (s.conditions || []).join(", ")];
    default: return [];
  }
}

async function showPatient(pid) {
  const c = await api(`/api/patients/${encodeURIComponent(pid)}`);
  if (location.hash !== `#/patient/${pid}`) return;
  const p = c.patient;
  const editable = can("edit_chart") && !p.locked;
  document.title = `${p.name} · PA-Packet`;
  const refresh = () => showPatient(pid);
  const post = (path, body) => api(`/api/patients/${encodeURIComponent(pid)}${path}`, body);
  const newRequest = () => formDialog({
    title: "New prior-authorization request", submit: "Create request",
    fields: [
      { name: "service", label: "Service", kind: "select", options: OPTIONS.services, required: true,
        help: "Services with an approved coverage policy." },
      { name: "date", label: "Request date", kind: "date", required: true, default: OPTIONS.today,
        help: "Every 'days before' in the policy counts back from this date." },
      { name: "reason", label: "For", kind: "select", options: own(c, "Condition") }],
    onSubmit: async (v) => { const r = await post("/records", { type: "ServiceRequest", form: v }); location.hash = `#/packet/${r.id.split("/")[1]}`; },
  });
  const row = (sec, r) => h("li", { class: `rec-row${r.removed ? " removed" : ""}` },
    h("div", {}, h("strong", {}, recordTitle(r.summary)), " ", h("span", { class: "mono muted small" }, r.summary.id),
      h("div", { class: "muted small" }, recordLine(sec.type, r.summary).filter(Boolean).join(" · "))),
    editable && !r.removed ? h("div", { class: "toolbar" },
      r.editable ? h("button", { class: "btn small", type: "button", onclick: () => formDialog({
        title: `Edit: ${recordTitle(r.summary)}`, fields: sec.fields(c), values: r.form, onChange: sec.onChange,
        intro: "Saving keeps the old version in the record's history.",
        onSubmit: async (v) => { await post(`/records/${r.summary.id}`, { form: v }); await refresh(); } }) }, "Edit") : null,
      h("button", { class: "btn small danger", type: "button", onclick: () => formDialog({
        title: `Remove: ${recordTitle(r.summary)}`, submit: "Mark as entered in error",
        intro: "The record stays in the history but Claude will no longer see it.",
        fields: [{ name: "reason", label: "Why is this record a mistake?", required: true }],
        onSubmit: async (v) => { await post(`/records/${r.summary.id}/remove`, v); await refresh(); } }) }, "Remove")) : null);
  const section = (sec) => {
    const rows = c.sections[sec.type] || [];
    const live = rows.filter((r) => !r.removed);
    const removed = rows.filter((r) => r.removed);
    if (sec.readOnly && !rows.length) return null;
    const list = h("ul", { class: "rec-list" }, live.slice(0, 15).map((r) => row(sec, r)));
    const more = live.length > 15 ? h("button", { class: "btn link small", type: "button", onclick: (e) => {
      list.replaceChildren(...live.map((r) => row(sec, r))); e.currentTarget.remove();
    } }, `Show all ${live.length}`) : null;
    return h("section", { class: "card chart-section", "aria-labelledby": `s-${sec.type}` },
      h("div", { class: "criterion-head" }, h("h2", { id: `s-${sec.type}` }, sec.title, h("span", { class: "muted small" }, ` (${live.length})`)),
        editable && !sec.readOnly ? h("button", { class: "btn small primary", type: "button", onclick: () => formDialog({
          title: sec.add, fields: sec.fields(c), onChange: sec.onChange, submit: "Add",
          onSubmit: async (v) => { await post("/records", { type: sec.type, form: v }); await refresh(); } }) }, sec.add) : null),
      live.length ? list : h("p", { class: "muted small" }, "None."), more,
      removed.length ? h("details", { class: "rules-detail" }, h("summary", {}, `Removed (entered in error): ${removed.length}`),
        h("ul", { class: "rec-list" }, removed.map((r) => row(sec, r)))) : null);
  };
  const requests = h("section", { class: "card chart-section", "aria-labelledby": "s-req" },
    h("div", { class: "criterion-head" }, h("h2", { id: "s-req" }, "Prior-authorization requests"),
      editable ? h("button", { class: "btn small primary", type: "button", onclick: newRequest }, "New request") : null),
    c.requests.length ? h("ul", { class: "rec-list" }, c.requests.map((r) => h("li", { class: `rec-row${r.removed ? " removed" : ""}` },
      h("div", {}, r.removed ? h("strong", {}, r.name) : h("a", { href: `#/packet/${r.packet}` }, h("strong", {}, r.name)),
        " ", h("span", { class: "mono muted small" }, r.packet),
        h("div", { class: "muted small" }, `requested ${r.authored}${r.removed ? " · removed" : ""}`)),
      r.removed ? null : h("div", { class: "toolbar" }, chip(r.draft_decision || "no_draft"), chip(r.status),
        editable ? h("button", { class: "btn small danger", type: "button", onclick: () => formDialog({
          title: "Remove this request", submit: "Mark as entered in error",
          fields: [{ name: "reason", label: "Why is this request a mistake?", required: true }],
          onSubmit: async (v) => { await post(`/records/ServiceRequest/${r.packet}/remove`, v); await refresh(); } }) }, "Remove") : null))))
      : h("p", { class: "muted small" }, "None yet."));
  show(
    h("div", { class: "page-head" }, h("div", {},
      h("a", { href: "#/patients", class: "small" }, "← All patients"),
      h("h1", { tabindex: -1 }, p.name || p.id),
      h("p", { class: "muted" }, `${p.gender || ""} · born ${p.birth_date || "?"} · `, chip(p.locked ? "none" : "in_review", p.kind)))),
    p.locked ? h("div", { class: "alert info" }, "This is a test-case patient. The chart is locked so the evaluation stays valid.") : null,
    !p.locked && !can("edit_chart") ? h("div", { class: "alert info" }, "Your role can read charts but not change them.") : null,
    requests, SECTIONS.map(section));
}

// ---------- coverage policies ----------

async function showPolicies() {
  const { policies } = await api("/api/policies");
  document.title = "Policies · PA-Packet";
  const fromText = () => formDialog({
    title: "Draft rules from policy text", submit: "Ask Claude to draft", busy: "Claude is reading the text (about a minute)…",
    intro: "Paste the section of a real insurer policy or clinical guideline for one service. Claude turns only that text into a checklist, and every rule must quote the sentence it comes from. Nothing is saved until you save it as a draft, and an admin must approve it before Claude uses it. This uses your Claude plan.",
    fields: [
      { name: "source_name", label: "Source: insurer or publisher, document, version or date", required: true },
      { name: "source_url", label: "Link to the source", kind: "url", required: true },
      { name: "text", label: "Policy text", kind: "textarea", required: true }],
    onSubmit: async (v) => { PENDING_POLICY = await api("/api/policies/from-text", v); location.hash = "#/policy-edit/new"; },
  });
  show(
    head("Coverage policies", "The rules Claude answers for each service. Claude only uses an approved version. Every change is a new version, and each packet keeps the version it was judged under.",
      can("edit_policy") ? h("a", { class: "btn primary", href: "#/policy-edit/new" }, "New service") : null,
      can("edit_policy") ? h("button", { class: "btn", type: "button", onclick: fromText }, "Draft from policy text") : null),
    h("div", { class: "card table-card" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Service", "CPT", "In force", "Draft", "Versions"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, policies.map((p) => {
        const inForce = p.versions.find((v) => v.version === p.active);
        const href = `#/policy/${p.cpt}/${p.active || p.latest}`;
        return h("tr", { class: "clickable", onclick: () => { location.hash = href; } },
          h("td", {}, h("a", { href }, p.service)), h("td", { class: "mono" }, p.cpt),
          h("td", {}, inForce ? [chip("approved", `Version ${p.active}`), h("div", { class: "muted small" },
            `approved by ${inForce.approved_by} · ${when(inForce.approved_at)}`)] : chip("none", "None approved")),
          h("td", {}, p.draft ? h("a", { href: `#/policy/${p.cpt}/${p.draft}` }, chip("in_review", `Version ${p.draft}`)) : "–"),
          h("td", {}, p.versions.length));
      })))));
}

const versionChip = (x, active) => (x.version === active ? chip("approved", "In force")
  : x.status === "draft" ? chip("in_review", "Draft") : x.status === "approved" ? chip("none", "Replaced") : chip("sent_back", "Discarded"));

async function showPolicy(cpt, version) {
  const v = await api(`/api/policies/${encodeURIComponent(cpt)}/${version}`);
  if (location.hash !== `#/policy/${cpt}/${version}`) return;
  const p = v.policy;
  document.title = `${p.service} v${version} · PA-Packet`;
  const draft = v.versions.find((x) => x.status === "draft");
  const act = async (path, question) => {
    if (!confirm(question)) return;
    try { await api(`/api/policies/${encodeURIComponent(cpt)}/${version}/${path}`, {}); await showPolicy(cpt, version); } catch (x) { alert(x.message); }
  };
  const isDraft = v.status === "draft";
  show(
    h("div", { class: "page-head" }, h("div", {},
      h("a", { href: "#/policies", class: "small" }, "← All policies"),
      h("h1", { tabindex: -1 }, p.service),
      h("p", { class: "muted" }, `CPT ${p.cpt} · version ${v.version} · `, versionChip(v, v.active))),
    h("div", { class: "toolbar" },
      isDraft && can("edit_policy") ? h("a", { class: "btn", href: `#/policy-edit/${cpt}` }, "Edit draft") : null,
      isDraft && can("approve_policy") ? h("button", { class: "btn primary", type: "button", onclick: () => act("approve",
        "Approve this version? Claude will use it for every new draft of this service. Packets drafted under an older version must be redrafted before they can be approved.") }, "Approve") : null,
      isDraft && can("edit_policy") ? h("button", { class: "btn danger", type: "button", onclick: () => act("discard",
        "Discard this draft? It stays in the version history.") }, "Discard") : null,
      !draft && can("edit_policy") && v.status !== "discarded" ? h("a", { class: "btn", href: `#/policy-edit/${cpt}/${version}` }, "Start a new version from this one") : null)),
    isDraft ? h("div", { class: "alert warn" }, "This is a draft. Claude does not use it until an admin approves it.") : null,
    !isDraft && draft ? h("div", { class: "alert info" }, "Version ", h("a", { href: `#/policy/${cpt}/${draft.version}` }, String(draft.version)), " is a draft waiting for approval.") : null,
    h("div", { class: "case-layout" },
      h("div", {},
        h("section", { class: "card" }, h("h2", {}, "Approval rule"), h("p", { class: "mono" }, p.approve_if),
          h("p", { class: "muted small" }, "Each answer is met, not met or insufficient. When the rule fails, the outcome is “needs more information” if insufficient answers could still make it pass, otherwise “does not meet criteria”.")),
        p.criteria.map((c) => h("section", { class: "card criterion" },
          h("div", { class: "criterion-head" }, h("div", {}, h("h2", {}, c.question), h("span", { class: "id" }, c.id))), ruleList(c)))),
      h("aside", { class: "side" },
        h("section", { class: "card" }, h("h2", {}, "About this version"), facts([
          ["Written by", (v.authors || []).join(", ")], ["Created", when(v.created_at)], ["Edited", when(v.edited_at)],
          ["Approved by", v.approved_by], ["Approved", when(v.approved_at)], ["Discarded by", v.discarded_by]]),
        p.note ? h("p", { class: "small muted spaced" }, p.note) : null),
        h("section", { class: "card" }, h("h2", {}, "Sources"), h("ul", { class: "plain-list small" }, p.sources.map((src) =>
          h("li", {}, h("a", { href: src.url, target: "_blank", rel: "noopener noreferrer" }, src.name))))),
        h("section", { class: "card" }, h("h2", {}, "Versions"), h("ol", { class: "timeline" }, [...v.versions].reverse().map((x) => h("li", {},
          x.version === v.version ? h("strong", {}, `Version ${x.version}`) : h("a", { href: `#/policy/${cpt}/${x.version}` }, `Version ${x.version}`),
          " ", versionChip(x, v.active), h("div", { class: "muted small" }, x.approved_by ? `approved by ${x.approved_by}`
            : `by ${(x.authors || []).join(", ")}`))))))));
}

async function showPolicyEditor(cpt, from) {
  let pol, base = null, quotes = null, title;
  if (cpt === "new") {
    const pending = PENDING_POLICY;
    PENDING_POLICY = null;
    pol = pending?.policy || { sources: [{}], criteria: [{}] };
    quotes = pending?.quotes || null;
    title = pending ? "Check the rules Claude drafted" : "New service";
  } else {
    const p = (await api("/api/policies")).policies.find((x) => x.cpt === cpt);
    if (!p) throw new Error("No such policy.");
    if (from && p.draft) throw new Error(`Version ${p.draft} is already a draft. Edit or discard it first.`);
    const version = from ? Number(from) : p.draft;
    if (!version) throw new Error("This policy has no draft to edit.");
    pol = (await api(`/api/policies/${encodeURIComponent(cpt)}/${version}`)).policy;
    base = from ? p.latest : p.draft;
    title = from ? `New version of ${pol.service}` : `Edit draft version ${p.draft}`;
  }
  const arr = (x) => (Array.isArray(x) ? x : []);
  document.title = `${title} · PA-Packet`;
  let n = 0;
  const control = (tag, value, attrs = {}) => {
    const el = h(tag, { id: `pe-${n++}`, ...(tag === "input" ? { type: "text" } : { rows: 3 }), ...attrs });
    el.value = value ?? "";
    return el;
  };
  const field = (label, el, help, optional) => h("div", { class: "field" },
    h("label", { for: el.id }, label, optional ? h("span", { class: "muted small" }, " (optional)") : null), el,
    help ? h("div", { class: "muted small" }, help) : null);

  const cptEl = control("input", pol.cpt, { disabled: cpt !== "new", class: "narrow-input", inputmode: "text" });
  const serviceEl = control("input", pol.service);
  const noteEl = control("textarea", pol.note);
  const ruleEl = control("input", pol.approve_if, { class: "mono" });

  const sources = [];
  const sourceBox = h("div", {});
  const addSource = (src = {}) => {
    const row = { name: control("input", src.name), url: control("input", src.url, { type: "url" }) };
    row.el = h("div", { class: "source-row" }, field("Source name", row.name), field("Link", row.url),
      h("button", { class: "btn small danger", type: "button", onclick: () => { sources.splice(sources.indexOf(row), 1); row.el.remove(); } }, "Remove"));
    sources.push(row);
    sourceBox.append(row.el);
  };
  arr(pol.sources).forEach(addSource);

  const crits = [];
  const critBox = h("div", {});
  const addCriterion = (c = {}) => {
    const listKey = c.red_flags ? "red_flags" : "findings";
    const row = {
      listKey, id: control("input", c.id, { class: "mono" }), question: control("input", c.question),
      counts: control("textarea", c.counts), list: control("textarea", arr(c[listKey]).join("\n"), { rows: 4 }),
      met: control("textarea", c.met), not_met: control("textarea", c.not_met), insufficient: control("textarea", c.insufficient),
      quote: control("textarea", c.source_quote),
    };
    const found = quotes && c.id in quotes ? quotes[c.id] : null;
    row.el = h("fieldset", { class: "card criterion-edit" },
      h("legend", {}, "Criterion"),
      found === true ? h("div", { class: "alert ok small" }, "✓ The quote below was found word for word in the text you pasted.") : null,
      found === false ? h("div", { class: "alert error small" }, "✗ The quote below was not found in the text you pasted. Check this rule against the source before saving.") : null,
      field("ID", row.id, "Used in the approval rule: a-z, 0-9 and _, like pain_duration."),
      field("Question", row.question),
      field("What counts", row.counts, "For example, which treatments count.", true),
      field(listKey === "red_flags" ? "Red flags, one per line" : "Findings that count, one per line", row.list, null, true),
      field("The answer is met when…", row.met), field("The answer is not met when…", row.not_met),
      field("The answer is insufficient when…", row.insufficient),
      field("Quote from the source", row.quote, "The sentence in the source this rule rests on.", true),
      h("button", { class: "btn small danger", type: "button", onclick: () => { crits.splice(crits.indexOf(row), 1); row.el.remove(); } }, "Remove criterion"));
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
  const form = h("form", { onsubmit: async (e) => {
    e.preventDefault();
    save.disabled = true;
    err.hidden = true;
    try {
      const policy = collect();
      if (cpt === "new") {
        const ex = (await api("/api/policies")).policies.find((x) => x.cpt === policy.cpt.toUpperCase());
        if (ex?.draft) throw new Error(`Version ${ex.draft} of the ${ex.service} policy is already a draft. Finish or discard it first.`);
        base = ex ? ex.latest : null; // a known CPT code: this becomes its next version
      }
      const r = await api("/api/policies", { policy, base_version: base });
      location.hash = `#/policy/${r.cpt}/${r.version}`;
    } catch (x) {
      err.textContent = x.message;
      err.hidden = false;
      save.disabled = false;
      err.scrollIntoView({ block: "center" });
    }
  } },
  h("section", { class: "card" }, h("h2", {}, "Service"),
    field("CPT code", cptEl, cpt === "new" ? "The procedure code on the request; it picks this policy." : null),
    field("Service name", serviceEl, "Shown on requests, like “MRI knee without contrast (CPT 73721)”."),
    field("Note", noteEl, "What the policy leaves out, and where its rules come from.", true)),
  h("section", { class: "card" }, h("h2", {}, "Sources"),
    h("p", { class: "muted small" }, "Rules must come from a real insurer policy or clinical guideline. Never invent them."),
    sourceBox, h("button", { class: "btn small", type: "button", onclick: () => addSource() }, "Add source")),
  h("h2", { class: "spaced" }, "Criteria"), critBox,
  h("button", { class: "btn small", type: "button", onclick: () => addCriterion() }, "Add criterion"),
  h("section", { class: "card spaced" }, h("h2", {}, "Approval rule"),
    field("Approve when", ruleEl, "Criterion IDs with “is met”, joined by AND and OR, with brackets. Example: xray is met AND (exam_findings is met OR conservative_care is met)")),
  err,
  h("div", { class: "toolbar spaced" }, save, h("a", { class: "btn", href: cpt === "new" ? "#/policies" : `#/policies` }, "Cancel")),
  h("p", { class: "muted small" }, "Saving makes a draft. Claude does not use it until an admin approves it."));
  show(h("div", { class: "page-head" }, h("div", {}, h("a", { href: "#/policies", class: "small" }, "← All policies"),
    h("h1", { tabindex: -1 }, title),
    quotes ? h("p", { class: "muted" }, "Claude drafted these rules from the text you pasted. Read every rule against the source and correct it before saving.") : null)),
  form);
}

// ---------- evaluation ----------

const bar = (fraction) => { const fill = h("span", {}); fill.style.width = `${Math.round((fraction || 0) * 100)}%`; return h("div", { class: "bar" }, fill); };

function casesTable(cases) {
  return h("div", { class: "card table-card" }, h("table", {},
    h("thead", {}, h("tr", {}, ["Case", "Service", "What it tests", "Correct answers"].map((t) => h("th", { scope: "col" }, t)))),
    h("tbody", {}, cases.map((c) => h("tr", {},
      h("td", {}, h("a", { href: `#/packet/${c.request.split("/")[1]}`, class: "mono" }, c.id),
        c.labeled_by ? h("div", { class: "muted small" }, `by ${c.labeled_by}`) : null),
      h("td", { class: "small" }, c.service || `CPT ${c.policy.cpt}`, h("div", { class: "muted" }, `labels for version ${c.policy.version}`),
        c.policy_changed ? h("div", { class: "alert warn small" }, "The policy has a newer version: check these labels.") : null),
      h("td", { class: "small" }, c.summary),
      h("td", {}, h("div", { class: "chips" }, Object.entries(c.expected).map(([k, e]) => chip(e.status, `${k}: ${LABEL[e.status]}`)))))))));
}

async function showEval() {
  clearTimeout(pollTimer);
  const { runs, running, cases } = await api("/api/eval");
  if (location.hash !== "#/eval") return;
  document.title = "Evaluation · PA-Packet";
  const appCases = cases.filter((c) => c.source === "app");
  const fileCases = cases.filter((c) => c.source === "file");
  const which = h("select", { "aria-label": "Test cases to run" }, [["all", `All test cases (${cases.length})`],
    ["app", `Made in the app (${appCases.length})`], ["file", `From eval/cases.json (${fileCases.length})`]]
    .map(([v, l]) => h("option", { value: v }, l)));
  const start = async (e) => {
    const n = { all: cases.length, app: appCases.length, file: fileCases.length }[which.value];
    if (!confirm(`Claude will answer ${n} test case${n === 1 ? "" : "s"}, two at a time, on your Claude plan: about ${Math.max(1, Math.round(n * 0.4))} minutes. Drafts made from a packet's own page are kept. Continue?`)) return;
    e.currentTarget.disabled = true;
    try { await api("/api/eval/start", { cases: which.value }); } catch (x) { alert(x.message); }
    await showEval();
  };
  const stop = async () => { try { await api("/api/eval/stop", {}); } catch (x) { alert(x.message); } await showEval(); };
  const runner = running
    ? h("section", { class: "card", role: "status" }, h("h2", {}, h("span", { class: "spinner" }), " Evaluation running"),
      h("p", { class: "small" }, `${running.run}: ${running.done} of ${running.total} test cases answered · started by ${running.by}. This page updates by itself.`),
      bar(running.done / running.total),
      running.stopping ? h("p", { class: "muted small spaced" }, "Stopping: cases already started will finish, then the run is scored.")
        : can("run_eval") ? h("button", { class: "btn small danger spaced", type: "button", onclick: stop }, "Stop") : null)
    : can("run_eval") ? h("section", { class: "card" }, h("h2", {}, "Run the evaluation"),
      h("p", { class: "muted small" }, "Claude answers each test case as it would a real packet, and every answer is scored against the hand labels: right when the status matches and it cites a labelled record, with no citation problems."),
      h("div", { class: "toolbar" }, which, h("button", { class: "btn primary", type: "button", onclick: start }, "Start run"))) : null;

  const mistakes = h("div", {});
  const claudeCell = (got) => (got.error ? h("span", { class: "small" }, got.error) : [chip(got.status),
    h("div", { class: "mono small" }, (got.citations || []).join(", ")),
    (got.problems || []).length ? h("div", { class: "small" }, got.problems.join("; ")) : null,
    got.reason ? h("div", { class: "small muted" }, got.reason) : null]);
  const row = (w) => h("tr", {},
    h("td", {}, h("a", { href: `#/packet/${w.request ? w.request.split("/")[1] : `${w.case}-mri`}`, class: "mono" }, w.case)),
    h("td", { class: "mono" }, w.criterion),
    h("td", {}, chip(w.expected.status), h("div", { class: "mono small" }, w.expected.citations.join(", "))),
    h("td", {}, claudeCell(w.got)));
  const showMistakes = (run) => mistakes.replaceChildren(
    h("h2", {}, `Wrong answers in ${run.run} (${run.wrong.length})`),
    run.wrong.length
      ? h("div", { class: "card table-card" }, h("table", {},
        h("thead", {}, h("tr", {}, ["Case", "Criterion", "Hand label", "Claude"].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", {}, run.wrong.map(row))))
      : h("p", { class: "muted" }, "None."));
  show(
    head("Evaluation", "Claude's answers scored against hand-labelled test cases. Mark any packet as a test case from its page."),
    runner,
    h("h2", { class: "spaced" }, "Runs"),
    runs.length ? h("div", { class: "runs" }, runs.map((r) => h("section", { class: "card" },
      h("div", { class: "criterion-head" }, h("h2", {}, r.run), h("span", { class: "muted small" }, `${r.model || ""} · ${when(r.saved)}`)),
      h("div", { class: "big" }, pct(r.answers.accuracy)),
      h("p", { class: "muted small" }, `${r.answers.correct}/${r.answers.total} answers right · decisions ${r.decisions.correct}/${r.decisions.total} (${pct(r.decisions.accuracy)})`),
      h("p", { class: "small" }, `Answers with citation problems: ${r.answers_with_citation_problems}` +
        (r.not_scored.length ? ` · not scored: ${r.not_scored.length > 6 ? `${r.not_scored.length} cases` : r.not_scored.join(", ")}` : "")),
      Object.entries(r.by_criterion).map(([c, t]) => h("div", { class: "small" }, h("span", { class: "mono" }, c), ` ${t.correct}/${t.total}`, bar(t.accuracy))),
      h("button", { class: "btn small spaced", type: "button", onclick: () => showMistakes(r) }, "Show wrong answers"))))
      : h("p", { class: "muted" }, "No runs yet."),
    mistakes,
    h("h2", { class: "spaced" }, `Test cases made in the app (${appCases.length})`),
    appCases.length ? casesTable(appCases) : h("p", { class: "muted small" }, "None yet. Open a packet and choose “Make this a test case”."),
    h("details", { class: "card spaced" }, h("summary", {}, h("strong", {}, `The ${fileCases.length} test cases from eval/cases.json`),
      h("span", { class: "muted small" }, " · read-only here; their charts are locked")), casesTable(fileCases)));
  if (runs.length) showMistakes(runs[0]);
  if (running) pollTimer = setTimeout(() => showEval().catch(() => {}), 5000);
}

// ---------- print / PDF ----------

function printRecord(rec) {
  if (rec.missing) return h("div", { class: "evidence" }, h("strong", { class: "mono" }, rec.id), ` · ${rec.missing}`);
  const skip = new Set(["id", "text", "preview", "name", "type"]);
  const rows = Object.entries(rec).filter(([k, v]) => !skip.has(k) && v != null && !(Array.isArray(v) && !v.length))
    .map(([k, v]) => [k.replaceAll("_", " "), Array.isArray(v) ? v.join("; ") : String(v)]);
  return h("div", { class: "evidence" }, h("div", {}, h("strong", {}, rec.name || rec.type || rec.relationship || ""), " ",
    h("span", { class: "mono small" }, rec.id)), facts(rows), rec.text ? h("p", { class: "note-text" }, rec.text) : null);
}

async function showPrint(id) {
  const d = await api(`/api/packets/${encodeURIComponent(id)}?print=1`);
  if (location.hash !== `#/print/${id}`) return;
  document.title = `Packet ${id} · ${d.patient.name}`; // browsers use the title as the PDF file name
  const dec = d.review.decision;
  const answers = d.draft?.answers || {};
  const final = (c) => d.review.answers[c.id];
  const outcome = dec ? dec.outcome : d.review.outcome || d.draft?.decision;
  const stamp = dec ? (dec.action === "approve_packet" ? ["ok", `Approved by ${dec.by} · ${when(dec.at)}`]
    : ["no", `Sent back by ${dec.by} · ${when(dec.at)}`]) : ["draft", "Not approved: draft for review"];
  show(
    h("div", { class: "toolbar no-print" }, h("a", { class: "btn", href: `#/packet/${id}` }, "← Back to the packet"),
      h("button", { class: "btn primary", type: "button", onclick: () => window.print() }, "Print or save as PDF"),
      h("span", { class: "muted small" }, "To get a PDF, choose “Save as PDF” as the printer.")),
    h("article", { class: "print-doc" },
      h("p", { class: "print-banner" }, "SYNTHETIC TEST DATA · not a real patient · research demo, not medical or billing advice"),
      h("div", { class: "print-head" }, h("div", {}, h("h1", { tabindex: -1 }, "Prior-authorization packet"),
        h("p", { class: "muted" }, `${d.request.name} · ${d.request.id}`)), h("p", { class: `stamp ${stamp[0]}` }, stamp[1])),
      h("div", { class: "print-grid" },
        h("section", {}, h("h2", {}, "Patient"), facts([["Name", d.patient.name], ["Sex", d.patient.gender],
          ["Born", d.patient.birth_date], ["Record", d.patient.ref]])),
        h("section", {}, h("h2", {}, "Request"), facts([["Service", d.request.name], ["Request date", d.request.request_date],
          ["Status", d.request.status], ["Policy", `${d.policy.service}, version ${d.policy.version}`],
          ["Outcome", outcome ? LABEL[outcome] || outcome : "No draft yet"]]))),
      d.stale && !dec ? h("p", { class: "alert warn" }, `${d.stale} Ask Claude to redraft before approving.`) : null,
      !d.draft || d.draft.error ? h("p", {}, "Claude has not drafted this packet yet.") : [
        h("h2", {}, "Answers"),
        h("table", { class: "print-table" }, h("thead", {}, h("tr", {}, ["Question", "Answer", "Reviewed by", "Evidence"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, d.policy.criteria.map((c) => h("tr", {}, h("td", {}, c.question),
            h("td", {}, chip(final(c)?.status || answers[c.id]?.status), final(c) && final(c).status !== answers[c.id]?.status
              ? h("div", { class: "small muted" }, `Claude said ${LABEL[answers[c.id]?.status] || "nothing"}`) : null),
            h("td", { class: "small" }, final(c) ? `${final(c).by} · ${when(final(c).at)}` : "Not reviewed"),
            h("td", { class: "mono small" }, (answers[c.id]?.citations || []).join(", ") || "–"))))),
        d.policy.criteria.map((c) => h("section", { class: "print-crit" },
          h("h3", {}, c.question, h("span", { class: "mono muted small" }, ` ${c.id}`)),
          h("p", {}, "Answer: ", chip(final(c)?.status || answers[c.id]?.status), final(c)?.note ? ` · reviewer's note: “${final(c).note}”` : ""),
          answers[c.id]?.reason ? h("p", { class: "small" }, h("strong", {}, "Claude's reason: "), answers[c.id].reason) : null,
          (answers[c.id]?.problems || []).length ? h("p", { class: "alert error small" }, `Citation check failed: ${answers[c.id].problems.join("; ")}`) : null,
          (answers[c.id]?.citations || []).map((ref) => printRecord(d.records[ref] || { id: ref, missing: "not loaded" })))),
      ],
      h("h2", {}, "Decision"),
      dec ? h("p", {}, `${dec.action === "approve_packet" ? "Approved" : "Sent back"} by ${dec.by} on ${when(dec.at)}. Outcome: `, chip(dec.outcome),
        dec.note ? ` · “${dec.note}”` : "") : h("p", {}, "Not decided yet."),
      h("h2", {}, "Audit trail"),
      h("ol", { class: "print-audit small" }, [...d.audit].reverse().map((e) => h("li", {}, `${when(e.at)} · ${e.username || "system"} · ${ACTION[e.action] || e.action}`,
        describe(e) ? ` · ${describe(e)}` : ""))),
      h("p", { class: "muted small spaced" }, `Printed by ${ME.username} on ${when(new Date().toISOString())} from PA-Packet. ` +
        `Sources of the policy: ${d.policy.sources.map((src) => src.name).join("; ")}. This demo does not send anything to an insurer.`)));
}

// ---------- audit log ----------

async function showAudit() {
  const { events } = await api("/api/audit");
  document.title = "Audit log · PA-Packet";
  view.replaceChildren(
    head("Audit log", "Every sign-in, chart change, Claude run, review and decision, newest first. The log cannot be edited or deleted."),
    h("div", { class: "card table-card" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Time", "User", "Action", "Packet", "Details"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, events.map((e) => h("tr", {},
        h("td", { class: "small" }, when(e.at)), h("td", {}, e.username || "system"), h("td", {}, ACTION[e.action] || e.action),
        h("td", {}, e.case_id ? (e.case_id.includes("-") ? h("a", { href: `#/packet/${e.case_id}`, class: "mono" }, e.case_id)
          : h("span", { class: "mono" }, e.case_id)) : e.detail.cpt && e.detail.version
          ? h("a", { href: `#/policy/${e.detail.cpt}/${e.detail.version}`, class: "small" }, `Policy ${e.detail.cpt} v${e.detail.version}`) : "–"),
        h("td", { class: "small" }, describe(e))))))));
}

// Search a hospital record system's public test server and copy one of its made-up patients.
function testSystemDialog() {
  const q = h("input", { id: "ts-q", type: "search", autocomplete: "off", spellcheck: "false" });
  const err = h("div", { class: "alert error", role: "alert", hidden: true });
  const results = h("div", { class: "spaced", "aria-live": "polite" });
  const find = h("button", { class: "btn primary", type: "submit" }, "Search");
  const buttons = () => results.querySelectorAll("button");
  const copy = async (p, button) => {
    for (const b of buttons()) b.disabled = true;
    err.hidden = true;
    button.replaceChildren(h("span", { class: "spinner" }), " Copying… (up to two minutes)");
    try {
      const local = await api("/api/test-system/import", { id: p.id });
      dlg.close();
      location.hash = `#/patient/${local.id}`;
    } catch (x) {
      err.textContent = x.message; err.hidden = false;
      for (const b of buttons()) b.disabled = false;
      button.textContent = "Copy";
    }
  };
  const search = async (e) => {
    e.preventDefault();
    err.hidden = true; find.disabled = true;
    results.replaceChildren(h("p", { class: "muted" }, h("span", { class: "spinner" }), " Searching the test server…"));
    try {
      const { patients } = await api(`/api/test-system/patients?q=${encodeURIComponent(q.value.trim())}`);
      results.replaceChildren(patients.length ? h("table", {}, h("tbody", {}, patients.map((p) => h("tr", {},
        h("td", {}, p.name || p.id, h("div", { class: "muted small" }, [p.gender, p.birth_date && `born ${p.birth_date}`, `ID ${p.id}`].filter(Boolean).join(" · "))),
        h("td", {}, h("button", { class: "btn small", type: "button", onclick: (ev) => copy(p, ev.currentTarget) }, "Copy"))))))
        : h("p", { class: "muted" }, "No test patients match."));
    } catch (x) { results.replaceChildren(); err.textContent = x.message; err.hidden = false; }
    find.disabled = false;
  };
  const dlg = h("dialog", { class: "dialog", "aria-labelledby": "ts-title" }, h("form", { onsubmit: search },
    h("h2", { id: "ts-title" }, "Copy a patient from a hospital test system"),
    h("p", { class: "muted small" }, "Searches Oracle Health's public test server, which holds made-up test patients only, " +
      "and copies one into this app with their conditions, visits, procedures, medicines, observations and plain-text notes. " +
      "Like a sample patient's, the copied records cannot be edited, only marked as entered in error. The name you type is " +
      "sent to that server, so never type a real person's name."),
    h("div", { class: "field" }, h("label", { for: "ts-q" }, "Name"), q, h("div", { class: "muted small" }, "For example: smart, peters")),
    err, h("div", { class: "toolbar" }, find, h("button", { class: "btn", type: "button", onclick: () => dlg.close() }, "Close")),
    results));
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
  const now = h("button", { class: "btn primary", type: "button", onclick: async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    b.replaceChildren(h("span", { class: "spinner" }), " Backing up… (about a minute)");
    try { await api("/api/backups", {}); } catch (x) { alert(x.message); }
    await showBackups();
  } }, "Back up now");
  show(head("Backups", "Everything the app keeps, in one file: patient records, accounts and the audit log, policies, " +
      `test cases, Claude's drafts and evaluation runs. The app makes one a day while it runs; the newest ${d.keep} are kept.`, now),
    failed ? h("div", { class: "alert error", role: "alert" }, `The last automatic backup failed (${when(d.last_failure.at)}): ${d.last_failure.error}. ` +
      "It is tried again every hour.") : null,
    !newest ? h("div", { class: "alert warn" }, "There is no backup yet.") : null,
    h("div", { class: "card table-card" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Backup", "Made", "By", "Records", "Size"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, d.backups.map((b) => h("tr", {}, h("td", { class: "mono" }, b.file), h("td", {}, when(b.created)),
        h("td", {}, b.by), h("td", {}, String(b.total_records)), h("td", {}, size(b.size))))))),
    h("div", { class: "card spaced" }, h("h2", {}, "Restore"),
      h("p", {}, "Restore runs on the server, with the app stopped. It first backs up what is there now, then puts the files and every record back:"),
      h("p", {}, h("code", {}, ".venv/Scripts/python -m pa_packet.backup restore output/backups/FILE.zip")),
      h("p", { class: "muted small" }, `Backups are kept in ${d.folder}. A backup on the same disk does not survive that disk failing: ` +
        "copy them somewhere else now and then, or set PA_BACKUP_DIR to a folder on another disk.")));
}

// ---------- users and account ----------

async function showUsers() {
  const { users } = await api("/api/users");
  document.title = "Users · PA-Packet";
  const roleOptions = [["admin", "Admin"], ["staff", "Staff"], ["reviewer", "Reviewer"], ["viewer", "Viewer"]];
  const tempShown = (title, name, temp) => infoDialog(title,
    h("p", {}, `Give this temporary password to ${name}. They must choose a new one when they first sign in. It is not shown again.`),
    h("p", { class: "temp-password mono" }, temp));
  const act = async (username, body) => {
    try {
      const r = await api(`/api/users/${encodeURIComponent(username)}`, body);
      if (r.temp_password) tempShown("Password reset", username, r.temp_password);
    } catch (x) { alert(x.message); }
    await showUsers();
  };
  const add = () => formDialog({
    title: "Add a user", submit: "Add user",
    fields: [{ name: "username", label: "Username", required: true, help: "2 to 32 of a-z, 0-9, _ . -" },
      { name: "role", label: "Role", kind: "select", options: roleOptions, required: true, default: "reviewer" }],
    onSubmit: async (v) => { const r = await api("/api/users", v); await showUsers(); tempShown("User added", r.username, r.temp_password); },
  });
  view.replaceChildren(
    head("Users", "Admin: staff enter charts and requests; reviewers review and decide; viewers can only read. " +
      "Two-step sign-in asks for a code from an authenticator app as well as the password.",
      h("button", { class: "btn primary", type: "button", onclick: add }, "Add a user")),
    h("div", { class: "card table-card" }, h("table", {},
      h("thead", {}, h("tr", {}, ["User", "Role", "Status", "Two-step sign-in", ""].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, users.map((u) => {
        const self = u.username === ME.username;
        const role = h("select", { "aria-label": `Role of ${u.username}`, disabled: self,
          onchange: (e) => act(u.username, { action: "role", role: e.currentTarget.value }) },
        roleOptions.map(([v, l]) => h("option", { value: v }, l)));
        role.value = u.role;
        return h("tr", {},
          h("td", {}, u.username, self ? h("span", { class: "muted small" }, " (you)") : null),
          h("td", {}, role),
          h("td", {}, u.disabled ? chip("sent_back", "Disabled") : u.must_change ? chip("in_review", "Must set password") : chip("approved", "Active")),
          h("td", {}, u.two_step ? chip("approved", "On") : u.two_step_required ? chip("in_review", "Required, not set up") : chip("none", "Off"),
            u.two_step && u.two_step_required ? h("div", { class: "muted small" }, "Required") : null),
          h("td", {}, h("div", { class: "toolbar" },
            h("button", { class: "btn small", type: "button", onclick: () => act(u.username, { action: "reset_password" }) }, "Reset password"),
            h("button", { class: "btn small", type: "button", onclick: () => act(u.username, { action: u.two_step_required ? "allow_without_two_step" : "require_two_step" }) },
              u.two_step_required ? "Stop requiring two-step" : "Require two-step"),
            u.two_step && !self ? h("button", { class: "btn small", type: "button", onclick: () => {
              if (confirm(`Reset two-step sign-in for ${u.username}? Use this when they lost their phone. They are signed out and set up their app again.`)) act(u.username, { action: "reset_two_step" });
            } }, "Reset two-step") : null,
            self ? null : h("button", { class: `btn small${u.disabled ? "" : " danger"}`, type: "button",
              onclick: () => act(u.username, { action: u.disabled ? "enable" : "disable" }) }, u.disabled ? "Enable" : "Disable"))));
      })))));
}

function showAccount() {
  document.title = "My account · PA-Packet";
  const current = h("input", { id: "pw-current", type: "password", autocomplete: "current-password" });
  const next = h("input", { id: "pw-new", type: "password", autocomplete: "new-password" });
  const again = h("input", { id: "pw-again", type: "password", autocomplete: "new-password" });
  const msg = h("div", { role: "alert" });
  const form = h("form", { class: "card narrow", onsubmit: async (e) => {
    e.preventDefault();
    msg.className = "alert error";
    if (next.value !== again.value) { msg.textContent = "The new passwords differ."; return; }
    try {
      await api("/api/account/password", { current: current.value, new: next.value });
      ME.must_change = false;
      msg.className = "alert ok";
      msg.textContent = "Password changed. Other sessions of your account were signed out.";
      form.reset();
    } catch (x) { msg.textContent = x.message; }
  } },
  h("h2", {}, "Change password"),
  h("div", { class: "field" }, h("label", { for: current.id }, ME.must_change ? "Temporary password" : "Current password"), current),
  h("div", { class: "field" }, h("label", { for: next.id }, "New password (10 or more characters)"), next),
  h("div", { class: "field" }, h("label", { for: again.id }, "New password again"), again),
  msg, h("button", { class: "btn primary", type: "submit" }, "Change password"));
  show(head("My account", `${ME.username} · ${LABEL[ME.role]}`),
    ME.must_change ? h("div", { class: "alert warn" }, "Choose your own password before you continue.") : null, form,
    ME.must_change ? null : twoStepCard());
}

function twoStepCard() {
  const confirmSetup = (r) => formDialog({
    title: "Add PA-Packet to your authenticator app", submit: "Turn on",
    intro: ["In the app, add an account with a setup key and enter this key:",
      h("span", { class: "setup-key mono" }, r.secret.match(/.{1,4}/g).join(" ")),
      `Account: PA-Packet (${ME.username}), time-based. Then type the 6-digit code the app shows. On a computer that has an authenticator app, `,
      h("a", { href: r.uri }, "this link"), " may add it for you."],
    fields: [{ name: "code", label: "6-digit code", required: true, autocomplete: "one-time-code" }],
    onSubmit: async (v) => {
      await api("/api/account/two-step/confirm", v);
      const wasGated = gated();
      ME.two_step = true;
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
      { name: "code", label: "6-digit code from your app", required: true, autocomplete: "one-time-code" }],
    onSubmit: async (v) => { await api("/api/account/two-step/off", v); ME.two_step = false; showAccount(); },
  });
  return h("div", { class: "card narrow spaced" },
    h("h2", {}, "Two-step sign-in ", ME.two_step ? chip("approved", "On") : chip("none", "Off")),
    h("p", { class: "muted small" }, ME.two_step ? "Signing in needs your password and a code from your authenticator app."
      : "With it on, signing in needs your password and a 6-digit code from an authenticator app on your phone."),
    ME.two_step_required && !ME.two_step ? h("div", { class: "alert warn" }, "An admin requires two-step sign-in for your account. Set it up to continue.") : null,
    !ME.two_step ? h("button", { class: "btn primary", type: "button", onclick: turnOn }, "Turn on")
      : ME.two_step_required ? h("p", { class: "muted small" }, "An admin requires it, so it stays on. If you lose your phone, ask an admin to reset it.")
        : h("button", { class: "btn", type: "button", onclick: turnOff }, "Turn off"));
}

function notFound() {
  document.title = "Page not found · PA-Packet";
  show(head("Page not found", "There is no page at this address, or your role cannot open it."),
    h("a", { class: "btn primary", href: "#/" }, "Go to the packets"));
}

// ---------- routing ----------

async function route() {
  clearTimeout(pollTimer);
  for (const d of document.querySelectorAll("dialog")) d.close();
  if (gated() && location.hash !== "#/account") { location.hash = "#/account"; return; }
  const hash = location.hash || "#/";
  const packet = hash.match(/^#\/packet\/([A-Za-z0-9.-]+)$/);
  const print = hash.match(/^#\/print\/([A-Za-z0-9.-]+)$/);
  const patient = hash.match(/^#\/patient\/([A-Za-z0-9.-]+)$/);
  const policy = hash.match(/^#\/policy\/([0-9A-Z]{5})\/([0-9]+)$/);
  const editor = hash.match(/^#\/policy-edit\/(new|[0-9A-Z]{5})(?:\/([0-9]+))?$/);
  const name = packet || print ? "packets" : patient ? "patients" : policy || editor ? "policies" : (hash.slice(2) || "packets");
  for (const a of document.querySelectorAll(".app-nav a")) {
    if (a.dataset.route === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  view.replaceChildren(h("p", { class: "muted" }, h("span", { class: "spinner" }), " Loading…"));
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
    view.replaceChildren(h("div", { class: "alert error", role: "alert" }, x.message),
      h("button", { class: "btn", type: "button", onclick: route }, "Try again"));
  }
}

document.getElementById("signout").addEventListener("click", async () => {
  await api("/api/logout", {}).catch(() => {});
  location.href = "/";
});

(async () => {
  try {
    ME = await api("/api/me");
    if (!gated()) OPTIONS = await api("/api/options");
  } catch (x) {
    view.replaceChildren(h("div", { class: "alert error", role: "alert" }, x.message),
      h("button", { class: "btn", type: "button", onclick: () => location.reload() }, "Try again"));
    return;
  }
  document.getElementById("who").textContent = `${ME.username} · ${LABEL[ME.role]}`;
  for (const a of document.querySelectorAll("[data-perm]")) a.hidden = !can(a.dataset.perm);
  window.addEventListener("hashchange", async () => {
    if (!OPTIONS && !gated()) OPTIONS = await api("/api/options");
    route();
  });
  route();
})();
