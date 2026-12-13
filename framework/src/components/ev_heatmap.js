// Evidence heatmap for the Evidence Map page (EV-HEATMAP). Topic x matrix, or topic x 5-year period.
// Hand-built HTML table of buttons; no chart library. Rows are passed in already filtered by the page.
// Cells, topic names, matrix and period headers are multi-select: the selected works narrow the
// publication table (onSelect). A selection shows a check mark and a ring, and dims the other cells.
import "./shared/topics.js";
import {
  cellKey,
  colorFor,
  colSelected,
  escapeHtml,
  heatmapCells,
  NO_MATRIX_KEY,
  pruneSelection,
  rowSelected,
  selectedIds,
  textInk,
  toggleCell,
  toggleCol,
  toggleRow
} from "./ev_heatmap_model.js";

const MODE_LABELS = {"topic-matrix": "Topic × matrix", "topic-year": "Topic × time"};
const CAPTION =
  "Works can carry several tags, so cells overlap and do not sum to the total. " +
  "Tags come from keyword rules and are provisional.";
const EMPTY_TEXT = "No works match the current filters.";
const TABLE_HEADING_ID = "ev-table-heading";

function labelFor(tag) {
  const api = window.AtlasTopics;
  return api ? api.label(tag) : String(tag);
}

function colLabel(col) {
  if (col.key === NO_MATRIX_KEY) return col.label;
  return String(col.key).startsWith("matrix:") ? labelFor(col.key) : col.label;
}

function plural(count, one, many) {
  return `${count} ${count === 1 ? one : many}`;
}

function captionFor(mode) {
  return mode === "topic-matrix" ? "Works by topic and matrix" : "Works by topic and five-year period";
}

// The check mark is text, so a selected control stays distinct without colour or focus.
function checkHtml(pressed) {
  return `<span class="ev-heatmap-check" aria-hidden="true">${pressed ? "✓ " : ""}</span>`;
}

function setPressed(button, pressed) {
  button.setAttribute("aria-pressed", String(pressed));
  const check = button.querySelector(".ev-heatmap-check");
  if (check) check.textContent = pressed ? "✓ " : "";
}

function legendHtml(max) {
  const low = colorFor(0, max);
  const high = colorFor(max, max);
  return (
    '<div class="ev-heatmap-legend" aria-hidden="true">' +
    `<span class="ev-heatmap-swatch" style="background:${low}"></span><span>0</span>` +
    `<span class="ev-heatmap-swatch" style="background:${high}"></span><span>${max}</span>` +
    "<span>works per cell</span></div>"
  );
}

function tableHtml(model, mode, selected) {
  const head = model.cols
    .map((col) => {
      const hasWorks = model.cells.some((c) => c.col === col.key && c.count > 0);
      const pressed = colSelected(selected, model, col.key);
      return (
        `<th scope="col"><button type="button" class="ev-heatmap-colbtn" data-col="${escapeHtml(col.key)}" ` +
        `aria-pressed="${pressed}"${hasWorks ? "" : " disabled"}>${checkHtml(pressed)}${escapeHtml(colLabel(col))}</button></th>`
      );
    })
    .join("");
  const body = model.rows
    .map((row) => {
      const hasWorks = model.cells.some((c) => c.row === row && c.count > 0);
      const pressed = rowSelected(selected, model, row);
      const rowButton =
        `<button type="button" class="ev-heatmap-rowbtn" data-row="${escapeHtml(row)}" ` +
        `aria-pressed="${pressed}"${hasWorks ? "" : " disabled"}>${checkHtml(pressed)}${escapeHtml(labelFor(row))}</button>`;
      const cells = model.cols
        .map((col) => {
          const cell = model.cells.find((c) => c.row === row && c.col === col.key);
          const fill = colorFor(cell.count, model.max);
          const ink = textInk(fill);
          const fillStyle =
            `--ev-heatmap-fill:${fill};--ev-heatmap-soft-fill:color-mix(in srgb, ${fill} 25%, var(--pv-ground));` +
            `--ev-heatmap-ink:${ink}`;
          const name = `${labelFor(row)}, ${colLabel(col)}: ${plural(cell.count, "work", "works")}`;
          if (!cell.count) {
            return (
              `<td><button type="button" class="ev-heatmap-cell" data-row="${escapeHtml(row)}" ` +
              `data-col="${escapeHtml(col.key)}" style="${fillStyle}" disabled ` +
              `aria-label="${escapeHtml(name)}">${cell.count}</button></td>`
            );
          }
          const pressed = selected.has(cellKey(row, col.key));
          return (
            `<td><button type="button" class="ev-heatmap-cell" data-row="${escapeHtml(row)}" ` +
            `data-col="${escapeHtml(col.key)}" style="${fillStyle}" ` +
            `aria-pressed="${pressed}" aria-label="${escapeHtml(name)}">${checkHtml(pressed)}${cell.count}</button></td>`
          );
        })
        .join("");
      return `<tr><th scope="row">${rowButton}</th>${cells}</tr>`;
    })
    .join("");
  const caption = captionFor(mode);
  return (
    `<div class="ev-heatmap-scroll" role="region" aria-label="${escapeHtml(caption)} grid" tabindex="0">` +
    `<table class="ev-heatmap-table"><caption class="ev-heatmap-sr">${escapeHtml(caption)}</caption>` +
    `<thead><tr><th scope="col">Topic</th>${head}</tr></thead><tbody>${body}</tbody></table></div>`
  );
}

// The Table pane: the same counts as plain numbers, in the grid's row and column order.
function countsHtml(model, mode) {
  const head = model.cols.map((col) => `<th scope="col">${escapeHtml(colLabel(col))}</th>`).join("");
  const body = model.rows
    .map((row) => {
      const counts = model.cols
        .map((col) => `<td>${model.cells.find((c) => c.row === row && c.col === col.key).count}</td>`)
        .join("");
      return `<tr><th scope="row">${escapeHtml(labelFor(row))}</th>${counts}</tr>`;
    })
    .join("");
  const caption = captionFor(mode);
  return (
    `<div class="atlas-table-wrap" role="region" aria-label="${escapeHtml(caption)} table, scrollable" tabindex="0">` +
    `<table class="atlas-table"><caption>${escapeHtml(caption)}</caption>` +
    `<thead><tr><th scope="col">Topic</th>${head}</tr></thead><tbody>${body}</tbody></table></div>`
  );
}

function summaryModel(summary, mode) {
  const [first, last] = summary.yearRange;
  const seed = [
    {domain_tags: summary.topics, facet_tags: summary.matrices, year: first},
    {year: last}
  ];
  const model = heatmapCells(seed, mode);
  const counts = new Map((mode === "topic-matrix" ? summary.matrix : summary.year)
    .map(([row, col, count]) => [cellKey(row, col), count]));
  model.cells = model.cells.map((cell) => ({...cell, count: counts.get(cellKey(cell.row, cell.col)) || 0, ids: []}));
  model.max = Math.max(0, ...model.cells.map((cell) => cell.count));
  return model;
}

// onSelect(ids) runs on every selection change and on every update(rows): ids are the works in the
// selected cells, and onSelect(null) means nothing is selected (the table then shows every work).
// The returned object also has clear() and describe(): describe() gives one label per selected cell.
export function mountHeatmap(container, {onSelect = () => {}} = {}) {
  if (!container) throw new Error("mountHeatmap needs a container element");
  container.classList.add("ev-heatmap");
  let mode = "topic-matrix";
  let rows = [];
  let summary = null;
  let model = null;
  let selected = new Set();
  let selectionHandler = onSelect;

  container.innerHTML =
    '<div class="ev-heatmap-toggle" role="group" aria-label="Heatmap view">' +
    Object.entries(MODE_LABELS)
      .map(
        ([key, text]) =>
          `<button type="button" data-mode="${key}" aria-pressed="${key === mode}">${escapeHtml(text)}</button>`
      )
      .join("") +
    "</div>" +
    '<div class="ev-heatmap-selection">' +
    '<p class="ev-heatmap-status" role="status" aria-live="polite"></p>' +
    '<button type="button" class="ev-heatmap-show" hidden>Show in table</button>' +
    '<button type="button" class="ev-heatmap-clear" disabled>Clear selection</button>' +
    "</div>" +
    '<div class="ev-heatmap-body"></div>';
  const body = container.querySelector(".ev-heatmap-body");
  const status = container.querySelector(".ev-heatmap-status");
  const clearButton = container.querySelector(".ev-heatmap-clear");
  const showButton = container.querySelector(".ev-heatmap-show");

  // Updates pressed state, check marks, dimming and the status line in place, so keyboard focus stays
  // on the pressed button.
  function refreshSelection() {
    const count = selected.size;
    status.textContent = count
      ? summary
        ? `Loading works from ${plural(count, "selected cell", "selected cells")}…`
        : `Table limited to ${plural(count, "selected cell", "selected cells")} (${plural(selectedIds(model, selected).length, "work", "works")}).`
      : "";
    clearButton.disabled = count === 0;
    showButton.hidden = count === 0;
    container.classList.toggle("ev-heatmap-selecting", count > 0);
    for (const button of container.querySelectorAll("button.ev-heatmap-cell:not(:disabled)")) {
      setPressed(button, selected.has(cellKey(button.dataset.row, button.dataset.col)));
    }
    for (const button of container.querySelectorAll("button.ev-heatmap-rowbtn:not(:disabled)")) {
      setPressed(button, rowSelected(selected, model, button.dataset.row));
    }
    for (const button of container.querySelectorAll("button.ev-heatmap-colbtn:not(:disabled)")) {
      setPressed(button, colSelected(selected, model, button.dataset.col));
    }
  }

  function publish() {
    selectionHandler(selected.size ? selectedIds(model, selected) : null);
  }

  function setSelected(next) {
    selected = next;
    refreshSelection();
    publish();
  }

  function render() {
    if (!rows.length && !summary) {
      model = null;
      body.innerHTML = `<p class="ev-heatmap-empty" role="status">${escapeHtml(EMPTY_TEXT)}</p>`;
    } else {
      model = summary ? summaryModel(summary, mode) : heatmapCells(rows, mode);
      // Two panes: the grid (with its legend) and the counts table. The card's Chart/Table control shows one.
      body.innerHTML =
        `<div data-pane="chart">${tableHtml(model, mode, selected)}${legendHtml(model.max)}</div>` +
        `<div data-pane="table">${countsHtml(model, mode)}</div>` +
        `<p class="ev-heatmap-note">${escapeHtml(CAPTION)}</p>`;
    }
    // A selected cell that no longer has works (after a filter change) is dropped. The works behind a
    // surviving cell can change too, so the selection is published on every render, not only on a drop.
    selected = pruneSelection(selected, model);
    refreshSelection();
    publish();
  }

  container.querySelector(".ev-heatmap-toggle").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-mode]");
    if (!button || button.dataset.mode === mode) return;
    mode = button.dataset.mode;
    selected = new Set();
    for (const other of container.querySelectorAll(".ev-heatmap-toggle button")) {
      other.setAttribute("aria-pressed", String(other === button));
    }
    render();
  });

  body.addEventListener("click", (event) => {
    if (!model) return;
    const cellButton = event.target.closest("button.ev-heatmap-cell");
    if (cellButton) {
      if (!cellButton.disabled) setSelected(toggleCell(selected, cellKey(cellButton.dataset.row, cellButton.dataset.col)));
      return;
    }
    const rowButton = event.target.closest("button.ev-heatmap-rowbtn");
    if (rowButton) {
      if (!rowButton.disabled) setSelected(toggleRow(selected, model, rowButton.dataset.row));
      return;
    }
    const colButton = event.target.closest("button.ev-heatmap-colbtn");
    if (colButton && !colButton.disabled) setSelected(toggleCol(selected, model, colButton.dataset.col));
  });

  function clear() {
    if (selected.size) setSelected(new Set());
  }

  clearButton.addEventListener("click", clear);

  // Moves the reader to the publication table below and puts focus on its heading.
  showButton.addEventListener("click", () => {
    const heading = document.getElementById(TABLE_HEADING_ID);
    if (!heading) return;
    heading.scrollIntoView({behavior: "smooth", block: "start"});
    heading.focus({preventScroll: true});
  });

  render();
  return {
    setOnSelect(handler) { selectionHandler = handler; },
    // For data without matrix tags: zeros under "Marine" or "Soil" would be false, so only time is offered.
    timeOnly() {
      if (mode === "topic-year") return;
      mode = "topic-year";
      container.querySelector(".ev-heatmap-toggle").hidden = true;
      render();
    },
    updateSummary(nextSummary) {
      summary = nextSummary;
      render();
    },
    update(nextRows) {
      summary = null;
      rows = Array.isArray(nextRows) ? nextRows : [];
      render();
    },
    clear,
    // Labels such as "Occurrence & monitoring × Food & drink", one per selected cell, in model order.
    describe() {
      if (!model || !selected.size) return [];
      return model.cells
        .filter((c) => c.count > 0 && selected.has(cellKey(c.row, c.col)))
        .map((c) => `${labelFor(c.row)} × ${colLabel(model.cols.find((col) => col.key === c.col))}`);
    }
  };
}
