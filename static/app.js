const state = { blocks: [], values: {}, placeholders: [] };
let dragPayload = null;

async function api(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).error || msg; } catch (e) { /* ignore */ }
    throw new Error(msg);
  }
  return res.json();
}

function uid() {
  return "b-" + Math.random().toString(36).slice(2, 10);
}

function findBlock(blocks, id, parent = null) {
  for (const b of blocks) {
    if (b.id === id) return { block: b, parent, siblings: blocks };
    const found = findBlock(b.children || [], id, b);
    if (found) return found;
  }
  return null;
}

function removeBlock(blocks, id) {
  const idx = blocks.findIndex(b => b.id === id);
  if (idx >= 0) return blocks.splice(idx, 1)[0];
  for (const b of blocks) {
    const removed = removeBlock(b.children || [], id);
    if (removed) return removed;
  }
  return null;
}

function insertBlock(blocks, targetId, position, newBlock) {
  if (!targetId) { blocks.push(newBlock); return; }
  const found = findBlock(blocks, targetId);
  if (!found) { blocks.push(newBlock); return; }
  if (position === "into") {
    found.block.children = found.block.children || [];
    found.block.children.push(newBlock);
  } else {
    const idx = found.siblings.findIndex(b => b.id === targetId);
    found.siblings.splice(position === "before" ? idx : idx + 1, 0, newBlock);
  }
}

function isDescendant(block, id) {
  return (block.children || []).some(c => c.id === id || isDescendant(c, id));
}

function collectPlaceholders(blocks, acc = []) {
  for (const b of blocks) {
    for (const m of (b.content || "").matchAll(/\{\{\s*([^{}]+?)\s*\}\}/g)) {
      if (!acc.includes(m[1])) acc.push(m[1]);
    }
    collectPlaceholders(b.children || [], acc);
  }
  return acc;
}

function newBlock(type) {
  const titles = { section: "Neuer Abschnitt", paragraph: "Neuer Textbaustein", raw: "Neuer Roh-LaTeX-Baustein" };
  return { id: uid(), type, title: titles[type] || "Neuer Baustein", content: "", raw: type === "raw", children: [] };
}

/* ---------- Tabs ---------- */
document.querySelectorAll(".tab").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("active", p.id === "tab-" + btn.dataset.tab));
    if (btn.dataset.tab === "eingabe") renderValuesForm();
    if (btn.dataset.tab === "latex") refreshLatex();
  });
});

/* ---------- Builder ---------- */
function renderTree() {
  const tree = document.getElementById("tree");
  tree.innerHTML = "";
  state.blocks.forEach(b => tree.appendChild(renderBlock(b)));
  if (!state.blocks.length) {
    const empty = document.createElement("p");
    empty.className = "hint";
    empty.textContent = "Noch keine Bausteine – ziehe links Bausteine hierher.";
    tree.appendChild(empty);
  }
}

function renderBlock(block) {
  const el = document.createElement("div");
  el.className = "block" + (block.type === "section" ? " section" : "");
  el.dataset.id = block.id;
  el.draggable = true;

  const head = document.createElement("div");
  head.className = "block-head";
  head.innerHTML = `<span class="drag-handle" title="Ziehen">⠿</span>
    <span class="block-type">${block.type === "section" ? "Abschnitt" : block.raw ? "Roh-LaTeX" : "Textbaustein"}</span>`;
  const title = document.createElement("input");
  title.className = "block-title";
  title.value = block.title || "";
  title.addEventListener("input", () => { block.title = title.value; });
  const del = document.createElement("button");
  del.className = "block-del";
  del.textContent = "✕";
  del.title = "Löschen";
  del.addEventListener("click", () => { removeBlock(state.blocks, block.id); renderTree(); });
  head.appendChild(title);
  head.appendChild(del);
  el.appendChild(head);

  const content = document.createElement("textarea");
  content.className = "block-content";
  content.value = block.content || "";
  content.placeholder = block.type === "section" ? "Text des Abschnitts (optional) – Platzhalter: {{name}}" : "Text – Platzhalter: {{name}}";
  content.addEventListener("input", () => { block.content = content.value; });
  el.appendChild(content);

  const tools = document.createElement("div");
  tools.className = "block-tools";
  const phBtn = document.createElement("button");
  phBtn.textContent = "+ Platzhalter {{…}}";
  phBtn.addEventListener("click", () => {
    const name = prompt("Name des Platzhalters:", "platzhalter");
    if (name && name.trim()) {
      block.content = (block.content || "") + "{{" + name.trim() + "}}";
      content.value = block.content;
    }
  });
  tools.appendChild(phBtn);
  for (const m of (block.content || "").matchAll(/\{\{\s*([^{}]+?)\s*\}\}/g)) {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = "{{ " + m[1] + " }}";
    tools.appendChild(chip);
  }
  el.appendChild(tools);

  if (block.children && block.children.length) {
    const kids = document.createElement("div");
    kids.className = "children";
    block.children.forEach(c => kids.appendChild(renderBlock(c)));
    el.appendChild(kids);
  }

  el.addEventListener("dragstart", e => {
    dragPayload = { kind: "move", id: block.id };
    el.classList.add("dragging");
    e.dataTransfer.effectAllowed = "move";
  });
  el.addEventListener("dragend", () => {
    el.classList.remove("dragging");
    document.querySelectorAll(".block").forEach(b => b.classList.remove("drop-before", "drop-after", "drop-into"));
  });
  el.addEventListener("dragover", e => {
    if (!dragPayload) return;
    if (dragPayload.kind === "move") {
      const found = findBlock(state.blocks, dragPayload.id);
      if (found && (found.block.id === block.id || isDescendant(found.block, block.id))) return;
    }
    e.preventDefault();
    const rect = el.getBoundingClientRect();
    const y = e.clientY - rect.top;
    el.classList.remove("drop-before", "drop-after", "drop-into");
    if (block.type === "section" && y < 32) el.classList.add("drop-into");
    else if (y < rect.height / 2) el.classList.add("drop-before");
    else el.classList.add("drop-after");
  });
  el.addEventListener("dragleave", () => el.classList.remove("drop-before", "drop-after", "drop-into"));
  el.addEventListener("drop", e => {
    e.preventDefault();
    if (!dragPayload) return;
    const rect = el.getBoundingClientRect();
    const y = e.clientY - rect.top;
    let position = y < rect.height / 2 ? "before" : "after";
    if (block.type === "section" && y < 32) position = "into";
    applyDrop(block.id, position);
  });
  return el;
}

function applyDrop(targetId, position) {
  if (!dragPayload) return;
  let block;
  if (dragPayload.kind === "palette") {
    block = newBlock(dragPayload.type);
  } else {
    block = removeBlock(state.blocks, dragPayload.id);
    if (!block) return;
  }
  insertBlock(state.blocks, targetId, position, block);
  dragPayload = null;
  renderTree();
}

document.querySelectorAll(".palette-item").forEach(item => {
  item.addEventListener("dragstart", e => {
    dragPayload = { kind: "palette", type: item.dataset.type };
    e.dataTransfer.effectAllowed = "copy";
  });
});
const tree = document.getElementById("tree");
tree.addEventListener("dragover", e => {
  if (!dragPayload) return;
  if (e.target === tree) { e.preventDefault(); }
});
tree.addEventListener("drop", e => {
  if (e.target === tree && dragPayload) {
    e.preventDefault();
    applyDrop(null, "after");
  }
});

document.getElementById("btn-save").addEventListener("click", async () => {
  const status = document.getElementById("save-status");
  try {
    const res = await api("/api/document", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ blocks: state.blocks }),
    });
    state.placeholders = res.placeholders;
    status.textContent = "Gespeichert ✓";
  } catch (err) {
    status.textContent = "Fehler: " + err.message;
  }
  setTimeout(() => { status.textContent = ""; }, 3000);
});

document.getElementById("btn-reset").addEventListener("click", async () => {
  if (!confirm("Struktur auf das Beispiel-Gutachten zurücksetzen?")) return;
  await api("/api/reset", { method: "POST" });
  await loadAll();
  renderTree();
});

/* ---------- Texteingabe ---------- */
async function renderValuesForm() {
  const form = document.getElementById("values-form");
  form.innerHTML = "";
  state.placeholders = collectPlaceholders(state.blocks);
  if (!state.placeholders.length) {
    form.innerHTML = '<p class="hint">Keine Platzhalter in der Struktur vorhanden.</p>';
    return;
  }
  for (const name of state.placeholders) {
    const label = document.createElement("label");
    label.textContent = "{{ " + name + " }}";
    const ta = document.createElement("textarea");
    ta.name = name;
    ta.value = state.values[name] || "";
    form.appendChild(label);
    form.appendChild(ta);
  }
}

document.getElementById("btn-save-values").addEventListener("click", async () => {
  const status = document.getElementById("values-status");
  const values = {};
  document.querySelectorAll("#values-form textarea").forEach(ta => { values[ta.name] = ta.value; });
  try {
    await api("/api/values", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
    state.values = values;
    status.textContent = "Gespeichert ✓";
  } catch (err) {
    status.textContent = "Fehler: " + err.message;
  }
  setTimeout(() => { status.textContent = ""; }, 3000);
});

/* ---------- LaTeX ---------- */
async function refreshLatex() {
  const out = document.getElementById("latex-output");
  const status = document.getElementById("latex-status");
  try {
    const res = await api("/api/latex");
    out.textContent = res.tex;
    status.textContent = "";
  } catch (err) {
    out.textContent = "Fehler: " + err.message;
  }
}

document.getElementById("btn-refresh-latex").addEventListener("click", refreshLatex);

document.getElementById("btn-compile").addEventListener("click", async () => {
  const status = document.getElementById("latex-status");
  status.textContent = "Kompiliere …";
  try {
    const res = await fetch("/api/compile", { method: "POST" });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || res.statusText);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "gutachten.pdf";
    a.click();
    URL.revokeObjectURL(url);
    status.textContent = "PDF erstellt ✓";
  } catch (err) {
    status.textContent = err.message;
  }
});

/* ---------- Init ---------- */
async function loadAll() {
  const doc = await api("/api/document");
  state.blocks = doc.blocks;
  state.placeholders = doc.placeholders;
  state.values = await api("/api/values");
}

loadAll().then(renderTree).catch(err => {
  document.getElementById("tree").textContent = "Fehler beim Laden: " + err.message;
});
