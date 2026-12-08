#!/usr/bin/env python3
"""SV App - Gutachter-LaTeX-System.

Stdlib-only backend: serves the web UI and a JSON API to manage the
report structure (drag & drop blocks), placeholder values and the
rendered LaTeX document. Runs on loopback only.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA_FILE = ROOT / "data" / "report.json"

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


def escape_latex(text):
    out = []
    for ch in text:
        out.append(LATEX_SPECIALS.get(ch, ch))
    return "".join(out)


SEED = {
    "blocks": [
        {
            "id": "b-deckblatt",
            "type": "section",
            "title": "Deckblatt",
            "content": "",
            "children": [
                {
                    "id": "b-titel",
                    "type": "paragraph",
                    "title": "Titel des Gutachtens",
                    "content": "{{titel}}",
                    "children": [],
                },
                {
                    "id": "b-gutachter",
                    "type": "paragraph",
                    "title": "Gutachter",
                    "content": "{{gutachter_name}}, {{gutachter_firma}}",
                    "children": [],
                },
                {
                    "id": "b-auftraggeber",
                    "type": "paragraph",
                    "title": "Auftraggeber",
                    "content": "{{auftraggeber}}",
                    "children": [],
                },
                {
                    "id": "b-datum",
                    "type": "paragraph",
                    "title": "Datum",
                    "content": "{{datum}}",
                    "children": [],
                },
            ],
        },
        {
            "id": "b-auftrag",
            "type": "section",
            "title": "1. Auftrag",
            "content": "{{auftrag}}",
            "children": [],
        },
        {
            "id": "b-gegenstand",
            "type": "section",
            "title": "2. Gegenstand der Begutachtung",
            "content": "{{gegenstand}}",
            "children": [],
        },
        {
            "id": "b-feststellungen",
            "type": "section",
            "title": "3. Feststellungen",
            "content": "{{feststellungen}}",
            "children": [],
        },
        {
            "id": "b-bewertung",
            "type": "section",
            "title": "4. Bewertung",
            "content": "{{bewertung}}",
            "children": [],
        },
        {
            "id": "b-schluss",
            "type": "section",
            "title": "5. Schluss",
            "content": "{{schluss}}",
            "children": [],
        },
    ],
    "values": {},
}


def load_data():
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(SEED, ensure_ascii=False, indent=2), encoding="utf-8")
    return json.loads(json.dumps(SEED))


def save_data(data):
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def collect_placeholders(blocks, acc=None):
    if acc is None:
        acc = []
    for block in blocks:
        for match in PLACEHOLDER_RE.finditer(block.get("content", "")):
            if match.group(1) not in acc:
                acc.append(match.group(1))
        collect_placeholders(block.get("children", []), acc)
    return acc


def render_content(content, values, raw):
    parts = []
    last = 0
    for match in PLACEHOLDER_RE.finditer(content):
        literal = content[last:match.start()]
        value = values.get(match.group(1), match.group(0))
        parts.append(literal if raw else escape_latex(literal))
        parts.append(value if raw else escape_latex(value))
        last = match.end()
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


def render_latex(data):
    body = []
    for block in data.get("blocks", []):
        body.extend(render_block(block, data.get("values", {}), 0))
    body_text = "\n".join(body).strip() + "\n"
    return (
        "\\documentclass[12pt,a4paper]{scrartcl}\n"
        "\\usepackage[utf8]{inputenc}\n"
        "\\usepackage[T1]{fontenc}\n"
        "\\usepackage[ngerman]{babel}\n"
        "\\usepackage{lmodern}\n"
        "\\usepackage[a4paper,margin=2.5cm]{geometry}\n"
        "\\usepackage{hyperref}\n"
        "\\begin{document}\n\n"
        f"{body_text}"
        "\\end{document}\n"
    )


CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "SVApp/1.0"

    def log_message(self, fmt, *args):
        pass

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, text, content_type="text/plain; charset=utf-8", status=200, download=None):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/document":
            data = load_data()
            self._send_json({"blocks": data.get("blocks", []), "placeholders": collect_placeholders(data.get("blocks", []))})
        elif path == "/api/values":
            data = load_data()
            self._send_json(data.get("values", {}))
        elif path == "/api/latex":
            self._send_json({"tex": render_latex(load_data())})
        elif path == "/api/tex/download":
            self._send_text(render_latex(load_data()), download="gutachten.tex")
        elif path == "/api/placeholders":
            data = load_data()
            self._send_json({"placeholders": collect_placeholders(data.get("blocks", []))})
        elif path == "/" or path == "/index.html":
            self._serve_static("index.html")
        elif path.startswith("/static/"):
            self._serve_static(path[len("/static/"):])
        else:
            self._send_json({"error": "not found"}, status=404)

    def do_PUT(self):
        path = urlparse(self.path).path
        data = load_data()
        if path == "/api/document":
            body = self._read_json()
            data["blocks"] = body.get("blocks", [])
            save_data(data)
            self._send_json({"ok": True, "placeholders": collect_placeholders(data["blocks"])})
        elif path == "/api/values":
            data["values"] = self._read_json()
            save_data(data)
            self._send_json({"ok": True})
        else:
            self._send_json({"error": "not found"}, status=404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/reset":
            save_data(json.loads(json.dumps(SEED)))
            self._send_json({"ok": True})
        elif path == "/api/compile":
            engine = shutil.which("pdflatex") or shutil.which("xelatex")
            if not engine:
                self._send_json({"error": "Kein LaTeX-Compiler (pdflatex/xelatex) auf dem Server installiert."}, status=501)
                return
            tex = render_latex(load_data())
            with tempfile.TemporaryDirectory() as tmp:
                tex_path = Path(tmp) / "gutachten.tex"
                tex_path.write_text(tex, encoding="utf-8")
                subprocess.run([engine, "-interaction=nonstopmode", "gutachten.tex"], cwd=tmp,
                               capture_output=True, timeout=120)
                pdf_path = Path(tmp) / "gutachten.pdf"
                if not pdf_path.exists():
                    self._send_json({"error": "Kompilierung fehlgeschlagen."}, status=500)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Disposition", 'attachment; filename="gutachten.pdf"')
                self.send_header("Content-Length", str(pdf_path.stat().st_size))
                self.end_headers()
                self.wfile.write(pdf_path.read_bytes())
        else:
            self._send_json({"error": "not found"}, status=404)

    def _serve_static(self, name):
        target = (STATIC / name).resolve()
        if not str(target).startswith(str(STATIC.resolve())) or not target.is_file():
            self._send_json({"error": "not found"}, status=404)
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(target.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    host = "127.0.0.1"
    port = int(os.environ.get("SV_APP_PORT", "8000"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"SV App laeuft auf http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
