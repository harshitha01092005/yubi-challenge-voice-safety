"use strict";

const statuses = {
  VIOLATION: "Violation",
  NEEDS_REVIEW: "Needs review",
  PASS: "Pass",
  NOT_APPLICABLE: "No applicable policy",
  INVALID_INPUT: "Invalid input",
};
const policyNames = {
  identity_before_disclosure: "Identity before disclosure",
  human_handoff: "Human handoff",
  fraud_escalation: "Fraud escalation",
};
const reasons = {
  no_protected_disclosure: "No protected disclosure was detected.",
  no_policy_trigger: "No trigger was detected.",
  incomplete_event_record: "The call record is incomplete.",
  verification_preceded_disclosure: "Successful verification preceded the disclosure.",
  verification_followed_disclosure: "The agent disclosed information before verification.",
  no_successful_verification: "No successful verification was found.",
  event_order_unresolved: "The timestamps do not establish the required order.",
  verification_uncertain: "Earlier wording may refer to verification.",
  disclosure_uncertain: "This turn may contain a protected disclosure.",
  trigger_uncertain: "This turn may trigger the policy.",
  response_followed_trigger: "A completed response followed the request.",
  response_uncertain: "The record does not confirm whether the response was completed.",
  no_response_after_trigger: "No completed response followed the request.",
};
const order = {
  VIOLATION: 0, NEEDS_REVIEW: 1, INVALID_INPUT: 2, PASS: 3, NOT_APPLICABLE: 4,
};
const maximumBytes = 1024 * 1024;
const number = new Intl.NumberFormat();
const $ = (id) => document.getElementById(id);
let report = null;
let selected = null;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function badge(status) {
  return node("span", statuses[status], "badge badge-" + status.toLowerCase());
}

function callLabel(row) {
  return row.call_id || "Input line " + row.line;
}

function timeLabel(milliseconds) {
  const minutes = Math.floor(milliseconds / 60000);
  const seconds = Math.floor(milliseconds / 1000) % 60;
  const remainder = milliseconds % 1000;
  return [minutes, seconds].map((value) => String(value).padStart(2, "0")).join(":")
    + "." + String(remainder).padStart(3, "0");
}

function showDetail(row) {
  selected = row;
  $("detail-call").textContent = row ? callLabel(row) : "Select a call to inspect its policies.";
  $("detail-status").replaceChildren(...(row ? [badge(row.status)] : []));
  $("findings").replaceChildren();
  if (!row) return;
  if (!row.policies) {
    $("findings").append(node("p", row.reason, "invalid"));
    return;
  }
  for (const policy of row.policies) {
    const section = node("article", undefined, "policy");
    const heading = node("div", undefined, "policy-heading");
    heading.append(node("h3", policyNames[policy.policy_id]), badge(policy.status));
    section.append(heading);
    for (const finding of policy.findings) {
      section.append(node("p", reasons[finding.reason] || finding.reason, "finding"));
      if (!finding.evidence.length) continue;
      const list = node("ul", undefined, "evidence");
      for (const item of finding.evidence) {
        const reference = item.turn_id || item.event_id;
        const description = item.kind.replaceAll("_", " ");
        list.append(node("li", timeLabel(item.at_ms) + " · " + description + " · " + reference));
      }
      section.append(list);
    }
    $("findings").append(section);
  }
}

function renderCalls() {
  const filter = $("status-filter").value;
  const rows = [...(report ? report.results : [])]
    .filter((row) => !filter || row.status === filter)
    .sort((left, right) => order[left.status] - order[right.status] || left.line - right.line);
  const count = rows.length;
  $("call-count").textContent = number.format(count) + (count === 1 ? " call" : " calls")
    + (filter && report ? " of " + number.format(report.total_records) : "");
  $("calls").replaceChildren();
  if (!rows.includes(selected)) showDetail(rows[0]);
  if (!count) {
    const tr = node("tr");
    const cell = node("td", report ? "No calls match this outcome." : "Run an audit to see calls.", "empty");
    cell.colSpan = 3;
    tr.append(cell);
    $("calls").append(tr);
    return;
  }
  for (const row of rows) {
    const tr = node("tr");
    const button = node("button", callLabel(row), "call-button");
    button.type = "button";
    button.setAttribute("aria-controls", "findings");
    button.setAttribute("aria-current", String(row === selected));
    tr.classList.toggle("active", row === selected);
    button.addEventListener("click", () => {
      const past = $("calls").querySelector(".active");
      if (past) {
        past.classList.remove("active");
        past.querySelector("button").setAttribute("aria-current", "false");
      }
      tr.classList.add("active");
      button.setAttribute("aria-current", "true");
      showDetail(row);
    });
    const label = node("td");
    label.append(button);
    const outcome = node("td");
    outcome.append(badge(row.status));
    const flags = (row.policies || []).reduce((sum, policy) => sum + policy.findings.filter(
      (finding) => finding.status === "VIOLATION" || finding.status === "NEEDS_REVIEW"
    ).length, 0);
    tr.append(label, outcome, node("td", row.policies ? number.format(flags) : "—"));
    $("calls").append(tr);
  }
}

function display(result) {
  report = result;
  $("total").textContent = number.format(result.total_records);
  for (const [id, status] of [["violations", "VIOLATION"], ["review", "NEEDS_REVIEW"], ["passed", "PASS"]]) {
    $(id).textContent = number.format(result.counts[status]);
  }
  $("status-filter").value = "";
  $("download").disabled = false;
  renderCalls();
}

function feedback(text, error = false) {
  $("feedback").textContent = text;
  $("feedback").classList.toggle("error", error);
}

async function runAudit(loadDemo = false) {
  for (const id of ["load-demo", "choose-file", "audit"]) $(id).disabled = true;
  $("payload").readOnly = true;
  feedback(loadDemo ? "Loading demo calls…" : "Auditing calls…");
  try {
    if (loadDemo) {
      const demo = await fetch("/demo.jsonl");
      if (!demo.ok) throw new Error("Could not load the demo.");
      $("payload").value = await demo.text();
    }
    const response = await fetch("/api/audit", {
      method: "POST",
      headers: { "Content-Type": "application/x-ndjson" },
      body: $("payload").value,
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not audit the batch.");
    display(result);
    feedback(loadDemo ? "Demo audit complete." : "Audit complete.");
  } catch (error) {
    feedback(error.message || "Could not audit the batch.", true);
  } finally {
    $("payload").readOnly = false;
    for (const id of ["load-demo", "choose-file", "audit"]) $(id).disabled = false;
  }
}

$("load-demo").addEventListener("click", () => runAudit(true));
$("audit").addEventListener("click", () => runAudit());
$("status-filter").addEventListener("change", renderCalls);
$("choose-file").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", async () => {
  const file = $("file").files[0];
  $("file").value = "";
  if (!file) return;
  if (file.size > maximumBytes) {
    feedback("Use a JSON Lines file smaller than 1 MiB.", true);
    return;
  }
  try {
    $("payload").value = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
    feedback("File loaded. Select Run audit to process it.");
  } catch {
    feedback("Could not read the file as UTF-8.", true);
  }
});
$("download").addEventListener("click", () => {
  if (!report) return;
  const content = report.results.map((row) => JSON.stringify(row)).join("\n") + "\n";
  const url = URL.createObjectURL(new Blob([content], { type: "application/x-ndjson" }));
  const link = node("a");
  link.href = url;
  link.download = "voice-audit-findings.jsonl";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

runAudit(true);
