"use strict";
// The PA-Packet app. Everything shown comes from the API; text is always added as text nodes, never as HTML.
// Buttons a role may not use are hidden, but the server checks every action itself.

const view = document.getElementById("view");
let ME = null;
let OPTIONS = null;
let pollTimer = null;

const LABEL = {
  met: "Met", not_met: "Not met", insufficient: "Insufficient",
  meets_criteria: "Meets criteria", does_not_meet: "Does not meet criteria", needs_more_information: "Needs more information",
  approved: "Approved", sent_back: "Sent back", in_review: "In review", not_reviewed: "Not reviewed", no_draft: "No draft yet",
  active: "Still taking", completed: "Finished", stopped: "Stopped early",
  admin: "Admin", staff: "Staff", reviewer: "Reviewer", viewer: "Viewer",
};
const ACTION = {
  login: "Signed in", login_failed: "Failed sign-in", logout: "Signed out", account_saved: "Account saved (command line)",
  password_changed: "Changed own password", user_added: "Added a user", role_changed: "Changed a role",
  user_disabled: "Disabled a user", user_enabled: "Enabled a user", password_reset: "Reset a password",
  create_patient: "Created a patient", load_sample_patient: "Loaded a sample patient", add_record: "Added a record",
  edit_record: "Edited a record", remove_record: "Removed a record (entered in error)", create_request: "Created a request",
  open_case: "Opened packet", open_packet: "Opened packet", run_agent: "Asked Claude to draft",
  agent_finished: "Claude finished drafting", review_answer: "Reviewed an answer", approve_packet: "Approved packet",
  send_back_packet: "Sent packet back",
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
// replaceChildren neither flattens arrays nor skips nulls
const show = (...nodes) => view.replaceChildren(...nodes.flat(Infinity).filter((n) => n != null && n !== false));
const facts = (pairs) => h("dl", { class: "facts" }, pairs.filter(([, v]) => v != null && v !== "")
  .map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
const head = (title, sub, ...actions) => h("div", { class: "page-head" },
  h("div", {}, h("h1", { tabindex: -1 }, title), sub ? h("p", { class: "muted" }, sub) : null),
  actions.length ? h("div", { class: "toolbar" }, actions) : null);

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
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
    case "user_disabled": case "user_enabled": case "password_reset": return d.user;
    case "login_failed": return d.reason || "";
    default: return "";
  }
}

// A modal form. fields: [{name, label, kind, options, required, help, default, showIf, step}]
function formDialog({ title, intro, fields, values = {}, submit = "Save", onSubmit, onChange }) {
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
      err.hidden = true;
      try {
        await onSubmit(current());
        dlg.close();
      } catch (x) { err.textContent = x.message; err.hidden = false; save.disabled = false; }
    },
  }, h("h2", { id: "dlg-title" }, title), intro ? h("p", { class: "muted small" }, intro) : null,
  fields.map((f) => rows[f.name]), err,
  h("div", { class: "toolbar" }, save, h("button", { class: "btn", type: "button", onclick: () => dlg.close() }, "Cancel")));
  sync();
  dlg.append(form);
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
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
  const kind = h("select", { "aria-label": "Kind" }, [["", "All packets"], ["new", "Created in the app"], ["test", "Test cases"]]
    .map(([v, l]) => h("option", { value: v }, l)));
  const tbody = h("tbody", {});
  const render = () => {
    const q = search.value.trim().toLowerCase();
    const rows = packets.filter((p) => (!status.value || p.status === status.value)
      && (!kind.value || (kind.value === "test") === p.test_case)
      && (!q || p.id.toLowerCase().includes(q) || (p.patient.name || "").toLowerCase().includes(q)));
    tbody.replaceChildren(...rows.map((p) => h("tr", { class: "clickable", onclick: () => { location.hash = `#/packet/${p.id}`; } },
      h("td", {}, h("a", { href: `#/packet/${p.id}`, class: "mono" }, p.id), p.test_case ? h("div", { class: "muted small" }, "test case") : null),
      h("td", {}, p.patient.name, h("div", { class: "muted small" }, `${p.patient.gender || ""} · born ${p.patient.birth_date || "?"}`)),
      h("td", { class: "small" }, p.date),
      h("td", {}, draftChip(p)),
      h("td", {}, !p.draft_decision ? "–" : p.citation_problems
        ? chip("not_met", `${p.citation_problems} problem${p.citation_problems > 1 ? "s" : ""}`) : chip("met", "All verified")),
      h("td", {}, chip(p.status)))));
    if (!rows.length) tbody.append(h("tr", {}, h("td", { colspan: 6, class: "muted" }, "No packets match.")));
  };
  for (const el of [search, status, kind]) el.addEventListener("input", render);
  render();
  view.replaceChildren(
    head("Prior-authorization packets", `${packets.length} packets · create new ones from a patient's chart`,
      can("edit_chart") ? h("a", { class: "btn primary", href: "#/patients" }, "New request") : null),
    h("div", { class: "stats" },
      stat("Drafted by Claude", `${packets.length - count("no_draft")}/${packets.length}`),
      stat("Waiting for review", count("not_reviewed", "in_review")), stat("Approved", count("approved")), stat("Sent back", count("sent_back"))),
    h("div", { class: "toolbar" }, search, status, kind),
    h("div", { class: "card table-card" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Request", "Patient", "Requested", "Claude's draft", "Citation check", "Review"]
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

function rulesDetail(c) {
  const extra = c.counts ? [["What counts as treatment", c.counts]] : c.red_flags ? [["Red flags", c.red_flags.join("; ")]] : [];
  return h("details", { class: "rules-detail" }, h("summary", {}, "What the policy counts as met, not met, insufficient"),
    h("dl", {}, [...extra, ["Met", c.met], ["Not met", c.not_met], ["Insufficient", c.insufficient]]
      .map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)])));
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

function packetSide(d) {
  const counts = Object.entries(d.request.record_counts || {}).filter(([, n]) => n).map(([t, n]) => `${n} ${t}`).join(", ");
  const draft = d.draft;
  return h("aside", { class: "side" },
    h("section", { class: "card" }, h("h2", {}, "Patient and request"), facts([
      ["Patient", d.patient.name], ["Sex", d.patient.gender], ["Born", d.patient.birth_date], ["Order", d.request.name],
      ["Requested", d.request.authored], ["Status", d.request.status], ["Records", counts]]),
    h("a", { href: `#/patient/${d.patient.id}`, class: "small" }, "Open the patient's chart →")),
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
    main.append(h("div", { class: "alert warn" }, h("strong", {}, "The chart changed after Claude drafted this packet. "),
      "Ask Claude to redraft before approving."));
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
    d.draft?.decision ? h("div", {}, h("span", { class: "muted small" }, "Claude's draft: "), chip(d.draft.decision)) : null),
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
      can("edit_chart") ? h("button", { class: "btn", type: "button", onclick: sample }, "Add a sample patient") : null),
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
      { name: "service", label: "Service", kind: "select", options: OPTIONS.choices.ServiceRequest, required: true },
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

// ---------- evaluation ----------

async function showEval() {
  const { runs } = await api("/api/eval");
  document.title = "Evaluation · PA-Packet";
  const top = head("Evaluation", "Claude's answers scored against the hand-labeled test cases. An answer is right when the status matches and it cites a labeled record, with no citation problems.");
  if (!runs.length) {
    view.replaceChildren(top, h("div", { class: "card empty" }, h("p", {}, "No runs yet."),
      h("code", {}, ".venv/Scripts/python scripts/run_eval.py --run baseline")));
    return;
  }
  const mistakes = h("div", {});
  const claudeCell = (got) => (got.error ? h("span", { class: "small" }, got.error) : [chip(got.status),
    h("div", { class: "mono small" }, (got.citations || []).join(", ")),
    (got.problems || []).length ? h("div", { class: "small" }, got.problems.join("; ")) : null,
    got.reason ? h("div", { class: "small muted" }, got.reason) : null]);
  const row = (w) => h("tr", {},
    h("td", {}, h("a", { href: `#/packet/${w.case}-mri`, class: "mono" }, w.case)),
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
  view.replaceChildren(top,
    h("div", { class: "runs" }, runs.map((r) => h("section", { class: "card" },
      h("div", { class: "criterion-head" }, h("h2", {}, r.run), h("span", { class: "muted small" }, `${r.model || ""} · ${when(r.saved)}`)),
      h("div", { class: "big" }, pct(r.answers.accuracy)),
      h("p", { class: "muted small" }, `${r.answers.correct}/${r.answers.total} answers right · decisions ${r.decisions.correct}/${r.decisions.total} (${pct(r.decisions.accuracy)})`),
      h("p", { class: "small" }, `Answers with citation problems: ${r.answers_with_citation_problems}` +
        (r.not_scored.length ? ` · not scored: ${r.not_scored.join(", ")}` : "")),
      Object.entries(r.by_criterion).map(([c, t]) => {
        const fill = h("span", {});
        fill.style.width = `${t.accuracy * 100}%`;
        return h("div", { class: "small" }, h("span", { class: "mono" }, c), ` ${t.correct}/${t.total}`, h("div", { class: "bar" }, fill));
      }),
      h("button", { class: "btn small spaced", type: "button", onclick: () => showMistakes(r) }, "Show wrong answers")))),
    mistakes);
  showMistakes(runs[0]);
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
          : h("span", { class: "mono" }, e.case_id)) : "–"),
        h("td", { class: "small" }, describe(e))))))));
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
    head("Users", "Admin: staff enter charts and requests; reviewers review and decide; viewers can only read.",
      h("button", { class: "btn primary", type: "button", onclick: add }, "Add a user")),
    h("div", { class: "card table-card" }, h("table", {},
      h("thead", {}, h("tr", {}, ["User", "Role", "Status", ""].map((t) => h("th", { scope: "col" }, t)))),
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
          h("td", {}, h("div", { class: "toolbar" },
            h("button", { class: "btn small", type: "button", onclick: () => act(u.username, { action: "reset_password" }) }, "Reset password"),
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
    ME.must_change ? h("div", { class: "alert warn" }, "Choose your own password before you continue.") : null, form);
}

// ---------- routing ----------

async function route() {
  clearTimeout(pollTimer);
  for (const d of document.querySelectorAll("dialog")) d.close();
  if (ME.must_change && location.hash !== "#/account") { location.hash = "#/account"; return; }
  const hash = location.hash || "#/";
  const packet = hash.match(/^#\/packet\/([A-Za-z0-9.-]+)$/);
  const patient = hash.match(/^#\/patient\/([A-Za-z0-9.-]+)$/);
  const name = packet ? "packets" : patient ? "patients" : (hash.slice(2) || "packets");
  for (const a of document.querySelectorAll(".app-nav a")) {
    if (a.dataset.route === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  view.replaceChildren(h("p", { class: "muted" }, h("span", { class: "spinner" }), " Loading…"));
  try {
    if (packet) await showPacket(packet[1], true);
    else if (patient) await showPatient(patient[1]);
    else if (name === "patients") await showPatients();
    else if (name === "eval") await showEval();
    else if (name === "audit") await showAudit();
    else if (name === "users" && can("manage_users")) await showUsers();
    else if (name === "account") showAccount();
    else await showPackets();
    view.querySelector("h1")?.focus({ preventScroll: true });
  } catch (x) {
    view.replaceChildren(h("div", { class: "alert error", role: "alert" }, x.message));
  }
}

document.getElementById("signout").addEventListener("click", async () => {
  await api("/api/logout", {}).catch(() => {});
  location.href = "/";
});

(async () => {
  try {
    ME = await api("/api/me");
    if (!ME.must_change) OPTIONS = await api("/api/options");
  } catch (x) {
    view.replaceChildren(h("div", { class: "alert error", role: "alert" }, x.message));
    return;
  }
  document.getElementById("who").textContent = `${ME.username} · ${LABEL[ME.role]}`;
  for (const a of document.querySelectorAll("[data-perm]")) a.hidden = !can(a.dataset.perm);
  window.addEventListener("hashchange", async () => {
    if (!OPTIONS && !ME.must_change) OPTIONS = await api("/api/options");
    route();
  });
  route();
})();
