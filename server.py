#!/usr/bin/env python3
"""SV App - Gutachter-LaTeX-System.

Stdlib-only backend: SQLite database for projects/documents/text blocks/images,
JSON API and LaTeX rendering (table of contents, appendix with figures,
label/ref cross-references). Runs on loopback only.
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA = ROOT / "data"
DB_FILE = DATA / "svapp.db"
UPLOADS = DATA / "uploads"

HOST = "127.0.0.1"
PORT = int(os.environ.get("SV_APP_PORT", "8000"))

LATEX_SPECIALS = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}

PLACEHOLDER_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
REF_RE = re.compile(r"\[\[\s*(abb|anh)\s*:\s*([A-Za-z0-9_-]+?)\s*\]\]")

DOCUMENT_ARTS = {
    "gutachten": "Gutachten",
    "terminsbericht": "Terminsbericht",
    "stellungnahme": "Stellungnahme",
}

PROJECT_VALUE_MAP = {
    "nummer": "nummer",
    "titel": "titel",
    "auftraggeber": "auftraggeber",
    "auftragnehmer": "auftragnehmer",
    "einsatzort": "einsatzort",
}


def escape_latex(text):
    return "".join(LATEX_SPECIALS.get(ch, ch) for ch in text)


def get_db():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_FILE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nummer TEXT NOT NULL UNIQUE,
  titel TEXT NOT NULL DEFAULT '',
  art TEXT NOT NULL DEFAULT 'gutachten',
  auftraggeber TEXT NOT NULL DEFAULT '',
  auftragnehmer TEXT NOT NULL DEFAULT '',
  einsatzort TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  art TEXT NOT NULL,
  name TEXT NOT NULL DEFAULT '',
  blocks TEXT NOT NULL DEFAULT '[]',
  doc_values TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS bausteine (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'allgemein',
  content TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS images (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  filename TEXT NOT NULL,
  anhang INTEGER NOT NULL DEFAULT 1,
  caption TEXT NOT NULL DEFAULT ''
);
"""


def seed_bausteine(db):
    if db.execute("SELECT COUNT(*) c FROM bausteine").fetchone()["c"]:
        return
    rows = [
        ("Haftungsausschluss", "rechtliches",
         "Dieses Dokument dient ausschließlich der internen Verwendung. "
         "Eine Haftung für die Richtigkeit und Vollständigkeit der Angaben wird - soweit gesetzlich zulässig - ausgeschlossen."),
        ("Allgemeine Hinweise", "allgemein",
         "Die Begutachtung erfolgte nach bestem Wissen und Gewissen auf Grundlage der vorgelegten Unterlagen und des Ortstermins vom {{datum}}."),
        ("Unterschriftenblock", "formal",
         "\\vspace{2cm}\\noindent Ort, Datum: {{einsatzort}}, {{datum}}\\vspace{1.5cm}\\noindent {{gutachter_name}}"),
    ]
    db.executemany("INSERT INTO bausteine (name, category, content) VALUES (?,?,?)", rows)


def seed_project(db):
    if db.execute("SELECT COUNT(*) c FROM projects").fetchone()["c"]:
        return
    cur = db.execute(
        "INSERT INTO projects (nummer, titel, art, auftraggeber, auftragnehmer, einsatzort) VALUES (?,?,?,?,?,?)",
        ("SV-2025-001", "Beispielprojekt", "gutachten", "Max Mustermann", "Musterbau GmbH", "Musterstadt"),
    )
    pid = cur.lastrowid
    blocks, values = template_blocks("gutachten")
    for key, field in PROJECT_VALUE_MAP.items():
        row = db.execute(f"SELECT {field} v FROM projects WHERE id=?", (pid,)).fetchone()
        if row and row["v"]:
            values[key] = row["v"]
    values["datum"] = time.strftime("%d.%m.%Y")
    db.execute(
        "INSERT INTO documents (project_id, art, name, blocks, doc_values) VALUES (?,?,?,?,?)",
        (pid, "gutachten", "Gutachten", json.dumps(blocks, ensure_ascii=False), json.dumps(values, ensure_ascii=False)),
    )


def init_db():
    db = get_db()
    db.executescript(SCHEMA)
    seed_bausteine(db)
    seed_project(db)
    db.commit()
    db.close()


def new_id(prefix):
    return f"{prefix}-{int(time.time()*1000)}-{os.urandom(3).hex()}"


def template_blocks(art):
    if art == "terminsbericht":
        return [
            {"id": new_id("b"), "type": "section", "title": "Deckblatt", "content": "", "children": [
                {"id": new_id("b"), "type": "paragraph", "title": "Titel", "content": "Terminsbericht {{nummer}}", "children": []},
                {"id": new_id("b"), "type": "paragraph", "title": "Auftraggeber", "content": "{{auftraggeber}}", "children": []},
                {"id": new_id("b"), "type": "paragraph", "title": "Auftragnehmer", "content": "{{auftragnehmer}}", "children": []},
                {"id": new_id("b"), "type": "paragraph", "title": "Ortstermin", "content": "{{einsatzort}}, {{datum}}", "children": []},
            ]},
            {"id": new_id("b"), "type": "section", "title": "1. Termin und Teilnehmer", "content": "{{teilnehmer}}", "children": []},
            {"id": new_id("b"), "type": "section", "title": "2. Feststellungen vor Ort", "content": "{{feststellungen}}", "children": []},
            {"id": new_id("b"), "type": "section", "title": "3. Ergebnis", "content": "{{ergebnis}}", "children": []},
        ], {}
    if art == "stellungnahme":
        return [
            {"id": new_id("b"), "type": "section", "title": "Deckblatt", "content": "", "children": [
                {"id": new_id("b"), "type": "paragraph", "title": "Titel", "content": "Stellungnahme {{nummer}}", "children": []},
                {"id": new_id("b"), "type": "paragraph", "title": "Auftraggeber", "content": "{{auftraggeber}}", "children": []},
                {"id": new_id("b"), "type": "paragraph", "title": "Einsatzort", "content": "{{einsatzort}}", "children": []},
            ]},
            {"id": new_id("b"), "type": "section", "title": "1. Anlass", "content": "{{anlass}}", "children": []},
            {"id": new_id("b"), "type": "section", "title": "2. Stellungnahme", "content": "{{stellungnahme}}", "children": []},
            {"id": new_id("b"), "type": "section", "title": "3. Schlussbemerkung", "content": "{{schluss}}", "children": []},
        ], {}
    return [
        {"id": new_id("b"), "type": "section", "title": "Deckblatt", "content": "", "children": [
            {"id": new_id("b"), "type": "paragraph", "title": "Titel", "content": "{{titel}}", "children": []},
            {"id": new_id("b"), "type": "paragraph", "title": "Gutachtensnummer", "content": "{{nummer}}", "children": []},
            {"id": new_id("b"), "type": "paragraph", "title": "Gutachter", "content": "{{gutachter_name}}, {{gutachter_firma}}", "children": []},
            {"id": new_id("b"), "type": "paragraph", "title": "Auftraggeber", "content": "{{auftraggeber}}", "children": []},
            {"id": new_id("b"), "type": "paragraph", "title": "Auftragnehmer", "content": "{{auftragnehmer}}", "children": []},
            {"id": new_id("b"), "type": "paragraph", "title": "Einsatzort", "content": "{{einsatzort}}", "children": []},
            {"id": new_id("b"), "type": "paragraph", "title": "Datum", "content": "{{datum}}", "children": []},
        ]},
        {"id": new_id("b"), "type": "section", "title": "1. Auftrag", "content": "{{auftrag}}", "children": []},
        {"id": new_id("b"), "type": "section", "title": "2. Gegenstand der Begutachtung", "content": "{{gegenstand}}", "children": []},
        {"id": new_id("b"), "type": "section", "title": "3. Feststellungen", "content": "{{feststellungen}}", "children": []},
        {"id": new_id("b"), "type": "section", "title": "4. Bewertung", "content": "{{bewertung}}", "children": []},
        {"id": new_id("b"), "type": "section", "title": "5. Schluss", "content": "{{schluss}}", "children": []},
    ], {}


def collect_placeholders(blocks, acc=None):
    if acc is None:
        acc = []
    for block in blocks:
        for m in PLACEHOLDER_RE.finditer(block.get("content", "")):
            if m.group(1) not in acc:
                acc.append(m.group(1))
        collect_placeholders(block.get("children", []), acc)
    return acc


def render_content(content, values, raw):
    tokens = []
    for m in REF_RE.finditer(content):
        kind, ident = m.group(1), m.group(2)
        repl = f"Abbildung~\\ref{{abb:{ident}}}" if kind == "abb" else f"Anhang~\\ref{{anh:{ident}}}"
        tokens.append((m.start(), m.end(), repl))
    parts = []
    last = 0
    spans = []
    for m in PLACEHOLDER_RE.finditer(content):
        spans.append((m.start(), m.end(), ("ph", m.group(1))))
    merged = sorted(spans + [(s, e, ("ref", r)) for s, e, r in tokens])
    for start, end, (kind, val) in merged:
        literal = content[last:start]
        parts.append(literal if raw else escape_latex(literal))
        if kind == "ph":
            v = values.get(val, "{{" + val + "}}")
            parts.append(v if raw else escape_latex(v))
        else:
            parts.append(val)
        last = end
    tail = content[last:]
    parts.append(tail if raw else escape_latex(tail))
    return "".join(parts)


def render_block(block, values, depth=0):
    lines = []
    rendered = render_content(block.get("content", ""), values, block.get("raw", False))
    title = block.get("title", "")
    if block.get("type") == "section":
        heading = {0: "\\section", 1: "\\subsection", 2: "\\subsubsection"}.get(depth, "\\paragraph")
        lines.append(f"{heading}{{{escape_latex(title)}}}")
        if rendered.strip():
            lines.append(rendered.strip())
        lines.append("")
        for child in block.get("children", []):
            lines.extend(render_block(child, values, depth + 1))
    else:
        if title:
            lines.append(f"\\textbf{{{escape_latex(title)}}}")
        if rendered.strip():
            lines.append(rendered.strip())
            lines.append("")
        for child in block.get("children", []):
            lines.extend(render_block(child, values, depth))
    return lines


def render_appendix(images):
    lines = []
    if not images:
        return lines
    by_anhang = {}
    for img in images:
        by_anhang.setdefault(img["anhang"], []).append(img)
    lines.append("\\appendix")
    lines.append("")
    for anhang in sorted(by_anhang):
        lines.append(f"\\section*{{Anhang {anhang}}}\\label{{anh:{anhang}}}")
        lines.append("\\addcontentsline{toc}{section}{Anhang %d}" % anhang)
        lines.append("")
        for img in sorted(by_anhang[anhang], key=lambda i: i["id"]):
            rel = f"uploads/{img['document_id']}/{img['filename']}"
            lines.append("\\begin{figure}[H]")
            lines.append("\\centering")
            lines.append(f"\\includegraphics[width=0.9\\textwidth]{{{rel}}}")
            caption = img["caption"] or img["filename"]
            lines.append(f"\\caption{{{escape_latex(caption)}}}\\label{{abb:{img['id']}}}")
            lines.append("\\end{figure}")
            lines.append("")
    return lines


def render_latex(doc, blocks, values, images):
    body = []
    for block in blocks:
        body.extend(render_block(block, values, 0))
    body.extend(render_appendix(images))
    body_text = "\n".join(body).strip() + "\n"
    return (
        "\\documentclass[12pt,a4paper]{scrartcl}\n"
        "\\usepackage[utf8]{inputenc}\n"
        "\\usepackage[T1]{fontenc}\n"
        "\\usepackage[ngerman]{babel}\n"
        "\\usepackage{lmodern}\n"
        "\\usepackage[a4paper,margin=2.5cm]{geometry}\n"
        "\\usepackage{graphicx}\n"
        "\\usepackage{float}\n"
        "\\usepackage{hyperref}\n"
        "\\begin{document}\n\n"
        "\\tableofcontents\n"
        "\\newpage\n\n"
        f"{body_text}"
        "\\end{document}\n"
    )


CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
    ".svg": "image/svg+xml",
}


def safe_filename(name):
    name = Path(name).name
    return re.sub(r"[^A-Za-z0-9._-]", "_", name) or "datei"


class Handler(BaseHTTPRequestHandler):
    server_version = "SVApp/2.0"

    def log_message(self, fmt, *args):
        pass

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, data, content_type="text/plain; charset=utf-8", status=200, download=None):
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _read_raw(self):
        length = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(length) if length else b""

    def _doc(self, doc_id):
        db = get_db()
        row = db.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        db.close()
        return row

    def _images(self, doc_id):
        db = get_db()
        rows = db.execute("SELECT * FROM images WHERE document_id=? ORDER BY anhang, id", (doc_id,)).fetchall()
        db.close()
        return [dict(r) for r in rows]

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        q = parse_qs(parsed.query)
        if path == "/api/arts":
            self._send_json({"arts": DOCUMENT_ARTS})
        elif path == "/api/projects":
            db = get_db()
            rows = db.execute("SELECT * FROM projects ORDER BY nummer").fetchall()
            db.close()
            self._send_json({"projects": [dict(r) for r in rows]})
        elif path == "/api/documents":
            pid = q.get("project_id", [None])[0]
            db = get_db()
            if pid:
                rows = db.execute("SELECT * FROM documents WHERE project_id=? ORDER BY id", (pid,)).fetchall()
            else:
                rows = db.execute("SELECT * FROM documents ORDER BY id").fetchall()
            db.close()
            self._send_json({"documents": [dict(r) for r in rows]})
        elif path.startswith("/api/document/"):
            rest = path[len("/api/document/"):]
            parts = rest.split("/")
            doc_id = int(parts[0])
            doc = self._doc(doc_id)
            if not doc:
                self._send_json({"error": "Dokument nicht gefunden"}, status=404)
                return
            blocks = json.loads(doc["blocks"])
            values = json.loads(doc["doc_values"])
            images = self._images(doc_id)
            if len(parts) == 1:
                self._send_json({
                    "document": dict(doc),
                    "blocks": blocks,
                    "values": values,
                    "placeholders": collect_placeholders(blocks),
                    "images": images,
                })
            elif parts[1] == "latex":
                self._send_json({"tex": render_latex(doc, blocks, values, images)})
            elif parts[1] == "tex" and len(parts) == 3 and parts[2] == "download":
                self._send_text(render_latex(doc, blocks, values, images), download="gutachten.tex")
            else:
                self._send_json({"error": "not found"}, status=404)
        elif path == "/api/bausteine":
            db = get_db()
            rows = db.execute("SELECT * FROM bausteine ORDER BY category, name").fetchall()
            db.close()
            self._send_json({"bausteine": [dict(r) for r in rows]})
        elif path.startswith("/uploads/"):
            self._serve_upload(path[len("/uploads/"):])
        elif path == "/" or path == "/index.html":
            self._serve_static("index.html")
        elif path.startswith("/static/"):
            self._serve_static(path[len("/static/"):])
        else:
            self._send_json({"error": "not found"}, status=404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        q = parse_qs(parsed.query)
        if path == "/api/projects":
            body = self._read_json()
            nummer = (body.get("nummer") or "").strip()
            if not nummer:
                self._send_json({"error": "Gutachtensnummer fehlt."}, status=400)
                return
            db = get_db()
            try:
                cur = db.execute(
                    "INSERT INTO projects (nummer, titel, art, auftraggeber, auftragnehmer, einsatzort) VALUES (?,?,?,?,?,?)",
                    (nummer, body.get("titel", ""), body.get("art", "gutachten"),
                     body.get("auftraggeber", ""), body.get("auftragnehmer", ""), body.get("einsatzort", "")),
                )
                db.commit()
                row = db.execute("SELECT * FROM projects WHERE id=?", (cur.lastrowid,)).fetchone()
                self._send_json({"project": dict(row)}, status=201)
            except sqlite3.IntegrityError:
                self._send_json({"error": f"Projektnummer {nummer} existiert bereits."}, status=409)
            finally:
                db.close()
        elif path == "/api/documents":
            body = self._read_json()
            pid = body.get("project_id")
            art = body.get("art", "gutachten")
            if art not in DOCUMENT_ARTS:
                self._send_json({"error": "Unbekannte Dokumentenart."}, status=400)
                return
            db = get_db()
            proj = db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
            if not proj:
                db.close()
                self._send_json({"error": "Projekt nicht gefunden."}, status=404)
                return
            blocks, values = template_blocks(art)
            for key, field in PROJECT_VALUE_MAP.items():
                if proj[field]:
                    values[key] = proj[field]
            values["datum"] = time.strftime("%d.%m.%Y")
            name = body.get("name") or DOCUMENT_ARTS[art]
            cur = db.execute(
                "INSERT INTO documents (project_id, art, name, blocks, doc_values) VALUES (?,?,?,?,?)",
                (pid, art, name, json.dumps(blocks, ensure_ascii=False), json.dumps(values, ensure_ascii=False)),
            )
            db.commit()
            row = db.execute("SELECT * FROM documents WHERE id=?", (cur.lastrowid,)).fetchone()
            db.close()
            self._send_json({"document": dict(row)}, status=201)
        elif path == "/api/bausteine":
            body = self._read_json()
            db = get_db()
            cur = db.execute("INSERT INTO bausteine (name, category, content) VALUES (?,?,?)",
                             (body.get("name", "Neuer Baustein"), body.get("category", "allgemein"), body.get("content", "")))
            db.commit()
            row = db.execute("SELECT * FROM bausteine WHERE id=?", (cur.lastrowid,)).fetchone()
            db.close()
            self._send_json({"baustein": dict(row)}, status=201)
        elif path.startswith("/api/document/") and path.endswith("/images"):
            doc_id = int(path.split("/")[3])
            doc = self._doc(doc_id)
            if not doc:
                self._send_json({"error": "Dokument nicht gefunden"}, status=404)
                return
            filename = safe_filename(q.get("filename", ["upload"])[0])
            anhang = int(q.get("anhang", ["1"])[0])
            data = self._read_raw()
            if not data:
                self._send_json({"error": "Keine Datei uebertragen."}, status=400)
                return
            dest_dir = UPLOADS / str(doc_id)
            dest_dir.mkdir(parents=True, exist_ok=True)
            stem, suffix = os.path.splitext(filename)
            target = dest_dir / filename
            i = 1
            while target.exists():
                target = dest_dir / f"{stem}-{i}{suffix}"
                i += 1
            target.write_bytes(data)
            db = get_db()
            cur = db.execute("INSERT INTO images (document_id, filename, anhang) VALUES (?,?,?)",
                             (doc_id, target.name, anhang))
            db.commit()
            row = db.execute("SELECT * FROM images WHERE id=?", (cur.lastrowid,)).fetchone()
            db.close()
            self._send_json({"image": dict(row)}, status=201)
        elif path.startswith("/api/document/") and path.endswith("/compile"):
            doc_id = int(path.split("/")[3])
            doc = self._doc(doc_id)
            if not doc:
                self._send_json({"error": "Dokument nicht gefunden"}, status=404)
                return
            engine = shutil.which("pdflatex") or shutil.which("xelatex")
            if not engine:
                self._send_json({"error": "Kein LaTeX-Compiler (pdflatex/xelatex) auf dem Server installiert."}, status=501)
                return
            blocks = json.loads(doc["blocks"])
            values = json.loads(doc["doc_values"])
            tex = render_latex(doc, blocks, values, self._images(doc_id))
            with tempfile.TemporaryDirectory() as tmp:
                tex_path = Path(tmp) / "gutachten.tex"
                tex_path.write_text(tex, encoding="utf-8")
                subprocess.run([engine, "-interaction=nonstopmode", "gutachten.tex"], cwd=tmp, capture_output=True, timeout=120)
                subprocess.run([engine, "-interaction=nonstopmode", "gutachten.tex"], cwd=tmp, capture_output=True, timeout=120)
                pdf_path = Path(tmp) / "gutachten.pdf"
                if not pdf_path.exists():
                    self._send_json({"error": "Kompilierung fehlgeschlagen."}, status=500)
                    return
                self._send_text(pdf_path.read_bytes(), content_type="application/pdf", download="gutachten.pdf")
        elif path == "/api/reset":
            if DB_FILE.exists():
                DB_FILE.unlink()
            shutil.rmtree(UPLOADS, ignore_errors=True)
            init_db()
            self._send_json({"ok": True})
        else:
            self._send_json({"error": "not found"}, status=404)

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json()
        if path.startswith("/api/projects/"):
            pid = int(path.split("/")[3])
            db = get_db()
            row = db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
            if not row:
                db.close()
                self._send_json({"error": "Projekt nicht gefunden"}, status=404)
                return
            fields = {k: body.get(k, row[k]) for k in ("nummer", "titel", "art", "auftraggeber", "auftragnehmer", "einsatzort")}
            try:
                db.execute("UPDATE projects SET nummer=?, titel=?, art=?, auftraggeber=?, auftragnehmer=?, einsatzort=? WHERE id=?",
                           (*fields.values(), pid))
                db.commit()
                row = db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
                self._send_json({"project": dict(row)})
            except sqlite3.IntegrityError:
                self._send_json({"error": "Projektnummer existiert bereits."}, status=409)
            finally:
                db.close()
        elif path.startswith("/api/document/"):
            parts = path.split("/")
            doc_id = int(parts[3])
            doc = self._doc(doc_id)
            if not doc:
                self._send_json({"error": "Dokument nicht gefunden"}, status=404)
                return
            db = get_db()
            if len(parts) == 4:
                db.execute("UPDATE documents SET blocks=?, updated_at=datetime('now') WHERE id=?",
                           (json.dumps(body.get("blocks", []), ensure_ascii=False), doc_id))
                db.commit()
                blocks = body.get("blocks", [])
                self._send_json({"ok": True, "placeholders": collect_placeholders(blocks)})
            elif parts[4] == "values":
                db.execute("UPDATE documents SET doc_values=?, updated_at=datetime('now') WHERE id=?",
                           (json.dumps(body, ensure_ascii=False), doc_id))
                db.commit()
                self._send_json({"ok": True})
            elif parts[4] == "images" and len(parts) == 6:
                img_id = int(parts[5])
                db.execute("UPDATE images SET anhang=?, caption=? WHERE id=? AND document_id=?",
                           (int(body.get("anhang", 1)), body.get("caption", ""), img_id, doc_id))
                db.commit()
                row = db.execute("SELECT * FROM images WHERE id=?", (img_id,)).fetchone()
                self._send_json({"image": dict(row) if row else None})
            else:
                db.close()
                self._send_json({"error": "not found"}, status=404)
                return
            db.close()
        elif path.startswith("/api/bausteine/"):
            bid = int(path.split("/")[3])
            db = get_db()
            db.execute("UPDATE bausteine SET name=?, category=?, content=? WHERE id=?",
                       (body.get("name", ""), body.get("category", "allgemein"), body.get("content", ""), bid))
            db.commit()
            row = db.execute("SELECT * FROM bausteine WHERE id=?", (bid,)).fetchone()
            db.close()
            self._send_json({"baustein": dict(row) if row else None})
        else:
            self._send_json({"error": "not found"}, status=404)

    def do_DELETE(self):
        path = urlparse(self.path).path
        parts = path.split("/")
        if path.startswith("/api/projects/") and len(parts) == 4:
            db = get_db()
            db.execute("DELETE FROM projects WHERE id=?", (int(parts[3]),))
            db.commit()
            db.close()
            self._send_json({"ok": True})
        elif path.startswith("/api/bausteine/") and len(parts) == 4:
            db = get_db()
            db.execute("DELETE FROM bausteine WHERE id=?", (int(parts[3]),))
            db.commit()
            db.close()
            self._send_json({"ok": True})
        elif path.startswith("/api/document/") and len(parts) == 6 and parts[4] == "images":
            doc_id, img_id = int(parts[3]), int(parts[5])
            db = get_db()
            row = db.execute("SELECT * FROM images WHERE id=? AND document_id=?", (img_id, doc_id)).fetchone()
            if row:
                db.execute("DELETE FROM images WHERE id=?", (img_id,))
                db.commit()
                f = UPLOADS / str(doc_id) / row["filename"]
                if f.exists():
                    f.unlink()
            db.close()
            self._send_json({"ok": True})
        else:
            self._send_json({"error": "not found"}, status=404)

    def _serve_static(self, name):
        target = (STATIC / name).resolve()
        if not str(target).startswith(str(STATIC.resolve())) or not target.is_file():
            self._send_json({"error": "not found"}, status=404)
            return
        self._send_text(target.read_bytes(), CONTENT_TYPES.get(target.suffix, "application/octet-stream"))

    def _serve_upload(self, rel):
        target = (UPLOADS / rel).resolve()
        if not str(target).startswith(str(UPLOADS.resolve())) or not target.is_file():
            self._send_json({"error": "not found"}, status=404)
            return
        self._send_text(target.read_bytes(), CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream"))


def main():
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"SV App laeuft auf http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
