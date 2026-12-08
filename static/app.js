const state = {
  projects: [], project: null, documents: [], document: null,
  blocks: [], values: {}, placeholders: [], images: [], bausteine: [],
};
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

function uid() { return "b-" + Math.random().toString(36).slice(2, 10); }
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* ---------- Screens & Tabs ---------- */
function showScreen(name) {
  document.getElementById("screen-projects").classList.toggle("hidden", name !== "projects");
  document.getElementById("screen-editor").classList.toggle("hidden", name !== "editor");
  document.getElementById("editor-tabs").classList.toggle("hidden", name !== "editor");
  document.getElementById("btn-switch-project").classList.toggle("hidden", name !== "editor");
}

document.querySelectorAll("#editor-tabs .tab").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#editor-tabs .tab").forEach(b => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("active", p.id === "tab-" + btn.dataset.tab));
    if (btn.dataset.tab === "eingabe") renderValuesForm();
    if (btn.dataset.tab === "bausteine") renderBausteine();
    if (btn.dataset.tab === "anhang") renderImages();
    if (btn.dataset.tab === "latex") refreshLatex();
  });
});

document.getElementById("btn-switch-project").addEventListener("click", () => {
  state.project = null; state.document = null;
  showScreen("projects");
  loadProjects();
});

/* ---------- Projects ---------- */
async function loadProjects() {
  const res = await api("/api/projects");
  state.projects = res.projects;
  renderProjects();
}

function renderProjects() {
  const tbody = document.querySelector("#project-table tbody");
  tbody.innerHTML = "";
  for (const p of state.projects) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td><strong>${esc(p.nummer)}</strong></td><td>${esc(p.titel)}</td><td>${esc(p.art)}</td><td>${esc(p.auftraggeber)}</td>`;
    const td = document.createElement("td");
    const open = document.createElement("button");
    open.textContent = "Öffnen";
    open.addEventListener("click", () => openProject(p.id));
    const edit = document.createElement("button");
    edit.textContent = "Bearbeiten";
    edit.addEventListener("click", () => fillProjectForm(p));
    td.appendChild(open); td.appendChild(edit);
    tr.appendChild(td);
    tbody.appendChild(tr);
  }
}

async function openProject(pid) {
  const res = await api("/api/projects");
  state.project = res.projects.find(p => p.id === pid) || null;
  const docs = await api("/api/documents?project_id=" + pid);
  state.documents = docs.documents;
  document.getElementById("project-badge").textContent =
    state.project ? `${state.project.nummer} – ${state.project.titel || state.project.art}` : "";
  document.getElementById("project-badge").classList.remove("hidden");
  renderDocuments();
  showScreen("projects");
}

function renderDocuments() {
  const box = document.getElementById("project-documents");
  if (!state.project) { box.classList.add("hidden"); return; }
  box.classList.remove("hidden");
  document.getElementById("pd-nummer").textContent = state.project.nummer;
  const ul = document.getElementById("document-list");
  ul.innerHTML = "";
  for (const d of state.documents) {
    const li = document.createElement("li");
    const a = document.createElement("button");
    a.textContent = `${d.name} (${d.art})`;
    a.addEventListener("click", () => openDocument(d.id));
    li.appendChild(a);
    ul.appendChild(li);
  }
  if (!state.documents.length) ul.innerHTML = "<li class='hint'>Noch keine Dokumente – rechts erstellen.</li>";
}

async function loadArts() {
  const res = await api("/api/arts");
  const sel = document.getElementById("new-doc-art");
  sel.innerHTML = "";
  for (const [val, label] of Object.entries(res.arts)) {
    const o = document.createElement("option");
    o.value = val; o.textContent = label;
    sel.appendChild(o);
  }
}

document.getElementById("btn-new-project").addEventListener("click", () => {
  document.getElementById("project-form").classList.remove("hidden");
  fillProjectForm(null);
});

function fillProjectForm(p) {
  const form = document.getElementById("project-form");
  form.classList.remove("hidden");
  document.getElementById("project-form-title").textContent = p ? "Projekt bearbeiten" : "Neues Projekt";
  document.getElementById("btn-cancel-project").classList.remove("hidden");
  form.dataset.editId = p ? p.id : "";
  form.nummer.value = p?.nummer || "";
  form.titel.value = p?.titel || "";
  form.art.value = p?.art || "gutachten";
  form.auftraggeber.value = p?.auftraggeber || "";
  form.auftragnehmer.value = p?.auftragnehmer || "";
  form.einsatzort.value = p?.einsatzort || "";
}

document.getElementById("btn-cancel-project").addEventListener("click", () => {
  document.getElementById("project-form").classList.add("hidden");
});

document.getElementById("project-form").addEventListener("submit", async e => {
  e.preventDefault();
  const form = e.target;
  const payload = {
    nummer: form.nummer.value.trim(),
    titel: form.titel.value, art: form.art.value,
    auftraggeber: form.auftraggeber.value, auftragnehmer: form.auftragnehmer.value,
    einsatzort: form.einsatzort.value,
  };
  const status = document.getElementById("project-status");
  try {
    if (form.dataset.editId) {
      await api("/api/projects/" + form.dataset.editId, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    } else {
      await api("/api/projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    }
    status.textContent = "Gespeichert ✓";
    form.classList.add("hidden");
    await loadProjects();
  } catch (err) {
    status.textContent = "Fehler: " + err.message;
  }
});

document.getElementById("btn-new-doc").addEventListener("click", async () => {
  if (!state.project) return;
  try {
    const res = await api("/api/documents", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project_id: state.project.id, art: document.getElementById("new-doc-art").value,
                             name: document.getElementById("new-doc-name").value }),
    });
    await openProject(state.project.id);
    openDocument(res.document.id);
  } catch (err) { alert(err.message); }
});

/* ---------- Document ---------- */
async function openDocument(id) {
  const res = await api("/api/document/" + id);
  state.document = res.document;
  state.blocks = res.blocks;
  state.values = res.values;
  state.placeholders = res.placeholders;
  state.images = res.images;
  document.getElementById("link-tex").href = "/api/document/" + id + "/tex/download";
  showScreen("editor");
  renderTree();
}

/* ---------- Builder ---------- */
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
    const r = removeBlock(b.children || [], id);
    if (r) return r;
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
    for (const m of (b.content || "").matchAll(/\{\{\s*([^{}]+?)\s*\}\}/g)) if (!acc.includes(m[1])) acc.push(m[1]);
    collectPlaceholders(b.children || [], acc);
  }
  return acc;
}
function newBlock(type) {
  const titles = { section: "Neuer Abschnitt", paragraph: "Neuer Textbaustein", raw: "Neuer Roh-LaTeX-Baustein" };
  return { id: uid(), type, title: titles[type] || "Neuer Baustein", content: "", raw: type === "raw", children: [] };
}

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
  del.className = "block-del"; del.textContent = "✕"; del.title = "Löschen";
  del.addEventListener("click", () => { removeBlock(state.blocks, block.id); renderTree(); });
  head.appendChild(title); head.appendChild(del);
  el.appendChild(head);

  const content = document.createElement("textarea");
  content.className = "block-content";
  content.value = block.content || "";
  content.placeholder = "Text – Platzhalter {{name}}, Verweise [[abb:ID]] / [[anh:N]]";
  content.addEventListener("input", () => { block.content = content.value; });
  el.appendChild(content);

  const tools = document.createElement("div");
  tools.className = "block-tools";
  const phBtn = document.createElement("button");
  phBtn.textContent = "+ Platzhalter {{…}}";
  phBtn.addEventListener("click", () => {
    const name = prompt("Name des Platzhalters:", "platzhalter");
    if (name && name.trim()) { block.content = (block.content || "") + "{{" + name.trim() + "}}"; content.value = block.content; }
  });
  tools.appendChild(phBtn);
  for (const m of (block.content || "").matchAll(/\{\{\s*([^{}]+?)\s*\}\}/g)) {
    const chip = document.createElement("span");
    chip.className = "chip"; chip.textContent = "{{ " + m[1] + " }}";
    tools.appendChild(chip);
  }
  for (const m of (block.content || "").matchAll(/\[\[\s*(abb|anh)\s*:\s*([A-Za-z0-9_-]+?)\s*\]\]/g)) {
    const chip = document.createElement("span");
    chip.className = "chip chip-ref"; chip.textContent = "[[ " + m[1] + ":" + m[2] + " ]]";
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
  if (dragPayload.kind === "palette") block = newBlock(dragPayload.type);
  else {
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
tree.addEventListener("dragover", e => { if (e.target === tree && dragPayload) e.preventDefault(); });
tree.addEventListener("drop", e => {
  if (e.target === tree && dragPayload) { e.preventDefault(); applyDrop(null, "after"); }
});

document.getElementById("btn-save").addEventListener("click", async () => {
  const status = document.getElementById("save-status");
  try {
    const res = await api("/api/document/" + state.document.id, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ blocks: state.blocks }),
    });
    state.placeholders = res.placeholders;
    status.textContent = "Gespeichert ✓";
  } catch (err) { status.textContent = "Fehler: " + err.message; }
  setTimeout(() => { status.textContent = ""; }, 3000);
});

document.getElementById("btn-insert-abb").addEventListener("click", () => {
  if (!state.images.length) { alert("Zuerst Bilder im Tab »Anhang / Bilder« hochladen."); return; }
  const opts = state.images.map(i => `${i.id} (Anhang ${i.anhang}: ${i.filename})`).join("\n");
  const id = prompt("Bild-ID eingeben:\n" + opts, String(state.images[0].id));
  if (id && state.images.some(i => String(i.id) === id)) {
    state.blocks.push({ id: uid(), type: "paragraph", title: "Abbildung", content: `Siehe [[abb:${id}]].`, children: [] });
    renderTree();
  }
});
document.getElementById("btn-insert-anh").addEventListener("click", () => {
  const n = prompt("Anhang-Nummer:", "1");
  if (n && /^\d+$/.test(n.trim())) {
    state.blocks.push({ id: uid(), type: "paragraph", title: "Anhang", content: `Siehe [[anh:${n.trim()}]].`, children: [] });
    renderTree();
  }
});

/* ---------- Texteingabe ---------- */
function renderValuesForm() {
  const form = document.getElementById("values-form");
  form.innerHTML = "";
  state.placeholders = collectPlaceholders(state.blocks);
  if (!state.placeholders.length) { form.innerHTML = '<p class="hint">Keine Platzhalter vorhanden.</p>'; return; }
  for (const name of state.placeholders) {
    const label = document.createElement("label");
    label.textContent = "{{ " + name + " }}";
    const ta = document.createElement("textarea");
    ta.name = name; ta.value = state.values[name] || "";
    form.appendChild(label); form.appendChild(ta);
  }
}

document.getElementById("btn-save-values").addEventListener("click", async () => {
  const status = document.getElementById("values-status");
  const values = {};
  document.querySelectorAll("#values-form textarea").forEach(ta => { values[ta.name] = ta.value; });
  try {
    await api("/api/document/" + state.document.id + "/values", {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(values),
    });
    state.values = values;
    status.textContent = "Gespeichert ✓";
  } catch (err) { status.textContent = "Fehler: " + err.message; }
  setTimeout(() => { status.textContent = ""; }, 3000);
});

/* ---------- Textbausteine ---------- */
async function renderBausteine() {
  const res = await api("/api/bausteine");
  state.bausteine = res.bausteine;
  const box = document.getElementById("baustein-list");
  box.innerHTML = "";
  for (const b of state.bausteine) {
    const card = document.createElement("div");
    card.className = "panel baustein-card";
    card.innerHTML = `<h3>${esc(b.name)} <span class="chip">${esc(b.category)}</span></h3>
      <textarea rows="4" class="baustein-content">${esc(b.content)}</textarea>
      <div class="actions">
        <button class="bs-save">Speichern</button>
        <button class="bs-add">➕ ins Dokument übernehmen</button>
        <button class="bs-del">Löschen</button>
      </div>`;
    const ta = card.querySelector(".baustein-content");
    card.querySelector(".bs-save").addEventListener("click", async () => {
      await api("/api/bausteine/" + b.id, { method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: b.name, category: b.category, content: ta.value }) });
      b.content = ta.value;
    });
    card.querySelector(".bs-add").addEventListener("click", () => {
      state.blocks.push({ id: uid(), type: "paragraph", title: b.name, content: ta.value, children: [] });
      renderTree();
      alert("Unten an die Struktur angehängt – per Drag & Drop an die gewünschte Stelle ziehen, dann »Struktur speichern«.");
    });
    card.querySelector(".bs-del").addEventListener("click", async () => {
      if (!confirm("Baustein löschen?")) return;
      await api("/api/bausteine/" + b.id, { method: "DELETE" });
      renderBausteine();
    });
    box.appendChild(card);
  }
}

document.getElementById("btn-new-baustein").addEventListener("click", async () => {
  const name = prompt("Name des neuen Bausteins:", "Neuer Baustein");
  if (!name) return;
  await api("/api/bausteine", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, category: "allgemein", content: "" }) });
  renderBausteine();
});

/* ---------- Anhang / Bilder ---------- */
document.getElementById("btn-upload").addEventListener("click", async () => {
  const files = document.getElementById("upload-files").files;
  const anhang = document.getElementById("upload-anhang").value || "1";
  const status = document.getElementById("upload-status");
  if (!files.length) { status.textContent = "Keine Datei ausgewählt."; return; }
  try {
    for (const f of files) {
      await fetch(`/api/document/${state.document.id}/images?filename=${encodeURIComponent(f.name)}&anhang=${anhang}`, {
        method: "POST", body: f,
      });
    }
    status.textContent = "Hochgeladen ✓";
    const res = await api("/api/document/" + state.document.id);
    state.images = res.images;
    renderImages();
  } catch (err) { status.textContent = "Fehler: " + err.message; }
  setTimeout(() => { status.textContent = ""; }, 3000);
});

function renderImages() {
  const box = document.getElementById("image-list");
  box.innerHTML = "";
  if (!state.images.length) { box.innerHTML = '<p class="hint">Noch keine Bilder hochgeladen.</p>'; return; }
  for (const img of state.images) {
    const card = document.createElement("div");
    card.className = "panel image-card";
    card.innerHTML = `
      <img src="/uploads/${state.document.id}/${encodeURIComponent(img.filename)}" alt="">
      <div class="image-meta">
        <strong>${esc(img.filename)}</strong>
        <span class="chip chip-ref">Verweis: [[abb:${img.id}]]</span>
        <label>Anhang <input type="number" min="1" value="${img.anhang}" class="img-anhang" style="width:70px"></label>
        <label>Bildunterschrift <input type="text" value="${esc(img.caption)}" class="img-caption"></label>
        <div class="actions">
          <button class="img-save">Speichern</button>
          <button class="img-del">Löschen</button>
        </div>
      </div>`;
    card.querySelector(".img-save").addEventListener("click", async () => {
      await api(`/api/document/${state.document.id}/images/${img.id}`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ anhang: card.querySelector(".img-anhang").value, caption: card.querySelector(".img-caption").value }),
      });
      img.anhang = Number(card.querySelector(".img-anhang").value);
      img.caption = card.querySelector(".img-caption").value;
    });
    card.querySelector(".img-del").addEventListener("click", async () => {
      if (!confirm("Bild löschen?")) return;
      await api(`/api/document/${state.document.id}/images/${img.id}`, { method: "DELETE" });
      state.images = state.images.filter(i => i.id !== img.id);
      renderImages();
    });
    box.appendChild(card);
  }
}

/* ---------- LaTeX ---------- */
async function refreshLatex() {
  const out = document.getElementById("latex-output");
  try {
    const res = await api("/api/document/" + state.document.id + "/latex");
    out.textContent = res.tex;
    document.getElementById("latex-status").textContent = "";
  } catch (err) { out.textContent = "Fehler: " + err.message; }
}

document.getElementById("btn-refresh-latex").addEventListener("click", refreshLatex);

document.getElementById("btn-compile").addEventListener("click", async () => {
  const status = document.getElementById("latex-status");
  status.textContent = "Kompiliere …";
  try {
    const res = await fetch(`/api/document/${state.document.id}/compile`, { method: "POST" });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || res.statusText);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = "gutachten.pdf"; a.click();
    URL.revokeObjectURL(url);
    status.textContent = "PDF erstellt ✓";
  } catch (err) { status.textContent = err.message; }
});

/* ---------- Init ---------- */
loadArts().then(loadProjects).then(() => showScreen("projects"))
  .catch(err => { document.body.innerHTML = "Fehler beim Laden: " + esc(err.message); });
