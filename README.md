# SV App – Gutachter-LaTeX-System

Weboberfläche zum Erstellen von Gutachten als LaTeX-Dokument:

- **Struktur per Drag & Drop**: Textbausteine (Abschnitte, Text, Roh-LaTeX) aus der
  Palette in die Dokumentstruktur ziehen, umordnen und in Abschnitten verschachteln.
- **Platzhalter**: Beliebige `{{platzhalter}}` in Bausteinen einfügen (per Button oder manuell).
- **Texteingabe**: Alle Platzhalter erscheinen automatisch als Formular und können befüllt werden.
- **LaTeX-Vorschau**: Generiertes `.tex` ansehen/herunterladen; PDF-Kompilierung, sofern
  `pdflatex`/`xelatex` auf dem Server installiert ist.

## Start

Alles in einem (holt das Repo, startet den Server, öffnet den Browser):

```bash
./start.sh
```

Schnellstart ohne Download (Repo liegt bereits lokal, z. B. zum Ausprobieren):

```bash
./start-lokal.sh
```

oder manuell:

```bash
python3 server.py
```

Dann im Browser öffnen: http://127.0.0.1:8000

Nur Python-Standardbibliothek nötig – keine Installation von Paketen erforderlich.
Optional: `pdflatex` oder `xelatex` installieren, um direkt PDFs kompilieren zu können.

Umgebungsvariablen: `SV_APP_DIR` (Zielverzeichnis), `SV_APP_BRANCH` (Branch), `SV_APP_PORT` (Port).

## Aufbau

- `server.py` – HTTP-Server (nur Loopback, 127.0.0.1:8000) mit JSON-API und LaTeX-Rendering
- `static/` – Weboberfläche (vanilla HTML/CSS/JS, Drag & Drop per HTML5-DnD)
- `data/report.json` – gespeicherte Struktur und Platzhalter-Werte (wird beim ersten Start angelegt)

## API

| Methode | Pfad | Beschreibung |
| --- | --- | --- |
| GET | `/api/document` | Struktur + gefundene Platzhalter |
| PUT | `/api/document` | Struktur speichern |
| GET/PUT | `/api/values` | Platzhalter-Werte lesen/speichern |
| GET | `/api/latex` | Gerendertes LaTeX |
| GET | `/api/tex/download` | `.tex`-Datei |
| POST | `/api/compile` | PDF kompilieren (falls TeX-Engine vorhanden) |
| POST | `/api/reset` | Beispielstruktur wiederherstellen |
