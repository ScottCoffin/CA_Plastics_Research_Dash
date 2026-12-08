// Living screening flow for the About page (owner request 2026-11-17).
// Reads build_metadata.json `flow` (written by every daily export) and falls back to the archived
// release flow in methods_flow.json. Every number shown comes from one of those two files.

const fmt = (n) => (Number.isFinite(n) ? n.toLocaleString("en-US") : "–");
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);

// Rows: {label, value, out: {label, value} | null, c: task colour token}.
export function liveFlowRows(flow) {
  if (!flow || !Number.isFinite(flow.published)) return null;
  const rows = [];
  if (Number.isFinite(flow.records_retrieved)) {
    rows.push({label: "Records retrieved", note: "OpenAlex search plus ORCID, eScholarship and curated additions", value: flow.records_retrieved,
      out: {label: "Duplicate records merged", value: flow.duplicates_collapsed}, c: "--pv-slate-2"});
  }
  rows.push({label: "Unique works screened", value: flow.unique_works,
    out: {label: "No California-affiliated author", value: flow.no_ca_authorship}, c: "--pv-slate-2"});
  rows.push({label: "With a California author", value: flow.unique_works - flow.no_ca_authorship,
    out: {label: "Removed by curation decisions", value: flow.removed_by_curation}, c: "--pv-slate"});
  rows.push({label: "Published in the Atlas", value: flow.published,
    out: {label: "Not plastic-related (kept, but not on the Evidence map)", value: flow.not_plastic_related}, c: "--pv-gold"});
  rows.push({label: "Plastic-related works", note: "shown on the Evidence map", value: flow.plastic_related, out: null, c: "--pv-ink"});
  return rows;
}

export function globalFlowRows(flow) {
  if (!flow || flow.schema !== "global-flow-v1" || typeof flow.generated_at !== "string" ||
      typeof flow.as_of !== "string" || typeof flow.query_version !== "string" ||
      typeof flow.method !== "string" || !Array.isArray(flow.steps) || flow.steps.length === 0) return null;
  const validCount = (value) => Number.isFinite(value) && Number.isInteger(value);
  const validLabel = (value) => typeof value === "string";
  if (!flow.steps.every((step) => step && validLabel(step.id) && validLabel(step.label) &&
      (step.note === null || typeof step.note === "string") && validCount(step.value) &&
      (step.out === null || (step.out && validLabel(step.out.label) && validCount(step.out.value))))) return null;
  const last = flow.steps.length - 1;
  return flow.steps.map((step, i) => ({
    label: step.label,
    note: step.note,
    value: step.value,
    out: step.out,
    c: i === last ? "--pv-ink" : i === last - 1 ? "--pv-gold" : i < 2 ? "--pv-slate-2" : "--pv-slate"
  }));
}

export function releaseFlowRows(data) {
  const steps = (data?.stages ?? []).flatMap((stage) => stage.steps ?? []).filter((s) => Number.isFinite(s.value));
  if (!steps.length) return null;
  const colours = ["--pv-slate-2", "--pv-slate-2", "--pv-slate", "--pv-gold", "--pv-ink", "--pv-ink"];
  return steps.map((step, i) => ({
    label: step.label,
    value: step.value,
    out: i < steps.length - 1 ? {label: "Not carried forward", value: step.value - steps[i + 1].value} : null,
    c: colours[Math.min(i, colours.length - 1)]
  }));
}

export function renderFlow(container, rows, caption) {
  if (!rows) {
    container.innerHTML = `<p class="about-flow__empty">Screening counts are unavailable in this snapshot.</p>`;
    return;
  }
  const items = rows.map((row, i) => `
    <li class="about-flow__row" style="--c: var(${row.c}); --i: ${i}">
      <div class="about-flow__box">
        <span class="about-flow__value">${fmt(row.value)}</span>
        <span class="about-flow__label">${esc(row.label)}</span>
        ${row.note ? `<span class="about-flow__note">${esc(row.note)}</span>` : ""}
      </div>
      ${row.out && Number.isFinite(row.out.value) ? `<div class="about-flow__out"><span class="about-flow__value">${fmt(row.out.value)}</span><span class="about-flow__label">${esc(row.out.label)}</span></div>` : ""}
    </li>`).join("");
  container.innerHTML = `<ol class="about-flow" aria-label="Screening flow, from records retrieved to plastic-related works">${items}</ol><p class="about-flow__caption">${caption}</p>`;
}

export function mountAboutFlow(container, metadata, releaseFlow) {
  const live = liveFlowRows(metadata?.flow);
  if (live) {
    renderFlow(container, live, "Counts from today’s build. They change as new work is published and as review decisions are recorded. Laid out after the PRISMA and ROSES flow diagrams used for systematic maps.");
  } else {
    const version = releaseFlow?.release_version ? ` ${esc(releaseFlow.release_version)}` : "";
    renderFlow(container, releaseFlowRows(releaseFlow), `Counts from the archived release${version}; the daily build will replace them with live counts. Laid out after the ROSES flow diagram for systematic maps (CC BY 4.0).`);
  }
}

export function mountGlobalFlow(container, flow) {
  const rows = globalFlowRows(flow);
  renderFlow(container, rows, "Counts for the whole global corpus from the latest build. Laid out after the PRISMA and ROSES flow diagrams used for systematic maps.");
  if (!rows) return;
  container.insertAdjacentHTML("beforeend", `<details class="about-flow__method"><summary>How each step is counted</summary><p>${esc(flow.method)}</p></details>`);
}
